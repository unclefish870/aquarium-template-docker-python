"""Parallel workers for jobs (DAT-11).

Threads for I/O-bound work and external tools, processes for CPU-bound Python code; which one comes
from `jobs.executor`, measured with scripts/benchmark. How many items run at a time is not a
setting: the `Controller` of adaptive-concurrency tunes it from the measured time of each item, and
adds a worker only while that raises the throughput. It runs between 1 and the cores of the
container for processes, up to four times as many, at most 32, for threads. The job's thread
stores the workers' results per batch; a worker writes to SQLite only for a change it must record
first, in one short transaction (DAT-11, DAT-12).

The package does one thing here, the decision; `WorkerTuner` is the only code that knows it, so that
it can be replaced in one place. The pool, the order of the results, the stop and the progress
remain this module's and the runner's.
"""

import logging
import logging.handlers
import multiprocessing
import signal
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Executor, Future, ProcessPoolExecutor, ThreadPoolExecutor
from concurrent.futures.thread import WorkerContext
from contextlib import contextmanager
from typing import Literal, cast

from adaptive_concurrency import AdaptiveConfig, Controller, Observation, Setting

from app.kernel import threads
from app.kernel.events import Event

type Kind = Literal["thread", "process"]

logger = logging.getLogger(__name__)

# Threads mostly wait for files and tools; they may outnumber the cores, within these limits.
THREADS_PER_CORE = 4
MAX_THREADS = 32


def ceiling(kind: Kind, cores: int) -> int:
    """The most workers a job may use: the container's cores for processes, more for threads."""
    cores = max(1, cores)
    return cores if kind == "process" else min(MAX_THREADS, THREADS_PER_CORE * cores)


class WorkerTuner:
    """How many items run at a time, decided by adaptive-concurrency's `Controller`.

    Each finished item is one observation: the setting it was started under and how long it took.
    The controller compares the throughput of the settings it tried and keeps a worker only while
    it pays; the batch size of the package stays 1, because the runner cuts its transactions
    itself.

    Args:
        start: The workers to start with.
        maximum: The most workers.
    """

    def __init__(self, start: int, maximum: int) -> None:
        maximum = max(1, maximum)
        config = AdaptiveConfig(
            label="items",
            workers=max(1, min(start, maximum)),
            max_workers=maximum,
            min_workers=1,
            batch_size=1,
            max_batch_size=1,
        )
        self._controller = Controller(config)

    @property
    def workers(self) -> int:
        """Items to keep in flight now."""
        return int(self._controller.setting.workers)

    @property
    def setting(self) -> Setting:
        """The setting an item starts under, handed back with its time."""
        return self._controller.setting

    def finished(self, setting: Setting, seconds: float) -> None:
        """Takes the time of one item; the controller may change the workers."""
        change = self._controller.observe(
            Observation(setting, 1, seconds, ok=True, size_fault=False)
        )
        if change:
            logger.debug("workers %s: %s", self.workers, change)


class PoolWorkers:
    """Runs items in a pool of threads or processes, results in the items' order.

    A job hands all its items to one `map` call, so that the pool starts once per job. The pool
    has room for the ceiling; how many items are in flight, the tuner decides.

    Args:
        kind: `thread` or `process`.
        cores: The cores of the container (`platform.capacity`).
        initialize: Runs once in each worker process, before its first item: Django's setup,
            so that an item writes to the database like the job's own process (DAT-11). It
            must be picklable, a function of a module with its arguments.
    """

    def __init__(
        self, kind: Kind, cores: int, initialize: Callable[[], object] | None = None
    ) -> None:
        self._kind = kind
        self._cores = max(1, cores)
        self._initialize = initialize

    def map[T, R](
        self, function: Callable[[T], R], items: Iterable[T], stop: Callable[[], bool]
    ) -> Iterator[R]:
        """Applies the function to the items until `stop` is true; running items are finished."""
        maximum = ceiling(self._kind, self._cores)
        tuner = WorkerTuner(min(self._cores, maximum), maximum)
        timings: deque[tuple[Setting, float]] = deque()
        lock = threading.Lock()
        with _pool(maximum, self._kind, function, self._initialize) as (executor, call):
            source = iter(items)
            running: deque[Future[R]] = deque()
            while True:
                _start(
                    executor, call, source, running, stop=stop, tuner=tuner, timings=(timings, lock)
                )
                if not running:
                    return
                result = running.popleft().result()
                with lock:
                    finished = list(timings)
                    timings.clear()
                for setting, seconds in finished:
                    tuner.finished(setting, seconds)
                yield result


def _start[T, R](  # noqa: PLR0913 - one dispatch step
    executor: Executor,
    call: Callable[[T], R],
    source: Iterator[T],
    running: deque[Future[R]],
    *,
    stop: Callable[[], bool],
    tuner: WorkerTuner,
    timings: tuple[deque[tuple[Setting, float]], threading.Lock],
) -> None:
    """Starts items until the tuner's workers are in flight, the items end or a stop."""
    while len(running) < tuner.workers and not stop():
        item = next(source, _END)
        if item is _END:
            return
        future = executor.submit(call, item)  # type: ignore[arg-type]  # the source's items are the function's items
        future.add_done_callback(_timer(tuner.setting, time.monotonic(), timings))
        running.append(future)


def _timer[R](
    setting: Setting, started: float, timings: tuple[deque[tuple[Setting, float]], threading.Lock]
) -> Callable[[Future[R]], None]:
    """Records how long an item took, when its future is done (in the pool's thread)."""
    found, lock = timings

    def done(_future: Future[R]) -> None:
        with lock:
            found.append((setting, time.monotonic() - started))

    return done


_END = object()


@contextmanager
def _pool[T, R](
    count: int, kind: Kind, function: Callable[[T], R], initialize: Callable[[], object] | None
) -> Iterator[tuple[Executor, Callable[[T], R]]]:
    """A thread pool, or a process pool, with the function each item is submitted to.

    Each process gets the function once when it starts, not with every item, ignores Ctrl+C,
    which the terminal sends to the whole process group (the job's own process decides when to
    stop, DAT-10), logs through this process (LOG-07) and runs `initialize`.
    """
    if kind == "thread":
        with _ProgramThreads(count) as executor:
            yield executor, _in_unit(function)
        return
    context = multiprocessing.get_context("forkserver")
    queue = context.Queue()
    listener = logging.handlers.QueueListener(
        queue, *logging.getLogger().handlers, respect_handler_level=True
    )
    listener.start()
    try:
        with ProcessPoolExecutor(
            count,
            mp_context=context,
            initializer=_start_worker,
            initargs=(queue, cast("Callable[[object], object]", function), initialize),
        ) as executor:
            yield executor, _call  # type: ignore[misc]  # each worker applies `function`, set when it starts
    finally:
        listener.stop()


# The function of this worker process, set once by `_start_worker`.
_FUNCTION: Callable[[object], object] | None = None


def _start_worker(
    queue: multiprocessing.Queue[logging.LogRecord],
    function: Callable[[object], object],
    initialize: Callable[[], object] | None,
) -> None:
    """Runs once in each worker process."""
    global _FUNCTION  # noqa: PLW0603 - one function per worker process, set at its start
    _FUNCTION = function
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    root = logging.getLogger()
    root.handlers[:] = [_EventQueueHandler(queue)]
    root.setLevel(logging.DEBUG)
    if initialize is not None:
        initialize()


def _call(item: object) -> object:
    """Applies the worker's function to one item."""
    if _FUNCTION is None:  # pragma: no cover - `_start_worker` always runs first
        raise RuntimeError(item)
    return _FUNCTION(item)


class _EventQueueHandler(logging.handlers.QueueHandler):
    """Keeps the event as the message and the traceback as text, so the parent formats them."""

    def prepare(self, record: logging.LogRecord) -> logging.LogRecord:
        """Returns a picklable copy of the record."""
        copy = logging.makeLogRecord(record.__dict__)
        if copy.exc_info:
            copy.exc_text = logging.Formatter().formatException(copy.exc_info)
            copy.exc_info = None
        if not isinstance(copy.msg, Event):
            copy.msg = copy.getMessage()
        copy.args = None
        return copy


class _ClosingContext(WorkerContext):
    """A pool thread's context: when the thread ends, its connections close (kernel/threads.py)."""

    def finalize(self) -> None:
        """Runs in the pool thread itself, as its last step."""
        threads.ending()


class _ProgramThreads(ThreadPoolExecutor):
    """A thread pool whose threads close their connections like a `ProgramThread`."""

    @classmethod
    def prepare_context(  # type: ignore[override]  # one signature for both overloads
        cls, initializer: Callable[..., object] | None, initargs: tuple[object, ...]
    ) -> tuple[Callable[[], WorkerContext], Callable[..., object]]:
        """The thread's context closes its connections when the thread ends."""
        return _ClosingContext.prepare(initializer, initargs)  # type: ignore[arg-type]  # the thread pool's own types of the initializer


def _in_unit[T, R](function: Callable[[T], R]) -> Callable[[T], R]:
    """Each item is a unit of work of its pool thread (DAT-14, kernel/threads.py).

    A connection to a file a restore replaced is opened anew before the item; the pool closes
    its threads' connections when they end (`_ProgramThreads`).
    """

    def item(value: T) -> R:
        threads.unit()
        return function(value)

    return item
