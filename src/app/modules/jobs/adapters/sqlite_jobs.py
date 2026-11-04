"""Adapter: the job table in the program database, lock files for running jobs (DAT-10).

One table holds the queue and the jobs, so one class serves both ports, `JobStore` and
`QueueStore`.
"""

import json
import os
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from itertools import batched, islice
from pathlib import Path

from app.kernel.errors import BlockedError
from app.modules.jobs.application.ports.queue_store import Enqueued, Taken
from app.modules.jobs.application.slots import Demand, Head, learned
from app.modules.jobs.domain.job import (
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
    Usage,
    average_cpu,
    share_of,
    state_of,
)
from app.platform import locks
from app.platform.database import Database
from app.platform.files import parse_json

_JOB = (
    "SELECT id, command, task, status, created, updated, exit_code, actor, attempt, schedule, "
    "cpu_percent, rss, cpu_seconds, run_seconds, max_rss, started, ended FROM job"
)
_COLUMNS = (
    "id, command, task, arguments, actor, way, status, time_limit, exit_code, result, error, "
    "params, error_id, priority, attempt, created, started, ended"
)
_QUEUED = f"SELECT {_COLUMNS} FROM job"  # noqa: S608 - fixed text
_TAKE = (
    "UPDATE job SET status = 'running', started = ?, ended = NULL, updated = ? "  # noqa: S608
    f"WHERE id = ? AND status = 'queued' RETURNING {_COLUMNS}"
)
# Jobs whose items one query counts; SQLite allows a few hundred parameters at least.
_COUNTED = 500
# The share a row counts against (domain.job.share_of), as SQL.
_SHARE = (
    "CASE WHEN way = 'schedule' THEN 'schedule' WHEN actor IS NULL THEN 'terminal' "
    "ELSE 'account:' || actor END"
)
# The first waiting job of each share that is due, with the share's last start.
_HEADS = f"""
WITH waiting AS (
    SELECT {_COLUMNS}, {_SHARE} AS share,
           row_number() OVER (PARTITION BY {_SHARE} ORDER BY priority DESC, id) AS place
    FROM job WHERE status = 'queued' AND (due IS NULL OR due <= ?)
), latest AS (
    SELECT {_SHARE} AS share, max(started) AS last FROM job WHERE started IS NOT NULL GROUP BY 1
)
SELECT {_COLUMNS}, latest.last FROM waiting LEFT JOIN latest USING (share) WHERE place = 1
"""  # noqa: S608 - fixed text
# Ended jobs per hour; times are stored in UTC, so the first 13 characters name the hour.
_ENDED_BY_HOUR = """
WITH ended AS (
    SELECT substr(coalesce(ended, updated), 1, 13) AS hour, status,
           coalesce(exit_code, 0) != 0
           OR EXISTS (SELECT 1 FROM job_item WHERE job_id = job.id AND state = 'failed') AS failed
    FROM job WHERE status IN ('finished', 'stopped') AND coalesce(ended, updated) >= ?
)
SELECT hour, sum(status = 'finished' AND NOT failed), sum(status = 'finished' AND failed),
       sum(status = 'stopped')
FROM ended GROUP BY hour ORDER BY hour
"""
# The recent runs of a command from which its demand is learned.
_RUNS_LEARNED = 5
# The stored status each state comes from; locks and failed items decide between two of them.
_STATUS = {
    JobState.QUEUED: "queued",
    JobState.RUNNING: "running",
    JobState.INTERRUPTED: "running",
    JobState.STOPPED: "stopped",
    JobState.FAILED: "finished",
    JobState.FINISHED: "finished",
}


class SqliteJobStore:
    """Jobs in the tables `job` and `job_item` (data/migrations/program/0001_jobs.sql, 0007).

    Args:
        database: The program database.
        locks: The folder of lock files; a running job's process holds `job-<id>.lock`.
        now: The current time, with time zone.
    """

    def __init__(self, database: Database, locks: Path, now: Callable[[], datetime]) -> None:
        self._database = database
        self._locks = locks
        self._now = now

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
            with self._database.transaction() as connection:
                cursor = connection.executemany(
                    "INSERT OR IGNORE INTO job_item (job_id, item) VALUES (?, ?)",
                    [(job, item) for item in chunk],
                )
                added += cursor.rowcount
        return added

    def mark_listed(self, job: int) -> None:
        """Records that every item is in the table."""
        self._update(job, "listed = 1")

    def listed(self, job: int) -> bool:
        """Tells whether every item is in the table."""
        return bool(self._value("SELECT listed FROM job WHERE id = ?", job))

    def pending(self, job: int, limit: int, after: int = 0) -> list[tuple[int, str]]:
        """Returns pending items after a position, as position and item."""
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT id, item FROM job_item WHERE job_id = ? AND state = 'pending' AND id > ? "
                "ORDER BY id LIMIT ?",
                (job, after, limit),
            )
            return [(int(seq), str(item)) for seq, item in rows]

    def record(self, job: int, results: Sequence[ItemResult]) -> None:
        """Stores the outcomes of a batch in one transaction; unprocessed items stay pending."""
        rows = [
            (
                result.state.value,
                result.error,
                json.dumps(dict(result.params), sort_keys=True) if result.error else None,
                result.exit_code,
                result.error_id,
                result.seq,
                job,
            )
            for result in results
            if result.state is not None
        ]
        with self._database.transaction() as connection:
            connection.executemany(
                "UPDATE job_item SET state = ?, error = ?, params = ?, exit_code = ?, "
                "error_id = ? WHERE id = ? AND job_id = ?",
                rows,
            )
            connection.execute("UPDATE job SET updated = ? WHERE id = ?", (self._timestamp(), job))

    def reset_failed(self, job: int) -> int:
        """Sets the failed items back to pending."""
        with self._database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE job_item SET state = 'pending', error = NULL, params = NULL, "
                "exit_code = NULL, error_id = NULL WHERE job_id = ? AND state = 'failed'",
                (job,),
            )
            return cursor.rowcount

    def set_status(self, job: int, status: str) -> None:
        """Stores the status and clears a stop request."""
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE job SET status = ?, stop_requested = 0, updated = ? WHERE id = ?",
                (status, self._timestamp(), job),
            )

    def request_stop(self, job: int) -> None:
        """Asks the job's process to stop."""
        self._update(job, "stop_requested = 1")

    def stop_requested(self, job: int) -> bool:
        """Tells whether a stop was requested."""
        return bool(self._value("SELECT stop_requested FROM job WHERE id = ?", job))

    def summary(self, job: int) -> JobSummary | None:
        """Returns the job, `None` if it does not exist."""
        summaries = list(self._summaries(f"{_JOB} WHERE id = ?", (job,)))
        return summaries[0] if summaries else None

    def arguments(self, job: int) -> Mapping[str, ArgumentValue]:
        """Returns the arguments the job was started with."""
        value = self._value("SELECT arguments FROM job WHERE id = ?", job)
        return parse_json(str(value)) if value is not None else {}

    def failures(self, job: int, limit: int) -> tuple[ItemFailure, ...]:
        """Returns the failed items in order."""
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT item, error, params, error_id FROM job_item "
                "WHERE job_id = ? AND state = 'failed' ORDER BY id LIMIT ?",
                (job, limit),
            ).fetchall()
        return tuple(
            ItemFailure(item, error or "item_unexpected", parse_json(params or "{}"), error_id)
            for item, error, params, error_id in rows
        )

    def failure_codes(self, job: int) -> tuple[int, ...]:
        """Returns the exit codes of the failed items."""
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT DISTINCT exit_code FROM job_item "
                "WHERE job_id = ? AND state = 'failed' AND exit_code IS NOT NULL",
                (job,),
            )
            return tuple(sorted(int(code) for (code,) in rows))

    def jobs(  # noqa: PLR0913 - the options of `dir job`
        self,
        state: JobState | None,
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
        clauses: list[str] = []
        parameters: list[object] = []
        if after is not None:
            clauses.append("id > ?" if oldest_first else "id < ?")
            parameters.append(after)
        if state is not None:
            clauses.append("status = ?")
            parameters.append(_STATUS[state])
        if schedule is not None:
            clauses.append("schedule = ?")
            parameters.append(schedule)
        since, before = ended
        if since is not None or before is not None:
            clauses.append("status IN ('finished', 'stopped')")
        if since is not None:
            clauses.append("coalesce(ended, updated) >= ?")
            parameters.append(self._iso(since))
        if before is not None:
            clauses.append("coalesce(ended, updated) < ?")
            parameters.append(self._iso(before))
        query = _JOB + (f" WHERE {' AND '.join(clauses)}" if clauses else "")
        query += f" ORDER BY id {'ASC' if oldest_first else 'DESC'}"
        exact = state is None or state in {JobState.QUEUED, JobState.STOPPED}
        if exact and limit is not None:
            query += " LIMIT ?"
            parameters.append(limit)
        found = (
            job
            for job in self._summaries(query, tuple(parameters))
            if state is None or job.state is state
        )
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
    ) -> Enqueued:
        """Puts a job into the queue, or returns the identical one that waits."""
        now = self._timestamp()
        values = _arguments(arguments)
        with self._database.transaction() as connection:
            waiting = connection.execute(
                "SELECT id FROM job WHERE status = 'queued' AND stop_requested = 0 "  # noqa: S608
                f"AND command = ? AND arguments = ? AND {_SHARE} = ? ORDER BY id LIMIT 1",
                (command, values, share_of(actor, way)),
            ).fetchone()
            if waiting is not None:
                return Enqueued(int(waiting[0]), merged=True)
            cursor = connection.execute(
                "INSERT INTO job (command, task, arguments, actor, way, status, time_limit, "
                "priority, due, schedule, created, updated) "
                "VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?)",
                (
                    command, task, values, actor, way, time_limit, priority,
                    None if due is None else self._iso(due), schedule, now, now,
                ),
            )  # fmt: skip
            return Enqueued(int(cursor.lastrowid or 0))

    def take(self, job: int | None = None) -> Taken | None:
        """Takes the oldest waiting job that is due, or this one once it is due, and locks it.

        The lock is taken before the row is changed, so that the job never counts as
        interrupted on its way to its process; a job whose lock another process holds, for
        example during `undo job`, waits for the next round.
        """
        query = "SELECT id FROM job WHERE status = 'queued' AND (due IS NULL OR due <= ?)"
        parameters: tuple[object, ...] = (self._timestamp(),)
        if job is not None:
            query += " AND id = ?"
            parameters = (*parameters, job)
        with self._database.connect() as connection:
            waiting = [
                int(found) for (found,) in connection.execute(query + " ORDER BY id", parameters)
            ]
        for candidate in waiting:
            fd = locks.take(self._lock(candidate))
            if fd is None:
                continue
            try:
                with self._database.transaction() as connection:
                    now = self._timestamp()
                    row = connection.execute(_TAKE, (now, now, candidate)).fetchone()
            except BaseException:
                os.close(fd)
                raise
            if row is None:  # another executor was faster
                os.close(fd)
                continue
            return Taken(_queued(row, JobState.RUNNING), fd)
        return None

    def heads(self, now: datetime) -> tuple[Head, ...]:
        """The first waiting job of each share that is due now."""
        with self._database.connect() as connection:
            rows = connection.execute(_HEADS, (self._iso(now),)).fetchall()
        return tuple(
            Head(
                _queued(row[:-1], JobState.QUEUED),
                None if row[-1] is None else datetime.fromisoformat(str(row[-1])),
            )
            for row in rows
        )

    def demands(self, commands: Collection[str]) -> Mapping[str, Demand]:
        """What jobs of these commands needed in their recent runs."""
        found: dict[str, Demand] = {}
        with self._database.connect() as connection:
            for command in commands:
                rows = connection.execute(
                    "SELECT cpu_seconds, max_rss, run_seconds FROM job "
                    "WHERE command = ? AND cpu_seconds IS NOT NULL ORDER BY id DESC LIMIT ?",
                    (command, _RUNS_LEARNED),
                ).fetchall()
                if rows:
                    found[command] = learned(
                        (float(cpu), int(rss or 0), float(seconds or 0))
                        for cpu, rss, seconds in rows
                    )
        return found

    def ended_by_hour(self, since: datetime) -> tuple[EndedHour, ...]:
        """The jobs that ended since `since`, counted per hour (UTC) and by how they ended.

        Hours without an ended job are left out; `failed` is a finished job with a failed item or
        an exit code other than 0, as `dir job` shows it.
        """
        with self._database.connect() as connection:
            rows = connection.execute(_ENDED_BY_HOUR, (self._iso(since),)).fetchall()
        return tuple(
            EndedHour(datetime.fromisoformat(f"{hour}:00:00+00:00"), finished, failed, stopped)
            for hour, finished, failed, stopped in rows
        )

    def figures(self) -> QueueFigures:
        """The length of the queue and the run times per command, for `/metrics` (LOG-13)."""
        with self._database.connect() as connection:
            states = dict(
                connection.execute(
                    "SELECT status, count(*) FROM job WHERE status IN ('queued', 'running') "
                    "GROUP BY status"
                ).fetchall()
            )
            runs = connection.execute(
                "SELECT command, count(*), sum(run_seconds), max(run_seconds) FROM job "
                "WHERE run_seconds IS NOT NULL GROUP BY command ORDER BY command"
            ).fetchall()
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

    def _prune(self, before: datetime, removing: Callable[[tuple[int, ...]], object]) -> int:
        with self._database.connect() as connection:
            ended = [
                number
                for (number,) in connection.execute(
                    "SELECT id FROM job WHERE ((status IN ('finished', 'stopped') "
                    "AND coalesce(ended, updated) < ?) OR (status = 'running' AND updated < ?)) "
                    "AND id < (SELECT max(id) FROM job) ORDER BY id",
                    (self._iso(before), self._iso(before)),
                )
            ]
        # A job whose lock is held stays: it runs, or `undo job` works on it right now.
        jobs = tuple(number for number in ended if not locks.is_held(self._lock(number)))
        if jobs:
            removing(jobs)
            with self._database.transaction() as connection:
                for part in batched(jobs, _COUNTED, strict=False):
                    marks = ",".join("?" * len(part))
                    connection.execute(f"DELETE FROM job WHERE id IN ({marks})", part)  # noqa: S608
        self._forget_locks(jobs)
        return len(jobs)

    def _forget_locks(self, removed: tuple[int, ...]) -> None:
        """Removes the lock files of removed jobs and of jobs older than every job in the table."""
        with self._database.connect() as connection:
            known = {number for (number,) in connection.execute("SELECT id FROM job")}
        newest = max(known, default=0)
        for path in self._locks.glob("job-*.lock"):
            number = path.stem.removeprefix("job-")
            if not number.isdigit():
                continue
            job = int(number)
            # A number above the newest belongs to a job being entered right now.
            if job in removed or (job not in known and job < newest):
                path.unlink(missing_ok=True)

    def record_load(self, job: int, cpu_percent: float, rss: int) -> None:
        """Stores what the running job uses now; its state and `updated` stay."""
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE job SET cpu_percent = ?, rss = ? WHERE id = ? AND status = 'running'",
                (cpu_percent, rss, job),
            )

    def record_usage(self, job: int, usage: Usage) -> None:
        """Stores what the job's process used."""
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE job SET cpu_seconds = ?, max_rss = ?, run_seconds = ? WHERE id = ?",
                (usage.cpu_seconds, usage.max_rss, usage.seconds, job),
            )

    def retry(self, job: int, failure: JobFailure, due: datetime) -> bool:
        """Keeps the failed attempt and queues the job again, unless a stop was asked."""
        now = self._timestamp()
        with self._database.transaction() as connection:
            asked = connection.execute(
                "SELECT stop_requested FROM job WHERE id = ?", (job,)
            ).fetchone()
            if asked is not None and asked[0]:
                connection.execute(
                    "UPDATE job SET status = 'stopped', stop_requested = 0, exit_code = ?, "
                    "error = ?, params = ?, error_id = ?, ended = ?, updated = ? WHERE id = ?",
                    (failure.exit_code, *_error(failure), now, now, job),
                )
                return False
            connection.execute(
                "INSERT INTO job_attempt (job_id, attempt, started, ended, exit_code, error, "
                "params, error_id) "
                "SELECT id, attempt, started, ?, ?, ?, ?, ? FROM job WHERE id = ?",
                (now, failure.exit_code, *_error(failure), job),
            )
            connection.execute(
                "UPDATE job SET status = 'queued', attempt = attempt + 1, due = ?, "
                "stop_requested = 0, exit_code = NULL, result = NULL, error = NULL, params = NULL, "
                "error_id = NULL, ended = NULL, updated = ? WHERE id = ?",
                (self._iso(due), now, job),
            )
            return True

    def attempts(self, job: int) -> tuple[JobAttempt, ...]:
        """The attempts of the job that failed and were retried."""
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT attempt, ended, exit_code, error, params, error_id FROM job_attempt "
                "WHERE job_id = ? ORDER BY id",
                (job,),
            ).fetchall()
        return tuple(
            JobAttempt(
                int(attempt),
                datetime.fromisoformat(str(ended)),
                JobFailure(
                    str(error or "job_unexpected"),
                    parse_json(str(params or "{}")),
                    int(code),
                    None if error_id is None else str(error_id),
                ),
            )
            for attempt, ended, code, error, params, error_id in rows
        )

    def get(self, job: int) -> QueuedJob | None:
        """Returns the job, `None` if it does not exist."""
        with self._database.connect() as connection:
            row = connection.execute(f"{_QUEUED} WHERE id = ?", (job,)).fetchone()
        if row is None:
            return None
        summary = self.summary(job)
        return _queued(row, summary.state if summary else JobState.INTERRUPTED)

    def requeue(self, job: int, *, retry: bool) -> int:
        """Puts a job that ended back into the queue; checked again under the write lock."""
        with self._database.transaction() as connection:
            # Another resume may have queued it since the use case looked, and the executor may run
            # it already: only a job that ended, or whose process is gone, goes back.
            found = connection.execute("SELECT status FROM job WHERE id = ?", (job,)).fetchone()
            if found is None:
                raise JobNotFoundError("job_not_found", job=job)
            if found[0] == "queued" or (found[0] == "running" and locks.is_held(self._lock(job))):
                raise JobRunningError(f"job_{found[0]}", job=job)
            reset = 0
            if retry:
                reset = connection.execute(
                    "UPDATE job_item SET state = 'pending', error = NULL, params = NULL, "
                    "exit_code = NULL, error_id = NULL WHERE job_id = ? AND state = 'failed'",
                    (job,),
                ).rowcount
            connection.execute(
                "UPDATE job SET status = 'queued', stop_requested = 0, exit_code = NULL, "
                "result = NULL, error = NULL, params = NULL, error_id = NULL, ended = NULL, "
                "attempt = 1, due = NULL, updated = ? WHERE id = ?",
                (self._timestamp(), job),
            )
            return reset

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
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE job SET status = ?, stop_requested = 0, exit_code = ?, result = ?, "
                "error = ?, params = ?, error_id = ?, ended = ?, updated = ? WHERE id = ?",
                (status, exit_code, result, *_error(error), now, now, job),
            )

    def cancel(self, job: int) -> bool:
        """Marks a waiting job stopped; `False` if its process took it meanwhile."""
        now = self._timestamp()
        with self._database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE job SET status = 'stopped', stop_requested = 0, exit_code = 130, "
                "ended = ?, updated = ? WHERE id = ? AND status = 'queued'",
                (now, now, job),
            )
            return cursor.rowcount == 1

    def stopped(self, job: int, error: JobFailure | None = None) -> None:
        """Marks a job the executor stopped, unless its process finished it first."""
        now = self._timestamp()
        code = error.exit_code if error else None
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE job SET status = 'stopped', stop_requested = 0, "
                "exit_code = coalesce(?, exit_code, 130), error = coalesce(?, error), "
                "params = coalesce(?, params), error_id = coalesce(?, error_id), "
                "ended = ?, updated = ? WHERE id = ? AND status != 'finished'",
                (code, *_error(error), now, now, job),
            )

    def started(self, job: int, pid: int, parent: int) -> None:
        """Stores the process that runs the job and the one that started it."""
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE job SET pid = ?, parent = ? WHERE id = ?", (pid, parent, job)
            )

    def left_behind(self) -> tuple[tuple[QueuedJob, int, int], ...]:
        """Returns the running jobs whose process holds their lock, with it and its starter."""
        with self._database.connect() as connection:
            rows = connection.execute(
                f"SELECT pid, parent, {_COLUMNS} FROM job "  # noqa: S608 - fixed text
                "WHERE status = 'running' AND pid IS NOT NULL AND parent IS NOT NULL ORDER BY id"
            ).fetchall()
        return tuple(
            (_queued(row[2:], JobState.RUNNING), int(row[0]), int(row[1]))
            for row in rows
            if locks.is_held(self._lock(int(row[2])))
        )

    def interrupt(self, job: int) -> None:
        """Marks a job interrupted by a shutdown, unless its process finished it first."""
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE job SET status = 'running', stop_requested = 0, updated = ? "
                "WHERE id = ? AND status != 'finished'",
                (self._timestamp(), job),
            )

    def interrupted(self) -> tuple[QueuedJob, ...]:
        """Returns the jobs whose process ended without finishing or stopping them."""
        with self._database.connect() as connection:
            rows = connection.execute(f"{_QUEUED} WHERE status = 'running' ORDER BY id").fetchall()
        return tuple(
            _queued(row, JobState.INTERRUPTED)
            for row in rows
            if not locks.is_held(self._lock(int(row[0])))
        )

    def restored(self, job: QueuedJob, *, exit_code: int, result: str) -> int:
        """Enters a job again after it replaced the data with a backup."""
        now = self._timestamp()
        error = JobFailure("job_restored", {}, 130)
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE job SET status = 'stopped', stop_requested = 0, exit_code = 130, "
                "error = ?, params = '{}', error_id = NULL, ended = ?, updated = ? "
                "WHERE status IN ('queued', 'running')",
                (error.key, now, now),
            )
            taken = connection.execute("SELECT 1 FROM job WHERE id = ?", (job.id,)).fetchone()
            cursor = connection.execute(
                "INSERT INTO job (id, command, task, arguments, actor, way, status, time_limit, "
                "created, updated, started, ended, exit_code, result) "
                "VALUES (?, ?, ?, ?, ?, ?, 'finished', ?, ?, ?, ?, ?, ?, ?)",
                (
                    None if taken else job.id, job.command, job.task, _arguments(job.arguments),
                    job.actor, job.way, job.time_limit, now, now, now, now, exit_code, result,
                ),
            )  # fmt: skip
            return int(cursor.lastrowid or 0)

    def _summaries(self, query: str, parameters: tuple[object, ...]) -> Iterator[JobSummary]:
        with self._database.connect() as connection:
            jobs = connection.execute(query, parameters).fetchall()
            counts: dict[int, dict[str, int]] = {}
            for batch in batched((row[0] for row in jobs), _COUNTED, strict=False):
                marks = ",".join("?" * len(batch))
                for job_id, state, number in connection.execute(
                    "SELECT job_id, state, count(*) FROM job_item "  # noqa: S608 - only marks
                    f"WHERE job_id IN ({marks}) GROUP BY job_id, state",
                    batch,
                ):
                    counts.setdefault(job_id, {})[state] = number
        for (
            job_id,
            command,
            task,
            status,
            created,
            updated,
            exit_code,
            actor,
            attempt,
            plan,
            cpu_percent,
            rss,
            cpu_seconds,
            run_seconds,
            max_rss,
            started,
            ended_at,
        ) in jobs:
            count = Counts(**counts.get(job_id, {}))
            alive = status == "running" and locks.is_held(self._lock(job_id))
            ended = cpu_seconds is not None
            yield JobSummary(
                job_id,
                command,
                task,
                state_of(status, alive=alive, failed=count.failed, exit_code=exit_code),
                datetime.fromisoformat(created),
                datetime.fromisoformat(updated),
                count,
                exit_code,
                actor,
                attempt,
                plan,
                cpu=average_cpu(cpu_seconds, run_seconds) if ended else cpu_percent,
                memory=max_rss if ended else rss,
                started=_moment(started),
                ended=_moment(ended_at),
            )

    def _update(self, job: int, assignment: str) -> None:
        with self._database.transaction() as connection:
            connection.execute(
                f"UPDATE job SET {assignment}, updated = ? WHERE id = ?",  # noqa: S608 - fixed text
                (self._timestamp(), job),
            )

    def _value(self, query: str, job: int) -> object:
        with self._database.connect() as connection:
            row = connection.execute(query, (job,)).fetchone()
        return row[0] if row else None

    def _lock(self, job: int) -> Path:
        return self._locks / f"job-{job}.lock"

    def _timestamp(self) -> str:
        return self._iso(self._now())

    @staticmethod
    def _iso(moment: datetime) -> str:
        """A moment as the tables keep it: in UTC, so that the text compares as the time does."""
        return moment.astimezone(UTC).isoformat(timespec="seconds")


def _arguments(arguments: Mapping[str, ArgumentValue]) -> str:
    return json.dumps(dict(arguments), sort_keys=True)


def _error(error: JobFailure | None) -> tuple[str | None, str | None, str | None]:
    if error is None:
        return None, None, None
    return error.key, json.dumps(dict(error.params), sort_keys=True), error.error_id


def _queued(row: Sequence[object], state: JobState) -> QueuedJob:
    """A job from a row of `_QUEUED`, in the state the caller worked out."""
    (number, command, task, arguments, actor, way, _status, limit, code, result, error,
     params, error_id, priority, attempt, created, started, ended) = row  # fmt: skip
    failure = None
    if error is not None:
        failure = JobFailure(
            str(error),
            parse_json(str(params or "{}")),
            int(code) if isinstance(code, int) else 1,
            None if error_id is None else str(error_id),
        )
    return QueuedJob(
        id=int(str(number)),
        command=str(command),
        task=None if task is None else str(task),
        arguments=parse_json(str(arguments)),
        actor=None if actor is None else str(actor),
        way=str(way),
        state=state,
        time_limit=limit if isinstance(limit, int) else None,
        exit_code=code if isinstance(code, int) else None,
        result=None if result is None else str(result),
        error=failure,
        priority=priority if isinstance(priority, int) else 0,
        attempt=attempt if isinstance(attempt, int) else 1,
        created=_moment(created),
        started=_moment(started),
        ended_at=_moment(ended),
    )


def _moment(value: object) -> datetime | None:
    return None if value is None else datetime.fromisoformat(str(value))
