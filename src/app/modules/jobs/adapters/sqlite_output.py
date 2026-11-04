"""Adapter: the output of the job processes in the table `job_output` (DAT-10, DAT-17).

The executor adds the lines while a job runs; a job keeps its newest `OUTPUT_KEPT_LINES` and counts
the older ones it dropped. The clean-up removes the output of jobs that ended long enough ago and
marks them, so that the interface can tell "gone" from "the job wrote nothing".
"""

from collections.abc import Sequence
from datetime import datetime
from itertools import batched

from app.modules.jobs.application.ports.output_store import Stream
from app.modules.jobs.domain.job import (
    OUTPUT_KEPT_LINES,
    JobNotFoundError,
    JobOutput,
    OutputLine,
)
from app.platform.database import Database

# Jobs whose output one statement removes; SQLite allows a few hundred parameters at least.
_REMOVED = 500


class SqliteJobOutput:
    """Lines in the table `job_output` (data/migrations/program/0012_job_output.sql).

    Args:
        database: The program database.
        kept: The newest lines a job keeps.
    """

    def __init__(self, database: Database, kept: int = OUTPUT_KEPT_LINES) -> None:
        self._database = database
        self._kept = kept

    def append(self, job: int, lines: Sequence[tuple[Stream, str]]) -> None:
        """Adds lines of a job; only its newest lines stay, the others are counted as dropped."""
        if not lines:
            return
        with self._database.transaction() as connection:
            if connection.execute("SELECT 1 FROM job WHERE id = ?", (job,)).fetchone() is None:
                return  # a restore replaced the job table meanwhile
            connection.executemany(
                "INSERT INTO job_output (job_id, stream, text) VALUES (?, ?, ?)",
                ((job, stream, text) for stream, text in lines),
            )
            (count,) = connection.execute(
                "SELECT count(*) FROM job_output WHERE job_id = ?", (job,)
            ).fetchone()
            excess = count - self._kept
            if excess > 0:
                connection.execute(
                    "DELETE FROM job_output WHERE id IN "
                    "(SELECT id FROM job_output WHERE job_id = ? ORDER BY id LIMIT ?)",
                    (job, excess),
                )
                connection.execute(
                    "UPDATE job SET output_dropped = output_dropped + ? WHERE id = ?",
                    (excess, job),
                )

    def output(self, job: int, after: int = 0, limit: int | None = None) -> JobOutput:
        """Returns the job's lines after line `after`, oldest first, at most `limit`.

        Raises:
            JobNotFoundError: There is no such job.
        """
        with self._database.connect() as connection:
            found = connection.execute(
                "SELECT output_dropped, output_removed FROM job WHERE id = ?", (job,)
            ).fetchone()
            if found is None:
                raise JobNotFoundError("job_not_found", job=job)
            rows = connection.execute(
                "SELECT id, stream, text FROM job_output WHERE job_id = ? AND id > ? "
                "ORDER BY id LIMIT ?",
                (job, after, -1 if limit is None else limit),
            ).fetchall()
        dropped, removed = found
        lines = tuple(OutputLine(number, stream, text) for number, stream, text in rows)
        return JobOutput(lines, lines[-1].id if lines else after, dropped, bool(removed))

    def prune(self, before: datetime) -> int:
        """Removes the output of the jobs that ended before `before` and marks them.

        Args:
            before: Jobs that ended earlier lose their output (`jobs.output_keep_days`).

        Returns:
            How many jobs lost their output.
        """
        with self._database.connect() as connection:
            jobs = [
                number
                for (number,) in connection.execute(
                    "SELECT id FROM job WHERE status IN ('finished', 'stopped') "
                    "AND coalesce(ended, updated) < ? AND output_removed = 0 "
                    "AND EXISTS (SELECT 1 FROM job_output WHERE job_id = job.id) ORDER BY id",
                    (before.isoformat(timespec="seconds"),),
                )
            ]
        if not jobs:
            return 0
        with self._database.transaction() as connection:
            for part in batched(jobs, _REMOVED, strict=False):
                marks = ",".join("?" * len(part))
                connection.execute(
                    f"DELETE FROM job_output WHERE job_id IN ({marks})",  # noqa: S608 - only marks
                    part,
                )
                connection.execute(
                    f"UPDATE job SET output_removed = 1 WHERE id IN ({marks})",  # noqa: S608
                    part,
                )
        return len(jobs)
