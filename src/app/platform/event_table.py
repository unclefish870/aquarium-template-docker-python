"""The event table in the program database, for the status page and the Vue app (LOG-09).

Every process adds its warnings, errors and the kept events, after the same secret filter as the
log; the interface reads them with a running ID (`after=<id>`), so that every worker shows the
same events and a restart keeps them. The log itself stays the log (LOG-08).
"""

import json
import logging
import os
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from app.kernel.background import Batches
from app.kernel.events import Event
from app.platform.database import Database
from app.platform.log import context_fields, event_name
from app.platform.orm import json_value, stored_datetime, translated

# Most entries one write takes, so that a flood never holds the writer for long.
_BATCH = 200
# How long a flush or the end of the process waits for the writer.
_WAIT_SECONDS = 30
_ERRORS = ("error", "critical")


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
    """Reads and writes the table `event` through Django's ORM."""

    def add(self, entries: Sequence[StoredEvent]) -> None:
        """Stores entries; their `id` is ignored, the table gives the next one."""
        from django.db import transaction  # noqa: PLC0415 - Django is set up in this process

        from app.platform.models import Event as Row  # noqa: PLC0415

        rows = [
            Row(
                at=e.at,
                level=e.level,
                event=e.event,
                error_id=e.error_id,
                fields=json_value(e.fields),
            )
            for e in entries
        ]
        with translated(), transaction.atomic():
            Row.objects.bulk_create(rows)

    def latest(self, limit: int) -> list[StoredEvent]:
        """Returns the newest errors and the newest other entries, up to `limit` each, newest first.

        Errors are counted apart from the rest, so that a flood of warnings, such as refused
        requests anyone can cause, never pushes an error out of sight.
        """
        from app.platform.models import Event as Row  # noqa: PLC0415 - Django is set up

        with translated():
            newest = Row.objects.order_by("-id")
            errors = list(newest.filter(level__in=_ERRORS)[:limit])
            others = list(newest.exclude(level__in=_ERRORS)[:limit])
        return sorted(map(_stored, [*errors, *others]), key=lambda e: e.id, reverse=True)

    def after(self, event_id: int, limit: int) -> list[StoredEvent]:
        """Returns the entries after an ID, oldest first, for polling (UI-02)."""
        from app.platform.models import Event as Row  # noqa: PLC0415 - Django is set up

        with translated():
            return [_stored(r) for r in Row.objects.filter(id__gt=event_id).order_by("id")[:limit]]

    def prune(self, before: datetime) -> int:
        """Removes the entries older than `before` (`log.events_keep_days`).

        Returns:
            How many were removed.
        """
        from app.platform.models import Event as Row  # noqa: PLC0415 - Django is set up

        with translated():
            removed, _ = Row.objects.filter(at__lt=before).delete()
        return removed


class EventWriter:
    """Adds entries to the table `event` without Django, for `serve` (PID 1) alone (LOG-09).

    `serve` loads no Django; its own few events (its start and end, children it restarts, the
    stages of the emergency mode) still belong on the status page. One `INSERT` in the form the
    ORM stores, so that the entries read back like every other; a test compares them.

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
                        stored_datetime(e.at),
                        e.level,
                        e.event,
                        e.error_id,
                        json.dumps(json_value(e.fields), ensure_ascii=False),
                    )
                    for e in entries
                ],
            )


def _stored(row: Any) -> StoredEvent:  # Any (QUA-02): Django's model, imported once it is set up
    return StoredEvent(row.id, row.at, row.level, row.event, row.error_id, dict(row.fields))


class EventSink(Protocol):
    """Where the handler writes: the table through the ORM, or `serve`'s own writer."""

    def add(self, entries: Sequence[StoredEvent]) -> None:
        """Stores entries."""
        ...


class EventTableHandler(logging.Handler):
    """Writes warnings and above, and the given events, to the event table.

    The records go to a writer in a thread of its own, right after each record (kernel/
    background.py): a log call inside a write transaction then never waits for its own lock, and
    a slow disk never slows a request. A record that cannot be stored is reported on stderr, never
    through logging, which would loop.

    Args:
        table: The event table.
        events: Events kept at any level, for example the job events.
        left_out: Events never stored, whatever their level, for example one that carries a
            one-time code meant for the container log only.
        paused: Tells whether a restore runs; meanwhile the records wait in the queue, and are
            stored in the restored database afterwards (BAK-04).
    """

    def __init__(
        self,
        table: EventSink,
        events: Iterable[Event] = (),
        left_out: Iterable[Event] = (),
        paused: Callable[[], bool] = lambda: False,
    ) -> None:
        super().__init__()
        self._table = table
        self._events = frozenset(events)
        self._left_out = frozenset(left_out)
        self._paused = paused
        self._start()

    def _start(self) -> None:
        self._pid = os.getpid()
        self._batches = Batches(
            "event-table",
            self._store,
            seconds=_WAIT_SECONDS,
            size=_BATCH,
            paused=self._paused,
            at_once=True,
        ).start()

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
        self._batches.add(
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
        if os.getpid() == self._pid:
            self._batches.flush(_WAIT_SECONDS)

    def close(self) -> None:
        """Stores what is queued and stops the writer; logging calls it at exit."""
        if os.getpid() == self._pid:
            self._batches.stop(_WAIT_SECONDS)
        super().close()

    def _store(self, batch: list[StoredEvent]) -> None:
        """A batch that cannot be stored is lost; the error goes to stderr, never to logging."""
        try:
            self._table.add(batch)
        except Exception as error:
            params = getattr(error, "params", {})
            detail = params.get("detail", "") if isinstance(params, dict) else ""
            detail = detail or str(error)
            sys.stderr.write(
                f"level=error event=event_table_failed entries={len(batch)} detail={detail!r}\n"
            )
