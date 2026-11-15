"""Human output of the event table: `dir event` and `type error` (LOG-05, LOG-09)."""

from collections.abc import Mapping
from datetime import datetime

from app.entrypoints.cli.units import time_text
from app.modules.system import ErrorDetails, EventList, EventValue
from app.platform.i18n import Translator


def render_event_list(events: EventList, t: Translator) -> list[str]:
    """`dir event`: one line per entry, newest first.

    Args:
        events: The result of `dir event`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not events.events:
        return [t.text("events.none")]
    return [
        _line(entry.at, entry.level, entry.event, entry.error_id, entry.fields)
        for entry in events.events
    ]


def render_error(error: ErrorDetails, t: Translator) -> list[str]:
    """`type error`: the error's line, each field on its own, then its traceback as a block.

    Args:
        error: The result of `type error`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    lines = [_line(error.at, error.level, error.event, error.error_id, {})]
    lines += [f"    {name}={_value(value)}" for name, value in error.fields.items()]
    if error.traceback is None:
        return [*lines, t.text("events.no_traceback")]
    return [
        *lines,
        t.text("events.traceback"),
        *(f"    {row}" for row in error.traceback.splitlines()),
    ]


def _line(
    at: datetime, level: str, event: str, error_id: str | None, fields: Mapping[str, EventValue]
) -> str:
    when = time_text(at)
    shown = " ".join(f"{name}={_value(value)}" for name, value in fields.items())
    return "  ".join(part for part in (when, level, event, error_id or "", shown) if part)


def _value(value: EventValue) -> str:
    """A value on one line: a line break of a message would split the list."""
    return str(value).replace("\n", "\\n")
