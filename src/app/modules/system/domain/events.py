"""The event table as `dir event` and `type error` show it: diagnosis from outside (LOG-05, LOG-09).

The program writes its warnings, errors and chosen events to the event table; an error keeps its
masked traceback there. These types are what a person or an agent reads back through CLI, API and
MCP, as far as the table keeps them (`log.events_keep_days`).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from app.kernel.errors import InvocationError

# The levels `dir event --level` takes; each means that level and above.
type EventLevel = Literal["info", "warning", "error", "critical"]
# A field of an event as the table keeps it, after the secret filter (LOG-11).
type EventValue = str | int | float | bool | None

# Every level the table knows, lowest first.
_LEVELS = ("debug", "info", "warning", "error", "critical")
# A span back from now, as `--since 12h` takes it.
_SPAN = re.compile(r"(\d{1,9})([mhd])")
_UNITS = {"m": timedelta(minutes=1), "h": timedelta(hours=1), "d": timedelta(days=1)}


@dataclass(frozen=True, slots=True)
class EventEntry:
    """One entry of the event table.

    Attributes:
        id: The running ID; a newer entry always has a higher one.
        at: When it happened, UTC.
        level: `warning`, `error` and so on.
        event: The event name (LOG-03).
        error_id: The error ID of an error (LOG-05).
        fields: The event's fields, masked; values that are no text or number as their text.
    """

    id: int
    at: datetime
    level: str
    event: str
    error_id: str | None
    fields: Mapping[str, EventValue] = field(hash=False)


@dataclass(frozen=True, slots=True)
class EventList:
    """The entries `dir event` shows, newest first.

    Attributes:
        events: The entries of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    events: tuple[EventEntry, ...]
    next: str | None = None


@dataclass(frozen=True, slots=True)
class ErrorDetails:
    """One error with its traceback, as `type error <error-id>` shows it.

    Attributes:
        id: The running ID of its entry.
        at: When it happened, UTC.
        level: `error` or `critical`; another level if a caller gave the ID itself.
        event: The event name.
        error_id: The error ID.
        fields: The event's fields, masked; `exc_type` names the exception.
        traceback: The masked traceback, shortened at its start if it was very long; `None` if
            the error had no exception.
    """

    id: int
    at: datetime
    level: str
    event: str
    error_id: str
    fields: Mapping[str, EventValue] = field(hash=False)
    traceback: str | None = None


def at_least(level: EventLevel) -> tuple[str, ...]:
    """Returns the levels from `level` up, as `dir event --level` filters."""
    return _LEVELS[_LEVELS.index(level) :]


def moment(text: str, now: datetime, argument: str) -> datetime:
    """Returns the time `--since` or `--until` names: a time, or a span back from now.

    Args:
        text: ISO 8601 such as `2026-10-29T13:00`, local time when it names no zone, or a span
            such as `30m`, `12h` or `7d`.
        now: The time a span counts back from.
        argument: The option it came with, for the message.

    Raises:
        InvocationError: The text is neither (exit code 2).
    """
    span = _SPAN.fullmatch(text.strip())
    try:
        if span is not None:
            return now - int(span[1]) * _UNITS[span[2]]
        found = datetime.fromisoformat(text)
    except ValueError, OverflowError:
        raise InvocationError("since_invalid", argument=argument, time=text) from None
    return found if found.tzinfo is not None else found.astimezone()
