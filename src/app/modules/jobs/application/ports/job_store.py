"""Port to the job table (DAT-10)."""

from collections.abc import Iterable, Mapping, Sequence
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Protocol

from app.modules.jobs.domain.job import (
    ArgumentValue,
    ItemFailure,
    ItemResult,
    JobState,
    JobSummary,
)


class JobStore(Protocol):
    """Jobs and their items in the database; every method is one transaction."""

    def hold(self, job: int) -> AbstractContextManager[bool]:
        """Keeps the job from starting while the block runs, for example during `undo job`.

        Returns:
            A context that tells whether this process got the job; `False` if it runs.

        Raises:
            BlockedError: A restore runs (BAK-04).
        """
        ...

    def share_data(self) -> AbstractContextManager[None]:
        """Holds the lock of the data shared while a job process runs the job's items.

        The job's own lock comes with the process from the executor (`QueueStore.take`).

        Raises:
            BlockedError: A restore runs (BAK-04).
        """
        ...

    def add_items(self, job: int, items: Iterable[str], batch: int) -> int:
        """Adds items in batches of one transaction each, skipping those the job already has.

        Returns:
            The number of items added.
        """
        ...

    def mark_listed(self, job: int) -> None:
        """Records that every item of the job is in the table."""
        ...

    def listed(self, job: int) -> bool:
        """Tells whether every item of the job is in the table."""
        ...

    def pending(self, job: int, limit: int, after: int = 0) -> list[tuple[int, str]]:
        """Returns pending items as position and item, in the order they were added.

        Args:
            job: The job.
            limit: At most this many.
            after: Only items after this position.
        """
        ...

    def record(self, job: int, results: Sequence[ItemResult]) -> None:
        """Stores the outcomes of one batch in one transaction (DAT-10)."""
        ...

    def reset_failed(self, job: int) -> int:
        """Sets the failed items of the job back to pending and returns how many."""
        ...

    def set_status(self, job: int, status: str) -> None:
        """Stores `running`, `stopped` or `finished` and clears a stop request."""
        ...

    def request_stop(self, job: int) -> None:
        """Asks the process that runs the job to stop after its current items."""
        ...

    def stop_requested(self, job: int) -> bool:
        """Tells whether a stop was requested."""
        ...

    def summary(self, job: int) -> JobSummary | None:
        """Returns the job, `None` if it does not exist."""
        ...

    def arguments(self, job: int) -> Mapping[str, ArgumentValue]:
        """Returns the arguments the job was started with."""
        ...

    def failures(self, job: int, limit: int) -> tuple[ItemFailure, ...]:
        """Returns the failed items in order."""
        ...

    def failure_codes(self, job: int) -> tuple[int, ...]:
        """Returns the exit codes of the failed items."""
        ...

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
        """Returns jobs, newest first, optionally only those in one state.

        Args:
            state: Only jobs in this state.
            limit: At most this many.
            after: Only jobs behind this number in the order, for the next page.
            oldest_first: The oldest job first.
            schedule: Only the runs of this schedule.
            ended: Only jobs that ended at or after the first time and before the second; a
                side that is `None` is open. With either, waiting and running jobs are left out.
        """
        ...

    def running(self) -> tuple[int, ...]:
        """Returns the jobs whose process runs now, in this or another process."""
        ...
