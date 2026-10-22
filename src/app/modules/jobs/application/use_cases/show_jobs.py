"""Use cases `dir job` and `type job` (CLI-04)."""

from app.modules.jobs.application.ports.job_store import JobStore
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
        self, status: str | None = None, *, reverse: bool = False, limit: int | None = None
    ) -> JobList:
        """Runs `dir job`.

        Args:
            status: Only jobs in this state.
            reverse: Oldest first.
            limit: At most this many jobs.

        Returns:
            The jobs.
        """
        state = JobState(status) if status else None
        jobs = self._store.jobs(state, None if reverse else limit)
        if reverse:
            jobs = tuple(reversed(jobs))[:limit]
        return JobList(jobs)


class ShowJob:
    """Shows one job with its arguments and failed items.

    Args:
        store: The job table.
    """

    def __init__(self, store: JobStore) -> None:
        self._store = store

    def __call__(self, job: int) -> JobDetails:
        """Runs `type job <id>`.

        Raises:
            JobNotFoundError: There is no such job.
        """
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        return JobDetails(
            summary, self._store.arguments(job), self._store.failures(job, FAILURES_SHOWN)
        )
