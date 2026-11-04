"""Fake and real store of the measured minutes behave alike (QUA-09) and keep one day (DAT-17)."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.modules.system import ActivityStore, Measurement
from app.modules.system.adapters.sqlite_activity import SqliteActivity
from app.platform.database import Database
from conftest import ROOT
from fakes.system import InMemoryActivity

NOON = datetime(2026, 10, 29, 12, tzinfo=UTC)


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> ActivityStore:
    if request.param == "fake":
        return InMemoryActivity()
    database = Database(
        tmp_path / "program.sqlite", ROOT / "data" / "migrations" / "program", tmp_path
    )
    database.migrate()
    return SqliteActivity(database)


def _measured(requests_total: int, stage: int | None = 0) -> Measurement:
    return Measurement(500, 1000, 1.5, stage, 1, 2, requests_total)


def _minute(minutes: int) -> datetime:
    return NOON + timedelta(minutes=minutes)


def test_the_requests_of_a_minute_are_counted_against_the_minute_before(
    store: ActivityStore,
) -> None:
    store.record(_minute(0), _measured(100))
    store.record(_minute(1), _measured(130))
    store.record(_minute(3), _measured(150))  # minute 2 is missing: serve did not run
    store.record(_minute(4), _measured(20))  # smaller: a restore brought older counters
    samples = store.samples()
    assert [(sample.at, sample.requests) for sample in samples] == [
        (_minute(0), None),
        (_minute(1), 30),
        (_minute(3), None),
        (_minute(4), None),
    ]
    first = samples[0]
    assert (first.memory_used, first.memory_limit, first.memory_pressure, first.stage) == (
        500,
        1000,
        1.5,
        0,
    )
    assert (first.jobs_running, first.jobs_waiting) == (1, 2)


def test_only_the_minutes_after_one_come_back(store: ActivityStore) -> None:
    for minute in range(3):
        store.record(_minute(minute), _measured(minute))
    assert [sample.at for sample in store.samples(_minute(0))] == [_minute(1), _minute(2)]
    # The browser sends the time back with any zone; it is the same moment.
    berlin = _minute(1).astimezone(timezone(timedelta(hours=1)))
    assert [sample.at for sample in store.samples(berlin)] == [_minute(2)]
    assert store.samples(_minute(2)) == ()


def test_a_minute_measured_twice_keeps_the_last(store: ActivityStore) -> None:
    store.record(_minute(0), _measured(1, stage=0))
    store.record(_minute(0), _measured(1, stage=None))
    assert [sample.stage for sample in store.samples()] == [None]


def test_the_store_keeps_one_day(store: ActivityStore) -> None:
    store.record(_minute(0), _measured(1))
    store.record(_minute(23 * 60), _measured(2))
    assert len(store.samples()) == 2
    store.record(_minute(24 * 60), _measured(3))
    assert [sample.at for sample in store.samples()] == [_minute(23 * 60), _minute(24 * 60)]
