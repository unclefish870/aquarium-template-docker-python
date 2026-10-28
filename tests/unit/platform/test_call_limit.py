"""The per-account limit of expensive API commands, in the program database (UI-18)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.platform.call_limit import CallLimit
from app.platform.database import Database
from app.platform.shipped import CommandRow, mirror_catalog
from conftest import ROOT

START = datetime(2026, 10, 27, 12, 0, 10, tzinfo=UTC)


def _limit(tmp_path: Path, clock: list[datetime]) -> CallLimit:
    database = Database(
        tmp_path / "program.sqlite", ROOT / "data" / "migrations" / "program", tmp_path / "locks"
    )
    database.migrate()
    mirror_catalog(database, [CommandRow("status", "status", "read", False, False, ())], START)
    return CallLimit(database, lambda: clock[0])


def test_calls_above_the_limit_wait_until_the_next_minute(tmp_path: Path) -> None:
    clock = [START]
    limit = _limit(tmp_path, clock)
    assert [limit.take("anna", "status", 2) for _ in range(3)] == [0, 0, 50]
    assert limit.take("ben", "status", 2) == 0  # every account counts on its own
    clock[0] = START + timedelta(minutes=1)
    assert limit.take("anna", "status", 2) == 0
