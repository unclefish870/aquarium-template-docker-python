"""Use cases of `run <task>`: its dry run, and the items of a job in its job process (DAT-10)."""

import itertools
import logging
from collections.abc import Mapping
from dataclasses import replace

from app.kernel.errors import AppError, DomainError, new_error_id
from app.kernel.events import Event
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.task import JobEnding, JobStart, Task
from app.modules.jobs.application.runner import JobRunner, plain, preview
from app.modules.jobs.domain.job import EndedRun, JobNotFoundError, JobReport, JobState

logger = logging.getLogger(__name__)


class RunJob:
    """Shows what `run <task>` would do; the run itself goes through the queue.

    The CLI, the API and the pages call it for `--dry-run` only: a real run is a job that
    `SubmitJob` queues and `RunItems` runs in its job process.

    Args:
        task: The task, provided by a business module.
        store: The job table.
        runner: Its workers serve the preview too.
    """

    def __init__(self, task: Task, store: JobStore, runner: JobRunner) -> None:
        self._task = task
        self._store = store
        self._runner = runner

    def __call__(self, *, dry_run: bool = False, **arguments: object) -> JobReport:
        """Runs `run <task> --dry-run` with the task's arguments.

        Returns:
            What would be done, skipped and fail; with `interrupted`, other jobs of the task.

        Raises:
            AppError: The arguments do not fit the task.
            TypeError: Called without `dry_run`; the catalog marks the command `queued`.
        """
        if not dry_run:
            raise TypeError(f"run {self._task.name} goes through the queue (SubmitJob)")
        values = plain(arguments)
        items = iter(self._task.items(values))
        first = list(itertools.islice(items, 1))
        report = preview(self._task, values, itertools.chain(first, items), self._runner.workers)
        return replace(report, interrupted=interrupted(self._store, self._task.name))


class RunItems:
    """Processes the items of a job in its job process: a new run, `resume job`, `retry job`.

    Args:
        tasks: Every task of the program, by name.
        store: The job table.
        runner: Processes the items.
        endings: What a task does once every item of a job is through, by the task's name.
        starts: What must hold before a job of a task starts, by the task's name.
    """

    def __init__(
        self,
        tasks: Mapping[str, Task],
        store: JobStore,
        runner: JobRunner,
        endings: Mapping[str, JobEnding] | None = None,
        starts: Mapping[str, JobStart] | None = None,
    ) -> None:
        self._tasks = tasks
        self._store = store
        self._runner = runner
        self._endings = endings or {}
        self._starts = starts or {}

    def __call__(self, job: int) -> JobReport:
        """Lists the job's items if it has not got them all yet, then processes the pending ones.

        Args:
            job: The job; this process got it from the executor with its lock.

        Returns:
            The job at its end; with `interrupted`, other jobs of the task.

        Raises:
            JobNotFoundError: There is no such job.
            DomainError: The program has no task of this name any more.
            BlockedError: A restore runs.
            AppError: What the task's start needs does not hold, such as its external program.
        """
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        task = self._tasks.get(summary.task or "")
        if task is None:
            raise DomainError("job_task_unknown", job=job, task=summary.task or summary.command)
        if task.name in self._starts:
            self._starts[task.name]()
        others = tuple(number for number in interrupted(self._store, task.name) if number != job)
        with self._store.share_data():
            logger.info(Event.JOB_STARTED, extra={"job": job, "task": task.name})
            report = self._runner.run(job, task, self._store.arguments(job))
            self._end(job, task.name, report)
        return replace(report, interrupted=others)

    def _end(self, job: int, task: str, report: JobReport) -> None:
        """Calls the task's ending once every item is through; a failing one leaves the job."""
        ending = self._endings.get(task)
        if ending is None or report.state not in {JobState.FINISHED, JobState.FAILED}:
            return
        summary = self._store.summary(job)
        if summary is None:  # pragma: no cover - this process holds the job
            return
        run = EndedRun(
            job,
            task,
            self._store.arguments(job),
            summary.actor,
            summary.started or summary.created,
            summary.ended or summary.updated,  # the table fills `ended` once the process ends
            summary.counts,
        )
        try:
            ending(run)
        except AppError as error:
            logger.warning(
                Event.JOB_END_NOT_RECORDED,
                extra={"job": job, "task": task, "error": error.message_key},
            )
        except Exception:
            logger.error(
                Event.JOB_END_NOT_RECORDED,
                exc_info=True,
                extra={"job": job, "task": task, "error_id": new_error_id()},
            )


def interrupted(store: JobStore, task: str) -> tuple[int, ...]:
    """The interrupted jobs of a task, to continue with `resume job`."""
    return tuple(job.id for job in store.jobs(JobState.INTERRUPTED, None) if job.task == task)
