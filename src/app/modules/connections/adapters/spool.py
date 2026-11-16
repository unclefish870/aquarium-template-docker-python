"""Adapter: the events that may go out through webhooks, handed to the worker (UI-20).

Block `external-connections`. Every process of the program logs; only the worker process sends.
A log handler writes each event of `connections.webhook_events` as a small file into
`/config/program/connections/spool/` through the writer of the config volume (written whole), and
the worker's round takes them, oldest first, and turns them into deliveries. A file that cannot
be read is dropped; the spool never holds more than `MOST` files, so that a program without a
running worker never fills its volume.
"""

import json
import logging
import os
import secrets
import time
from collections.abc import Collection
from datetime import UTC, datetime

from app.kernel.events import Event
from app.kernel.json_value import JsonValue
from app.modules.connections.domain.webhook import LoggedEvent
from app.platform.config_files import ConfigFiles
from app.platform.files import parse_json
from app.platform.log import context_fields

SPOOL = "program/connections/spool"
MOST = 10_000


class SpoolHandler(logging.Handler):
    """Writes each record of an offered event into the spool; never blocks, never raises.

    Args:
        spool: The writer of the spool, `/config/program/connections/spool`.
        events: The events a webhook may get.
    """

    def __init__(self, spool: ConfigFiles, events: Collection[str]) -> None:
        super().__init__(logging.DEBUG)
        self._spool = spool
        self._events = frozenset(events)

    def emit(self, record: logging.LogRecord) -> None:
        """Spools the record if it is an offered event."""
        if not isinstance(record.msg, Event) or record.msg.value not in self._events:
            return
        fields = {name: _plain(value) for name, value in context_fields(record).items()}
        entry = {"event": record.msg.value, "at": record.created, "fields": fields}
        name = f"{time.time_ns():020d}-{os.getpid()}-{secrets.token_hex(4)}.json"
        try:
            if len(_waiting(self._spool)) >= MOST:
                return
            self._spool.write(name, json.dumps(entry, default=str).encode())
        except Exception:  # a full or read-only volume: the program logs on
            self.handleError(record)


def take(spool: ConfigFiles) -> list[LoggedEvent]:
    """Reads the spooled events, oldest first; each file stays until `forget` (a damaged one goes).

    A file that went before its deliveries were stored would be an event lost when the program
    stops in between; one that stays is read again, at worst delivered twice (at least once).
    """
    taken: list[LoggedEvent] = []
    for name in _waiting(spool):
        try:
            entry = parse_json(spool.path(name).read_text(encoding="utf-8"))
            taken.append(
                LoggedEvent(
                    str(entry["event"]),
                    datetime.fromtimestamp(float(entry["at"]), UTC),
                    dict(entry["fields"]),
                    source=name,
                )
            )
        except OSError, ValueError, KeyError, TypeError:
            spool.remove(name)  # a damaged file is no event
    return taken


def forget(spool: ConfigFiles, events: list[LoggedEvent]) -> None:
    """Removes the files of events whose deliveries are stored."""
    for event in events:
        if event.source:
            spool.remove(event.source)


def _waiting(spool: ConfigFiles) -> list[str]:
    """The spooled files, oldest first."""
    folder = spool.root
    return sorted(p.name for p in folder.glob("*.json")) if folder.is_dir() else []


def _plain(value: object) -> JsonValue:
    """A field as JSON: numbers, texts and truth values stay, everything else is its text."""
    if value is None or isinstance(value, bool | int | float | str):
        return value
    return str(value)
