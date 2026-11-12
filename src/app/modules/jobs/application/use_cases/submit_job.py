"""Use case: put a long-running command into the queue (DAT-10).

The same use case serves the catalog commands of every way and the tasks of Django Tasks.
An identical job of the same share that still waits takes the call instead of a new one.
"""

import itertools
import logging
from collections.abc import Mapping
from datetime import datetime

from app.kernel.errors import DomainError, NotAllowedError
from app.kernel.events import Event
from app.kernel.requester import Requester
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.queue_store import QueueStore
from app.modules.jobs.application.ports.task import JobStart, Task
from app.modules.jobs.application.runner import plain
from app.modules.jobs.domain.job import JobNotFoundError, JobRunningError, JobState, JobSummary

logger = logging.getLogger(__name__)

# The commands that continue a job instead of queuing a new one; the job keeps its command and
# account, so the entry points record who continued it in the audit log.
_CONTINUE = {"resume_job": False, "retry_job": True}
CONTINUING = frozenset(_CONTINUE)
# The commands that act on an earlier job; who asks must be allowed to touch it.
ON_A_JOB = frozenset({*_CONTINUE, "undo_job"})


class SubmitJob:
    """Queues a command as a new job, or a job that ended again for `resume job`/`retry job`.

    An account continues or undoes only its own jobs, administrators and the terminal every one,
    and only if it may run the job's command itself (UI-04).

    Args:
        queue: The queue.
        store: The job table.
        tasks: The task behind each `run <task>` command, by command key.
        admin_commands: The keys of the commands only administrators may run.
        starts: What must hold before a job of a task starts, by the task's name.
    """

    def __init__(
        self,
        queue: QueueStore,
        store: JobStore,
        tasks: Mapping[str, Task],
        admin_commands: frozenset[str] = frozenset(),
        starts: Mapping[str, JobStart] | None = None,
    ) -> None:
        self._queue = queue
        self._store = store
        self._tasks = tasks
        self._admin_commands = admin_commands
        self._starts = starts or {}

    def __call__(  # noqa: PLR0913 - one value per column of the job
        self,
        command: str,
        arguments: Mapping[str, object],
        *,
        actor: str | None,
        way: str,
        time_limit: int | None,
        priority: int = 0,
        due: datetime | None = None,
        schedule: str | None = None,
        requester: Requester | None = None,
    ) -> int:
        """Queues the command and returns the job that runs it.

        Args:
            command: The command's key, or the path of a Django task.
            arguments: The use case's arguments, without `dry_run`.
            actor: The account; `None` in a terminal.
            way: How the command reached the program.
            time_limit: Seconds the job may run, `None` without a limit.
            priority: Higher runs sooner, -100 to 100.
            due: Not before this time; `None` at once.
            schedule: The schedule whose run it is.
            requester: Who asks; needed for the commands that act on an earlier job.

        Returns:
            The job.

        Raises:
            AppError: The arguments of a `run` do not fit its task, or what its start needs does
                not hold, such as its external program; no job is queued.
            JobNotFoundError: `resume job` or `retry job` for a job that does not exist.
            JobRunningError: The job to continue runs or waits already.
            NotAllowedError: The job belongs to another account, or its command is for
                administrators only.
        """
        values = plain(arguments)
        if command in ON_A_JOB:
            summary = self._allowed(int(str(values["job"])), requester)
            if command in _CONTINUE:
                return self._continue(summary, retry=_CONTINUE[command])
        task = self._tasks.get(command)
        if task is not None:
            if task.name in self._starts:
                self._starts[task.name]()
            # The first item is listed now, so that wrong arguments queue no job.
            list(itertools.islice(task.items(values), 1))
        queued = self._queue.enqueue(
            command,
            values,
            task=task.name if task else None,
            actor=actor,
            way=way,
            time_limit=time_limit,
            priority=priority,
            due=due,
            schedule=schedule,
        )
        event = Event.JOB_MERGED if queued.merged else Event.JOB_QUEUED
        logger.info(event, extra={"job": queued.job, "command": command, "way": way})
        return queued.job

    def _allowed(self, job: int, requester: Requester | None) -> JobSummary:
        if requester is None:
            raise TypeError(f"job {job}: a command on an earlier job needs the requester")
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        if not requester.admin and (
            summary.actor != requester.account or summary.command in self._admin_commands
        ):
            raise NotAllowedError("not_allowed")
        return summary

    def _continue(self, summary: JobSummary, *, retry: bool) -> int:
        job = summary.id
        if summary.state in {JobState.RUNNING, JobState.QUEUED}:
            raise JobRunningError(f"job_{summary.state.value}", job=job)
        names = {task.name for task in self._tasks.values()}
        if summary.task is not None and summary.task not in names:
            raise DomainError("job_task_unknown", job=job, task=summary.task)
        retried = self._queue.requeue(job, retry=retry)
        logger.info(
            Event.JOB_QUEUED,
            extra={"job": job, "command": summary.command, "resumed": True, "retried": retried},
        )
        return job
