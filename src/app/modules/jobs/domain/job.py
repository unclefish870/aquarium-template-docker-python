"""Jobs and their items as `run`, `dir job` and `type job` show them (DAT-10)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Literal

from app.kernel.errors import BlockedError, DomainError
from app.kernel.exit_codes import ExitCode


class JobState(StrEnum):
    """The state of a job.

    `interrupted` is a job whose process ended without finishing or stopping it, for example
    after `docker kill` or a crash; `failed` is a finished job with failed items.
    """

    RUNNING = "running"
    INTERRUPTED = "interrupted"
    STOPPED = "stopped"
    FAILED = "failed"
    FINISHED = "finished"


class ItemState(StrEnum):
    """The state of one item of a job."""

    PENDING = "pending"
    DONE = "done"
    SKIPPED = "skipped"
    FAILED = "failed"


# What processing an item did: `skipped` means nothing to do, for example already up to date. A
# failed item raises an error instead. Plain text, so that tasks need no import of this module.
type ItemOutcome = Literal["done", "skipped"]

# The value types of catalog arguments; a job stores its arguments as JSON.
type ArgumentValue = str | int | bool | None


@dataclass(frozen=True, slots=True)
class ItemContext:
    """What a task needs besides the item itself; it crosses process boundaries (DAT-11).

    Attributes:
        job: The job, for example to group the changes in the undo log; `None` in a dry run.
        arguments: The arguments the job was started with.
        dry_run: Tell what would happen, change nothing.
    """

    job: int | None
    arguments: Mapping[str, ArgumentValue] = field(hash=False)
    dry_run: bool


@dataclass(frozen=True, slots=True)
class ItemResult:
    """The outcome of one item, as data, so that it crosses process boundaries.

    Attributes:
        seq: The item's position in the job.
        item: The item.
        state: `done`, `skipped` or `failed`; `None` when it was not processed because the job
            stops; it stays pending.
        error: For a failed item, the message key below `error.`.
        params: The values of the message.
        exit_code: The exit code of the error (ARC-11).
        error_id: The error ID of an unexpected error (LOG-05).
    """

    seq: int
    item: str
    state: ItemState | None
    error: str | None = None
    params: Mapping[str, ArgumentValue] = field(
        default_factory=dict[str, ArgumentValue], hash=False
    )
    exit_code: int | None = None
    error_id: str | None = None


@dataclass(frozen=True, slots=True)
class ItemFailure:
    """A failed item with its message (`type job`)."""

    item: str
    error: str
    params: Mapping[str, ArgumentValue] = field(hash=False)
    error_id: str | None


@dataclass(frozen=True, slots=True)
class Counts:
    """How many items are in each state."""

    pending: int = 0
    done: int = 0
    skipped: int = 0
    failed: int = 0

    @property
    def total(self) -> int:
        """All items."""
        return self.pending + self.done + self.skipped + self.failed

    @property
    def handled(self) -> int:
        """Items that are through: done, skipped or failed."""
        return self.done + self.skipped + self.failed


@dataclass(frozen=True, slots=True)
class JobSummary:
    """One job in `dir job`.

    Attributes:
        id: The job number.
        task: The task, for example `checksum`.
        state: Its state.
        created: When it was started.
        updated: When its state last changed.
        counts: Items per state.
    """

    id: int
    task: str
    state: JobState
    created: datetime
    updated: datetime
    counts: Counts


@dataclass(frozen=True, slots=True)
class JobList:
    """The jobs `dir job` shows, newest first unless reversed."""

    jobs: tuple[JobSummary, ...]


@dataclass(frozen=True, slots=True)
class JobDetails:
    """One job with its arguments and failed items (`type job`).

    Attributes:
        job: The job.
        arguments: The arguments it was started with.
        failures: The failed items, at most `FAILURES_SHOWN`.
    """

    job: JobSummary
    arguments: Mapping[str, ArgumentValue] = field(hash=False)
    failures: tuple[ItemFailure, ...]


@dataclass(frozen=True, slots=True)
class JobReport:
    """The result of `run`, `resume job` and `retry job`.

    Attributes:
        job: The job; `None` for a dry run, which creates none.
        task: The task.
        state: The job's state at the end; `None` for a dry run.
        counts: Items per state; in a dry run, what would be done or skipped.
        failures: The items that failed in this call, at most `FAILURES_SHOWN`.
        changes: In a dry run, the items that would be changed, at most `CHANGES_SHOWN`.
        interrupted: Other interrupted jobs of the same task, to continue with `resume job`.
        signal: The run stopped because of Ctrl+C or SIGTERM.
        failure_codes: The exit codes of the failed items, which decide the job's exit code.
    """

    job: int | None
    task: str
    state: JobState | None
    counts: Counts
    failures: tuple[ItemFailure, ...] = ()
    changes: tuple[str, ...] = ()
    interrupted: tuple[int, ...] = ()
    signal: bool = False
    failure_codes: tuple[int, ...] = ()

    def exit_status(self) -> ExitCode:
        """Success, aborted for a stopped job, otherwise the code of the worst failure."""
        if self.state is JobState.STOPPED or self.signal:
            return ExitCode.ABORTED
        if self.counts.failed:
            return failure_exit_code(self.failure_codes)
        return ExitCode.SUCCESS

    def item_counts(self) -> tuple[int, int, int]:
        """Done, skipped and failed items for `run_finished` (LOG-06)."""
        return self.counts.done, self.counts.skipped, self.counts.failed


FAILURES_SHOWN = 100
CHANGES_SHOWN = 100

# The order in which failure codes decide a job's exit code: a program error first, then a tool.
_SEVERITY = (
    ExitCode.UNEXPECTED,
    ExitCode.TOOL,
    ExitCode.CONFIGURATION,
    ExitCode.VERSION,
    ExitCode.BLOCKED,
    ExitCode.INPUT,
)


def failure_exit_code(codes: Iterable[int]) -> ExitCode:
    """Returns the exit code of a job with failed items: that of its most serious failure.

    Args:
        codes: The exit codes of the failed items.

    Returns:
        1 if any item failed unexpectedly, else 4 for a tool, and so on down to 5 for input.
    """
    found = set(codes)
    return next((code for code in _SEVERITY if code in found), ExitCode.UNEXPECTED)


def state_of(stored: str, *, alive: bool, failed: int) -> JobState:
    """Returns the state of a job from its stored status and whether its process still runs.

    Args:
        stored: `running`, `stopped` or `finished`, as the job table holds it.
        alive: Whether a process holds the job's lock.
        failed: The number of failed items.

    Returns:
        The state.
    """
    if stored == "running":
        return JobState.RUNNING if alive else JobState.INTERRUPTED
    if stored == "stopped":
        return JobState.STOPPED
    return JobState.FAILED if failed else JobState.FINISHED


class JobNotFoundError(DomainError):
    """There is no job with this number."""


class JobRunningError(BlockedError):
    """The job runs in another process; it cannot be resumed or retried now."""


class JobNotRunningError(DomainError):
    """`stop job` for a job that does not run."""
