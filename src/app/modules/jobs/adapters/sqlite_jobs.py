"""Adapter: the job table in the user database, lock files for running jobs (DAT-10)."""

import json
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime
from itertools import batched, islice
from pathlib import Path

from app.kernel.errors import BlockedError
from app.modules.jobs.domain.job import (
    ArgumentValue,
    Counts,
    ItemFailure,
    ItemResult,
    JobState,
    JobSummary,
    state_of,
)
from app.platform import locks
from app.platform.database import Database
from app.platform.files import parse_json

_JOB = "SELECT id, task, status, created, updated FROM job"


class SqliteJobStore:
    """Jobs in the tables `job` and `job_item` (data/migrations/user/0001_jobs.sql).

    Args:
        database: The user database.
        locks: The folder of lock files; a running job's process holds `job-<id>.lock`.
        now: The current time, with time zone.
    """

    def __init__(self, database: Database, locks: Path, now: Callable[[], datetime]) -> None:
        self._database = database
        self._locks = locks
        self._now = now

    def create(self, task: str, arguments: Mapping[str, ArgumentValue]) -> int:
        """Creates a running job without items and returns its number."""
        now = self._timestamp()
        with self._database.transaction() as connection:
            cursor = connection.execute(
                "INSERT INTO job (task, arguments, status, created, updated) "
                "VALUES (?, ?, 'running', ?, ?)",
                (task, json.dumps(dict(arguments), sort_keys=True), now, now),
            )
            return int(cursor.lastrowid or 0)

    @contextmanager
    def hold(self, job: int) -> Iterator[bool]:
        """Holds the job's lock while the block runs; `False` if another process holds it.

        The lock of the data is held shared alongside, so that no restore starts while the job
        runs, and no job while a restore runs (BAK-04).

        Raises:
            BlockedError: A restore runs.
        """
        with locks.held(self._locks / locks.DATA, wait=False, shared=True) as data:
            if not data:
                raise BlockedError("restore_running")
            with locks.held(self._lock(job), wait=False) as held:
                yield held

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
        summaries = list(self._summaries(f"{_JOB} WHERE id = ?", (job,), only=job))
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

    def jobs(self, state: JobState | None, limit: int | None) -> tuple[JobSummary, ...]:
        """Returns jobs, newest first, optionally only those in one state."""
        found = (
            job
            for job in self._summaries(f"{_JOB} ORDER BY id DESC", ())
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

    def _summaries(
        self, query: str, parameters: tuple[object, ...], only: int | None = None
    ) -> Iterator[JobSummary]:
        counting = "SELECT job_id, state, count(*) FROM job_item"
        if only is not None:
            counting += f" WHERE job_id = {only:d}"
        with self._database.connect() as connection:
            jobs = connection.execute(query, parameters).fetchall()
            counts: dict[int, dict[str, int]] = {}
            for job_id, state, number in connection.execute(f"{counting} GROUP BY job_id, state"):
                counts.setdefault(job_id, {})[state] = number
        for job_id, task, status, created, updated in jobs:
            count = Counts(**counts.get(job_id, {}))
            alive = status == "running" and locks.is_held(self._lock(job_id))
            yield JobSummary(
                job_id,
                task,
                state_of(status, alive=alive, failed=count.failed),
                datetime.fromisoformat(created),
                datetime.fromisoformat(updated),
                count,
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
        return self._now().isoformat(timespec="seconds")
