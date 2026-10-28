"""Processing the items of a job: batches, stop, failures (DAT-10), shared by run, resume, retry.

Every item is processed by `Attempt`, which turns its outcome or error into data. The results of a
batch are stored in one transaction; a batch is stored every `BATCH_SECONDS`, also while the next
item still runs, or at `MAX_BATCH` items, whichever comes first, so that fast items share a
transaction and a stop or a kill loses little work, with no setting. A stop, requested with
`stop job` or by a signal, takes effect before the next item starts; the items already running
are finished first.
"""

import contextlib
import logging
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from types import TracebackType

from app.kernel.errors import AppError, new_error_id
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.task import Task
from app.modules.jobs.application.ports.workers import Interruption, Workers
from app.modules.jobs.domain.job import (
    CHANGES_SHOWN,
    FAILURES_SHOWN,
    ArgumentValue,
    Counts,
    ItemContext,
    ItemFailure,
    ItemResult,
    ItemState,
    JobNotFoundError,
    JobReport,
)

logger = logging.getLogger(__name__)

# How often a running job asks the database whether `stop job` was called.
_STOP_POLL_SECONDS = 1.0
# A batch of results is stored after this long, or once it has this many items.
BATCH_SECONDS = 2.0
MAX_BATCH = 500
# Items read from the job table, or added to it, per query or transaction.
PAGE = 500


class SequentialWorkers:
    """One item after another; the workers without the `parallel` block."""

    def map[T, R](
        self, function: Callable[[T], R], items: Iterable[T], stop: Callable[[], bool]
    ) -> Iterator[R]:
        """Applies the function to each item until `stop` is true."""
        for item in items:
            if stop():
                return
            yield function(item)


@dataclass(frozen=True, slots=True)
class Attempt:
    """Processes one item and returns its outcome as data; picklable for process workers.

    Attributes:
        task: The task.
        context: Job, arguments and dry run.
    """

    task: Task
    context: ItemContext

    def __call__(self, entry: tuple[int, str]) -> ItemResult:
        """Processes the item at a position; an error fails only this item (DAT-10)."""
        seq, item = entry
        try:
            outcome = self.task.process(item, self.context)
        except AppError as error:
            logger.warning(
                Event.JOB_ITEM_FAILED,
                extra={"job": self.context.job, "item": item, "error": error.message_key},
            )
            return ItemResult(
                seq,
                item,
                ItemState.FAILED,
                error.message_key,
                plain(error.params),
                int(error.exit_code),
            )
        except Exception:
            error_id = new_error_id()
            logger.error(
                Event.JOB_ITEM_FAILED,
                exc_info=True,
                extra={"job": self.context.job, "item": item, "error_id": error_id},
            )
            return ItemResult(
                seq, item, ItemState.FAILED, "item_unexpected", {}, ExitCode.UNEXPECTED, error_id
            )
        return ItemResult(seq, item, ItemState(outcome))


class JobRunner:
    """Runs the pending items of a job that this process holds.

    Args:
        store: The job table.
        workers: Sequential, or parallel with the `parallel` block (DAT-11).
        interruption: Ctrl+C and SIGTERM.
        batch_seconds: How often the results so far are stored.
    """

    def __init__(
        self,
        store: JobStore,
        workers: Workers,
        interruption: Interruption,
        batch_seconds: float = BATCH_SECONDS,
    ) -> None:
        self._store = store
        self._workers = workers
        self._interruption = interruption
        self._batch_seconds = batch_seconds

    @property
    def workers(self) -> Workers:
        """The workers, also for a dry run."""
        return self._workers

    def run(
        self,
        job: int,
        task: Task,
        arguments: Mapping[str, ArgumentValue],
        items: Iterable[str] | None = None,
    ) -> JobReport:
        """Lists the items if the job has not got them all yet, then processes the pending ones.

        Args:
            job: The job; this process holds it (`JobStore.hold`).
            task: Its task.
            arguments: Its arguments.
            items: The items of a new job, already started; `None` to list them from the task.

        Returns:
            The job's state and counts at the end, and the items that failed in this call.
        """
        started = time.monotonic()
        attempt = Attempt(task, ItemContext(job, arguments, dry_run=False))
        failures: list[ItemFailure] = []
        with self._interruption.watch() as signalled:
            stop = _StopCheck(self._store, job, signalled)
            if not self._store.listed(job):
                self._store.add_items(job, task.items(arguments) if items is None else items, PAGE)
                self._store.mark_listed(job)
            # One call for all items, so that parallel workers start once per job; the results
            # come in the items' order and are stored batch by batch.
            results = self._workers.map(attempt, self._pending(job), stop)
            with _Batches(self._store, job, self._batch_seconds) as batches:
                for result in results:
                    batches.add(result)
            failures += batches.failures
            done = not self._store.pending(job, 1)
            self._store.set_status(job, "finished" if done else "stopped")
            report = self._report(job, task.name, failures, signal=signalled() and not done)
        logger.info(
            Event.JOB_FINISHED,
            extra={
                "job": job,
                "task": task.name,
                "state": report.state,
                "done": report.counts.done,
                "skipped": report.counts.skipped,
                "failed": report.counts.failed,
                "pending": report.counts.pending,
                "ms": round((time.monotonic() - started) * 1000),
            },
        )
        return report

    def _pending(self, job: int) -> Iterator[tuple[int, str]]:
        """The pending items, read page by page; those in flight are not read twice."""
        after = 0
        while page := self._store.pending(job, PAGE, after):
            yield from page
            after = page[-1][0]

    def _report(
        self, job: int, task: str, failures: list[ItemFailure], *, signal: bool
    ) -> JobReport:
        summary = self._store.summary(job)
        if summary is None:  # removed by another process while this one held it
            raise JobNotFoundError("job_not_found", job=job)
        return JobReport(
            job,
            task,
            summary.state,
            summary.counts,
            failures=tuple(failures[:FAILURES_SHOWN]),
            signal=signal,
            failure_codes=self._store.failure_codes(job),
        )


def preview(
    task: Task, arguments: Mapping[str, ArgumentValue], items: Iterable[str], workers: Workers
) -> JobReport:
    """Asks the task what it would do with every item, without a job and without changes.

    Args:
        task: The task.
        arguments: The arguments.
        items: The items, already started.
        workers: The workers.

    Returns:
        The counts, the items that would fail and those that would be changed; its exit code is
        the one the run would end with.
    """
    attempt = Attempt(task, ItemContext(None, arguments, dry_run=True))
    counts = Counts()
    failures: list[ItemFailure] = []
    changes: list[str] = []
    codes: set[int] = set()
    for result in workers.map(attempt, enumerate(items, 1), lambda: False):
        if result.state is ItemState.DONE:
            counts = replace(counts, done=counts.done + 1)
            changes.append(result.item)
        elif result.state is ItemState.SKIPPED:
            counts = replace(counts, skipped=counts.skipped + 1)
        else:
            counts = replace(counts, failed=counts.failed + 1)
            failures += _failures([result])
            codes.add(result.exit_code or ExitCode.UNEXPECTED)
    return JobReport(
        None,
        task.name,
        None,
        counts,
        failures=tuple(failures[:FAILURES_SHOWN]),
        changes=tuple(changes[:CHANGES_SHOWN]),
        failure_codes=tuple(sorted(codes)),
    )


def plain(values: Mapping[str, object]) -> dict[str, ArgumentValue]:
    """Returns values a job can store as JSON: paths as text, anything unknown as its text form."""
    return {key: _plain(value) for key, value in values.items()}


def _plain(value: object) -> ArgumentValue:
    if value is None or isinstance(value, bool | int | str):
        return value
    return str(value)


def _failures(results: Iterable[ItemResult]) -> list[ItemFailure]:
    return [
        ItemFailure(r.item, r.error or "item_unexpected", r.params, r.error_id)
        for r in results
        if r.state is ItemState.FAILED
    ]


class _Batches:
    """Stores a job's results in batches, from the job's thread and from a thread of its own.

    The own thread stores what came in every few seconds, so that a finished item is saved even
    while the next one runs for hours. At the end, also after an error, the rest is stored.
    """

    def __init__(self, store: JobStore, job: int, seconds: float) -> None:
        self._store = store
        self._job = job
        self._lock = threading.Lock()
        self._batch: list[ItemResult] = []
        self._done = threading.Event()
        self._thread = threading.Thread(
            target=self._every, args=(seconds,), name=f"job-{job}-batches", daemon=True
        )
        self.failures: list[ItemFailure] = []

    def __enter__(self) -> _Batches:
        self._thread.start()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._done.set()
        self._thread.join()
        self.flush()

    def add(self, result: ItemResult) -> None:
        """Adds a result; a full batch is stored at once."""
        with self._lock:
            self._batch.append(result)
            if len(self._batch) >= MAX_BATCH:
                self._store_batch()

    def flush(self) -> None:
        """Stores the results so far in one transaction."""
        with self._lock:
            self._store_batch()

    def _store_batch(self) -> None:
        if self._batch:
            self._store.record(self._job, self._batch)  # on an error the batch stays
            self.failures += _failures(self._batch)
            self._batch = []

    def _every(self, seconds: float) -> None:
        while not self._done.wait(seconds):
            # A failed write keeps the batch; the last flush, in the job's thread, reports it.
            with contextlib.suppress(Exception):
                self.flush()


class _StopCheck:
    """Whether the job must stop: a signal came, or `stop job` was called in another process.

    Called from the thread that starts the items; the database is asked at most once a second.
    """

    def __init__(self, store: JobStore, job: int, signalled: Callable[[], bool]) -> None:
        self._store = store
        self._job = job
        self._signalled = signalled
        self._checked = time.monotonic()
        self._stopped = False

    def __call__(self) -> bool:
        if self._stopped:
            return True
        now = time.monotonic()
        if self._signalled():
            self._stopped = True
        elif now - self._checked >= _STOP_POLL_SECONDS:
            self._checked = now
            self._stopped = self._store.stop_requested(self._job)
        return self._stopped
