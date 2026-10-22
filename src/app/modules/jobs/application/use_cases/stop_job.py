"""Use case `stop job`: ask a running job to stop (DAT-10)."""

import logging

from app.kernel.events import Event
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.domain.job import JobNotFoundError, JobNotRunningError, JobState, JobSummary

logger = logging.getLogger(__name__)


class StopJob:
    """Stops a running job after its current items; marks an interrupted one as stopped.

    Args:
        store: The job table.
    """

    def __init__(self, store: JobStore) -> None:
        self._store = store

    def __call__(self, job: int, *, dry_run: bool = False) -> JobSummary:
        """Runs `stop job <id>`; the job's own process ends it and saves its state.

        Args:
            job: The job number.
            dry_run: Check only.

        Returns:
            The job as it was when the stop was requested.

        Raises:
            JobNotFoundError: There is no such job.
            JobNotRunningError: The job is stopped or finished already.
        """
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        if summary.state not in {JobState.RUNNING, JobState.INTERRUPTED}:
            raise JobNotRunningError("job_not_running", job=job, state=summary.state.value)
        if dry_run:
            return summary
        if summary.state is JobState.RUNNING:
            self._store.request_stop(job)
        else:
            self._store.set_status(job, "stopped")
        logger.info(Event.JOB_STOP_REQUESTED, extra={"job": job, "state": summary.state})
        return summary
