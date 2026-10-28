"""The event table in the program database, for the status page and the Vue app (LOG-09).

Every process adds its warnings, errors and the kept events, after the same secret filter as the
log; the interface reads them with a running ID (`after=<id>`), so that every worker shows the
same events and a restart keeps them. The log itself stays the log (LOG-08).
"""

import json
import logging
import os
import queue
import sys
import threading
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from app.kernel.events import Event
from app.platform.database import Database, DatabaseError
from app.platform.files import parse_json
from app.platform.log import context_fields, event_name

# Most entries one write takes from the queue, so that a flood never holds the writer for long.
_BATCH = 200
# How long a flush or the end of the process waits for the writer.
_WAIT_SECONDS = 30
# Ends the writer thread once everything before it is stored.
_STOP = object()
_ERRORS = "('error', 'critical')"


@dataclass(frozen=True, slots=True)
class StoredEvent:
    """One entry of the event table.

    Attributes:
        id: The running ID; a newer entry always has a higher one.
        at: When it happened.
        level: `warning`, `error` and so on.
        event: The event name.
        error_id: The error ID of an error (LOG-05).
        fields: The event's fields, masked.
    """

    id: int
    at: datetime
    level: str
    event: str
    error_id: str | None
    fields: dict[str, object]


class EventTable:
    """Reads and writes the table `event`.

    Args:
        database: The program database.
    """

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, entries: Sequence[StoredEvent]) -> None:
        """Stores entries; their `id` is ignored, the table gives the next one."""
        with self._database.transaction() as connection:
            connection.executemany(
                "INSERT INTO event (at, level, event, error_id, fields) VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        e.at.astimezone(UTC).isoformat(),
                        e.level,
                        e.event,
                        e.error_id,
                        json.dumps(e.fields, ensure_ascii=False, sort_keys=True, default=str),
                    )
                    for e in entries
                ],
            )

    def latest(self, limit: int) -> list[StoredEvent]:
        """Returns the newest errors and the newest other entries, up to `limit` each, newest first.

        Errors are counted apart from the rest, so that a flood of warnings, such as refused
        requests anyone can cause, never pushes an error out of sight.
        """
        errors = self._select(f"WHERE level IN {_ERRORS} ORDER BY id DESC LIMIT ?", (limit,))
        others = self._select(f"WHERE level NOT IN {_ERRORS} ORDER BY id DESC LIMIT ?", (limit,))
        return sorted([*errors, *others], key=lambda entry: entry.id, reverse=True)

    def after(self, event_id: int, limit: int) -> list[StoredEvent]:
        """Returns the entries after an ID, oldest first, for polling (UI-02)."""
        return self._select("WHERE id > ? ORDER BY id LIMIT ?", (event_id, limit))

    def prune(self, before: datetime) -> int:
        """Removes the entries older than `before` (`log.events_keep_days`).

        Returns:
            How many were removed.
        """
        with self._database.transaction() as connection:
            cursor = connection.execute(
                "DELETE FROM event WHERE at < ?", (before.astimezone(UTC).isoformat(),)
            )
            return cursor.rowcount

    def _select(self, clause: str, parameters: tuple[int, ...]) -> list[StoredEvent]:
        query = f"SELECT id, at, level, event, error_id, fields FROM event {clause}"  # noqa: S608
        with self._database.connect() as connection:
            return [
                StoredEvent(id, datetime.fromisoformat(at), level, event, error_id, parse_json(f))
                for id, at, level, event, error_id, f in connection.execute(query, parameters)
            ]


class EventTableHandler(logging.Handler):
    """Writes warnings and above, and the given events, to the event table.

    The records go through a queue to a thread of their own: a log call inside a write
    transaction then never waits for its own lock, and a slow disk never slows a request. A
    record that cannot be stored is reported on stderr, never through logging, which would loop.

    Args:
        table: The event table.
        events: Events kept at any level, for example the job events.
        left_out: Events never stored, whatever their level, for example one that carries a
            one-time code meant for the container log only.
    """

    def __init__(
        self, table: EventTable, events: Iterable[Event] = (), left_out: Iterable[Event] = ()
    ) -> None:
        super().__init__()
        self._table = table
        self._events = frozenset(events)
        self._left_out = frozenset(left_out)
        self._start()

    def _start(self) -> None:
        self._pid = os.getpid()
        self._queue: queue.SimpleQueue[StoredEvent | threading.Event | object] = queue.SimpleQueue()
        self._writer = threading.Thread(target=self._write, name="event-table", daemon=True)
        self._writer.start()

    def emit(self, record: logging.LogRecord) -> None:
        """Queues the record if it is a warning or above, or one of the kept events."""
        if record.levelno < logging.WARNING and not (
            isinstance(record.msg, Event) and record.msg in self._events
        ):
            return
        if isinstance(record.msg, Event) and record.msg in self._left_out:
            return
        if os.getpid() != self._pid:  # a forked child has no writer thread
            self._start()
        fields = context_fields(record)
        error_id = fields.pop("error_id", None)
        self._queue.put(
            StoredEvent(
                id=0,
                at=datetime.fromtimestamp(record.created, UTC),
                level=record.levelname.lower(),
                event=event_name(record),
                error_id=None if error_id is None else str(error_id),
                fields=fields,
            )
        )

    def flush(self) -> None:
        """Waits until every record queued so far is stored."""
        if self._running():
            done = threading.Event()
            self._queue.put(done)
            done.wait(_WAIT_SECONDS)

    def close(self) -> None:
        """Stores what is queued and stops the writer; logging calls it at exit."""
        if self._running():
            self._queue.put(_STOP)
            self._writer.join(_WAIT_SECONDS)
        super().close()

    def _running(self) -> bool:
        return os.getpid() == self._pid and self._writer.is_alive()

    def _write(self) -> None:
        stop = False
        while not stop:
            item = self._queue.get()
            batch: list[StoredEvent] = []
            waiting: list[threading.Event] = []
            while True:
                if isinstance(item, StoredEvent):
                    batch.append(item)
                elif isinstance(item, threading.Event):
                    waiting.append(item)
                else:
                    stop = True
                if stop or len(batch) >= _BATCH:
                    break
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    break
            if batch:
                self._store(batch)
            for done in waiting:
                done.set()

    def _store(self, batch: list[StoredEvent]) -> None:
        try:
            self._table.add(batch)
        except DatabaseError as error:
            detail = error.params.get("detail", "")
            sys.stderr.write(
                f"level=error event=event_table_failed entries={len(batch)} detail={detail!r}\n"
            )
