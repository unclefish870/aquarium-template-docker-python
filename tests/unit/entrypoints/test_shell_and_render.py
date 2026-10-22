"""The interactive shell (CLI-09) and the human output of the results."""

import io
import json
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
    HealthReport,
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
        settings=settings_with(LogSettings("info", False, 1, 1), UiSettings("en")),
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
    )
    assert render.render_settings(view, T) == [
        "log.level    debug  (stored; default: info)",
        "ui.language  en",
        "log.files    true  "
        "(from an environment variable, which wins over a stored value; default: false)",
        "Saved.",
    ]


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
    )
    assert render.render_status(report, T) == [
        "myprog 1.2.3",
        "Python 3.14.8 on aarch64",
        "Language: en",
        "Log files: on (/data/logs)",
        "Volume data at /data: 2.5 MB free, writable",
        "Volume backups at /backups: ? free, NOT writable",
        "Warning: /backups is on the same disk as /data; a failing disk takes the backups with it.",
    ]
