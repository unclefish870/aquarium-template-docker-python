"""The audit log in the program database: who changed what, through which way (LOG-14).

The entry points record every command with `changes_data` or `deletes_data` through
`entrypoints.application.perform`, so that the CLI, the web interface, the API, MCP and schedules
all land in the same table. Secret arguments are masked before they reach it.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum

from app.kernel.changes import Change
from app.platform.database import Database
from app.platform.files import parse_json

_SELECT = "SELECT id, at, actor, way, command, arguments, exit_code, error, changes FROM audit"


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
        changes: Sequence[Change] = (),
    ) -> None:
        """Adds an entry for a command that just ended."""
        with self._database.transaction() as connection:
            connection.execute(
                "INSERT INTO audit (at, actor, way, command, arguments, exit_code, error, changes) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    self._now().astimezone(UTC).isoformat(),
                    actor,
                    way.value,
                    command,
                    json.dumps(arguments, ensure_ascii=False, sort_keys=True, default=str),
                    exit_code,
                    error,
                    json.dumps([asdict(change) for change in changes], ensure_ascii=False),
                ),
            )

    def latest(
        self,
        limit: int,
        *,
        before: int | None = None,
        command: str | None = None,
        actor: str | None = None,
        way: Way | None = None,
    ) -> list[AuditEntry]:
        """Returns the newest entries, newest first.

        Args:
            limit: How many at most.
            before: Only entries with a smaller ID, for the next page.
            command: Only this command key.
            actor: Only this account's.
            way: Only those that came this way.
        """
        conditions = {
            "id < ?": before,
            "command = ?": command,
            "actor = ?": actor,
            "way = ?": None if way is None else way.value,
        }
        used = {condition: value for condition, value in conditions.items() if value is not None}
        where = f"WHERE {' AND '.join(used)} " if used else ""
        query = f"{_SELECT} {where}ORDER BY id DESC LIMIT ?"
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
                    tuple(Change(**change) for change in parse_json(row[8])),
                )
                for row in connection.execute(query, (*used.values(), limit))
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
