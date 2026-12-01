"""The event table in the core database, for the status page and the Vue app (LOG-09).

Every process adds its warnings, errors and the kept events, after the same secret filter as the
log; the interface reads them with a running ID (`after=<id>`), so that every worker shows the
same events and a restart keeps them. An error keeps its masked traceback, which `type error`
shows (LOG-05). The log itself stays the log (LOG-08).
"""

import fcntl
import json
import logging
import os
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from app.kernel.background import Batches
from app.kernel.events import Event
from app.platform.database import Database, DatabaseError, of_the_record
from app.platform.files import parse_json
from app.platform.log import context_fields, event_name
from app.platform.orm import (
    beyond,
    json_value,
    older,
    retried,
    retrying,
    stored_datetime,
    translated,
)

# Most entries one write takes, so that a flood never holds the writer for long.
_BATCH = 200
# How many entries wait for the writer at most, during a restore for instance: a flood of
# warnings meanwhile loses its newest (each entry may hold a traceback of `TRACEBACK_MAX`).
WAITING_MOST = 2_000
# How long a flush or the end of the process waits for the writer.
_WAIT_SECONDS = 30
_ERRORS = ("error", "critical")
# The longest traceback an entry keeps; a longer one loses its start, the end names the error.
TRACEBACK_MAX = 20_000
# The field of the stored JSON that holds the traceback, apart from the event's own fields.
_TRACEBACK = "traceback"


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
        traceback: The masked traceback of an error with an exception, at most `TRACEBACK_MAX`
            characters; `None` for every other entry.
    """

    id: int
    at: datetime
    level: str
    event: str
    error_id: str | None
    fields: dict[str, object]
    traceback: str | None = None


class EventTable:
    """Reads and writes the table `event` through Django's ORM."""

    def add(self, entries: Sequence[StoredEvent]) -> None:
        """Stores entries; their `id` is ignored, the table gives the next one."""
        from app.platform.models import Event as Row  # noqa: PLC0415 - the model needs Django set up

        rows = [
            Row(
                at=e.at,
                level=e.level,
                event=e.event,
                error_id=e.error_id,
                fields=json_value(_kept(e)),
            )
            for e in entries
        ]
        for attempt in retrying():
            with translated(), attempt:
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

    def page(  # noqa: PLR0913 - one per filter
        self,
        *,
        limit: int | None,
        before: int | None = None,
        levels: Sequence[str] | None = None,
        event: str | None = None,
        error_id: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[StoredEvent]:
        """Returns the newest entries that pass the filters, newest first (`dir event`).

        Args:
            limit: At most this many; `None` returns all.
            before: Only entries with a smaller ID, for the next page.
            levels: Only entries of these levels.
            event: Only this event.
            error_id: Only this error ID, whatever its case.
            since: Only entries from this time on.
            until: Only entries before this time.
        """
        from app.platform.models import Event as Row  # noqa: PLC0415 - Django is set up

        rows = Row.objects.order_by("-id")
        if before is not None:
            rows = rows.filter(id__lt=before)
        if levels is not None:
            rows = rows.filter(level__in=levels)
        if event is not None:
            rows = rows.filter(event=event)
        if error_id is not None:
            rows = rows.filter(error_id__iexact=error_id)
        if since is not None:
            rows = rows.filter(at__gte=since)
        if until is not None:
            rows = rows.filter(at__lt=until)
        with translated():
            return [_stored(r) for r in (rows if limit is None else rows[:limit])]

    def error(self, error_id: str) -> StoredEvent | None:
        """Returns the newest entry with this error ID, whatever its case (`type error`)."""
        from app.platform.models import Event as Row  # noqa: PLC0415 - Django is set up

        with translated():
            found = Row.objects.filter(error_id__iexact=error_id).order_by("-id").first()
        return None if found is None else _stored(found)

    def prune(self, before: datetime) -> int:
        """Removes the entries older than `before` (`log.events_keep_days`).

        Returns:
            How many were removed.
        """
        from app.platform.models import Event as Row  # noqa: PLC0415 - Django is set up

        with translated():
            removed, _ = retried(lambda: older(Row.objects, before).delete())
        return int(removed)

    def cap(self, most: int) -> int:
        """Removes the oldest entries beyond the newest `most` (`log.events_keep_max`).

        Returns:
            How many were removed.
        """
        from app.platform.models import Event as Row  # noqa: PLC0415 - Django is set up

        with translated():
            removed, _ = retried(lambda: beyond(Row.objects, most).delete())
        return int(removed)


class EventWriter:
    """Adds entries to the table `event` without Django, for `serve` (PID 1) alone (LOG-09).

    `serve` loads no Django; its own few events (its start and end, children it restarts, the
    stages of the emergency mode) still belong on the status page. One `INSERT` in the form the
    ORM stores, so that the entries read back like every other; a test compares them.

    Args:
        database: The core database.
    """

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, entries: Sequence[StoredEvent]) -> None:
        """Stores entries; their `id` is ignored, the table gives the next one."""
        for attempt in self._database.transactions():
            with attempt as connection:
                connection.executemany(
                    "INSERT INTO event (at, level, event, error_id, fields) VALUES (?, ?, ?, ?, ?)",
                    [
                        (
                            stored_datetime(e.at),
                            e.level,
                            e.event,
                            e.error_id,
                            json.dumps(json_value(_kept(e)), ensure_ascii=False),
                        )
                        for e in entries
                    ],
                )


def _stored(row: Any) -> StoredEvent:  # Any (QUA-02): Django's model, imported once it is set up
    fields = dict(row.fields)
    traceback = fields.pop(_TRACEBACK, None)
    return StoredEvent(
        row.id,
        row.at,
        row.level,
        row.event,
        row.error_id,
        fields,
        traceback if isinstance(traceback, str) else None,
    )


def _kept(entry: StoredEvent) -> dict[str, object]:
    """The JSON an entry keeps: its fields, and its traceback beside them."""
    if entry.traceback is None:
        return entry.fields
    return {**entry.fields, _TRACEBACK: entry.traceback}


def shortened(traceback: str) -> str:
    """A traceback of at most `TRACEBACK_MAX` characters: a long one loses its start.

    The end names the exception and the line that raised it, so it stays; a long chain of causes
    loses its oldest ones.
    """
    if len(traceback) <= TRACEBACK_MAX:
        return traceback
    note = f"[{len(traceback) - TRACEBACK_MAX} characters left out]\n"
    return note + traceback[len(traceback) - TRACEBACK_MAX + len(note) :]


class EventSink(Protocol):
    """Where the handler writes: the table through the ORM, or `serve`'s own writer."""

    def add(self, entries: Sequence[StoredEvent]) -> None:
        """Stores entries."""
        ...


# Events the event table keeps at any level; warnings and errors it keeps anyway (LOG-09).
KEPT_EVENTS = (
    Event.JOB_STARTED,
    Event.JOB_FINISHED,
    Event.JOB_STOP_REQUESTED,
    Event.BACKUP_CREATED,
    Event.BACKUP_RESTORED,
    Event.PASSWORD_CHANGED,
    Event.ACCOUNT_CREATED,
)
# Never in the event table, which backups hold: the one-time code of the first setup belongs in the
# container log only (SEC-09).
LEFT_OUT_EVENTS = (Event.WEB_SETUP_CODE,)


# The most bytes one spool holds. A spool lies in memory (`/run/aquarium`, tmpfs) and `serve`'s
# worker takes it every second; it fills only while nobody takes it, as during a restore that lasts
# or a database that stays locked. Normal entries are a few hundred bytes, a traceback at most
# `TRACEBACK_MAX` characters: this holds some thousands of events, for each of the six spools.
SPOOL_MOST_BYTES = 2 * 1024 * 1024


class EventSpool:
    """The events of a process that writes no database, for `serve` to store (LOG-09).

    The steward never opens a database (entrypoints/web/steward.py): its handler appends each entry
    as one JSON line to this file, and `serve` takes them into the event table every round
    (`take_spool`).

    A writer appends under a lock on the file that `take_spool` takes as well before it renames
    the file, and writes only to the file it opened when that is still the spool: no line goes into
    a file that was taken already.

    The file holds at most `most` bytes, so that a spool nobody takes never fills the memory. A
    full spool keeps what it holds, which shows how it began, and drops the newer entries. The
    first drop is reported once on stderr (never through logging, which would write here again);
    the next entry that finds room is preceded by one entry `event_spool_dropped` with the number
    dropped meanwhile, which `serve` stores like any other.

    Args:
        path: The spool file.
        most: The most bytes the file may hold.
    """

    def __init__(self, path: Path, most: int = SPOOL_MOST_BYTES) -> None:
        self._path = path
        self._most = most
        self._dropped = 0

    def add(self, entries: Sequence[StoredEvent]) -> None:
        """Appends entries that fit; the handler reports a failure on stderr."""
        try:
            size = self._path.stat().st_size
        except FileNotFoundError:
            size = 0
        lines: list[str] = []
        for entry in entries:
            line = self._line(entry)
            size += len(line.encode("utf-8"))
            if size > self._most:
                self._drop()
                continue
            lines.append(line)
        if lines and self._dropped:  # room again: the number first, so that it is said in order
            lines.insert(0, self._line(self._announcement()))
            self._dropped = 0
        if lines:
            self._append("".join(lines))

    def _append(self, text: str) -> None:
        """Appends under the spool's lock to the file `take_spool` has not taken yet."""
        while True:
            with self._path.open("a", encoding="utf-8") as file:
                fcntl.flock(file, fcntl.LOCK_EX)  # released as the file closes
                try:
                    current = self._path.stat().st_ino
                except FileNotFoundError:  # taken meanwhile: a new file
                    continue
                if os.fstat(file.fileno()).st_ino == current:
                    file.write(text)
                    return

    def _drop(self) -> None:
        if not self._dropped:
            sys.stderr.write(
                f"level=warning event=event_spool_full spool={self._path.name} limit={self._most}\n"
            )
        self._dropped += 1

    def _announcement(self) -> StoredEvent:
        fields = {"spool": self._path.name, "dropped": self._dropped}
        return StoredEvent(
            0, datetime.now(UTC), "warning", Event.EVENT_SPOOL_DROPPED.value, None, fields, None
        )

    @staticmethod
    def _line(entry: StoredEvent) -> str:
        return (
            json.dumps(
                {
                    "at": entry.at.isoformat(),
                    "level": entry.level,
                    "event": entry.event,
                    "error_id": entry.error_id,
                    "fields": entry.fields,
                    "traceback": entry.traceback,
                },
                default=str,
            )
            + "\n"
        )


def take_spool(path: Path) -> list[StoredEvent]:
    """Takes every entry of a spool: renamed first, so that none is read twice or lost.

    It renames the file under the writers' lock (`EventSpool`), and first reads a taken file that
    a taker before it left, as it ended between renaming and reading. A line that is no entry,
    such as the half line of a killed writer, is left out.
    """
    taken = path.with_name(path.name + ".taken")
    entries = _taken(taken)
    try:
        with path.open("rb") as current:
            fcntl.flock(current, fcntl.LOCK_EX)
            path.replace(taken)
    except FileNotFoundError:
        return entries
    return entries + _taken(taken)


def _taken(taken: Path) -> list[StoredEvent]:
    """The entries of a taken spool file, which is removed; none without one."""
    try:
        text = taken.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    entries = []
    try:
        for line in text.splitlines():
            try:
                raw = parse_json(line)
                entries.append(
                    StoredEvent(
                        id=0,
                        at=datetime.fromisoformat(raw["at"]),
                        level=str(raw["level"]),
                        event=str(raw["event"]),
                        error_id=raw["error_id"],
                        fields=dict(raw["fields"]),
                        traceback=raw["traceback"],
                    )
                )
            except ValueError, KeyError, TypeError:
                continue
    finally:
        taken.unlink(missing_ok=True)
    return entries


class EventTableHandler(logging.Handler):
    """Writes warnings and above, and the given events, to the event table.

    The records go to a writer in a thread of its own, right after each record (kernel/
    background.py): a log call inside a write transaction then never waits for its own lock, and
    a slow disk never slows a request. Records the database or the disk refuses stay in the queue
    and are tried again; the refusal is reported on stderr once until a write succeeds again,
    never through logging, which would loop. A batch that fails for any other reason, the
    database's refusal of its records themselves too (`database.of_the_record`), is dropped,
    reported on stderr each time and counted in the next `event_spool_dropped`, so that one bad
    record never stops the queue. A level of its own (`logging.log(35, ...)`) is stored as the
    standard level below it. The container's log has every record anyway.

    Args:
        table: The event table.
        events: Events kept at any level, for example the job events.
        left_out: Events never stored, whatever their level, for example one that carries a
            one-time code meant for the container log only.
        paused: Tells whether a restore runs; meanwhile the records wait in the queue, and are
            stored in the restored database afterwards (BAK-04). The queue holds `most` of them;
            newer ones are dropped, and the entry `event_spool_dropped` (`spool` is `queue`)
            tells how many.
        most: How many records wait at most.
    """

    def __init__(
        self,
        table: EventSink,
        events: Iterable[Event] = (),
        left_out: Iterable[Event] = (),
        paused: Callable[[], bool] = lambda: False,
        most: int = WAITING_MOST,
    ) -> None:
        super().__init__()
        self._table = table
        self._events = frozenset(events)
        self._left_out = frozenset(left_out)
        self._paused = paused
        self._most = most
        self._start()

    def _start(self) -> None:
        self._pid = os.getpid()
        self._dropped = 0  # dropped records not reported in the table yet
        self._failing = False
        self._batches = Batches(
            "event-table",
            self._store,
            seconds=_WAIT_SECONDS,
            size=_BATCH,
            paused=self._paused,
            at_once=True,
            most=self._most,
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
        fields.pop(_TRACEBACK, None)  # the place of the traceback, never a field of its own
        error_id = fields.pop("error_id", None)
        traceback = None
        if record.levelno >= logging.ERROR and record.exc_info and record.exc_info[0]:
            fields["exc_type"] = record.exc_info[0].__name__
            # The secret filter wrote the masked text before this handler sees the record.
            traceback = shortened(record.exc_text) if record.exc_text else None
        self._batches.add(
            StoredEvent(
                id=0,
                at=datetime.fromtimestamp(record.created, UTC),
                level=_level(record.levelno),
                event=event_name(record),
                error_id=None if error_id is None else str(error_id),
                fields=fields,
                traceback=traceback,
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
        """Stores a batch; a refused one stays in the queue, its error goes to stderr, not logging.

        Raises:
            DatabaseError: The database refused the batch; the writer keeps it for the next try.
            OSError: The disk refused it (a spool); the same.
        """
        self._dropped += self._batches.take_dropped()
        dropped = self._dropped
        if dropped:
            fields = {"spool": "queue", "dropped": dropped}
            now = datetime.now(UTC)
            batch = [
                StoredEvent(0, now, "warning", Event.EVENT_SPOOL_DROPPED.value, None, fields),
                *batch,
            ]
        try:
            self._table.add(batch)
        except Exception as error:
            refused = isinstance(error, OSError) or (
                isinstance(error, DatabaseError) and not of_the_record(error)
            )
            if not (refused and self._failing):  # a refusal once until a write succeeds again
                params = getattr(error, "params", {})
                detail = params.get("detail", "") if isinstance(params, dict) else ""
                detail = detail or str(error)
                sys.stderr.write(
                    f"level=error event=event_table_failed entries={len(batch)} detail={detail!r}\n"
                )
            if refused:
                self._failing = True
                raise
            self._dropped = dropped + len(batch) - (1 if dropped else 0)  # its own records too
            return
        self._dropped = 0
        self._failing = False


_STANDARD_LEVELS = (
    (logging.CRITICAL, "critical"),
    (logging.ERROR, "error"),
    (logging.WARNING, "warning"),
    (logging.INFO, "info"),
)


def _level(number: int) -> str:
    """The standard level of a record, the one below for a level of its own (`LEVELS`)."""
    return next((name for least, name in _STANDARD_LEVELS if number >= least), "debug")
