"""The audit log in the program database: who changed what, through which way (LOG-14).

The entry points record every command with `changes_data` or `deletes_data` through
`entrypoints.application.perform`, so that the CLI, the web interface, the API, MCP and schedules
all land in the same table. Secret arguments are masked before they reach it.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from app.platform.database import Database
from app.platform.files import parse_json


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
    """

    id: int
    at: datetime
    actor: str | None
    way: Way
    command: str
    arguments: dict[str, object]
    exit_code: int
    error: str | None


class AuditLog:
    """Reads and writes the table `audit`.

    Args:
        database: The program database.
        now: The clock.
    """

    def __init__(self, database: Database, now: Callable[[], datetime]) -> None:
        self._database = database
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
    ) -> None:
        """Adds an entry for a command that just ended."""
        with self._database.transaction() as connection:
            connection.execute(
                "INSERT INTO audit (at, actor, way, command, arguments, exit_code, error) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    self._now().astimezone(UTC).isoformat(),
                    actor,
                    way.value,
                    command,
                    json.dumps(arguments, ensure_ascii=False, sort_keys=True, default=str),
                    exit_code,
                    error,
                ),
            )

    def latest(self, limit: int) -> list[AuditEntry]:
        """Returns the newest entries, newest first."""
        query = (
            "SELECT id, at, actor, way, command, arguments, exit_code, error FROM audit "
            "ORDER BY id DESC LIMIT ?"
        )
        with self._database.connect() as connection:
            return [
                AuditEntry(
                    row[0],
                    datetime.fromisoformat(row[1]),
                    row[2],
                    Way(row[3]),
                    row[4],
                    parse_json(row[5]),
                    row[6],
                    row[7],
                )
                for row in connection.execute(query, (limit,))
            ]

    def prune(self, before: datetime) -> int:
        """Removes the entries older than `before` (`log.audit_keep_days`).

        Returns:
            How many were removed.
        """
        with self._database.transaction() as connection:
            cursor = connection.execute(
                "DELETE FROM audit WHERE at < ?", (before.astimezone(UTC).isoformat(),)
            )
            return cursor.rowcount
