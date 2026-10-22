"""The jobs module: resumable batch work with `run`, `stop`, `resume`, `retry` (DAT-10).

Building block `jobs`. Business modules provide their work as a `Task`; bootstrap.py wires each one
into its own `run <task>` command. The names below are the public interface (ARC-04).
"""

from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.task import Task
from app.modules.jobs.application.ports.workers import Interruption, Workers
from app.modules.jobs.application.runner import JobRunner, SequentialWorkers
from app.modules.jobs.application.use_cases.continue_job import ResumeJob
from app.modules.jobs.application.use_cases.run_job import RunJob
from app.modules.jobs.application.use_cases.show_jobs import ListJobs, ShowJob
from app.modules.jobs.application.use_cases.stop_job import StopJob
from app.modules.jobs.domain.job import (
    ArgumentValue,
    Counts,
    ItemContext,
    ItemFailure,
    ItemOutcome,
    ItemState,
    JobDetails,
    JobList,
    JobNotFoundError,
    JobNotRunningError,
    JobReport,
    JobRunningError,
    JobState,
    JobSummary,
)

__all__ = [
    "ArgumentValue",
    "Counts",
    "Interruption",
    "ItemContext",
    "ItemFailure",
    "ItemOutcome",
    "ItemState",
    "JobDetails",
    "JobList",
    "JobNotFoundError",
    "JobNotRunningError",
    "JobReport",
    "JobRunner",
    "JobRunningError",
    "JobState",
    "JobStore",
    "JobSummary",
    "ListJobs",
    "ResumeJob",
    "RunJob",
    "SequentialWorkers",
    "ShowJob",
    "StopJob",
    "Task",
    "Workers",
]
