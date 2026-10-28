"""Schedules and what the schedule commands show (DAT-16)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime

from app.kernel.errors import DomainError, NotFoundError

# The value types of catalog arguments, as a schedule stores them for its command.
type ArgumentValue = str | int | bool | None

# How a schedule's runs count in the queue: the share of the schedules.
WAY = "schedule"


@dataclass(frozen=True, slots=True)
class Schedule:
    """A command line and when it runs.

    Attributes:
        name: Its name, unique, for example `backup`.
        when: The cron string, five fields, in local time.
        line: The command line as it was given, for example `dump`.
        command: The key of its command in the catalog.
        arguments: The use case's arguments from the line.
        owner: The account that made it; `None` for the terminal and the preset entries.
        enabled: Whether the clock runs it.
        version: Counts every change.
        due: The next time it runs, UTC; `None` while it is off.
        last_job: The job of its last run.
    """

    name: str
    when: str
    line: str
    command: str
    arguments: Mapping[str, ArgumentValue] = field(hash=False)
    owner: str | None
    enabled: bool
    version: int = 1
    due: datetime | None = None
    last_job: int | None = None


@dataclass(frozen=True, slots=True)
class LastRun:
    """The last run of a schedule, from its job.

    Attributes:
        job: The job number.
        state: The job's state, for example `finished` or `failed`.
        started: When it was queued.
        exit_code: Its exit code once it ended.
        error: The message key of its error, for example `job_time_limit`.
        error_id: The error ID of an unexpected error (LOG-05).
    """

    job: int
    state: str
    started: datetime
    exit_code: int | None = None
    error: str | None = None
    error_id: str | None = None


@dataclass(frozen=True, slots=True)
class ScheduleSummary:
    """One schedule in `dir schedule`, with its next time and its last run.

    Attributes:
        name: Its name.
        when: Its cron string.
        line: Its command line.
        owner: Who made it; `None` for the terminal and the preset entries.
        enabled: Whether it runs.
        version: Its version, for `If-Match`.
        next_run: When it runs next, UTC; `None` while it is off.
        last_run: Its last run, `None` before the first.
    """

    name: str
    when: str
    line: str
    owner: str | None
    enabled: bool
    version: int
    next_run: datetime | None
    last_run: LastRun | None = None


@dataclass(frozen=True, slots=True)
class ScheduleList:
    """The schedules `dir schedule` shows, by name.

    Attributes:
        schedules: The schedules of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    schedules: tuple[ScheduleSummary, ...]
    next: str | None = None


@dataclass(frozen=True, slots=True)
class ScheduleReport:
    """The result of `new`, `edit`, `del` and `run schedule`.

    Attributes:
        schedule: The schedule as it is now, or was before `del`.
        changed: Whether anything was stored; `False` for a dry run.
        removed: Whether it was deleted.
        job: The job of `run schedule`.
        preview: What the scheduled command would delete now, from its dry run.
    """

    schedule: ScheduleSummary
    changed: bool = False
    removed: bool = False
    job: int | None = None
    preview: tuple[str, ...] = ()

    @property
    def version(self) -> int:
        """The schedule's version now, the `ETag` of the API."""
        return self.schedule.version


class ScheduleNotFoundError(NotFoundError):
    """There is no schedule with this name."""


class ScheduleExistsError(DomainError):
    """A schedule with this name exists already."""
