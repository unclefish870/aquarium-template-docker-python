"""Use cases `approve job` and `reject job`: a person's answer to a job that waits (DAT-10).

The person who may run the job's command decides on their own jobs, administrators and the terminal
on every job. A call through an access from outside or by an AI agent never does: whoever asks
for the work this way does not approve it too (UI-18, MCP-02).
"""

import logging
from collections.abc import Callable
from datetime import datetime

from app.kernel.approval import Approval
from app.kernel.errors import NotAllowedError
from app.kernel.events import Event
from app.kernel.requester import Requester
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.queue_store import QueueStore
from app.modules.jobs.domain.job import (
    ApprovalRequest,
    JobNotFoundError,
    JobNotWaitingError,
    JobSummary,
)

logger = logging.getLogger(__name__)


class ApproveJob:
    """Puts a job that waits for an approval back into the queue; its command runs with it.

    Args:
        store: The job table.
        queue: The queue.
        now: The current time, with time zone.
    """

    def __init__(self, store: JobStore, queue: QueueStore, now: Callable[[], datetime]) -> None:
        self._store = store
        self._queue = queue
        self._now = now

    def __call__(
        self,
        job: int,
        *,
        request: str,
        input: str | None = None,
        requester: Requester,
        dry_run: bool = False,
    ) -> JobSummary:
        """Runs `approve job <id> --request <id of the question> [--input <text>]`.

        Args:
            job: The job number.
            request: The ID of the question the person read; the job may ask another one since.
            input: What the question asks to enter.
            requester: Who approves.
            dry_run: Check only.

        Returns:
            The job, back in the queue; in a dry run as it is.

        Raises:
            JobNotFoundError: There is no such job.
            NotAllowedError: It is another account's job, its command is not granted, or the
                call came from outside.
            JobNotWaitingError: It waits for no approval, also when another call decided it just
                now.
            ApprovalRefusedError: The approval is for another question, comes too late, or the
                input is missing.
        """
        waiting, asked = _waiting(self._store, job, requester)
        asked.check(job, request, input, self._now())
        if dry_run:
            return waiting
        if not self._queue.approve(job, request, Approval(requester.account, input)):
            _, asked = _waiting(self._store, job, requester)
            asked.check(job, request, input, self._now())  # its time ended, or it asks again
            raise JobNotWaitingError("job_not_waiting", job=job)
        logger.info(Event.JOB_DECIDED, extra={"job": job, "decision": "approved"})
        return self._store.summary(job) or waiting


class RejectJob:
    """Stops a job that waits for an approval; nothing of it runs.

    Args:
        store: The job table.
        queue: The queue.
    """

    def __init__(self, store: JobStore, queue: QueueStore) -> None:
        self._store = store
        self._queue = queue

    def __call__(self, job: int, *, requester: Requester, dry_run: bool = False) -> JobSummary:
        """Runs `reject job <id>`.

        Args:
            job: The job number.
            requester: Who rejects.
            dry_run: Check only.

        Returns:
            The job, stopped; in a dry run as it is.

        Raises:
            JobNotFoundError: There is no such job.
            NotAllowedError: It is another account's job, its command is not granted, or the
                call came from outside.
            JobNotWaitingError: It waits for no approval, also when another call decided it just
                now.
        """
        waiting, _ = _waiting(self._store, job, requester)
        if dry_run:
            return waiting
        if not self._queue.reject(job):
            raise JobNotWaitingError("job_not_waiting", job=job)
        logger.info(Event.JOB_DECIDED, extra={"job": job, "decision": "rejected"})
        return self._store.summary(job) or waiting


def _waiting(store: JobStore, job: int, requester: Requester) -> tuple[JobSummary, ApprovalRequest]:
    """The job and its question, for someone who may decide it."""
    summary = store.summary(job)
    if summary is None:
        raise JobNotFoundError("job_not_found", job=job)
    outside = requester.access is not None or requester.agent
    own = requester.admin or summary.actor == requester.account
    if outside or not own or not requester.may(summary.command):
        raise NotAllowedError("not_allowed")
    if summary.approval is None:
        raise JobNotWaitingError("job_not_waiting", job=job)
    return summary, summary.approval
