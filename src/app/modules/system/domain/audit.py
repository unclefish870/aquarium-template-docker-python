"""The audit log as `dir audit` shows it: who changed what, through which way (LOG-14)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.kernel.changes import Change

# How a command reached the program.
type AuditWay = Literal["cli", "web", "api", "mcp", "schedule"]
# An argument as the audit log stores it; secret ones are masked.
type AuditValue = str | int | float | bool | None


@dataclass(frozen=True, slots=True)
class AuditRecord:
    """One entry of the audit log.

    Attributes:
        id: The running number; newer entries have larger ones.
        at: When the command ended, UTC.
        actor: The account; `None` in a terminal.
        way: How the command reached the program.
        command: The command key, for example `del_user`.
        arguments: The arguments, secret ones masked.
        exit_code: The command's exit code.
        error: The message key of a failed command.
        changes: The values it changed, before and after; empty for commands that name none.
        access: The name of the access from outside the call came through, beside its user
            (UI-18); `None` for every other way.
    """

    id: int
    at: datetime
    actor: str | None
    way: AuditWay
    command: str
    arguments: Mapping[str, AuditValue] = field(hash=False)
    exit_code: int
    error: str | None
    changes: tuple[Change, ...]
    access: str | None = None


@dataclass(frozen=True, slots=True)
class AuditList:
    """The entries `dir audit` shows, newest first.

    Attributes:
        entries: The entries of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    entries: tuple[AuditRecord, ...]
    next: str | None = None
