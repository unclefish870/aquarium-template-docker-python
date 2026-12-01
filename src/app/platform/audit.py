"""The audit log in the core database: who changed what, through which way (LOG-14).

The entry points record every command with `changes_data` or `deletes_data` through
`entrypoints.application.perform`, so that the CLI, the web interface, the API, MCP and schedules
all land in the same table. Secret arguments are masked before they reach it.

An entry the core database refuses is never dropped in silence. In the transaction of a change of
the core database it is part of the change, and the change rolls back with it. The entry of a
change of the program database is written into that change's transaction first, as a row of
`program_audit` (`stage`), and moved into `audit` after the commit (`move`): a process that ends
in between leaves it there, and any process that writes the audit log moves it every
`AGAIN_SECONDS`, the worker's clean-up too (`move_staged`). Every other entry (the command line, a
job, a call that failed, a change outside both databases) is kept by the process when the core
database refuses it, and written again every `AGAIN_SECONDS`; one it still holds as it ends, or
one beyond `KEPT_MOST`, goes whole to the container's log as `audit_lost`. So does one the
database refuses for itself, such as one that breaks a constraint (`database.of_the_record`): it
would be refused every time, and never holds back the ones behind it.
"""

import atexit
import json
import logging
import threading
import weakref
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import cast

from app.kernel.background import Periodic
from app.kernel.changes import Change
from app.kernel.events import Event
from app.platform import request_ids
from app.platform.database import DatabaseError, of_the_record
from app.platform.files import parse_json
from app.platform.orm import beyond, json_value, older, retried, retrying, translated
from app.platform.routers import PROGRAM

logger = logging.getLogger(__name__)

# The entries a process keeps while the core database refuses them; an older one beyond them goes
# to the log at once, so that the backlog never grows without a limit.
KEPT_MOST = 1000
# The time between two tries to write the kept entries; a staged entry this old is moved by any
# process, since the one that staged it moves it at once after its commit.
AGAIN_SECONDS = 5.0
# How many staged entries one try moves at most.
MOVE_MOST = 100


class Way(StrEnum):
    """How a command reached the program."""

    CLI = "cli"
    WEB = "web"
    API = "api"
    MCP = "mcp"
    SCHEDULE = "schedule"


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One entry of the audit log.

    Attributes:
        id: The running ID.
        at: When the command ended.
        actor: The account; `None` in a terminal.
        way: How the command reached the program.
        command: The command key, for example `restore`.
        arguments: The arguments, secret ones masked.
        exit_code: The command's exit code.
        error: The message key of a failed command.
        changes: The values it changed, before and after, as far as its result names them.
        access: The access from outside the call came through, beside its user (UI-18).
    """

    id: int
    at: datetime
    actor: str | None
    way: Way
    command: str
    arguments: dict[str, object]
    exit_code: int
    error: str | None
    changes: tuple[Change, ...] = ()
    access: str | None = None


@dataclass(frozen=True, slots=True)
class Unwritten:
    """An entry on its way into the audit log; the attributes as in `AuditEntry`, without an ID."""

    at: datetime
    actor: str | None
    way: Way
    command: str
    arguments: Mapping[str, object]
    exit_code: int
    error: str | None = None
    changes: tuple[Change, ...] = ()
    access: str | None = None

    def fields(self) -> dict[str, object]:
        """The whole entry for the log, when it cannot be written (`audit_lost`)."""
        return {
            "at": self.at.isoformat(),
            "actor": self.actor,
            "way": self.way.value,
            "command": self.command,
            "arguments": json_value(self.arguments),
            "exit_code": self.exit_code,
            "error": self.error,
            "changes": [asdict(change) for change in self.changes],
            "access": self.access,
        }

    @classmethod
    def from_fields(cls, fields: Mapping[str, object]) -> Unwritten:
        """The entry from its `fields()`, as a staged entry holds it."""
        changes = cast("list[dict[str, str | None]]", fields["changes"])
        return cls(
            datetime.fromisoformat(str(fields["at"])),
            cast("str | None", fields["actor"]),
            Way(str(fields["way"])),
            str(fields["command"]),
            cast("dict[str, object]", fields["arguments"]),
            int(cast("int", fields["exit_code"])),
            cast("str | None", fields["error"]),
            tuple(_change(c) for c in changes),
            cast("str | None", fields["access"]),
        )


# The audit logs of this process whose thread runs, which `close_all` stops.
_STARTED: weakref.WeakSet[AuditLog] = weakref.WeakSet()


def close_all() -> None:
    """Closes every audit log of this process whose thread runs, for a process that starts over.

    Such as a test: a log left running would go on reading the program database of the next
    test every `AGAIN_SECONDS`, with its own clock and its own connection.
    """
    for log in list(_STARTED):
        log.close()


class AuditLog:
    """Reads and writes the table `audit` through Django's ORM.

    Args:
        now: The clock.
        paused: Tells whether a restore runs; meanwhile kept entries wait (BAK-04).
    """

    def __init__(
        self, now: Callable[[], datetime], paused: Callable[[], bool] = lambda: False
    ) -> None:
        self._now = now
        self._paused = paused
        self._lock = threading.Lock()
        self._kept: deque[Unwritten] = deque()
        self._writing: Unwritten | None = None  # the kept entry `write_kept` writes now
        self._failing = False  # since `audit_failed`, until every entry is written again
        self._again: Periodic | None = None

    def entry(  # noqa: PLR0913 - one value per column
        self,
        *,
        actor: str | None,
        way: Way,
        command: str,
        arguments: Mapping[str, object],
        exit_code: int,
        error: str | None = None,
        changes: Sequence[Change] = (),
        access: str | None = None,
    ) -> Unwritten:
        """An entry for a command that just ended, not written yet."""
        return Unwritten(
            self._now(), actor, way, command, arguments, exit_code, error, tuple(changes), access
        )

    def write(self, entry: Unwritten, origin: int | None = None) -> None:
        """Writes an entry.

        Args:
            entry: The entry.
            origin: The key of the staged entry it comes from; one with this origin written
                before stays the only one.

        Raises:
            DatabaseError: The core database refused it.
        """
        from app.platform.models import Audit  # noqa: PLC0415 - the model needs Django set up

        for attempt in retrying():
            with translated(), attempt:
                if origin is None or not Audit.objects.filter(origin=origin).exists():
                    Audit.objects.create(
                        at=entry.at,
                        actor=entry.actor,
                        way=entry.way.value,
                        command_id=entry.command,
                        arguments=json_value(entry.arguments),
                        exit_code=entry.exit_code,
                        error=entry.error,
                        changes=[asdict(change) for change in entry.changes],
                        access=entry.access,
                        origin=origin,
                    )

    def keep(self, entry: Unwritten, failure: DatabaseError) -> None:
        """Keeps an entry the core database refused, to write it again every `AGAIN_SECONDS`.

        The first refusal after the entries were all written logs `audit_failed`; an entry beyond
        `KEPT_MOST`, the oldest that is not being written just now, goes to the log as
        `audit_lost`, as does one the database refused for itself (`of_the_record`).
        """
        if of_the_record(failure):
            _lost(entry, _detail(failure))
            return
        with self._lock:
            self._kept.append(entry)
            dropped = None
            if len(self._kept) > KEPT_MOST:
                at = 1 if self._kept[0] is self._writing else 0
                dropped = self._kept[at]
                del self._kept[at]
        self._refused(entry.command, failure)
        self._start()
        if dropped is not None:
            _lost(dropped)

    def stage(self, entry: Unwritten) -> int:
        """Writes the entry of a change of the program database into that change's transaction.

        Returns:
            Its key, for `move` after the commit.

        Raises:
            DatabaseError: The program database refused it; the change rolls back with it.
        """
        from app.platform.answers.models import StagedAudit  # noqa: PLC0415 - Django is set up

        key = request_ids.new_key()
        text = json.dumps(entry.fields(), ensure_ascii=False)
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                StagedAudit.objects.using(PROGRAM).create(key=key, at=entry.at, entry=text)
        self._start()  # moves it, should this process miss it after the commit
        return key

    def move(self, key: int, entry: Unwritten) -> bool:
        """Moves a staged entry into `audit` and removes it from the program database.

        A refusal of the core database leaves it staged for the next try; one the database
        refuses for itself goes to the log as `audit_lost` and is removed.

        Returns:
            Whether it is gone from the program database.
        """
        from app.platform.answers.models import StagedAudit  # noqa: PLC0415 - Django is set up

        try:
            self.write(entry, origin=key)
        except DatabaseError as failure:
            if not of_the_record(failure):
                self._refused(entry.command, failure)
                return False
            if not self._arrived(key):  # not another process that moved it at the same time
                _lost(entry, _detail(failure))
        try:
            with translated(PROGRAM):
                retried(StagedAudit.objects.using(PROGRAM).filter(key=key).delete, PROGRAM)
        except DatabaseError:
            return False  # it is in `audit`; the next try finds it there and only removes it
        return True

    def move_staged(self, older: float = AGAIN_SECONDS) -> int:
        """Moves the staged entries of every process older than `older` seconds, oldest first.

        One that cannot be read goes to the log as `audit_lost`, with its text, and is removed:
        it never holds back the ones behind it.

        Returns:
            How many it moved; none while the core database refuses them.
        """
        return self._move_staged(older)[0]

    def _move_staged(self, older: float) -> tuple[int, bool]:
        """How many it moved, and whether one stays staged because the core database refuses."""
        from app.platform.answers.models import StagedAudit  # noqa: PLC0415 - Django is set up

        before = self._now() - timedelta(seconds=older)
        with translated(PROGRAM):
            rows = list(
                StagedAudit.objects.using(PROGRAM).filter(at__lte=before).order_by("at")[:MOVE_MOST]
            )
        moved = 0
        for row in rows:
            entry = _read(row.entry)
            if entry is None:
                self._unreadable(row.key, row.entry)
                continue
            if not self.move(row.key, entry):
                return moved, True
            moved += 1
        return moved, False

    def _unreadable(self, key: int, text: str) -> None:
        """Logs a staged entry that cannot be read as `audit_lost` and removes it."""
        from app.platform.answers.models import StagedAudit  # noqa: PLC0415 - Django is set up

        logger.error(Event.AUDIT_LOST, extra={"entry": text, "detail": "unreadable"})
        with translated(PROGRAM):
            retried(StagedAudit.objects.using(PROGRAM).filter(key=key).delete, PROGRAM)

    @property
    def kept(self) -> int:
        """How many entries wait to be written."""
        with self._lock:
            return len(self._kept)

    def write_kept(self) -> None:
        """Writes the kept entries, then the staged ones any process left behind.

        The kept ones go oldest first, until the core database refuses one.
        """
        while True:
            with self._lock:
                if not self._kept:
                    break
                entry = self._writing = self._kept[0]
            written = self._kept_written(entry)
            with self._lock:
                self._writing = None
                if written and self._kept and self._kept[0] is entry:
                    self._kept.popleft()
            if not written:
                return
        try:
            _moved, blocked = self._move_staged(AGAIN_SECONDS)
        except DatabaseError:
            return  # the program database refuses: the next try reads them again
        except Exception:  # never ends the thread that writes the kept ones
            logger.exception(Event.AUDIT_FAILED, extra={"command": "", "detail": "staged"})
            return
        with self._lock:
            if not self._kept and not blocked:  # `audit_failed` once until all are written
                self._failing = False

    def _kept_written(self, entry: Unwritten) -> bool:
        """Writes a kept entry; `False` while the database refuses every one."""
        try:
            self.write(entry)
        except DatabaseError as failure:
            if not of_the_record(failure):
                return False
            _lost(entry, _detail(failure))  # never holds back the ones behind it
        return True

    def close(self) -> None:
        """Tries the kept entries once more; each one left goes to the log as `audit_lost`.

        Staged entries stay in the program database for the next process.
        """
        if self._again is not None:
            self._again.stop()
        _STARTED.discard(self)
        with self._lock:
            left, self._kept = list(self._kept), deque()
        for entry in left:
            _lost(entry)

    def _start(self) -> None:
        with self._lock:
            if self._again is not None:
                return
            self._again = Periodic(
                "audit", self.write_kept, seconds=AGAIN_SECONDS, paused=self._paused
            ).start()
        _STARTED.add(self)
        atexit.register(self.close)

    def _refused(self, command: str, failure: DatabaseError) -> None:
        """Logs `audit_failed` at the first refusal since every entry was written."""
        with self._lock:
            first, self._failing = not self._failing, True
        if first:
            logger.error(Event.AUDIT_FAILED, extra={"command": command, "detail": _detail(failure)})

    def _arrived(self, key: int) -> bool:
        from app.platform.models import Audit  # noqa: PLC0415 - Django is set up

        try:
            with translated():
                return Audit.objects.filter(origin=key).exists()
        except DatabaseError:
            return False

    def latest(  # noqa: PLR0913 - one per filter
        self,
        limit: int,
        *,
        before: int | None = None,
        command: str | None = None,
        actor: str | None = None,
        way: Way | None = None,
        access: str | None = None,
    ) -> list[AuditEntry]:
        """Returns the newest entries, newest first.

        Args:
            limit: How many at most; a negative one means all.
            before: Only entries with a smaller ID, for the next page.
            command: Only this command key.
            actor: Only this account's.
            way: Only those that came this way.
            access: Only those that came through the access of this name.
        """
        from app.platform.models import Audit  # noqa: PLC0415 - Django is set up

        rows = Audit.objects.order_by("-id")
        if before is not None:
            rows = rows.filter(id__lt=before)
        if command is not None:
            rows = rows.filter(command_id=command)
        if actor is not None:
            rows = rows.filter(actor=actor)
        if way is not None:
            rows = rows.filter(way=way.value)
        if access is not None:
            rows = rows.filter(access=access)
        with translated():
            return [
                AuditEntry(
                    row.id,
                    row.at,
                    row.actor,
                    Way(row.way),
                    row.command_id,
                    dict(cast("dict[str, object]", row.arguments)),
                    row.exit_code,
                    row.error,
                    tuple(_change(c) for c in cast("list[dict[str, str | None]]", row.changes)),
                    row.access,
                )
                for row in (rows if limit < 0 else rows[:limit])
            ]

    def prune(self, before: datetime) -> int:
        """Removes the entries older than `before` (`log.audit_keep_days`).

        Returns:
            How many were removed.
        """
        from app.platform.models import Audit  # noqa: PLC0415 - Django is set up

        with translated():
            removed, _ = retried(lambda: older(Audit.objects, before).delete())
        return int(removed)

    def cap(self, most: int) -> int:
        """Removes the oldest entries beyond the newest `most` (`log.audit_keep_max`).

        Returns:
            How many were removed.
        """
        from app.platform.models import Audit  # noqa: PLC0415 - Django is set up

        with translated():
            removed, _ = retried(lambda: beyond(Audit.objects, most).delete())
        return int(removed)


def _change(stored: Mapping[str, str | None]) -> Change:
    return Change(str(stored["subject"]), stored["before"], stored["after"])


def _read(text: str) -> Unwritten | None:
    """A staged entry from its text; `None` if it cannot be read, for example after an update."""
    try:
        fields = parse_json(text)
        return Unwritten.from_fields(fields) if isinstance(fields, dict) else None
    except ValueError, TypeError, KeyError:
        return None


def _lost(entry: Unwritten, detail: str = "") -> None:
    extra = entry.fields()
    if detail:
        extra["detail"] = detail
    logger.error(Event.AUDIT_LOST, extra=extra)


def _detail(failure: DatabaseError) -> str:
    return str(failure.params.get("detail", ""))
