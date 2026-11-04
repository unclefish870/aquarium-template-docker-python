"""Health report (system module)."""

from app.kernel.exit_codes import ExitCode
from app.modules.system import CheckResult, HealthReport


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
