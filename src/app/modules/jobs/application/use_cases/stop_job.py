"""Use case `stop job`: ask a running job to stop (DAT-10).

Accounts stop their own jobs; administrators and the terminal stop every job.
"""

import logging

from app.kernel.errors import NotAllowedError
from app.kernel.events import Event
from app.kernel.requester import Requester
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.queue_store import QueueStore
from app.modules.jobs.domain.job import JobNotFoundError, JobNotRunningError, JobState, JobSummary

logger = logging.getLogger(__name__)


class StopJob:
    """Stops a running job, takes a waiting one out of the queue, marks an interrupted one stopped.

    A job that waits for an approval ends the same way as one in the queue.

    A running job's executor sends SIGTERM to its process group: an item job finishes its
    current items and saves its state, any other job ends at once (DAT-10).

    Args:
        store: The job table.
        queue: The queue.
    """

    def __init__(self, store: JobStore, queue: QueueStore) -> None:
        self._store = store
        self._queue = queue

    def __call__(self, job: int, *, requester: Requester, dry_run: bool = False) -> JobSummary:
        """Runs `stop job <id>`.

        Args:
            job: The job number.
            requester: Who asks; an account that is no administrator stops only its own jobs.
            dry_run: Check only.

        Returns:
            The job as it was when the stop was requested.

        Raises:
            JobNotFoundError: There is no such job.
            NotAllowedError: The job belongs to another account, or to the terminal.
            JobNotRunningError: The job is stopped or finished already.
        """
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        if not requester.admin and summary.actor != requester.account:
            raise NotAllowedError("not_allowed")
        if summary.state not in {JobState.QUEUED, JobState.RUNNING, JobState.INTERRUPTED}:
            raise JobNotRunningError("job_not_running", job=job, state=summary.state.value)
        if dry_run:
            return summary
        if summary.state is JobState.INTERRUPTED:
            self._store.set_status(job, "stopped")
        else:
            # Also for a waiting job, in case its process starts before it is taken out.
            self._store.request_stop(job)
            if summary.state is JobState.QUEUED:
                self._queue.cancel(job)
        logger.info(Event.JOB_STOP_REQUESTED, extra={"job": job, "state": summary.state})
        return summary
