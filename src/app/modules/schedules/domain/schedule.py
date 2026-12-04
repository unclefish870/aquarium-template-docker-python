"""Schedules and what the schedule commands show (DAT-16)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.kernel.changes import Change
from app.kernel.errors import DomainError, NotFoundError

# The value types of catalog arguments, as a schedule stores them for its command.
type ArgumentValue = str | int | bool | None

# How a schedule's runs count in the queue: the share of the schedules.
WAY = "schedule"

type Every = Literal["minutes", "hours", "day", "week", "month", "custom"]


@dataclass(frozen=True, slots=True)
class Timing:
    """When a schedule runs, in the words of the interface's selection fields (DAT-16).

    The stored form stays the cron string; this is how the program reads it back, once, for the
    CLI and the Vue app alike. A cron string the fields cannot say is `custom` and shown as it is.

    Attributes:
        every: `minutes` and `hours` every `count`; `day`, `week` and `month` at `hour`:`minute`.
        count: Every how many minutes or hours; it divides the hour or the day.
        minute: The minute of the hour, also for `hours`.
        hour: The hour of the day.
        weekday: 0 for Sunday to 6 for Saturday, for `week`.
        day: The day of the month, 1 to 31, for `month`.
    """

    every: Every
    count: int | None = None
    minute: int | None = None
    hour: int | None = None
    weekday: int | None = None
    day: int | None = None


def timing(cron: str) -> Timing:
    """Reads a five-field cron string as the selection fields would set it.

    Args:
        cron: A cron string as stored, for example `30 2 * * *`.

    Returns:
        Its timing; `custom` for lists, ranges, steps of other fields and named months or days.
    """
    fields = cron.split()
    if len(fields) != 5 or fields[3] != "*":  # noqa: PLR2004 - the five fields of cron
        return Timing("custom")
    minute, hour, day, _month, weekday = fields
    every = _interval(minute, hour) if day == weekday == "*" else None
    return every or _at_time(minute, hour, day, weekday) or Timing("custom")


def _interval(minute: str, hour: str) -> Timing | None:
    """Every n minutes, or every n hours at a minute."""
    count = _step(minute, 60)
    if hour == "*" and count is not None:
        return Timing("minutes", count=count)
    at, count = _number(minute, 0, 59), _step(hour, 24)
    if at is not None and count is not None:
        return Timing("hours", count=count, minute=at)
    return None


def _at_time(minute: str, hour: str, day: str, weekday: str) -> Timing | None:
    """Daily, weekly on one day or monthly on one date, at a time of day."""
    at, clock = _number(minute, 0, 59), _number(hour, 0, 23)
    on, date = _number(weekday, 0, 7), _number(day, 1, 31)
    if at is None or clock is None:
        return None
    if day == "*" and weekday == "*":
        return Timing("day", minute=at, hour=clock)
    if day == "*" and on is not None:
        return Timing("week", minute=at, hour=clock, weekday=on % 7)
    if weekday == "*" and date is not None:
        return Timing("month", minute=at, hour=clock, day=date)
    return None


def _number(text: str, lowest: int, highest: int) -> int | None:
    """A plain number of a cron field in its range, else `None`."""
    if not text.isdecimal():
        return None
    value = int(text)
    return value if lowest <= value <= highest else None


def _step(text: str, whole: int) -> int | None:
    """`*` as 1 and `*/n` as n, when n divides `whole`; else `None`."""
    if text == "*":
        return 1
    count = _number(text.removeprefix("*/"), 1, whole) if text.startswith("*/") else None
    return count if count is not None and whole % count == 0 else None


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
        held: Whether it is held: the clock does not run it (`hold schedule`).
        version: Counts every change.
        due: The next time it runs, UTC; `None` while it is held.
        last_job: The job of its last run.
        preset: Whether the program preset it in a migration, such as `backup`.
    """

    name: str
    when: str
    line: str
    command: str
    arguments: Mapping[str, ArgumentValue] = field(hash=False)
    owner: str | None
    held: bool
    version: int = 1
    due: datetime | None = None
    last_job: int | None = None
    preset: bool = False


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


# The runs ahead `dir schedule` names per schedule: a week, and at most so many (every minute
# would be thousands).
UPCOMING_DAYS = 7
UPCOMING_MOST = 50


@dataclass(frozen=True, slots=True)
class ScheduleSummary:
    """One schedule in `dir schedule`, with its next time and its last run.

    Attributes:
        name: Its name.
        when: Its cron string.
        timing: Its cron string as the selection fields read it.
        line: Its command line.
        owner: Who made it; `None` for the terminal and the preset entries.
        held: Whether it is held, so that only `run schedule` runs it.
        version: Its version, for `If-Match`.
        next_run: When it runs next, UTC; `None` while it is held.
        last_run: Its last run, `None` before the first.
        upcoming: Its runs of the next `UPCOMING_DAYS` days, UTC, at most `UPCOMING_MOST`, for
            the week view of the schedules page; only `dir schedule` gives them.
        preset: Whether the program preset it; the app tells it from one made at the terminal.
    """

    name: str
    when: str
    timing: Timing
    line: str
    owner: str | None
    held: bool
    version: int
    next_run: datetime | None
    last_run: LastRun | None = None
    upcoming: tuple[datetime, ...] = ()
    preset: bool = False


@dataclass(frozen=True, slots=True)
class ScheduleList:
    """The schedules `dir schedule` shows, by name.

    Attributes:
        schedules: The schedules of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    schedules: tuple[ScheduleSummary, ...]
    next: str | None = None


# What the audit log compares of a schedule: the arguments of `edit schedule` and its state.
_AUDITED: tuple[tuple[str, Callable[[ScheduleSummary], str]], ...] = (
    ("when", lambda schedule: schedule.when),
    ("command", lambda schedule: schedule.line),
    ("held", lambda schedule: "yes" if schedule.held else "no"),
)


@dataclass(frozen=True, slots=True)
class ScheduleReport:
    """The result of `new`, `edit`, `hold`, `unhold`, `del` and `run schedule`.

    Attributes:
        schedule: The schedule as it is now, or was before `del`.
        changed: Whether anything was stored; `False` for a dry run.
        removed: Whether it was deleted.
        job: The job of `run schedule`.
        preview: What the scheduled command would delete now, from its dry run.
        before: The schedule before `edit`, `hold` or `unhold`; `None` for the other commands.
    """

    schedule: ScheduleSummary
    changed: bool = False
    removed: bool = False
    job: int | None = None
    preview: tuple[str, ...] = ()
    before: ScheduleSummary | None = None

    def audit_changes(self) -> tuple[Change, ...]:
        """Time, command line and state before and after (LOG-14); a run changes none of them."""
        if not self.changed or self.job is not None:
            return ()
        old = self.schedule if self.removed else self.before
        new = None if self.removed else self.schedule
        found: list[Change] = []
        for name, value in _AUDITED:
            before = None if old is None else value(old)
            after = None if new is None else value(new)
            if before != after:
                found.append(Change(f"schedule {self.schedule.name} {name}", before, after))
        return tuple(found)

    @property
    def version(self) -> int:
        """The schedule's version now, the `ETag` of the API."""
        return self.schedule.version


class ScheduleNotFoundError(NotFoundError):
    """There is no schedule with this name."""


class ScheduleExistsError(DomainError):
    """A schedule with this name exists already."""
