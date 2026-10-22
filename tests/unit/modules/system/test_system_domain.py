"""Health report and setting entries (system module)."""

import pytest

from app.kernel.exit_codes import ExitCode
from app.kernel.settings import Source
from app.modules.system import CheckResult, HealthReport, SettingEntry


def test_a_report_with_passing_checks_is_healthy() -> None:
    report = HealthReport(
        (CheckResult("data_volume", healthy=True), CheckResult("settings", healthy=True))
    )
    assert report.healthy is True
    assert report.failed == ()
    assert report.exit_status() is ExitCode.SUCCESS


def test_one_failing_check_makes_the_report_unhealthy() -> None:
    report = HealthReport(
        (CheckResult("data_volume", healthy=False), CheckResult("settings", healthy=True))
    )
    assert report.healthy is False
    assert report.failed == ("data_volume",)
    assert report.exit_status() is ExitCode.UNEXPECTED


def test_a_report_without_checks_is_healthy() -> None:
    assert HealthReport(()).healthy is True


ENTRY = SettingEntry("log.level", "info", "info", Source.DEFAULT)


def test_storing_a_value_makes_it_the_users() -> None:
    assert ENTRY.with_stored("debug") == SettingEntry("log.level", "debug", "info", Source.USER)


def test_removing_the_stored_value_brings_back_the_default() -> None:
    stored = SettingEntry("log.level", "debug", "info", Source.USER)
    assert stored.with_stored(None) == ENTRY


@pytest.mark.parametrize("source", [Source.ENVIRONMENT, Source.ARGUMENT])
@pytest.mark.parametrize("value", ["debug", None])
def test_environment_and_arguments_win_over_stored_values(
    source: Source, value: str | None
) -> None:
    entry = SettingEntry("log.level", "error", "info", source)
    assert entry.with_stored(value) == entry
