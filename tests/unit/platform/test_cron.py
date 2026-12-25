"""Cron strings of the schedules: short forms, refusals, daylight saving time (DAT-16)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import InvocationError
from app.platform.cron import LocalCron, local_zone, next_after, normalize
from app.platform.files import read_csv

BERLIN = ZoneInfo("Europe/Berlin")
SEED = Path(__file__).resolve().parents[3] / "reference" / "seed" / "schedule_form.csv"
FORMS = {str(name): str(cron) for name, cron in list(read_csv(SEED))[1:]}


def _local(cron: str, start: datetime, count: int = 3) -> list[str]:
    """The next times after `start`, as local wall-clock texts."""
    found, moment = [], start
    for _ in range(count):
        moment = next_after(cron, moment, BERLIN)
        found.append(moment.astimezone(BERLIN).strftime("%m-%d %H:%M %z"))
    return found


@pytest.mark.parametrize(
    ("given", "cron"),
    [
        ("@hourly", "0 * * * *"),
        ("@daily", "0 0 * * *"),
        ("@DAILY", "0 0 * * *"),
        ("@weekly", "0 0 * * 0"),
        ("@monthly", "0 0 1 * *"),
        ("every 15m", "*/15 * * * *"),
        ("every 1m", "* * * * *"),
        ("every 6h", "0 */6 * * *"),
        ("every 1h", "0 * * * *"),
        ("30  2 * *  1-5", "30 2 * * 1-5"),
    ],
)
def test_short_forms_and_cron_strings_become_one_cron_string(given: str, cron: str) -> None:
    assert normalize(given, FORMS) == cron


@pytest.mark.parametrize(
    ("given", "key"),
    [
        ("61 * * * *", "schedule_when_invalid"),
        ("* * * *", "schedule_when_invalid"),
        ("0 0 * * * *", "schedule_when_invalid"),
        ("tomorrow", "schedule_when_invalid"),
        ("@yearly", "schedule_when_invalid"),
        ("every 7m", "schedule_interval_uneven"),
        ("every 5h", "schedule_interval_uneven"),
        ("every 0m", "schedule_interval_uneven"),
    ],
)
def test_anything_else_is_refused_with_exit_code_2(given: str, key: str) -> None:
    with pytest.raises(InvocationError) as raised:
        normalize(given, FORMS)
    assert raised.value.message_key == key
    assert raised.value.exit_code == 2


def test_an_uneven_interval_names_the_cron_string_that_fits() -> None:
    with pytest.raises(InvocationError) as raised:
        normalize("every 7m", FORMS)
    assert raised.value.params["cron"] == "*/7 * * * *"


def test_a_daily_time_that_does_not_exist_runs_after_the_gap() -> None:
    """29 March 2026: the clocks go from 02:00 to 03:00 in Berlin."""
    start = datetime(2026, 3, 28, 12, tzinfo=BERLIN)
    assert _local("30 2 * * *", start) == [
        "03-29 03:00 +0200",
        "03-30 02:30 +0200",
        "03-31 02:30 +0200",
    ]


def test_a_daily_time_that_exists_twice_runs_once() -> None:
    """25 October 2026: the clocks go from 03:00 back to 02:00 in Berlin."""
    start = datetime(2026, 10, 24, 12, tzinfo=BERLIN)
    assert _local("30 2 * * *", start) == [
        "10-25 02:30 +0200",
        "10-26 02:30 +0100",
        "10-27 02:30 +0100",
    ]


def test_an_hourly_schedule_keeps_its_real_intervals_at_both_changes() -> None:
    back = datetime(2026, 10, 25, 1, 30, tzinfo=BERLIN)
    assert _local("0 * * * *", back) == [
        "10-25 02:00 +0200",
        "10-25 02:00 +0100",
        "10-25 03:00 +0100",
    ]
    forward = datetime(2026, 3, 29, 1, 30, tzinfo=BERLIN)
    assert _local("0 * * * *", forward) == [
        "03-29 03:00 +0200",
        "03-29 04:00 +0200",
        "03-29 05:00 +0200",
    ]


def test_the_next_time_comes_back_in_utc() -> None:
    found = next_after("0 3 * * *", datetime(2026, 7, 1, tzinfo=UTC), BERLIN)
    assert found == datetime(2026, 7, 1, 1, 0, tzinfo=UTC)
    assert found.tzinfo is UTC
    assert (
        LocalCron(BERLIN, lambda: FORMS).next_after("0 3 * * *", datetime(2026, 7, 1, tzinfo=UTC))
        == found
    )


def test_the_zone_comes_from_tz_then_from_the_system(tmp_path: Path) -> None:
    assert local_zone({"TZ": "Europe/Berlin"}, tmp_path / "none") == BERLIN
    assert local_zone({"TZ": ":Europe/Berlin"}, tmp_path / "none") == BERLIN
    assert local_zone({"TZ": "Nowhere/City"}, tmp_path / "none") is UTC
    assert local_zone({}, tmp_path / "none") is UTC
    system = Path("/usr/share/zoneinfo/Europe/Berlin")
    if system.exists():
        zone = local_zone({}, system)
        moment = datetime(2026, 7, 1, 12, tzinfo=zone)
        assert moment.utcoffset() == timedelta(hours=2)


_minutes = st.sampled_from(["0", "15", "30", "*/10"])
_hours = st.sampled_from(["*", "2", "3", "0-6", "*/2", "1,2,3"])
_crons = st.builds(lambda m, h: f"{m} {h} * * *", _minutes, _hours)
_moments = st.datetimes(
    min_value=datetime(2026, 1, 1), max_value=datetime(2027, 12, 31), timezones=st.just(BERLIN)
)


@given(_crons, _moments)
def test_the_next_time_is_always_later_and_fits_the_cron_string(cron: str, after: datetime) -> None:
    found = next_after(cron, after, BERLIN)
    assert found > after
    local = found.astimezone(BERLIN)
    minute = cron.split(" ", maxsplit=1)[0]
    if minute.isdecimal():
        assert local.minute == int(minute) or (local.hour == 3 and local.minute == 0)  # after a gap


@given(st.sampled_from(["30 2 * * *", "0 3 * * *", "15 1 * * *"]), _moments)
def test_a_time_of_day_runs_at_most_once_a_local_day(cron: str, after: datetime) -> None:
    first = next_after(cron, after, BERLIN)
    second = next_after(cron, first, BERLIN)
    assert first.astimezone(BERLIN).date() != second.astimezone(BERLIN).date()
    assert timedelta(hours=22) <= second - first <= timedelta(hours=26)
