"""The interactive shell (CLI-09) and the human output of the results."""

import io
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.entrypoints.application import Application, Terminal
from app.entrypoints.cli import render
from app.entrypoints.cli.render_records import render_audit_list, render_metric_list
from app.entrypoints.shell.shell import run_shell
from app.kernel.changes import Change
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import LogSettings, Source, UiSettings
from app.modules.system import (
    AuditList,
    AuditRecord,
    ChangedValue,
    CheckResult,
    ConnectionStatus,  # aquarium:block external-db
    DataPart,
    HealthReport,
    JobHour,
    LastDay,
    MetricList,
    MetricSeries,
    ServerStatus,
    SettingEntry,
    SettingsImport,
    SettingsView,
    SkippedValue,
    StatusReport,
    StoredValue,
    VolumeStatus,
)
from app.platform.i18n import Translator, load_texts
from app.platform.secrets import SecretRegistry, SecretsReader
from app.platform.system import read_banner
from conftest import settings_with, shipped_definition

ROOT = Path(__file__).resolve().parents[3]
TEXTS = load_texts(ROOT / "config" / "frontend" / "i18n")
T = Translator(TEXTS, "en")


def _app(calls: list[str]) -> Application:
    from app.catalog.commands import COMMANDS  # noqa: PLC0415 - keeps the test's imports short

    def health() -> HealthReport:
        calls.append("health")
        return HealthReport((CheckResult("config_volume", healthy=True),))

    return Application(
        program=ProgramInfo("myprog", "1.2.3", "3.14.8", "x86_64"),
        paths=AppPaths.container(),
        settings=settings_with(
            LogSettings("info", False, 1, 1, 30, 365), UiSettings("en", "system")
        ),
        translator=T,
        commands=COMMANDS,
        actions={"health": health},
        sessions={},
        config_sources=(),
        definition=shipped_definition(),
        secrets=SecretsReader(Path("/run/secrets"), {}, SecretRegistry()),
    )


class Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


def _shell(lines: str) -> tuple[int, str, str, list[str]]:
    calls: list[str] = []
    stdout, stderr = io.StringIO(), io.StringIO()
    code = run_shell(_app(calls), Terminal(io.StringIO(lines), stdout, stderr))
    return code, stdout.getvalue(), stderr.getvalue(), calls


def test_an_import_names_every_change_and_every_value_left_out() -> None:
    report = SettingsImport(
        Path("/data/exports/nas.xml"),
        2,
        (ChangedValue(StoredValue("role", "user", "ui.theme", "dark"), "system"),),
        (SkippedValue(StoredValue("user", "ada", "ui.language", "de"), "account_unknown"),),
        changed=False,
    )
    assert render.render_import(report, T) == [
        "Would take over 2 values from /data/exports/nas.xml.",
        "  role user ui.theme: system → dark",
        "  left out: user ada ui.language (account_unknown)",
    ]


def test_the_audit_log_names_who_did_what_and_every_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TZ", "UTC")
    at = datetime(2026, 11, 3, 18, 5, tzinfo=UTC)
    changes = (
        Change("log.level", "info", "debug"),
        Change("schedule nightly when", None, "@daily"),
    )
    entries = (
        AuditRecord(
            2, at, "anna", "web", "set", {"key": "log.level", "reset": False}, 0, None, changes
        ),
        AuditRecord(1, at, None, "cli", "del_user", {"name": "ben"}, 5, "account_unknown", ()),
    )
    assert render_audit_list(AuditList(entries), T) == [
        "2026-11-03 18:05  anna  web  set key=log.level  done",
        "    log.level: info → debug",
        "    schedule nightly when: (none) → @daily",
        "2026-11-03 18:05  terminal  cli  del user name=ben  failed with 5 account_unknown",
    ]
    assert render_audit_list(AuditList(()), T) == ["The audit log is empty."]


def test_the_metrics_show_milliseconds_and_the_layout_shift_score() -> None:
    series = (
        MetricSeries("request", {"route": "api/v1/status", "method": "GET"}, 4, 10.0, 6.25),
        MetricSeries("web_vital", {"name": "CLS", "rating": "good"}, 2, 0.05, 0.04),
    )
    assert render_metric_list(MetricList(series), T) == [
        "request  route=api/v1/status method=GET  4 times, average 2.5 ms, largest 6.2 ms",
        "web_vital  name=CLS rating=good  2 times, average 0.025, largest 0.040",
    ]
    assert render_metric_list(MetricList(()), T) == ["Nothing was counted yet."]


def test_the_shell_runs_commands_until_exit() -> None:
    code, out, err, calls = _shell("health\n\nhealth --json\nexit\nhealth\n")
    assert code == ExitCode.SUCCESS
    assert calls == ["health", "health"]
    assert err.count("myprog> ") == 4
    assert out.startswith("healthy\n{")
    assert json.loads(out.removeprefix("healthy\n"))["healthy"] is True
    assert err.startswith("myprog 1.2.3 shell.")


def test_the_shell_greets_a_person_at_a_terminal_with_the_banner() -> None:
    """CLI-09: the banner above the welcome, on stderr with the prompts; never for a pipe."""
    stdout, stderr = Tty(), io.StringIO()
    run_shell(_app([]), Terminal(io.StringIO("exit\n"), stdout, stderr))
    assert stderr.getvalue().startswith(f"{read_banner()}\n\nmyprog 1.2.3 shell.")
    assert stdout.getvalue() == ""
    assert read_banner() not in _shell("exit\n")[2]


def test_the_end_of_input_ends_the_shell() -> None:
    code, _, err, calls = _shell("health\n")
    assert (code, calls) == (ExitCode.SUCCESS, ["health"])
    assert err.endswith("myprog> \n")


@pytest.mark.parametrize(("line", "hint"), [("HEALTH", "health"), ("Status --json", "status")])
def test_uppercase_gets_a_hint_instead_of_an_alias(line: str, hint: str) -> None:
    _, _, err, calls = _shell(f"{line}\nexit\n")
    assert f"Commands are lowercase: {hint}\n" in err
    assert calls == []


def test_sessions_and_broken_quotes_are_refused() -> None:
    _, _, err, calls = _shell('shell\nhealth "open\nexit\n')
    assert "shell does not work inside the shell." in err
    assert "A quotation mark is not closed." in err
    assert calls == []


def test_cls_clears_the_screen() -> None:
    _, out, err, _ = _shell("cls\nexit\n")
    assert "\x1b[H\x1b[2J" in err
    assert out == ""


def test_settings_show_their_source() -> None:
    view = SettingsView(
        (
            SettingEntry("log.level", "debug", "info", Source.SYSTEM),
            SettingEntry("ui.language", "en", "en", Source.DEFAULT),
            SettingEntry("log.files", "true", "false", Source.ENVIRONMENT),
        ),
        changed=True,
        version=1,
    )
    assert render.render_settings(view, T) == [
        "log.level    debug  (stored for the program; default: info)",
        "ui.language  en",
        "log.files    true  "
        "(from an environment variable, which wins over a stored value; default: false)",
        "Saved.",
    ]


SERVING = ServerStatus(
    running=True,
    cores=3,
    quota="250000 100000",
    workers=2,
    workers_by_cores=3,
    threads_limit=32,
    threads=41,
    stage=2,
    memory_used=900_000_000,
    memory_limit=1_000_000_000,
    memory_pressure=12.5,
)


HOUR = datetime(2026, 10, 29, 12, tzinfo=UTC)
BUSY_DAY = LastDay(
    minutes=812,
    memory_peak=63.2,
    stage_peak=1,
    jobs_peak=3,
    requests=12_400,
    jobs=(JobHour(HOUR, finished=40, failed=1), JobHour(HOUR, failed=1, stopped=1)),
)
QUIET_DAY = LastDay(0, None, None, 0, 0, ())


def test_status_lists_the_volumes() -> None:
    report = StatusReport(
        "myprog",
        "1.2.3",
        "3.14.8",
        "aarch64",
        "en",
        log_files=True,
        volumes=(
            VolumeStatus("config", Path("/config"), 2_500_000, writable=True),
            VolumeStatus("data", Path("/data"), None, writable=False),
        ),
        same_device=True,
        server=SERVING,
        data=(DataPart("core.sqlite", 2_000_000), DataPart("logs", 500_000)),
        last_day=BUSY_DAY,
        backup_key="3f2a 91bc",
    )
    assert render.render_status(report, T) == [
        "myprog 1.2.3",
        "Python 3.14.8 on aarch64",
        "Language: en",
        "Log files: on (/config/logs)",
        "Volume config at /config: 2.5 MB free, writable",
        "Volume data at /data: ? free, NOT writable",
        "Warning: /data is on the same disk as /config; a failing disk takes the backups with it.",
        "Backup signing key: 3f2a 91bc (note it down: after the loss of /config a restore asks "
        "for it)",
        "/config holds 2.5 MB: core.sqlite 2.0 MB, logs 500.0 KB",
        "Cores: 3 (CPU quota: 250000 100000)",
        "Web: 2 of 3 workers, up to 32 threads each, 41 threads now",
        "Memory: 900.0 MB of 1.0 GB in use, pressure 12.5 %",
        "Memory emergency mode: stage 2",
        "Last 24 hours: 812 minutes measured, memory at most 63.2 %, emergency mode at most "
        "stage 1, at most 3 jobs at once, 12400 requests",
        "Jobs ended in the last 24 hours: 40 finished, 2 failed, 1 stopped",
    ]


# aquarium:begin block external-db
def test_status_names_the_external_database_and_whether_it_answers() -> None:
    report = StatusReport(
        "myprog", "1.2.3", "3.14.8", "aarch64", "en", False, (), False, SERVING, (), QUIET_DAY, None
    )
    connections = (
        ConnectionStatus("external_db", None, configured=False, reachable=None, seconds=None),
        ConnectionStatus("external_db", "app on db:5432", True, reachable=True, seconds=0.0042),
        ConnectionStatus("external_db", "app on db:5432", True, reachable=False, seconds=None),
    )
    lines = render.render_status(replace(report, connections=connections), T)
    assert [line for line in lines if line.startswith("External database")] == [
        "External database: none set up",
        "External database app on db:5432: reachable, answered in 4 ms",
        "External database app on db:5432: NOT reachable; only the commands that need it fail",
    ]


# aquarium:end block external-db
def test_status_without_serve_shows_what_the_cores_allow() -> None:
    server = replace(
        SERVING,
        running=False,
        quota=None,
        workers=None,
        threads=None,
        stage=None,
        memory_used=None,
    )
    report = StatusReport(
        "myprog", "1.2.3", "3.14.8", "aarch64", "en", False, (), False, server, (), QUIET_DAY, None
    )
    assert render.render_status(report, T)[-4:] == [
        "Cores: 3 (CPU quota: none)",
        "Web: serve does not run (3 workers by the cores)",
        "Last 24 hours: nothing measured; serve measures once a minute while it runs",
        "Jobs ended in the last 24 hours: 0 finished, 0 failed, 0 stopped",
    ]
