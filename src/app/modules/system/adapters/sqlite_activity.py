"""Adapter: the measured minutes in the table `activity` (UI-13, DAT-17)."""

from datetime import UTC, datetime, timedelta

from app.modules.system.domain.activity import DAY, ActivitySample, Measurement
from app.platform.database import Database

_COLUMNS = (
    "at, memory_used, memory_limit, memory_pressure, stage, jobs_running, jobs_waiting, requests"
)


class SqliteActivity:
    """Minutes in the table `activity` (data/migrations/program/0013_activity.sql).

    Args:
        database: The program database.
    """

    def __init__(self, database: Database) -> None:
        self._database = database

    def record(self, at: datetime, measurement: Measurement) -> None:
        """Stores the minute `at`, with its requests against the minute before; drops the old."""
        with self._database.transaction() as connection:
            before = connection.execute(
                "SELECT requests_total FROM activity WHERE at = ?",
                (_iso(at - timedelta(minutes=1)),),
            ).fetchone()
            total = measurement.requests_total
            # A missing minute or a smaller total (a restore brought older counters) tells nothing.
            requests = total - before[0] if before is not None and total >= before[0] else None
            connection.execute(
                "INSERT OR REPLACE INTO activity (at, memory_used, memory_limit, memory_pressure, "
                "stage, jobs_running, jobs_waiting, requests_total, requests) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    _iso(at),
                    measurement.memory_used,
                    measurement.memory_limit,
                    measurement.memory_pressure,
                    measurement.stage,
                    measurement.jobs_running,
                    measurement.jobs_waiting,
                    total,
                    requests,
                ),
            )
            connection.execute("DELETE FROM activity WHERE at <= ?", (_iso(at - DAY),))

    def samples(self, after: datetime | None = None) -> tuple[ActivitySample, ...]:
        """Returns the stored minutes after `after`, oldest first."""
        query = f"SELECT {_COLUMNS} FROM activity"  # noqa: S608 - fixed text
        parameters: tuple[str, ...] = ()
        if after is not None:
            query += " WHERE at > ?"
            parameters = (_iso(after),)
        with self._database.connect() as connection:
            rows = connection.execute(f"{query} ORDER BY at", parameters).fetchall()
        return tuple(ActivitySample(datetime.fromisoformat(at), *values) for at, *values in rows)


def _iso(moment: datetime) -> str:
    """UTC, so that the stored texts sort and compare as times."""
    return moment.astimezone(UTC).isoformat(timespec="seconds")
