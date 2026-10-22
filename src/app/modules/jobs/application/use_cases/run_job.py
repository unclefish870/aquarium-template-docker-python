"""Use case `run <task>`: start a task as a job (DAT-10, CLI-04)."""

import itertools
import logging
from dataclasses import replace

from app.kernel.events import Event
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.task import Task
from app.modules.jobs.application.runner import JobRunner, plain, preview
from app.modules.jobs.domain.job import JobReport, JobRunningError, JobState

logger = logging.getLogger(__name__)


class RunJob:
    """Starts one task as a new job, or shows in a dry run what it would do.

    Args:
        task: The task, provided by a business module.
        store: The job table.
        runner: Processes the items.
    """

    def __init__(self, task: Task, store: JobStore, runner: JobRunner) -> None:
        self._task = task
        self._store = store
        self._runner = runner

    def __call__(self, *, dry_run: bool = False, **arguments: object) -> JobReport:
        """Runs `run <task>` with the task's arguments.

        Args:
            dry_run: List what would be changed; no job is created.
            **arguments: The arguments of the task's command.

        Returns:
            The job at its end; with `interrupted`, other jobs of the task to continue.

        Raises:
            AppError: The arguments do not fit the task; no job was created.
        """
        values = plain(arguments)
        items = iter(self._task.items(values))
        # The first item is listed before the job exists, so that wrong arguments create none.
        first = list(itertools.islice(items, 1))
        items = itertools.chain(first, items)
        interrupted = tuple(
            job.id
            for job in self._store.jobs(JobState.INTERRUPTED, None)
            if job.task == self._task.name
        )
        if dry_run:
            report = preview(self._task, values, items, self._runner.workers)
            return replace(report, interrupted=interrupted)
        job = self._store.create(self._task.name, values)
        with self._store.hold(job) as held:
            if not held:  # only another process that guessed the new number could hold it
                raise JobRunningError("job_running", job=job)
            logger.info(Event.JOB_STARTED, extra={"job": job, "task": self._task.name})
            report = self._runner.run(job, self._task, values, items)
        return JobReport(
            report.job,
            report.task,
            report.state,
            report.counts,
            failures=report.failures,
            interrupted=interrupted,
            signal=report.signal,
            failure_codes=report.failure_codes,
        )
