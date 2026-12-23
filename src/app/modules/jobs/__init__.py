"""The jobs module: the queue and resumable batch work (DAT-10).

Building block `jobs`. Every long-running command is a job in one queue; the executor runs each job
in a process of its own. Business modules provide their batch work as a `Task`; wiring.py wires
each one into its own `run <task>` command. The names below are the public interface (ARC-04).
"""

from app.modules.jobs.application.executor import JobExecutor
from app.modules.jobs.application.ports.capacity import Capacity
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.output_store import OutputStore
from app.modules.jobs.application.ports.processes import JobProcess, JobProcesses
from app.modules.jobs.application.ports.queue_store import Enqueued, QueueStore, Taken
from app.modules.jobs.application.ports.task import JobEnding, JobStart, Task
from app.modules.jobs.application.ports.workers import Interruption, Workers
from app.modules.jobs.application.runner import JobRunner
from app.modules.jobs.application.slots import Demand, Supply
from app.modules.jobs.application.use_cases.continue_job import ContJob
from app.modules.jobs.application.use_cases.decide_job import ApproveJob, RejectJob
from app.modules.jobs.application.use_cases.run_job import RunItems, RunJob
from app.modules.jobs.application.use_cases.show_jobs import ListJobs, ReadOutput, ShowJob
from app.modules.jobs.application.use_cases.stop_job import StopJob
from app.modules.jobs.application.use_cases.submit_job import CONTINUING, SubmitJob
from app.modules.jobs.domain.job import (
    SHOWN_STATES,
    WAITING,
    ApprovalRefusedError,
    ApprovalRequest,
    ArgumentValue,
    CommandRuns,
    Counts,
    EndedHour,
    EndedRun,
    ItemContext,
    ItemFailure,
    ItemOutcome,
    ItemState,
    JobAttempt,
    JobDetails,
    JobFailure,
    JobList,
    JobNotFoundError,
    JobNotRunningError,
    JobNotWaitingError,
    JobOutput,
    JobReport,
    JobRunningError,
    JobState,
    JobSummary,
    OutputLine,
    Policy,
    QueuedJob,
    QueueFigures,
    Usage,
    retried,
    retry_pause,
)

__all__ = [
    "CONTINUING",
    "SHOWN_STATES",
    "WAITING",
    "ApprovalRefusedError",
    "ApprovalRequest",
    "ApproveJob",
    "ArgumentValue",
    "Capacity",
    "CommandRuns",
    "ContJob",
    "Counts",
    "Demand",
    "EndedHour",
    "EndedRun",
    "Enqueued",
    "Interruption",
    "ItemContext",
    "ItemFailure",
    "ItemOutcome",
    "ItemState",
    "JobAttempt",
    "JobDetails",
    "JobEnding",
    "JobExecutor",
    "JobFailure",
    "JobList",
    "JobNotFoundError",
    "JobNotRunningError",
    "JobNotWaitingError",
    "JobOutput",
    "JobProcess",
    "JobProcesses",
    "JobReport",
    "JobRunner",
    "JobRunningError",
    "JobStart",
    "JobState",
    "JobStore",
    "JobSummary",
    "ListJobs",
    "OutputLine",
    "OutputStore",
    "Policy",
    "QueueFigures",
    "QueueStore",
    "QueuedJob",
    "ReadOutput",
    "RejectJob",
    "RunItems",
    "RunJob",
    "ShowJob",
    "StopJob",
    "SubmitJob",
    "Supply",
    "Taken",
    "Task",
    "Usage",
    "Workers",
    "retried",
    "retry_pause",
]
