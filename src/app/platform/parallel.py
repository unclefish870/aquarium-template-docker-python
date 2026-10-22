"""Parallel workers for jobs (DAT-11), building block `parallel`.

Threads for I/O-bound work and external tools, processes for CPU-bound Python code; which one, and
how many, comes from `jobs.executor` and `jobs.workers`, measured with scripts/benchmark. At most
twice as many items as workers are in flight, so that a large job is streamed (DAT-08). The job's
thread stores the workers' results per batch; a worker writes to SQLite only for a change it must
record first, in one short transaction (DAT-11, DAT-12).
"""

import logging
import logging.handlers
import math
import multiprocessing
import os
import signal
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Executor, Future, ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Literal, cast

from app.kernel.events import Event

type Kind = Literal["thread", "process"]

_CPU_MAX = Path("/sys/fs/cgroup/cpu.max")


def worker_count(configured: int, quota: Path = _CPU_MAX) -> int:
    """Returns the number of workers: the configured one, or the CPU cores available for 0.

    The cores available are the fewer of those the process may run on (`--cpuset-cpus`) and the
    container's CPU quota (`--cpus`, the cgroup's `cpu.max`).

    Args:
        configured: `jobs.workers`.
        quota: The cgroup file of the CPU quota.

    Returns:
        At least 1.
    """
    if configured:
        return configured
    cores = os.process_cpu_count() or 1
    try:
        limit, period = quota.read_text(encoding="ascii").split()
    except OSError, ValueError:
        return cores
    if limit == "max" or not limit.isdecimal() or not period.isdecimal() or int(period) == 0:
        return cores
    return max(1, min(cores, math.ceil(int(limit) / int(period))))


class PoolWorkers:
    """Runs items in a pool of threads or processes, results in the items' order.

    A job hands all its items to one `map` call, so that the pool starts once per job.

    Args:
        count: The number of workers.
        kind: `thread` or `process`.
    """

    def __init__(self, count: int, kind: Kind) -> None:
        self._count = count
        self._kind = kind

    def map[T, R](
        self, function: Callable[[T], R], items: Iterable[T], stop: Callable[[], bool]
    ) -> Iterator[R]:
        """Applies the function to the items until `stop` is true; running items are finished."""
        with _pool(self._count, self._kind, function) as (executor, call):
            source = iter(items)
            running: deque[Future[R]] = deque()
            while True:
                self._start(executor, call, source, running, stop)
                if not running:
                    return
                yield running.popleft().result()

    def _start[T, R](
        self,
        executor: Executor,
        call: Callable[[T], R],
        source: Iterator[T],
        running: deque[Future[R]],
        stop: Callable[[], bool],
    ) -> None:
        """Starts items until twice as many as workers are in flight, the items end or a stop."""
        while len(running) < 2 * self._count and not stop():
            item = next(source, _END)
            if item is _END:
                return
            running.append(executor.submit(call, item))  # type: ignore[arg-type]


_END = object()


@contextmanager
def _pool[T, R](
    count: int, kind: Kind, function: Callable[[T], R]
) -> Iterator[tuple[Executor, Callable[[T], R]]]:
    """A thread pool, or a process pool, with the function each item is submitted to.

    Each process gets the function once when it starts, not with every item, ignores Ctrl+C,
    which the terminal sends to the whole process group (the job's own process decides when to
    stop, DAT-10), and logs through this process (LOG-07).
    """
    if kind == "thread":
        with ThreadPoolExecutor(count) as executor:
            yield executor, function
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
            initargs=(queue, cast("Callable[[object], object]", function)),
        ) as executor:
            yield executor, _call  # type: ignore[misc]
    finally:
        listener.stop()


# The function of this worker process, set once by `_start_worker`.
_FUNCTION: Callable[[object], object] | None = None


def _start_worker(
    queue: multiprocessing.Queue[logging.LogRecord], function: Callable[[object], object]
) -> None:
    """Runs once in each worker process."""
    global _FUNCTION  # noqa: PLW0603 - one function per worker process, set at its start
    _FUNCTION = function
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    root = logging.getLogger()
    root.handlers[:] = [_EventQueueHandler(queue)]
    root.setLevel(logging.DEBUG)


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
