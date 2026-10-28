"""Adapter: the undo log in the program database (data/migrations/program/0002_undo_log.sql)."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from app.modules.protection.domain.change import Change
from app.platform.database import Database


class SqliteUndoLog:
    """Changes in the table `undo_change`.

    Args:
        database: The program database.
        now: The current time, with time zone.
    """

    def __init__(self, database: Database, now: Callable[[], datetime]) -> None:
        self._database = database
        self._now = now

    def record(self, job: int, path: Path, original: Path | None) -> None:
        """Records a change before it happens; its own transaction, committed at once."""
        with self._database.transaction() as connection:
            connection.execute(
                "INSERT INTO undo_change (job_id, path, original, created) VALUES (?, ?, ?, ?)",
                (
                    job,
                    str(path),
                    None if original is None else str(original),
                    self._now().isoformat(timespec="seconds"),
                ),
            )

    def record_result(self, job: int, path: Path, digest: str | None) -> None:
        """Records what the newest change of the file left."""
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE undo_change SET result = ? WHERE id = (SELECT max(id) FROM undo_change "
                "WHERE job_id = ? AND path = ?)",
                (digest, job, str(path)),
            )

    def changes(self, job: int) -> tuple[Change, ...]:
        """Returns the job's changes that are not undone yet."""
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT id, path, original, result FROM undo_change "
                "WHERE job_id = ? AND undone IS NULL ORDER BY id",
                (job,),
            ).fetchall()
        return tuple(
            Change(number, job, Path(path), None if original is None else Path(original), result)
            for number, path, original, result in rows
        )

    def mark_undone(self, changes: tuple[Change, ...]) -> None:
        """Records that the changes were undone."""
        now = self._now().isoformat(timespec="seconds")
        with self._database.transaction() as connection:
            connection.executemany(
                "UPDATE undo_change SET undone = ? WHERE id = ?",
                [(now, change.id) for change in changes],
            )
