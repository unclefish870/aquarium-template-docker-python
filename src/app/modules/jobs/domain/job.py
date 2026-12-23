"""Jobs and their items as `run`, `dir job` and `type job` show them (DAT-10)."""

import secrets
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final, Literal

from app.kernel.errors import BlockedError, DomainError, NotFoundError
from app.kernel.exit_codes import ExitCode
from app.kernel.json_value import JsonValue


class JobState(StrEnum):
    """The state of a job.

    `queued` waits for the worker process (DAT-10); `interrupted` is a job whose process ended
    without finishing or stopping it, for example after `docker kill` or a crash; `failed` is a
    finished job with failed items or an exit code other than 0.

    A job that waits for a person's approval is `queued` here too and carries the `approval` it
    waits for (`JobSummary.shown_state` says `waiting`): the clients of the API know these six
    states (UI-18).
    """

    QUEUED = "queued"
    RUNNING = "running"
    INTERRUPTED = "interrupted"
    STOPPED = "stopped"
    FAILED = "failed"
    FINISHED = "finished"


# The state people see, and filter by, of a job that waits for an approval.
WAITING: Final = "waiting"
type ShownState = JobState | Literal["waiting"]
SHOWN_STATES: tuple[str, ...] = (JobState.QUEUED, WAITING, *tuple(JobState)[1:])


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
class EndedRun:
    """A job whose items are all through, for a task that records its runs (`JobEnding`).

    Attributes:
        job: The job.
        task: Its task.
        arguments: The arguments it was started with.
        actor: The account that queued it, only its name; `None` in a terminal.
        started: When its process started this run.
        ended: When its last item was through.
        counts: Items per state; none is pending.
    """

    job: int
    task: str
    arguments: Mapping[str, ArgumentValue] = field(hash=False)
    actor: str | None
    started: datetime
    ended: datetime
    counts: Counts


_REQUEST_BYTES = 16  # 128 bits of randomness, 32 characters


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    """The question a job waits with for a person's answer (DAT-10).

    The job's state moves only through the store's methods: `wait` makes the job ask, `approve`,
    `reject`, `cancel` and `expire` end the question, each in one conditional change.

    Attributes:
        id: The question's own ID, long and random, never a counter: an approval names it, so
            that it never answers another question than the one its person read.
        question: The key of the question below `approval.`.
        params: The values of the question.
        needs_input: The person has to enter something, which the question names.
        expires: Until when it may be approved; afterward the job is stopped.
    """

    id: str
    question: str
    params: Mapping[str, ArgumentValue] = field(hash=False)
    needs_input: bool
    expires: datetime

    @classmethod
    def ask(
        cls,
        question: str,
        params: Mapping[str, ArgumentValue],
        *,
        needs_input: bool,
        now: datetime,
        valid_for: timedelta,
    ) -> ApprovalRequest:
        """Makes a question with a new ID that waits for `valid_for`."""
        # Hexadecimal: a person types it into a command, where a leading `-` would be an option.
        request = secrets.token_hex(_REQUEST_BYTES)
        return cls(request, question, dict(params), needs_input, now + valid_for)

    def check(self, job: int, request: str, given: str | None, now: datetime) -> None:
        """Refuses an approval that does not fit this question.

        Args:
            job: The job that asks.
            request: The ID of the question the person read.
            given: What the person entered.
            now: The current time.

        Raises:
            ApprovalRefusedError: It is for another question, comes too late, or the input is
                missing.
        """
        if not secrets.compare_digest(request.encode(), self.id.encode()):
            raise ApprovalRefusedError("job_request_changed", job=job)
        if now >= self.expires:
            raise ApprovalRefusedError("job_approval_late", job=job)
        if self.needs_input and not given:
            raise ApprovalRefusedError("job_input_missing", job=job)


@dataclass(frozen=True, slots=True)
class JobSummary:
    """One job in `dir job`.

    Attributes:
        id: The job number.
        command: The command it runs, by its key, for example `backup` or `dump`.
        task: The task of an item job, for example `checksum`; `None` for other commands.
        state: Its state.
        created: When it was queued.
        updated: When its state last changed.
        counts: Items per state; all zero for a job without items.
        exit_code: The exit code of a finished or stopped job, else `None`.
        actor: The account that queued it; `None` in a terminal.
        attempt: Its attempt, from 1; a retry counts up.
        schedule: The schedule whose run it is.
        cpu: Percentage of one core: now while it runs, on average once its process ended; `None`
            before the first measurement and for a job that never ran.
        memory: Bytes in memory: now while it runs, at the peak once its process ended.
        started: When its process started last; `None` while it never ran.
        ended: When it ended; `None` while it waits or runs.
        approval: The question it waits with for a person's approval; `None` for every other job.
    """

    id: int
    command: str
    task: str | None
    state: JobState
    created: datetime
    updated: datetime
    counts: Counts
    exit_code: int | None = None
    actor: str | None = None
    attempt: int = 1
    schedule: str | None = None
    cpu: float | None = None
    memory: int | None = None
    started: datetime | None = None
    ended: datetime | None = None
    approval: ApprovalRequest | None = None

    @property
    def shown_state(self) -> ShownState:
        """The state as people see it: `waiting` for a job that waits for an approval."""
        return self.state if self.approval is None else WAITING

    def as_running(self) -> JobSummary:
        """The job as it shows while its process still holds it: running, no ending yet (DAT-10).

        `cpu` and `memory` already show the average and the peak of its ended process, which lets
        go of the job a moment later.
        """
        return replace(self, state=JobState.RUNNING, exit_code=None, ended=None)


def average_cpu(cpu_seconds: float, run_seconds: float | None) -> float | None:
    """Percentage of one core a job's process kept busy over its whole run."""
    if not run_seconds:
        return None
    return round(cpu_seconds / run_seconds * 100, 1)


@dataclass(frozen=True, slots=True)
class JobList:
    """The jobs `dir job` shows, newest first unless reversed.

    Attributes:
        jobs: The jobs of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    jobs: tuple[JobSummary, ...]
    next: str | None = None


@dataclass(frozen=True, slots=True)
class OutputLine:
    """One line a job process wrote.

    Attributes:
        id: The running number over all jobs; a later line always has a higher one.
        stream: `stdout` or `stderr`.
        text: The line without its line break, cut at `OUTPUT_LINE_CHARS`; colors of a tool stay
            as its escape codes.
    """

    id: int
    stream: Literal["stdout", "stderr"]
    text: str


@dataclass(frozen=True, slots=True)
class JobOutput:
    """The kept output of a job (`type job --output`, `GET /api/v1/jobs/<id>/output`).

    Attributes:
        lines: The lines, oldest first; after a given line only those that followed it.
        last: The number of the last line given, the `after` of the next call; when none
            followed, the `after` of this one.
        dropped: Older lines that went because the job wrote more than `OUTPUT_KEPT_LINES`.
        removed: The whole output went after `jobs.output_keep_days`.
    """

    lines: tuple[OutputLine, ...]
    last: int = 0
    dropped: int = 0
    removed: bool = False


@dataclass(frozen=True, slots=True)
class JobDetails:
    """One job with its arguments, failed items and error (`type job`).

    Attributes:
        job: The job.
        arguments: The arguments it was started with.
        failures: The failed items, at most `FAILURES_SHOWN`.
        error: Why it failed or stopped as a whole, for example its time limit.
        attempts: The attempts that failed before this one and were retried.
        output: What its process wrote, with `--output`; else `None`.
        result: The command's result as `--json` writes it, once the job ended with one; `None`
            while it waits or runs, and after an error. An agent or a script that queued a long
            command reads it here (DAT-10).
    """

    job: JobSummary
    arguments: Mapping[str, ArgumentValue] = field(hash=False)
    failures: tuple[ItemFailure, ...]
    error: JobFailure | None = None
    attempts: tuple[JobAttempt, ...] = ()
    output: JobOutput | None = None
    result: JsonValue = field(default=None, hash=False)


@dataclass(frozen=True, slots=True)
class JobReport:
    """The result of `run`, `cont job` and `retry job`.

    Attributes:
        job: The job; `None` for a dry run, which creates none.
        task: The task.
        state: The job's state at the end; `None` for a dry run.
        counts: Items per state; in a dry run, what would be done or skipped.
        failures: The items that failed in this call, at most `FAILURES_SHOWN`.
        changes: In a dry run, the items that would be changed, at most `CHANGES_SHOWN`.
        interrupted: Other interrupted jobs of the same task, to continue with `cont job`.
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


@dataclass(frozen=True, slots=True)
class JobFailure:
    """Why a job failed as a whole, as data, so that whoever waits for it shows it.

    Attributes:
        key: The message key below `error.`.
        params: The values of the message.
        exit_code: The exit code (ARC-11).
        error_id: The error ID (LOG-05); `None` for a rejected input.
    """

    key: str
    params: Mapping[str, ArgumentValue] = field(hash=False)
    exit_code: int
    error_id: str | None = None


@dataclass(frozen=True, slots=True)
class JobAttempt:
    """An attempt of a job that failed and was retried.

    Attributes:
        attempt: Its number, from 1.
        ended: When it ended.
        failure: Why it failed.
    """

    attempt: int
    ended: datetime
    failure: JobFailure


@dataclass(frozen=True, slots=True)
class Policy:
    """How the queue treats the jobs of one command, from its catalog entry (DAT-10).

    Attributes:
        retries: Attempts after the first when it fails with exit code 4.
        exclusive: It runs alone, and nothing starts while it runs.
        repeatable: An interrupted job is queued again at the next start.
    """

    retries: int = 0
    exclusive: bool = False
    repeatable: bool = False


@dataclass(frozen=True, slots=True)
class Usage:
    """What a job process used, as the kernel reports it when the process ends.

    Attributes:
        cpu_seconds: User and system time of the process and of the children it waited for.
        max_rss: Bytes of its largest process at the peak.
        seconds: Wall time from its start to its end.
    """

    cpu_seconds: float
    max_rss: int
    seconds: float


@dataclass(frozen=True, slots=True)
class QueuedJob:
    """A job as the queue holds it: what to run, for whom, and how it ended (DAT-10).

    Attributes:
        id: The job number.
        command: The command's key.
        task: The task of an item job; `None` for other commands.
        arguments: The use case's arguments.
        actor: The account that queued it; `None` in a terminal.
        way: How it reached the program: `cli`, `web`, `api`, `mcp` or `schedule`.
        state: Its state.
        time_limit: Seconds it may run, `None` without a limit.
        exit_code: The exit code once it ended.
        result: The command's result as JSON text, as `--json` writes it; `None` until it ends
            and after an error.
        error: Why it failed as a whole.
        priority: Higher runs sooner, -100 to 100 (Django Tasks).
        attempt: Its attempt, from 1.
        created: When it was queued.
        started: When a job process took it last.
        ended_at: When it ended.
        access: The access from outside that queued it (UI-18); it runs with what the access
            grants then, and the audit log names it.
        approval: The question it waits with for a person's approval.
    """

    id: int
    command: str
    task: str | None
    arguments: Mapping[str, ArgumentValue] = field(hash=False)
    actor: str | None
    way: str
    state: JobState
    time_limit: int | None = None
    exit_code: int | None = None
    result: str | None = None
    error: JobFailure | None = None
    priority: int = 0
    attempt: int = 1
    created: datetime | None = None
    started: datetime | None = None
    ended_at: datetime | None = None
    access: str | None = None
    approval: ApprovalRequest | None = None

    @property
    def share(self) -> str:
        """Whose share of the slots it counts against."""
        return share_of(self.actor, self.way)

    @property
    def ended(self) -> bool:
        """Whether nothing runs or waits any more: stopped, interrupted, failed or finished."""
        return self.state not in {JobState.QUEUED, JobState.RUNNING}

    def settled(self, running: Collection[int]) -> bool:
        """Whether nothing happens to the job by itself any more, and its process let go (DAT-10).

        It ended, or it waits for a person's approval.

        A job process stores how the job ended and then still finishes its work, the lock of
        the job last; until then the job counts as running everywhere it is shown or awaited.

        Args:
            running: The jobs whose process runs now (`QueueStore.running`).
        """
        return (self.ended or self.approval is not None) and self.id not in running

    def as_running(self) -> QueuedJob:
        """The job as it shows while its process still holds it: running, no ending yet."""
        return replace(
            self, state=JobState.RUNNING, exit_code=None, result=None, error=None, ended_at=None
        )


FAILURES_SHOWN = 100
CHANGES_SHOWN = 100
# The newest lines a job keeps of its output; older ones go (DAT-17).
OUTPUT_KEPT_LINES = 10_000
# Characters of one output line; a longer one is cut into pieces of this size.
OUTPUT_LINE_CHARS = 4_000

# The pauses before the 2nd, 3rd … attempt of a job that failed with exit code 4; later
# attempts wait as long as the last.
RETRY_PAUSES = (60, 300, 900)


def share_of(actor: str | None, way: str) -> str:
    """The share of the slots a job counts against: its account, the terminal or the schedules.

    The same key decides which waiting job a new, identical one is merged with.
    """
    if way == "schedule":
        return "schedule"
    return "terminal" if actor is None else f"account:{actor}"


def retry_pause(attempt: int) -> int:
    """Seconds to wait before the attempt after this failed one."""
    return RETRY_PAUSES[min(attempt, len(RETRY_PAUSES)) - 1]


def retried(failure: JobFailure, *, attempt: int, retries: int) -> bool:
    """Whether a failed job is tried again: exit code 4 only, at most `retries` times."""
    return failure.exit_code == ExitCode.TOOL and attempt <= retries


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


def state_of(stored: str, *, alive: bool, failed: int, exit_code: int | None = None) -> JobState:
    """Returns the state of a job from its stored status and whether its process still runs.

    Args:
        stored: `queued`, `waiting`, `running`, `stopped` or `finished`, as the job table holds
            it; `waiting`, for an approval, counts as queued (`JobState`).
        alive: Whether a process holds the job's lock.
        failed: The number of failed items.
        exit_code: The exit code of a job that ended.

    Returns:
        The state.
    """
    if stored in {"queued", WAITING}:
        return JobState.QUEUED
    if stored == "running":
        return JobState.RUNNING if alive else JobState.INTERRUPTED
    if stored == "stopped":
        return JobState.STOPPED
    return JobState.FAILED if failed or exit_code else JobState.FINISHED


class JobNotFoundError(NotFoundError):
    """There is no job with this number."""


class JobRunningError(BlockedError):
    """The job runs or waits in the queue; it cannot be continued or retried now."""


class JobNotWaitingError(DomainError):
    """`approve job` or `reject job` for a job that waits for no approval (any more)."""


class ApprovalRefusedError(DomainError):
    """The approval does not fit the job's question: another one, too late, or without input."""


class JobNotRunningError(DomainError):
    """`stop job` for a job that does not run."""


@dataclass(frozen=True, slots=True)
class CommandRuns:
    """The finished runs of one command that the job table still holds.

    Attributes:
        command: The command key, for example `backup`.
        count: How many runs.
        seconds: Their wall time together.
        longest: The longest run.
    """

    command: str
    count: int
    seconds: float
    longest: float


@dataclass(frozen=True, slots=True)
class EndedHour:
    """The jobs that ended in one hour, by how they ended (the status page's chart, UI-13).

    Attributes:
        hour: The start of the hour, UTC.
        finished: Ended without a failure.
        failed: Ended with a failed item or an exit code other than 0.
        stopped: Stopped by a user, a time limit or the queue.
    """

    hour: datetime
    finished: int
    failed: int
    stopped: int


@dataclass(frozen=True, slots=True)
class QueueFigures:
    """The length of the queue and the run times of the jobs, for `/metrics` (LOG-13).

    Attributes:
        waiting: Jobs in the queue, also those waiting for their next attempt, not those that wait
            for an approval.
        running: Jobs that run now.
        runs: The run times per command.
    """

    waiting: int
    running: int
    runs: tuple[CommandRuns, ...]
