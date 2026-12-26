"""The interactive shell (CLI-09) and the human output of the results."""

import io
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.entrypoints.application import Application, Terminal
from app.entrypoints.cli import render
from app.entrypoints.cli.render_accounts import render_account
from app.entrypoints.cli.render_backup import render_restore
from app.entrypoints.cli.render_jobs import render_approved
from app.entrypoints.cli.render_records import render_audit_list, render_metric_list
from app.entrypoints.shell.shell import run_shell
from app.kernel.changes import Change
from app.kernel.databases import DatabaseCapabilities  # aquarium:block external-db
from app.kernel.exit_codes import ExitCode
from app.kernel.files import Reach, StorageCapabilities
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import LogSettings, Source
from app.modules.accounts import AccountReport
from app.modules.backup import RestoreReport
from app.modules.jobs import Counts, JobState, JobSummary
from app.modules.system import (
    AuditList,
    AuditRecord,
    ChangedValue,
    CheckResult,
    CleanupDue,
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
    SystemProfile,
    ToolEntry,
    ToolState,
    VolumeStatus,
)
from app.platform.i18n import Translator, load_texts
from app.platform.secrets import SecretRegistry, SecretsReader
from app.platform.system import read_banner
from conftest import settings_with, shipped_definition

ROOT = Path(__file__).resolve().parents[4]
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
        settings=settings_with(LogSettings("info", False, 1, 1, 30, 365, 100_000, 1_000_000), "en"),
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


def test_an_approved_job_the_worker_took_at_once_reads_as_approved() -> None:
    at = datetime(2026, 11, 3, 18, 5, tzinfo=UTC)
    for state in (JobState.QUEUED, JobState.RUNNING):
        job = JobSummary(3, "backup", None, state, at, at, Counts())
        assert render_approved(job, T) == [T.text("jobs.approved", job=3)]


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
    stdout, stderr = io.StringIO(), Tty()
    run_shell(_app([]), Terminal(io.StringIO("exit\n"), stdout, stderr, no_color=True))
    assert stderr.getvalue().startswith(f"{read_banner()}\n\nmyprog 1.2.3 shell.")
    assert stdout.getvalue() == ""
    assert read_banner() not in _shell("exit\n")[2]


def test_cls_shows_the_banner_again_at_a_terminal() -> None:
    """CLI-12: `cls` clears the screen and shows the banner, as the shell does at its start."""
    stderr = Tty()
    run_shell(_app([]), Terminal(io.StringIO("cls\nexit\n"), io.StringIO(), stderr, no_color=True))
    shown = stderr.getvalue()
    assert shown.count(read_banner()) == 2
    assert shown.index("\x1b[H\x1b[2J") > shown.index("shell.")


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
    workers_min=2,
    workers_by_cores=3,
    threads_limit=32,
    threads=41,
    stage=2,
    memory_used=900_000_000,
    memory_limit=1_000_000_000,
    memory_pressure=12.5,
    regulator="cpu_full",
    regulator_change="up",
    regulator_why="cpu",
    caches_used=40_000_000,
    caches_budget=60_000_000,
    # aquarium:begin part rack-cache
    rack_most=2_500_000_000,
    cache_tmpfs=5_000_000_000,
    # aquarium:end part rack-cache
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


SHARE = StorageCapabilities(
    Reach.SHARE,
    True,
    True,
    server_side_copy=False,
    range_reads=True,
    free_space=True,
    set_times=True,
)
EVERYTHING = replace(SHARE, reach=Reach.LOCAL, server_side_copy=True)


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
            VolumeStatus("data", Path("/data"), None, writable=False, files=SHARE),
            VolumeStatus("photos", Path("/mnt/p"), 1_000_000, writable=True, files=EVERYTHING),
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
        "\N{HEAVY CHECK MARK} volume config  READY      /config \N{MIDDLE DOT} 2.5 MB free",
        "\N{HEAVY BALLOT X} volume data    NOT READY  /data \N{MIDDLE DOT} missing "
        "\N{MIDDLE DOT} NOT writable \N{MIDDLE DOT} mounted share: folders, atomic rename, range "
        "reads, free space, file times",
        "\N{HEAVY CHECK MARK} volume photos  READY      /mnt/p \N{MIDDLE DOT} 1.0 MB free "
        "\N{MIDDLE DOT} local folder: folders, atomic rename, copy in place, range reads, "
        "free space, file times",
        "\N{HEAVY CHECK MARK} web            ONLINE     "
        "2 workers (2 to 3 by the load), up to 32 threads each, 41 threads now",
        "Warning: /data is on the same disk as /config; a failing disk takes the backups with it.",
        "Backup signing key: 3f2a 91bc (note it down: after the loss of /config a restore asks "
        "for it)",
        "/config holds 2.5 MB: core.sqlite 2.0 MB, logs 500.0 KB",
        "Tool directory: nothing recorded yet; the next start of the program records it",
        "Cores: 3 (CPU quota: 2.5 cores)",
        "Memory: 900.0 MB of 1.0 GB in use, pressure 12.5%",
        "Memory emergency mode: stage 2",
        "Capacity regulator: CPU full, no further web worker helps",
        "Last step of the capacity regulator: one more web worker (the web workers kept the CPU "
        "busy)",
        "Caches: 40.0 MB of 60.0 MB the memory regulator allows",
        "Cache ceiling: 5.0 GB (tmpfs), rack cache at most 2.5 GB",  # aquarium:part rack-cache
        "Last 24 hours: 812 minutes measured, memory at most 63.2%, emergency mode at most "
        "stage 1, at most 3 jobs at once, 12400 requests",
        "Jobs ended in the last 24 hours: 40 finished, 2 failed, 1 stopped",
    ]


def test_status_shows_what_the_start_recorded_of_the_system_and_the_tools() -> None:
    """DAT-07: the versions and the base image, then every tool with its state."""
    report = StatusReport(
        "myprog", "1.2.3", "3.14.8", "aarch64", "en", False, (), False, SERVING, (), QUIET_DAY, None
    )
    system = SystemProfile(
        "aarch64", 3, None, 1_000_000_000, "3.14.8", "6.0", "2.5", "debian:13-slim@sha256:ab12"
    )
    tools = (
        ToolEntry("exiftool", Path("/opt/tools/exiftool/exiftool"), ToolState.OK, "13.25", "ab"),
        ToolEntry("ffmpeg", Path("/usr/bin/ffmpeg"), ToolState.MISSING),
        ToolEntry("jq", Path("/usr/bin/jq"), ToolState.UNFIT, "1.5", "cd"),
        ToolEntry("magick", Path("/usr/bin/magick"), ToolState.FAILED, None, "ef"),
    )
    lines = render.render_status(replace(report, system=system, tools=tools), T)
    dot = "\N{MIDDLE DOT}"
    ok, bad = "\N{HEAVY CHECK MARK} ", "\N{HEAVY BALLOT X} "
    assert [line for line in lines if "tool " in line] == [
        f"{ok}tool exiftool  READY      13.25 at /opt/tools/exiftool/exiftool",
        f"{bad}tool ffmpeg    NOT READY  at /usr/bin/ffmpeg {dot} MISSING",
        f"{bad}tool jq        NOT READY  1.5 at /usr/bin/jq {dot} does NOT fit this program",
        f"{bad}tool magick    NOT READY  at /usr/bin/magick {dot} does NOT answer as expected",
    ]
    system_line = (
        "Recorded at the start: Django 6.0, Granian 2.5, base image debian:13-slim@sha256:ab12"
    )
    assert system_line in lines
    unnamed = render.render_status(replace(report, system=replace(system, base_image="")), T)
    assert "Recorded at the start: Django 6.0, Granian 2.5, base image not named" in unnamed


# aquarium:begin block external-db
def test_status_names_the_external_database_and_whether_it_answers() -> None:
    report = StatusReport(
        "myprog", "1.2.3", "3.14.8", "aarch64", "en", False, (), False, SERVING, (), QUIET_DAY, None
    )
    every = DatabaseCapabilities("sqlite", True, True, backup=True, alter_in_place=True)
    one = DatabaseCapabilities("sqlite", True, False, backup=False, alter_in_place=False)
    connections = (
        ConnectionStatus("external_db", None, configured=False, reachable=None, seconds=None),
        ConnectionStatus("external_db", "/db/app.sqlite", True, reachable=True, seconds=0.0042),
        ConnectionStatus("external_db", "/db/app.sqlite", True, reachable=False, seconds=None),
        ConnectionStatus("external_db", "/db/app.sqlite", True, True, 0.002, None, every),
        ConnectionStatus("external_db", "/db/app.sqlite", True, False, None, None, one),
    )
    lines = render.render_status(replace(report, connections=connections), T)
    dot = "\N{MIDDLE DOT}"
    assert [line for line in lines if "External database" in line] == [
        f"\N{HEAVY CHECK MARK} External database  ONLINE   /db/app.sqlite {dot} answered in 4 ms",
        "\N{HEAVY BALLOT X} External database  OFFLINE  "
        f"/db/app.sqlite {dot} only the commands that need it fail",
        f"\N{HEAVY CHECK MARK} External database  ONLINE   /db/app.sqlite {dot} answered in 2 ms "
        f"{dot} sqlite: transactional DDL, migration lock, backup, columns altered in place",
        "\N{HEAVY BALLOT X} External database  OFFLINE  "
        f"/db/app.sqlite {dot} only the commands that need it fail {dot} sqlite: transactional DDL",
        "External database: none set up",
    ]
    instance = ConnectionStatus(
        "station_b",
        "https://feed.example/",
        True,
        reachable=True,
        seconds=0.011,
        need="external_db",
    )
    rendered = render.render_status(replace(report, connections=(instance,)), T)
    assert any("station_b (External database)" in line and "11 ms" in line for line in rendered)
    halfway = replace(instance, name="external_db", restore_interrupted=True)
    rendered = render.render_status(replace(report, connections=(halfway,)), T)
    assert any("a restore of it ended halfway" in line for line in rendered)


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
        regulator=None,
        caches_used=None,
        caches_budget=None,
        rack_most=None,  # aquarium:part rack-cache
        cache_tmpfs=None,  # aquarium:part rack-cache
    )
    report = StatusReport(
        "myprog", "1.2.3", "3.14.8", "aarch64", "en", False, (), False, server, (), QUIET_DAY, None
    )
    lines = render.render_status(report, T)
    assert lines[-3:] == [
        "Cores: 3 (CPU quota: none)",
        "Last 24 hours: nothing measured; serve measures once a minute while it runs",
        "Jobs ended in the last 24 hours: 0 finished, 0 failed, 0 stopped",
    ]
    assert "  web  OFFLINE  serve does not run (2 to 3 workers by the load)" in lines[4]


def test_status_shows_no_placeholder_for_what_is_not_counted_or_measured_yet() -> None:
    """Right after the start: no threads counted, no entries of a cache countable, a day without
    a memory limit; what is missing stays out of the line, never a `?`."""
    server = replace(SERVING, threads=None)
    # aquarium:begin part rack-cache
    server = replace(server, cache_rack=8_000_000, cache_entries=None)
    # aquarium:end part rack-cache
    day = replace(BUSY_DAY, memory_peak=None, stage_peak=None)
    report = StatusReport(
        "myprog", "1.2.3", "3.14.8", "aarch64", "en", False, (), False, server, (), day, None
    )
    lines = render.render_status(report, T)
    assert not [line for line in lines if "?" in line]
    assert "2 workers (2 to 3 by the load), up to 32 threads each" in lines[4]
    assert "Rack cache: 8.0 MB in use" in lines  # aquarium:part rack-cache
    assert "Last 24 hours: 812 minutes measured, at most 3 jobs at once, 12400 requests" in lines
    # aquarium:begin part rack-cache
    counted = render.render_status(replace(report, server=replace(server, cache_entries=5)), T)
    assert "Rack cache: 8.0 MB in use, 5 entries" in counted
    one = render.render_status(replace(report, server=replace(server, cache_entries=1)), T)
    assert "Rack cache: 8.0 MB in use, 1 entry" in one
    # aquarium:end part rack-cache


def test_status_and_del_user_name_the_cleanups_of_deleted_accounts() -> None:
    """DAT-03: `del user` names the cleanups that run after it; `status` those still due."""
    report = StatusReport(
        "myprog", "1.2.3", "3.14.8", "aarch64", "en", False, (), False, SERVING, (), BUSY_DAY, None
    )
    due = (CleanupDue("ben", ("example.exclusions", "example.files")), CleanupDue(None, ("a",)))
    lines = render.render_status(replace(report, cleanups_due=due), T)
    assert (
        "Cleanup still due for the deleted user ben: example.exclusions, example.files;"
        " the worker runs it again until it ran."
    ) in lines
    assert (
        "Cleanup still due for a deleted user: a; the worker runs it again until it ran." in lines
    )
    assert not [line for line in render.render_status(report, T) if "Cleanup" in line]
    deleted = AccountReport("ben", "operate", changed=True, cleanups_due=("example.exclusions",))
    assert render_account(deleted, T, "deleted") == [
        "The user ben was deleted.",
        "Cleanup runs afterward: example.exclusions. One that fails stays due and shows in status"
        " until it ran.",
    ]
    assert render_account(replace(deleted, cleanups_due=()), T, "deleted") == [
        "The user ben was deleted."
    ]


def test_a_restore_preview_says_what_happens_to_the_external_database() -> None:
    """BAK-04: replaced, left as it is, or missing here, so that only /config comes back."""
    preview = RestoreReport(
        "aquarium-backup.tar.gz",
        "1.0.0",
        datetime(2026, 10, 19, tzinfo=UTC),
        ("core.sqlite",),
        (),
        None,
        False,
    )
    replaced = replace(
        preview, external=True, external_database="aquarium on db:5432", external_tables=("run",)
    )
    kept = replace(preview, external=True)
    missing = replace(preview, external=True, external_missing=True)
    lines = [render_restore(report, T)[-1] for report in (preview, replaced, kept, missing)]
    assert lines[0].startswith("It replaces or removes 0 files")
    assert lines[1].startswith("It replaces the external database aquarium on db:5432: 1 table")
    assert lines[2] == "It leaves the external database as it is (--internal-only)."
    assert lines[3].startswith("It holds the external database, but none is set up here")
    assert lines[3].endswith("A yes restores only the data on /config (--internal-only).")
