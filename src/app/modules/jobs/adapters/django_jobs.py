"""Adapter: the job table in the core database, lock files for running jobs (DAT-10).

One table holds the queue and the jobs, so one class serves both ports, `JobStore` and
`QueueStore`. Everything goes through Django's ORM except two reads it cannot express well:
the heads of the fair order (a window over the shares, DAT-10) and the ended jobs per hour; they
are raw SQL on Django's connection.
"""

import os
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import partial
from itertools import batched, islice
from pathlib import Path
from typing import Any, cast

from app.kernel.approval import Approval
from app.kernel.errors import BlockedError
from app.modules.jobs.application.ports.queue_store import Enqueued, Taken
from app.modules.jobs.application.slots import Demand, Head, learned
from app.modules.jobs.domain.job import (
    WAITING,
    ApprovalRequest,
    ArgumentValue,
    CommandRuns,
    Counts,
    EndedHour,
    ItemFailure,
    ItemResult,
    JobAttempt,
    JobFailure,
    JobNotFoundError,
    JobRunningError,
    JobState,
    JobSummary,
    QueuedJob,
    QueueFigures,
    ShownState,
    Usage,
    average_cpu,
    share_of,
    state_of,
)
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.orm import json_value, retried, retrying, stored_datetime, translated
from app.platform.sealed import Sealer

# Django is imported inside the methods, once it is set up in this process.
# ruff: noqa: PLC0415

# Jobs whose items one query counts, and jobs one statement removes.
_COUNTED = 500
# The purpose the inputs of approvals are sealed for (`Sealer`).
INPUT_PURPOSE = "job-input"
# How often a job that looks interrupted is read: once more confirms it (`_consistent`).
_CONSISTENT_READS = 2
# The share a row counts against (domain.job.share_of), as SQL.
_SHARE = (
    "CASE WHEN way = 'schedule' THEN 'schedule' WHEN actor IS NULL THEN 'terminal' "
    "ELSE 'account:' || actor END"
)
# The first waiting job of each share that is due, with the share's last start.
_HEADS = f"""
WITH waiting AS (
    SELECT id, {_SHARE} AS share,
           row_number() OVER (PARTITION BY {_SHARE} ORDER BY priority DESC, id) AS place
    FROM job WHERE status = 'queued' AND (due IS NULL OR due <= %s)
), latest AS (
    SELECT {_SHARE} AS share, max(started) AS last FROM job WHERE started IS NOT NULL GROUP BY 1
)
SELECT id, latest.last FROM waiting LEFT JOIN latest USING (share) WHERE place = 1
"""  # noqa: S608 - fixed text
# Ended jobs per hour; times are stored in UTC, so the first 13 characters name the hour.
_ENDED_BY_HOUR = """
WITH ended AS (
    SELECT substr(coalesce(ended, updated), 1, 13) AS hour, status,
           coalesce(exit_code, 0) != 0
           OR EXISTS (SELECT 1 FROM job_item WHERE job_id = job.id AND state = 'failed') AS failed
    FROM job WHERE status IN ('finished', 'stopped') AND coalesce(ended, updated) >= %s
)
SELECT hour, sum(status = 'finished' AND NOT failed), sum(status = 'finished' AND failed),
       sum(status = 'stopped')
FROM ended GROUP BY hour ORDER BY hour
"""
# The recent runs of a command from which its demand is learned.
_RUNS_LEARNED = 5
# The stored status each state comes from; locks and failed items decide between two of them.
_STATUS: Mapping[ShownState, str] = {
    JobState.QUEUED: "queued",
    WAITING: "waiting",
    JobState.RUNNING: "running",
    JobState.INTERRUPTED: "running",
    JobState.STOPPED: "stopped",
    JobState.FAILED: "finished",
    JobState.FINISHED: "finished",
}
_ENDED = ("finished", "stopped")
# A failure's columns left empty.
_NO_ERROR = {"error": None, "params": None, "error_id": None}
# The columns of a question that was answered or is over, and of an approval that was used.
_NO_QUESTION = {
    "request": None,
    "question": None,
    "question_params": None,
    "needs_input": False,
    "expires": None,
}
_NO_APPROVAL = {"approved": False, "approved_by": None, "sealed_input": None}
_NOTHING_ASKED = {**_NO_QUESTION, **_NO_APPROVAL}


class DjangoJobStore:
    """Jobs in the tables `job`, `job_item` and `job_attempt`.

    Args:
        locks: The writer of the folder of lock files (platform/config_files.py); a running
            job's process holds `job-<id>.lock`.
        now: The current time, with time zone.
        sealer: Encrypts what a person entered with an approval until the job's run takes it, for
            the purpose `INPUT_PURPOSE` (SEC-05).
        register: Registers what a person entered for the log's mask, once a run takes it (LOG-11).
    """

    def __init__(
        self,
        locks: ConfigFiles,
        now: Callable[[], datetime],
        sealer: Sealer,
        register: Callable[[str], None],
    ) -> None:
        self._files = locks
        self._locks = locks.root
        self._now = now
        self._sealer = sealer
        self._register = register

    @contextmanager
    def hold(self, job: int) -> Iterator[bool]:
        """Holds the job's lock while the block runs; `False` if its process runs it.

        The lock of the data is held shared alongside, so that no restore starts meanwhile
        (BAK-04).

        Raises:
            BlockedError: A restore runs.
        """
        with self.share_data(), locks.held(self._lock(job), wait=False) as held:
            yield held

    @contextmanager
    def share_data(self) -> Iterator[None]:
        """Holds the lock of the data shared: no restore while a job runs, and no job during one.

        See BAK-04.

        Raises:
            BlockedError: A restore runs.
        """
        with locks.held(self._locks / locks.DATA, wait=False, shared=True) as data:
            if not data:
                raise BlockedError("restore_running")
            yield

    def add_items(self, job: int, items: Iterable[str], batch: int) -> int:
        """Adds items in batches of one transaction each; items the job has are skipped."""
        added = 0
        for chunk in batched(items, batch, strict=False):
            for attempt in retrying():
                with translated(), attempt:
                    before = _items().filter(job_id=job).count()
                    _items().bulk_create(
                        [_item_model()(job_id=job, item=item) for item in chunk],
                        ignore_conflicts=True,
                    )
                    new = _items().filter(job_id=job).count() - before
            added += new
        return added

    def mark_listed(self, job: int) -> None:
        """Records that every item is in the table."""
        self._update(job, listed=True)

    def listed(self, job: int) -> bool:
        """Tells whether every item is in the table."""
        return bool(self._value(job, "listed"))

    def pending(self, job: int, limit: int, after: int = 0) -> list[tuple[int, str]]:
        """Returns pending items after a position, as position and item."""
        rows = (
            _items()
            .filter(job_id=job, state="pending", id__gt=after)
            .order_by("id")
            .values_list("id", "item")[:limit]
        )
        with translated():
            return [(int(seq), str(item)) for seq, item in rows]

    def record(self, job: int, results: Iterable[ItemResult]) -> None:
        """Stores the outcomes of a batch in one transaction; unprocessed items stay pending."""
        stored = tuple(results)  # read again when the transaction runs again

        def store() -> None:  # one transaction, run again after a conflict
            for result in stored:
                if result.state is None:
                    continue
                _items().filter(id=result.seq, job_id=job).update(
                    state=result.state.value,
                    error=result.error,
                    params=json_value(dict(result.params)) if result.error else None,
                    exit_code=result.exit_code,
                    error_id=result.error_id,
                )
            _jobs().filter(id=job).update(updated=self._timestamp())

        with translated():
            retried(store)

    def set_status(self, job: int, status: str) -> None:
        """Stores the status and clears a stop request."""
        self._update(job, status=status, stop_requested=False)

    def request_stop(self, job: int) -> None:
        """Asks the job's process to stop."""
        self._update(job, stop_requested=True)

    def stop_requested(self, job: int) -> bool:
        """Tells whether a stop was requested."""
        return bool(self._value(job, "stop_requested"))

    def summary(self, job: int) -> JobSummary | None:
        """Returns the job, `None` if it does not exist."""
        found = self._consistent(job)
        return None if found is None else found[1]

    def _consistent(self, job: int) -> tuple[Any, JobSummary] | None:  # Any (QUA-02): its row
        """The job's row and its summary, from one moment of the job.

        A job's process stores how it ended before it lets go of the job's lock: a row read
        `running` before that, with the lock seen free after it, looks interrupted though the job
        finished. Its row is read once more then; still `running`, its process ended without
        storing an end, and the job was interrupted indeed.
        """
        for _ in range(_CONSISTENT_READS):
            with translated():
                row = _jobs().filter(id=job).first()
            if row is None:
                return None
            (summary,) = self._summaries([row])
            if summary.state is not JobState.INTERRUPTED:
                break
        return row, summary

    def arguments(self, job: int) -> Mapping[str, ArgumentValue]:
        """Returns the arguments the job was started with."""
        value = self._value(job, "arguments")
        return cast("Mapping[str, ArgumentValue]", value) if value is not None else {}

    def failures(self, job: int, limit: int) -> tuple[ItemFailure, ...]:
        """Returns the failed items in order."""
        rows = (
            _items()
            .filter(job_id=job, state="failed")
            .order_by("id")
            .values_list("item", "error", "params", "error_id")[:limit]
        )
        with translated():
            return tuple(
                ItemFailure(item, error or "item_unexpected", dict(params or {}), error_id)
                for item, error, params, error_id in rows
            )

    def failure_codes(self, job: int) -> tuple[int, ...]:
        """Returns the exit codes of the failed items."""
        rows = (
            _items()
            .filter(job_id=job, state="failed", exit_code__isnull=False)
            .values_list("exit_code", flat=True)
            .distinct()
        )
        with translated():
            return tuple(sorted(int(code) for code in rows))

    def jobs(  # noqa: PLR0913 - the options of `dir job`
        self,
        state: ShownState | None,
        limit: int | None,
        *,
        after: int | None = None,
        oldest_first: bool = False,
        schedule: str | None = None,
        ended: tuple[datetime | None, datetime | None] = (None, None),
    ) -> tuple[JobSummary, ...]:
        """Returns jobs, newest first, optionally only those in one state or after a number.

        The query reads only the jobs of the page, except when locks or failed items decide the
        state; then it reads the jobs of that stored status from the start of the page on.
        """
        from django.db.models.functions import Coalesce

        rows = _jobs().all()
        if after is not None:
            rows = rows.filter(id__gt=after) if oldest_first else rows.filter(id__lt=after)
        if state is not None:
            rows = rows.filter(status=_STATUS[state])
        if schedule is not None:
            rows = rows.filter(schedule=schedule)
        since, before = ended
        if since is not None or before is not None:
            rows = rows.filter(status__in=_ENDED).annotate(at=Coalesce("ended", "updated"))
        if since is not None:
            rows = rows.filter(at__gte=_second(since))
        if before is not None:
            rows = rows.filter(at__lt=_second(before))
        rows = rows.order_by("id" if oldest_first else "-id")
        exact = state is None or state in {JobState.QUEUED, WAITING, JobState.STOPPED}
        if exact and limit is not None:
            rows = rows[:limit]
        found = (job for job in self._summaries(rows) if state is None or job.shown_state == state)
        return tuple(islice(found, limit))

    def running(self) -> tuple[int, ...]:
        """Returns the jobs whose process runs now, from their lock files alone.

        It needs no database, so that `restore` can ask also before any migration (BAK-04).
        """
        found = []
        for lock in self._locks.glob("job-*.lock"):
            number = lock.name.removeprefix("job-").removesuffix(".lock")
            if number.isdecimal() and locks.is_held(lock):
                found.append(int(number))
        return tuple(sorted(found))

    def enqueue(  # noqa: PLR0913 - one value per column
        self,
        command: str,
        arguments: Mapping[str, ArgumentValue],
        *,
        task: str | None,
        actor: str | None,
        way: str,
        time_limit: int | None,
        priority: int = 0,
        due: datetime | None = None,
        schedule: str | None = None,
        access: str | None = None,
    ) -> Enqueued:
        """Puts a job into the queue, or returns the identical one that waits."""
        now = self._timestamp()
        values = json_value(dict(arguments))

        def enqueue() -> Enqueued:  # one transaction, run again after a conflict
            waiting = (
                _jobs()
                .filter(status="queued", stop_requested=False, command=command, arguments=values)
                .filter(_share(share_of(actor, way)), access=access)
                .order_by("id")
                .values_list("id", flat=True)
                .first()
            )
            if waiting is not None:
                return Enqueued(int(waiting), merged=True)
            row = _jobs().create(
                command=command,
                task=task,
                arguments=values,
                actor=actor,
                way=way,
                access=access,
                status="queued",
                time_limit=time_limit,
                priority=priority,
                due=None if due is None else _second(due),
                schedule=schedule,
                created=now,
                updated=now,
            )
            return Enqueued(int(row.id))

        with translated():
            return retried(enqueue)

    def take(self, job: int | None = None) -> Taken | None:
        """Takes the oldest waiting job that is due, or this one once it is due, and locks it.

        The lock is taken before the row is changed, so that the job never counts as
        interrupted on its way to its process; a job whose lock another process holds, for
        example during `undo job`, waits for the next round.
        """
        from django.db.models import Q

        rows = _jobs().filter(Q(due__isnull=True) | Q(due__lte=self._timestamp()), status="queued")
        if job is not None:
            rows = rows.filter(id=job)
        with translated():
            waiting = [int(found) for found in rows.order_by("id").values_list("id", flat=True)]
        for candidate in waiting:
            fd = locks.take(self._lock(candidate))
            if fd is None:
                continue
            try:
                with translated():
                    row = retried(partial(self._started, candidate))
            except BaseException:
                os.close(fd)
                raise
            if row is None:  # another executor was faster
                os.close(fd)
                continue
            return Taken(_queued(row, JobState.RUNNING), fd)
        return None

    def _started(self, job: int) -> Any:  # Any (QUA-02): the row, `None` if it was taken
        """Marks a waiting job running; one transaction, run again after a conflict."""
        now = self._timestamp()
        changed = (
            _jobs()
            .filter(id=job, status="queued")
            .update(status="running", started=now, ended=None, updated=now)
        )
        return _jobs().filter(id=job).first() if changed else None

    def heads(self, now: datetime) -> tuple[Head, ...]:
        """The first waiting job of each share that is due now (raw SQL: a window)."""
        from django.db import connection

        with translated():
            with connection.cursor() as cursor:
                cursor.execute(_HEADS, [stored_datetime(_second(now))])
                found = cursor.fetchall()
            rows = _jobs().in_bulk([number for number, _ in found])
        return tuple(
            Head(_queued(rows[number], JobState.QUEUED), _parsed(last))
            for number, last in found
            if number in rows
        )

    def demands(self, commands: Collection[str]) -> Mapping[str, Demand]:
        """What jobs of these commands needed in their recent runs."""
        found: dict[str, Demand] = {}
        with translated():
            for command in commands:
                rows = list(
                    _jobs()
                    .filter(command=command, cpu_seconds__isnull=False)
                    .order_by("-id")
                    .values_list("cpu_seconds", "max_rss", "run_seconds")[:_RUNS_LEARNED]
                )
                if rows:
                    found[command] = learned(
                        (float(cpu), int(rss or 0), float(seconds or 0))
                        for cpu, rss, seconds in rows
                    )
        return found

    def ended_by_hour(self, since: datetime) -> tuple[EndedHour, ...]:
        """The jobs that ended since `since`, counted per hour (UTC) and by how they ended.

        Hours without an ended job are left out; `failed` is a finished job with a failed item or
        an exit code other than 0, as `dir job` shows it. Raw SQL: a count per hour of the
        stored text.
        """
        from django.db import connection

        with translated(), connection.cursor() as cursor:
            cursor.execute(_ENDED_BY_HOUR, [stored_datetime(_second(since))])
            rows = cursor.fetchall()
        return tuple(
            EndedHour(datetime.fromisoformat(f"{hour}:00:00+00:00"), finished, failed, stopped)
            for hour, finished, failed, stopped in rows
        )

    def figures(self) -> QueueFigures:
        """The length of the queue and the run times per command, for `/metrics` (LOG-13)."""
        from django.db.models import Count, Max, Sum

        with translated():
            states = dict(
                _jobs()
                .filter(status__in=("queued", "running"))
                .values_list("status")
                .annotate(number=Count("id"))
                .values_list("status", "number")
            )
            runs = list(
                _jobs()
                .filter(run_seconds__isnull=False)
                .values("command")
                .annotate(count=Count("id"), total=Sum("run_seconds"), most=Max("run_seconds"))
                .order_by("command")
                .values_list("command", "count", "total", "most")
            )
        return QueueFigures(
            waiting=states.get("queued", 0),
            running=states.get("running", 0),
            runs=tuple(CommandRuns(*row) for row in runs),
        )

    def prune(
        self, before: datetime, removing: Callable[[tuple[int, ...]], object] = lambda _jobs: None
    ) -> int:
        """Removes the jobs that ended before `before`, with their items and attempts (DAT-17).

        An interrupted job goes too once its last change is older: nobody continued it. Waiting
        jobs stay, and running ones, whose process holds the lock, however old their last change;
        so does the newest job of all, so that SQLite never hands out an old number again. The lock
        files of the removed jobs go with them, and those of jobs the table no longer knows.

        Args:
            before: Jobs that ended, or were interrupted and last changed, earlier go
                (`jobs.keep_days`).
            removing: Called with the numbers before they are removed, for what belongs to them
                elsewhere (the copies of `undo job`); if it raises, the jobs stay for next time.

        Returns:
            How many jobs were removed; none while a restore runs.
        """
        try:
            with self.share_data():  # no restore meanwhile (BAK-04)
                return self._prune(before, removing)
        except BlockedError:
            return 0

    def cap(
        self, most: int, removing: Callable[[tuple[int, ...]], object] = lambda _jobs: None
    ) -> int:
        """Removes the oldest ended jobs beyond the newest `most` (`jobs.keep_max`).

        The other bound next to `prune`: a flood of jobs inside `jobs.keep_days` must not fill the
        disk. Only jobs that ended count and go; waiting and running ones stay, and the newest job
        of all, and every job whose lock is held, as with `prune`.

        Args:
            most: How many ended jobs stay.
            removing: As in `prune`.

        Returns:
            How many jobs were removed; none while a restore runs.
        """
        from django.db.models import Max

        try:
            with self.share_data():  # no restore meanwhile (BAK-04)
                with translated():
                    newest = _jobs().aggregate(newest=Max("id"))["newest"] or 0
                    ended = _jobs().filter(status__in=_ENDED)
                    excess = ended.count() - most
                    oldest = (
                        list(
                            ended.filter(id__lt=newest)
                            .order_by("id")
                            .values_list("id", flat=True)[:excess]
                        )
                        if excess > 0
                        else []
                    )
                return self._remove(tuple(oldest), removing)
        except BlockedError:
            return 0

    def _prune(self, before: datetime, removing: Callable[[tuple[int, ...]], object]) -> int:
        from django.db.models import Max, Q
        from django.db.models.functions import Coalesce

        moment = _second(before)
        with translated():
            newest = _jobs().aggregate(newest=Max("id"))["newest"] or 0
            ended = list(
                _jobs()
                .annotate(at=Coalesce("ended", "updated"))
                .filter(
                    Q(status__in=_ENDED, at__lt=moment) | Q(status="running", updated__lt=moment),
                    id__lt=newest,
                )
                .order_by("id")
                .values_list("id", flat=True)
            )
        return self._remove(tuple(ended), removing)

    def _remove(self, ended: tuple[int, ...], removing: Callable[[tuple[int, ...]], object]) -> int:
        """Removes these jobs, those whose lock is held excepted, and the lock files that remain."""
        # A job whose lock is held stays: it runs, or `undo job` works on it right now.
        jobs = tuple(number for number in ended if not locks.is_held(self._lock(number)))
        if jobs:
            removing(jobs)

            def remove() -> None:  # one transaction, run again after a conflict
                for part in batched(jobs, _COUNTED, strict=False):
                    _jobs().filter(id__in=part).delete()

            with translated():
                retried(remove)
        self._forget_locks(jobs)
        return len(jobs)

    def _forget_locks(self, removed: tuple[int, ...]) -> None:
        """Removes the lock files of removed jobs and of jobs older than every job in the table."""
        with translated():
            known = set(_jobs().values_list("id", flat=True))
        newest = max(known, default=0)
        for path in self._locks.glob("job-*.lock"):
            number = path.stem.removeprefix("job-")
            if not number.isdigit():
                continue
            job = int(number)
            # A number above the newest belongs to a job being entered right now.
            if job in removed or (job not in known and job < newest):
                self._files.remove(path.name)

    def record_load(self, job: int, cpu_percent: float, rss: int) -> None:
        """Stores what the running job uses now; its state and `updated` stay."""
        with translated():
            _jobs().filter(id=job, status="running").update(cpu_percent=cpu_percent, rss=rss)

    def record_usage(self, job: int, usage: Usage) -> None:
        """Stores what the job's process used."""
        with translated():
            _jobs().filter(id=job).update(
                cpu_seconds=usage.cpu_seconds, max_rss=usage.max_rss, run_seconds=usage.seconds
            )

    def retry(self, job: int, failure: JobFailure, due: datetime) -> bool:
        """Keeps the failed attempt and queues the job again, unless a stop was asked."""
        from django.db.models import F

        now = self._timestamp()

        def fail() -> bool:  # one transaction, run again after a conflict
            row = _jobs().filter(id=job).first()
            if row is not None and row.stop_requested:
                _jobs().filter(id=job).update(
                    status="stopped",
                    stop_requested=False,
                    exit_code=failure.exit_code,
                    **_error(failure),
                    ended=now,
                    updated=now,
                )
                return False
            if row is not None:
                _attempts().create(
                    job_id=job,
                    attempt=row.attempt,
                    started=row.started,
                    ended=now,
                    exit_code=failure.exit_code,
                    **_error(failure),
                )
            _jobs().filter(id=job).update(
                status="queued",
                attempt=F("attempt") + 1,
                due=_second(due),
                stop_requested=False,
                exit_code=None,
                result=None,
                **_NO_ERROR,
                ended=None,
                updated=now,
            )
            return True

        with translated():
            return retried(fail)

    def attempts(self, job: int) -> tuple[JobAttempt, ...]:
        """The attempts of the job that failed and were retried."""
        rows = (
            _attempts()
            .filter(job_id=job)
            .order_by("id")
            .values_list("attempt", "ended", "exit_code", "error", "params", "error_id")
        )
        with translated():
            return tuple(
                JobAttempt(
                    int(attempt),
                    ended,
                    JobFailure(
                        str(error or "job_unexpected"), dict(params or {}), int(code), error_id
                    ),
                )
                for attempt, ended, code, error, params, error_id in rows
            )

    def get(self, job: int) -> QueuedJob | None:
        """Returns the job, `None` if it does not exist; its state and its row of one moment.

        An item job's runner marks it finished or stopped after its last item, and reads that
        back for its report (`summary`); its process stores the result and the exit code after
        that, then lets go of the lock. Until then the job still runs for whoever waits for it;
        once the lock is free, its row is read again, with what the process stored.
        """
        for _ in range(_CONSISTENT_READS):
            found = self._consistent(job)
            if found is None:
                return None
            row, summary = found
            if not (row.status in _ENDED and row.exit_code is None):
                break
            if locks.is_held(self._lock(job)):
                return _queued(row, JobState.RUNNING)
        return _queued(row, summary.state)

    def requeue(self, job: int, *, retry: bool) -> int:
        """Puts a job that ended back into the queue; checked again in the same transaction."""

        def requeue() -> int:  # one transaction, run again after a conflict
            # Another `cont job` may have queued it since the use case looked, and the executor
            # may run it already: only a job that ended, or whose process is gone, goes back.
            status = _jobs().filter(id=job).values_list("status", flat=True).first()
            if status is None:
                raise JobNotFoundError("job_not_found", job=job)
            if status in {"queued", "waiting"} or (
                status == "running" and locks.is_held(self._lock(job))
            ):
                raise JobRunningError(f"job_{status}", job=job)
            reset = _reset_failed(job) if retry else 0
            _jobs().filter(id=job).update(
                status="queued",
                **_NO_APPROVAL,
                stop_requested=False,
                exit_code=None,
                result=None,
                **_NO_ERROR,
                ended=None,
                attempt=1,
                due=None,
                updated=self._timestamp(),
            )
            return int(reset)

        with translated():
            return retried(requeue)

    def complete(
        self,
        job: int,
        *,
        status: str,
        exit_code: int,
        result: str | None = None,
        error: JobFailure | None = None,
    ) -> None:
        """Stores how the job process ended the job."""
        now = self._timestamp()
        with translated():
            _jobs().filter(id=job).update(
                status=status,
                stop_requested=False,
                exit_code=exit_code,
                result=result,
                **_error(error),
                ended=now,
                updated=now,
            )

    def cancel(self, job: int) -> bool:
        """Marks a waiting job stopped; `False` if its process took it meanwhile."""
        return self._ended_unrun(_jobs().filter(id=job, status__in=("queued", "waiting")), None)

    def _ended_unrun(self, rows: Any, error: JobFailure | None) -> bool:  # Any (QUA-02): a QuerySet
        """Stops the job of these rows, which no process runs, in one conditional `UPDATE`."""
        now = self._timestamp()
        with translated():
            changed = rows.update(
                status="stopped",
                stop_requested=False,
                exit_code=130,
                **_error(error),
                **_NOTHING_ASKED,
                ended=now,
                updated=now,
            )
        return bool(changed == 1)

    def wait(self, job: int, approval: ApprovalRequest) -> bool:
        """Lets the job wait for a person's approval, unless a stop was asked."""
        now = self._timestamp()
        asked = {
            "status": "waiting",
            "request": approval.id,
            "question": approval.question,
            "question_params": json_value(dict(approval.params)),
            "needs_input": approval.needs_input,
            "expires": _second(approval.expires),
            **_NO_APPROVAL,
        }
        with translated():
            changed = (
                _jobs()
                .filter(id=job, status="running", stop_requested=False)
                .update(**asked, updated=now)
            )
        if not changed:
            self.stopped(job)
        return bool(changed == 1)

    def approve(self, job: int, request: str, approval: Approval) -> bool:
        """Puts the job back into the queue with the approval; one conditional `UPDATE`."""
        now = self._timestamp()
        given = approval.input
        sealed = None if given is None else self._sealer.seal(given, _owner(job))
        with translated():
            changed = (
                _jobs()
                .filter(
                    id=job,
                    status="waiting",
                    request=request,
                    expires__gt=now,
                    stop_requested=False,
                )
                .update(
                    status="queued",
                    due=None,
                    **_NO_QUESTION,
                    approved=True,
                    approved_by=approval.by,
                    sealed_input=sealed,
                    updated=now,
                )
            )
        return bool(changed == 1)

    def reject(self, job: int) -> bool:
        """Stops a job that waits for an approval; `False` if it no longer waits."""
        rows = _jobs().filter(id=job, status="waiting")
        return self._ended_unrun(rows, JobFailure("job_rejected", {}, 130))

    def take_approval(self, job: int) -> Approval | None:
        """Returns the approval the job goes on with and forgets it: it counts for one run."""

        def take() -> Approval | None:  # one transaction, run again after a conflict
            row = _jobs().filter(id=job, approved=True).first()
            if row is None:
                return None
            _jobs().filter(id=job).update(**_NO_APPROVAL)
            if row.sealed_input is None:
                return Approval(row.approved_by)
            given = self._sealer.open(bytes(row.sealed_input), _owner(job))
            if given is None:
                return None
            self._register(given)
            return Approval(row.approved_by, given)

        with translated():
            return retried(take)

    def expire(self) -> tuple[int, ...]:
        """Stops the jobs whose question nobody answered in time; returns them."""
        over = {"status": "waiting", "expires__lte": self._timestamp()}
        with translated():
            late = list(_jobs().filter(**over).order_by("id").values_list("id", flat=True))
        error = JobFailure("job_approval_expired", {}, 130)
        return tuple(
            int(job) for job in late if self._ended_unrun(_jobs().filter(id=job, **over), error)
        )

    def stopped(self, job: int, error: JobFailure | None = None) -> None:
        """Marks a job the executor stopped, unless its process finished it first.

        A failure the executor names replaces the stored one; without one the job keeps what its
        process stored, and its exit code is 130 if it stored none.
        """
        now = self._timestamp()

        def mark() -> None:
            row = _jobs().filter(id=job).exclude(status="finished").first()
            if row is None:
                return
            stored = {"error": row.error, "params": row.params, "error_id": row.error_id}
            code = row.exit_code if row.exit_code is not None else 130
            _jobs().filter(id=job).update(
                status="stopped",
                stop_requested=False,
                exit_code=code if error is None else error.exit_code,
                **(stored if error is None else _error(error)),
                **_NOTHING_ASKED,
                ended=now,
                updated=now,
            )

        with translated():
            retried(mark)

    def started(self, job: int, pid: int, parent: int) -> None:
        """Stores the process that runs the job and the one that started it."""
        with translated():
            _jobs().filter(id=job).update(pid=pid, parent=parent)

    def left_behind(self) -> tuple[tuple[QueuedJob, int, int], ...]:
        """Returns the running jobs whose process holds their lock, with it and its starter."""
        with translated():
            rows = list(
                _jobs()
                .filter(status="running", pid__isnull=False, parent__isnull=False)
                .order_by("id")
            )
        return tuple(
            (_queued(row, JobState.RUNNING), int(row.pid), int(row.parent))
            for row in rows
            if locks.is_held(self._lock(int(row.id)))
        )

    def interrupt(self, job: int) -> None:
        """Marks a job interrupted by a shutdown, unless its process finished it first.

        One it put back into the queue, or that waits for an approval since, stays there.
        """
        over = ("finished", "queued", "waiting")
        with translated():
            _jobs().filter(id=job).exclude(status__in=over).update(
                status="running", stop_requested=False, updated=self._timestamp()
            )

    def interrupted(self) -> tuple[QueuedJob, ...]:
        """Returns the jobs whose process ended without finishing or stopping them."""
        with translated():
            rows = list(_jobs().filter(status="running").order_by("id"))
        return tuple(
            _queued(row, JobState.INTERRUPTED)
            for row in rows
            if not locks.is_held(self._lock(int(row.id)))
        )

    def stop_restored(self) -> None:
        """Stops every job a restored backup has as unended, so that none runs by itself."""
        with translated():
            retried(self._stop_unended)

    def _stop_unended(self) -> None:
        now = self._timestamp()
        _jobs().filter(status__in=("queued", "waiting", "running")).update(
            status="stopped",
            **_NOTHING_ASKED,
            stop_requested=False,
            exit_code=130,
            error="job_restored",
            params={},
            error_id=None,
            ended=now,
            updated=now,
        )

    def restored(self, job: QueuedJob, *, exit_code: int, result: str) -> int:
        """Enters a job again after it replaced the data with a backup."""
        now = self._timestamp()

        def restore() -> int:  # one transaction, run again after a conflict
            self._stop_unended()
            taken = _jobs().filter(id=job.id).exists()
            row = _jobs().create(
                id=None if taken else job.id,
                command=job.command,
                task=job.task,
                arguments=json_value(dict(job.arguments)),
                actor=job.actor,
                way=job.way,
                access=job.access,
                status="finished",
                time_limit=job.time_limit,
                created=now,
                updated=now,
                started=now,
                ended=now,
                exit_code=exit_code,
                result=result,
            )
            return int(row.id)

        with translated():
            return retried(restore)

    def _summaries(self, rows: Any) -> Iterator[JobSummary]:  # Any (QUA-02): a QuerySet
        from django.db.models import Count

        with translated():
            jobs = list(rows)
            counts: dict[int, dict[str, int]] = {}
            for batch in batched((job.id for job in jobs), _COUNTED, strict=False):
                for job_id, state, number in (
                    _items()
                    .filter(job_id__in=batch)
                    .values_list("job_id", "state")
                    .annotate(number=Count("id"))
                    .values_list("job_id", "state", "number")
                ):
                    counts.setdefault(job_id, {})[state] = number
        for job in jobs:
            count = Counts(**counts.get(job.id, {}))
            alive = job.status == "running" and locks.is_held(self._lock(job.id))
            ended = job.cpu_seconds is not None
            yield JobSummary(
                job.id,
                job.command,
                job.task,
                state_of(job.status, alive=alive, failed=count.failed, exit_code=job.exit_code),
                job.created,
                job.updated,
                count,
                job.exit_code,
                job.actor,
                job.attempt,
                job.schedule,
                cpu=average_cpu(job.cpu_seconds, job.run_seconds) if ended else job.cpu_percent,
                memory=job.max_rss if ended else job.rss,
                started=job.started,
                ended=job.ended,
                approval=_asked(job),
            )

    def _update(self, job: int, **values: object) -> None:
        with translated():
            _jobs().filter(id=job).update(**values, updated=self._timestamp())

    def _value(self, job: int, column: str) -> object:
        with translated():
            return _jobs().filter(id=job).values_list(column, flat=True).first()

    def _lock(self, job: int) -> Path:
        return self._locks / f"job-{job}.lock"

    def _timestamp(self) -> datetime:
        return _second(self._now())


def _jobs() -> Any:  # Any (QUA-02): Django's manager, known once Django is set up
    from app.modules.jobs.adapters.models import Job

    return Job.objects


def _items() -> Any:  # Any (QUA-02): Django's manager
    from app.modules.jobs.adapters.models import JobItem

    return JobItem.objects


def _item_model() -> Any:  # Any (QUA-02): Django's model
    from app.modules.jobs.adapters.models import JobItem

    return JobItem


def _attempts() -> Any:  # Any (QUA-02): Django's manager
    from app.modules.jobs.adapters.models import JobAttempt as Row

    return Row.objects


def _reset_failed(job: int) -> int:
    return int(
        _items()
        .filter(job_id=job, state="failed")
        .update(state="pending", error=None, params=None, exit_code=None, error_id=None)
    )


def _share(share: str) -> Any:  # Any (QUA-02): Django's Q
    """The rows of a share (domain.job.share_of)."""
    from django.db.models import Q

    if share == "schedule":
        return Q(way="schedule")
    if share == "terminal":
        return ~Q(way="schedule") & Q(actor__isnull=True)
    return ~Q(way="schedule") & Q(actor=share.removeprefix("account:"))


def _second(moment: datetime) -> datetime:
    """Times to the second, as the queue counts them."""
    return moment.replace(microsecond=0)


def _parsed(stored: object) -> datetime | None:
    """A datetime as Django stored it, read by raw SQL: UTC without its offset."""
    if stored is None:
        return None
    return datetime.fromisoformat(str(stored)).replace(tzinfo=UTC)


def _error(error: JobFailure | None) -> dict[str, object]:
    if error is None:
        return dict(_NO_ERROR)
    return {
        "error": error.key,
        "params": json_value(dict(error.params)),
        "error_id": error.error_id,
    }


def _owner(job: int) -> str:
    """Whom the input of an approval is sealed for: its job alone."""
    return f"job:{job}"


def _asked(row: Any) -> ApprovalRequest | None:  # Any (QUA-02): Django's model
    """The question of a job that waits for an approval, from its row."""
    if row.status != "waiting":
        return None
    return ApprovalRequest(
        row.request, row.question, dict(row.question_params or {}), row.needs_input, row.expires
    )


def _queued(row: Any, state: JobState) -> QueuedJob:  # Any (QUA-02): Django's model
    """A job from its row, in the state the caller worked out."""
    failure = None
    if row.error is not None:
        failure = JobFailure(
            str(row.error),
            dict(row.params or {}),
            row.exit_code if row.exit_code is not None else 1,
            row.error_id,
        )
    return QueuedJob(
        id=int(row.id),
        command=row.command,
        task=row.task,
        arguments=dict(row.arguments),
        actor=row.actor,
        way=row.way,
        state=state,
        time_limit=row.time_limit,
        exit_code=row.exit_code,
        result=row.result,
        error=failure,
        priority=row.priority,
        attempt=row.attempt,
        created=row.created,
        started=row.started,
        ended_at=row.ended,
        access=row.access,
        approval=_asked(row),
    )
