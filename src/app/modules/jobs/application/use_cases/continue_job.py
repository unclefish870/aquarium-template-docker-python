"""Use cases `resume job` and `retry job`: continue a job, or repeat its failed items (DAT-10)."""

import logging
from collections.abc import Mapping

from app.kernel.errors import DomainError
from app.kernel.events import Event
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.task import Task
from app.modules.jobs.application.runner import JobRunner
from app.modules.jobs.domain.job import JobNotFoundError, JobReport, JobRunningError

logger = logging.getLogger(__name__)


class ResumeJob:
    """Continues a stopped or interrupted job with its pending items.

    Args:
        tasks: Every task of the program, by name.
        store: The job table.
        runner: Processes the items.
        retry: Set the failed items back to pending first (`retry job`).
    """

    def __init__(
        self, tasks: Mapping[str, Task], store: JobStore, runner: JobRunner, *, retry: bool = False
    ) -> None:
        self._tasks = tasks
        self._store = store
        self._runner = runner
        self._retry = retry

    def __call__(self, job: int, *, dry_run: bool = False) -> JobReport:
        """Runs `resume job <id>` or `retry job <id>`.

        Args:
            job: The job number.
            dry_run: Show the job's counts; process nothing.

        Returns:
            The job at its end.

        Raises:
            JobNotFoundError: There is no such job.
            JobRunningError: Another process runs it.
            DomainError: The program has no task of this name any more.
        """
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        task = self._tasks.get(summary.task)
        if task is None:
            raise DomainError("job_task_unknown", job=job, task=summary.task)
        if dry_run:
            return JobReport(job, summary.task, summary.state, summary.counts)
        with self._store.hold(job) as held:
            if not held:
                raise JobRunningError("job_running", job=job)
            retried = self._store.reset_failed(job) if self._retry else 0
            self._store.set_status(job, "running")
            logger.info(
                Event.JOB_STARTED,
                extra={"job": job, "task": task.name, "resumed": True, "retried": retried},
            )
            return self._runner.run(job, task, self._store.arguments(job))
