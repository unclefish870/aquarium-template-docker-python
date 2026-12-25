"""Adapter: the events that may go out through webhooks, waiting for the worker (UI-20).

Every process of the program logs; only the worker process sends. Whatever stores the program's
events (platform/event_table.py) hands them here too, in the same transaction: the events of
`connections.webhook_events` become rows of the table `webhook_event`, and the worker's round
takes them, oldest first, and turns them into deliveries. The table never holds more than `MOST`
rows, so that a program without a running worker never fills its database.

Up to version 1.4.0 each waiting event was a small file in `/config/program/connections/spool/`;
the start takes over those it finds, also those of a restored backup.
"""

from collections.abc import Callable, Collection, Sequence
from datetime import UTC, datetime
from pathlib import Path

from app.kernel.json_value import JsonValue
from app.modules.connections.domain.webhook import LoggedEvent
from app.platform.config_files import ConfigFiles
from app.platform.event_table import KEPT_EVENTS, EventSink, StoredEvent
from app.platform.files import parse_json
from app.platform.orm import json_value, retried, retrying, translated

# Django is imported inside the functions, once `ready` set it up (see django_connections.py).
# ruff: noqa: PLC0415

MOST = 10_000
# The folder of the waiting files up to version 1.4.0, relative to /config, and the spool in it.
OLD_FOLDER = "program/connections"
_OLD_SPOOL = "spool"
# What the event table adds to the fields of an error; it is no field of the event.
_ADDED = "exc_type"
# The levels the event table keeps only for the events it names (`KEPT_EVENTS`).
_DETAILS = ("debug", "info")


class WaitingEvents:
    """The table `webhook_event`.

    Args:
        ready: Sets Django up, once per process.
        offered: The events a webhook may get (`connections.webhook_events`).
    """

    def __init__(self, ready: Callable[[], None], offered: Collection[str]) -> None:
        self._ready = ready
        self._offered = frozenset(offered)

    def add(self, entries: Sequence[StoredEvent]) -> None:
        """Stores the offered ones of the entries; those a full table has no room for are lost."""
        self._store(
            [
                LoggedEvent(entry.event, entry.at, _fields(entry))
                for entry in entries
                if entry.event in self._offered
            ]
        )

    def take(self) -> list[LoggedEvent]:
        """The waiting events, oldest first; each stays until `forget`.

        One that went before its deliveries were stored would be lost when the program stops in
        between; one that stays is read again, at worst delivered twice (at least once).
        """
        self._ready()
        from app.modules.connections.adapters.models import WaitingEvent

        with translated():
            return [
                LoggedEvent(row.event, row.at, _plain(row.fields), source=row.id)
                for row in WaitingEvent.objects.order_by("id")
            ]

    def forget(self, events: Sequence[LoggedEvent]) -> None:
        """Removes the events whose deliveries are stored."""
        self._ready()
        from app.modules.connections.adapters.models import WaitingEvent

        done = WaitingEvent.objects.filter(id__in=[event.source for event in events])
        with translated():
            retried(done.delete)

    def take_over(self, files: ConfigFiles) -> int:
        """Moves the events that waited as files into the table (`OLD_FOLDER`).

        A stop between the table and the files takes them over again: at least once, never lost.

        Args:
            files: The writer of /config.

        Returns:
            How many events the files held.
        """
        folder = files.path(OLD_FOLDER)
        if not folder.is_dir():
            return 0
        waiting = [event for path in _old_files(folder) if (event := _old_event(path)) is not None]
        self._store(waiting)
        files.remove_tree(OLD_FOLDER)
        return len(waiting)

    def _store(self, events: Sequence[LoggedEvent]) -> None:
        if not events:
            return
        self._ready()
        from app.modules.connections.adapters.models import WaitingEvent

        rows = [
            WaitingEvent(at=event.at, event=event.event, fields=json_value(event.fields))
            for event in events
        ]
        for attempt in retrying():
            with translated(), attempt:
                room = max(0, MOST - WaitingEvent.objects.count())
                WaitingEvent.objects.bulk_create(rows[:room])


class EventStore:
    """The event table and the events that wait for a webhook, filled in one transaction.

    Every process stores its events here from a thread of its own (platform/event_table.py), so
    that logging never waits for the database; the worker process stores here what the processes
    that open none spooled (LOG-09).

    Args:
        table: The event table.
        waiting: The events that wait for a webhook.
    """

    def __init__(self, table: EventSink, waiting: WaitingEvents) -> None:
        self._table = table
        self._waiting = waiting

    def add(self, entries: Sequence[StoredEvent]) -> None:
        """Stores each entry where it belongs, in one place, both or none."""
        kept = [e for e in entries if e.level not in _DETAILS or e.event in KEPT_EVENTS]
        for attempt in retrying():
            with translated(), attempt:
                if kept:
                    self._table.add(kept)
                self._waiting.add(entries)


def _fields(entry: StoredEvent) -> dict[str, JsonValue]:
    """An entry's fields as the log has them, with the error ID that finds it in the program."""
    fields = {name: value for name, value in entry.fields.items() if name != _ADDED}
    if entry.error_id is not None:
        fields["error_id"] = entry.error_id
    return _plain(fields)


def _plain(fields: dict[str, object]) -> dict[str, JsonValue]:
    """Fields as JSON: numbers, texts and truth values stay, everything else is its text."""
    return {
        name: value if value is None or isinstance(value, bool | int | float | str) else str(value)
        for name, value in fields.items()
    }


def _old_files(folder: Path) -> list[Path]:
    """The files of the old spool, oldest first."""
    return sorted((folder / _OLD_SPOOL).glob("*.json"))


def _old_event(path: Path) -> LoggedEvent | None:
    """The event of an old file; `None` for a damaged one, which is no event."""
    try:
        entry = parse_json(path.read_text(encoding="utf-8"))
        at = datetime.fromtimestamp(float(entry["at"]), UTC)
        return LoggedEvent(str(entry["event"]), at, dict(entry["fields"]))
    except OSError, ValueError, KeyError, TypeError, OverflowError:
        return None
