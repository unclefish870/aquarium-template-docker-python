"""Use cases `resume job` and `retry job` for their dry run: what the job has left (DAT-10)."""

from collections.abc import Mapping

from app.kernel.errors import DomainError
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.task import Task
from app.modules.jobs.domain.job import JobNotFoundError, JobReport


class ResumeJob:
    """Shows a job's counts before it is continued; `SubmitJob` puts it back into the queue.

    Args:
        tasks: Every task of the program, by name.
        store: The job table.
    """

    def __init__(self, tasks: Mapping[str, Task], store: JobStore) -> None:
        self._tasks = tasks
        self._store = store

    def __call__(self, job: int, *, dry_run: bool = False) -> JobReport:
        """Runs `resume job <id> --dry-run` or `retry job <id> --dry-run`.

        Returns:
            The job with its counts.

        Raises:
            JobNotFoundError: There is no such job.
            DomainError: The program has no task of this name any more.
            TypeError: Called without `dry_run`; the catalog marks the command `queued`.
        """
        if not dry_run:
            raise TypeError(f"resume job {job} goes through the queue (SubmitJob)")
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        if summary.task is not None and summary.task not in self._tasks:
            raise DomainError("job_task_unknown", job=job, task=summary.task)
        return JobReport(job, summary.task or summary.command, summary.state, summary.counts)
