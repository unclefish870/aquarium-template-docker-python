"""The interactive shell (CLI-09) and the human output of the results."""

import io
import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.entrypoints.application import Application, Terminal
from app.entrypoints.cli import render
from app.entrypoints.shell.shell import run_shell
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import LogSettings, Source, UiSettings
from app.modules.system import (
    CheckResult,
    DataPart,
    HealthReport,
    ServerStatus,
    SettingEntry,
    SettingsView,
    StatusReport,
    VolumeStatus,
)
from app.platform.i18n import Translator, load_texts
from app.platform.secrets import SecretRegistry, SecretsReader
from conftest import settings_with

ROOT = Path(__file__).resolve().parents[3]
TEXTS = load_texts(ROOT / "config" / "frontend" / "i18n")
T = Translator(TEXTS, "en")


def _app(calls: list[str]) -> Application:
    from app.catalog.commands import COMMANDS  # noqa: PLC0415 - keeps the test's imports short

    def health() -> HealthReport:
        calls.append("health")
        return HealthReport((CheckResult("data_volume", healthy=True),))

    return Application(
        program=ProgramInfo("myprog", "1.2.3", "3.14.8", "x86_64"),
        paths=AppPaths.container(),
        settings=settings_with(LogSettings("info", False, 1, 1, 30, 365), UiSettings("en")),
        translator=T,
        commands=COMMANDS,
        actions={"health": health},
        sessions={},
        config_sources=(),
        secrets=SecretsReader(Path("/run/secrets"), {}, SecretRegistry()),
    )


def _shell(lines: str) -> tuple[int, str, str, list[str]]:
    calls: list[str] = []
    stdout, stderr = io.StringIO(), io.StringIO()
    code = run_shell(_app(calls), Terminal(io.StringIO(lines), stdout, stderr))
    return code, stdout.getvalue(), stderr.getvalue(), calls


def test_the_shell_runs_commands_until_exit() -> None:
    code, out, err, calls = _shell("health\n\nhealth --json\nexit\nhealth\n")
    assert code == ExitCode.SUCCESS
    assert calls == ["health", "health"]
    assert err.count("myprog> ") == 4
    assert out.startswith("healthy\n{")
    assert json.loads(out.removeprefix("healthy\n"))["healthy"] is True
    assert err.startswith("myprog 1.2.3 shell.")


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
            SettingEntry("log.level", "debug", "info", Source.USER),
            SettingEntry("ui.language", "en", "en", Source.DEFAULT),
            SettingEntry("log.files", "true", "false", Source.ENVIRONMENT),
        ),
        changed=True,
        version=1,
    )
    assert render.render_settings(view, T) == [
        "log.level    debug  (stored; default: info)",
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


def test_status_lists_the_volumes() -> None:
    report = StatusReport(
        "myprog",
        "1.2.3",
        "3.14.8",
        "aarch64",
        "en",
        log_files=True,
        volumes=(
            VolumeStatus("data", Path("/data"), 2_500_000, writable=True),
            VolumeStatus("backups", Path("/backups"), None, writable=False),
        ),
        same_device=True,
        server=SERVING,
        data=(DataPart("program.sqlite", 2_000_000), DataPart("logs", 500_000)),
    )
    assert render.render_status(report, T) == [
        "myprog 1.2.3",
        "Python 3.14.8 on aarch64",
        "Language: en",
        "Log files: on (/data/logs)",
        "Volume data at /data: 2.5 MB free, writable",
        "Volume backups at /backups: ? free, NOT writable",
        "Warning: /backups is on the same disk as /data; a failing disk takes the backups with it.",
        "/data holds 2.5 MB: program.sqlite 2.0 MB, logs 500.0 KB",
        "Cores: 3 (CPU quota: 250000 100000)",
        "Web: 2 of 3 workers, up to 32 threads each, 41 threads now",
        "Memory: 900.0 MB of 1.0 GB in use, pressure 12.5 %",
        "Memory emergency mode: stage 2",
    ]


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
        "myprog", "1.2.3", "3.14.8", "aarch64", "en", False, (), False, server, ()
    )
    assert render.render_status(report, T)[-2:] == [
        "Cores: 3 (CPU quota: none)",
        "Web: serve does not run (3 workers by the cores)",
    ]
