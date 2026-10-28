"""Use cases `dir job` and `type job` (CLI-04)."""

from app.kernel.paging import cut, position
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.queue_store import QueueStore
from app.modules.jobs.domain.job import (
    FAILURES_SHOWN,
    JobDetails,
    JobList,
    JobNotFoundError,
    JobState,
)


class ListJobs:
    """Lists the jobs, newest first.

    Args:
        store: The job table.
    """

    def __init__(self, store: JobStore) -> None:
        self._store = store

    def __call__(
        self,
        status: str | None = None,
        *,
        reverse: bool = False,
        limit: int | None = None,
        after: str | None = None,
        schedule: str | None = None,
    ) -> JobList:
        """Runs `dir job`.

        Args:
            status: Only jobs in this state.
            schedule: Only the runs of this schedule, its history.
            reverse: Oldest first.
            limit: At most this many jobs.
            after: The cursor of the page before.

        Returns:
            The jobs, and the cursor of the next page if there is one.

        Raises:
            InvocationError: The cursor is not valid.
        """
        state = JobState(status) if status else None
        start = position(after, int)
        jobs = self._store.jobs(
            state,
            None if limit is None else limit + 1,  # one more tells whether a next page exists
            after=None if start is None else int(start[0]),
            oldest_first=reverse,
            schedule=schedule,
        )
        page, following = cut(jobs, limit, lambda job: (job.id,))
        return JobList(page, following)


class ShowJob:
    """Shows one job with its arguments, failed items, error and the attempts before.

    Args:
        store: The job table.
        queue: The queue, which keeps a job's error.
    """

    def __init__(self, store: JobStore, queue: QueueStore) -> None:
        self._store = store
        self._queue = queue

    def __call__(self, job: int) -> JobDetails:
        """Runs `type job <id>`.

        Raises:
            JobNotFoundError: There is no such job.
        """
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        queued = self._queue.get(job)
        return JobDetails(
            summary,
            self._store.arguments(job),
            self._store.failures(job, FAILURES_SHOWN),
            queued.error if queued else None,
            self._queue.attempts(job),
        )
