"""The audit log in the core database: who changed what, through which way (LOG-14).

The entry points record every command with `changes_data` or `deletes_data` through
`entrypoints.application.perform`, so that the CLI, the web interface, the API, MCP and schedules
all land in the same table. Secret arguments are masked before they reach it.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import StrEnum
from typing import cast

from app.kernel.changes import Change
from app.platform.orm import beyond, json_value, older, retried, retrying, translated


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


class AuditLog:
    """Reads and writes the table `audit` through Django's ORM.

    Args:
        now: The clock.
    """

    def __init__(self, now: Callable[[], datetime]) -> None:
        self._now = now

    def record(  # noqa: PLR0913 - one value per column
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
    ) -> None:
        """Adds an entry for a command that just ended."""
        from app.platform.models import Audit  # noqa: PLC0415

        for attempt in retrying():
            with translated(), attempt:
                Audit.objects.create(
                    at=self._now(),
                    actor=actor,
                    way=way.value,
                    command_id=command,
                    arguments=json_value(arguments),
                    exit_code=exit_code,
                    error=error,
                    changes=[asdict(change) for change in changes],
                    access=access,
                )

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
