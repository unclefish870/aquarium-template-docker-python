"""Adapter: the schedules in the program database (data/migrations/program/0009_schedules.sql)."""

import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from app.kernel.errors import ChangedMeanwhileError
from app.modules.schedules.domain.schedule import (
    Schedule,
    ScheduleExistsError,
    ScheduleNotFoundError,
)
from app.platform.database import Database
from app.platform.files import parse_json

_COLUMNS = "name, cron, line, command, arguments, owner, enabled, version, due, last_job"
_SELECT = f"SELECT {_COLUMNS} FROM schedule"  # noqa: S608 - fixed text


class SqliteScheduleStore:
    """Schedules in the table `schedule`.

    Args:
        database: The program database.
        now: The current time, with time zone.
    """

    def __init__(self, database: Database, now: Callable[[], datetime]) -> None:
        self._database = database
        self._now = now

    def page(self, limit: int | None, after: str | None = None) -> tuple[Schedule, ...]:
        """The schedules by name, after a name, at most `limit`."""
        query, parameters = f"{_SELECT} WHERE name > ? ORDER BY name", [after or ""]
        if limit is not None:
            query += " LIMIT ?"
            parameters.append(str(limit))
        with self._database.connect() as connection:
            return tuple(_schedule(row) for row in connection.execute(query, parameters))

    def get(self, name: str) -> Schedule | None:
        """The schedule, `None` if there is none of this name."""
        with self._database.connect() as connection:
            row = connection.execute(f"{_SELECT} WHERE name = ?", (name,)).fetchone()
        return None if row is None else _schedule(row)

    def add(self, schedule: Schedule) -> Schedule:
        """Stores a new schedule at version 1."""
        now = self._iso(self._now())
        with self._database.transaction() as connection:
            taken = connection.execute(
                "SELECT 1 FROM schedule WHERE name = ?", (schedule.name,)
            ).fetchone()
            if taken is not None:
                raise ScheduleExistsError("schedule_exists", schedule=schedule.name)
            connection.execute(
                "INSERT INTO schedule (name, cron, line, command, arguments, owner, enabled, "
                "version, due, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)",
                (*_values(schedule), now, now),
            )
        stored = self.get(schedule.name)
        assert stored is not None  # noqa: S101 - stored in this call
        return stored

    def replace(self, schedule: Schedule, *, version: int | None) -> Schedule:
        """Stores a changed schedule, if it is still at `version` (compare and swap).

        The stored next time stays unless the time or the switch changed: the clock may have
        moved it on since the caller read the schedule.
        """
        with self._database.transaction() as connection:
            current = connection.execute(
                "SELECT version FROM schedule WHERE name = ?", (schedule.name,)
            ).fetchone()
            if current is None:
                raise ScheduleNotFoundError("schedule_not_found", schedule=schedule.name)
            if version is not None and int(current[0]) != version:
                raise ChangedMeanwhileError(
                    "changed_meanwhile", version=version, current=int(current[0])
                )
            name, cron, line, command, arguments, owner, enabled, due = _values(schedule)
            # On the right of SET, the columns are the stored values, before this change.
            connection.execute(
                "UPDATE schedule SET due = CASE WHEN cron = ? AND enabled = ? THEN due ELSE ? END, "
                "cron = ?, line = ?, command = ?, arguments = ?, owner = ?, enabled = ?, "
                "version = version + 1, updated = ? WHERE name = ?",
                (
                    cron, enabled, due, cron, line, command, arguments, owner, enabled,
                    self._iso(self._now()), name,
                ),
            )  # fmt: skip
        stored = self.get(schedule.name)
        assert stored is not None  # noqa: S101 - changed in this call
        return stored

    def remove(self, name: str, *, version: int | None) -> None:
        """Deletes the schedule, if it is still at `version`; the jobs of its runs stay."""
        with self._database.transaction() as connection:
            current = connection.execute(
                "SELECT version FROM schedule WHERE name = ?", (name,)
            ).fetchone()
            if current is None:
                raise ScheduleNotFoundError("schedule_not_found", schedule=name)
            if version is not None and int(current[0]) != version:
                raise ChangedMeanwhileError(
                    "changed_meanwhile", version=version, current=int(current[0])
                )
            connection.execute("DELETE FROM schedule WHERE name = ?", (name,))

    def due(self, now: datetime) -> tuple[Schedule, ...]:
        """The enabled schedules whose time has come, earliest first."""
        with self._database.connect() as connection:
            rows = connection.execute(
                f"{_SELECT} WHERE enabled = 1 AND due IS NOT NULL AND due <= ? ORDER BY due, name",
                (self._iso(now),),
            ).fetchall()
        return tuple(_schedule(row) for row in rows)

    def planned(self, name: str, *, due: datetime | None, last_job: int | None) -> None:
        """Stores the clock's bookkeeping; the version stays, so that no `If-Match` breaks."""
        with self._database.transaction() as connection:
            connection.execute(
                "UPDATE schedule SET due = ?, last_job = ? WHERE name = ?",
                (None if due is None else self._iso(due), last_job, name),
            )

    def ran(self, name: str, job: int) -> None:
        """Stores a run queued now, outside the clock; the version and the next time stay."""
        with self._database.transaction() as connection:
            connection.execute("UPDATE schedule SET last_job = ? WHERE name = ?", (job, name))

    def unreported(self) -> tuple[Schedule, ...]:
        """The schedules whose last run was not looked at since it was queued."""
        with self._database.connect() as connection:
            rows = connection.execute(
                f"{_SELECT} WHERE last_job IS NOT NULL "
                "AND last_job IS NOT reported_job ORDER BY name"
            ).fetchall()
        return tuple(_schedule(row) for row in rows)

    def reported(self, name: str, job: int) -> None:
        """Records that this run's outcome was looked at."""
        with self._database.transaction() as connection:
            connection.execute("UPDATE schedule SET reported_job = ? WHERE name = ?", (job, name))

    @staticmethod
    def _iso(moment: datetime) -> str:
        return _iso(moment)


def _iso(moment: datetime) -> str:
    """A moment as the table keeps it: in UTC, so that the text compares as the time does."""
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def _values(schedule: Schedule) -> tuple[object, ...]:
    due = None if schedule.due is None else _iso(schedule.due)
    return (
        schedule.name, schedule.when, schedule.line, schedule.command,
        json.dumps(dict(schedule.arguments), sort_keys=True), schedule.owner,
        int(schedule.enabled), due,
    )  # fmt: skip


def _schedule(row: Sequence[object]) -> Schedule:
    name, cron, line, command, arguments, owner, enabled, version, due, last_job = row
    return Schedule(
        name=str(name),
        when=str(cron),
        line=str(line),
        command=str(command),
        arguments=parse_json(str(arguments)),
        owner=None if owner is None else str(owner),
        enabled=bool(enabled),
        version=int(str(version)),
        due=None if due is None else datetime.fromisoformat(str(due)),
        last_job=None if last_job is None else int(str(last_job)),
    )
