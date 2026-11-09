"""The wired program with its real adapters on temporary volumes (QUA-09)."""

import json
import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import Run

type Cli = Callable[..., Run]


def test_settings_persist_between_calls(cli: Cli, paths: AppPaths) -> None:
    assert cli("set", "ui.language", "de").code == ExitCode.SUCCESS
    assert "Sprache: de" in cli("status").stdout
    with closing(sqlite3.connect(paths.core_db)) as connection:
        stored = connection.execute("SELECT scope, subject, key, value FROM setting").fetchall()
    assert stored == [("system", "", "ui.language", "de")]
    assert cli("set", "ui.language", "--reset").code == ExitCode.SUCCESS
    assert "Language: en" in cli("status").stdout


def test_settings_go_out_as_a_document_and_come_back(cli: Cli, paths: AppPaths) -> None:
    assert cli("set", "ui.language", "de").code == ExitCode.SUCCESS
    exported = cli("export", "setting", "--name", "nas.xml")
    assert exported.code == ExitCode.SUCCESS, exported.stderr
    assert (paths.data / "exports" / "nas.xml").is_file()
    assert cli("set", "ui.language", "--reset").code == ExitCode.SUCCESS
    asked = cli("import", "setting", "nas.xml")  # no terminal: asks first, refuses (CLI-07)
    assert asked.code == ExitCode.USAGE
    imported = cli("import", "setting", "nas.xml", "--yes")
    assert imported.code == ExitCode.SUCCESS, imported.stderr
    assert "Sprache: de" in cli("status").stdout


def test_the_environment_overrides_a_stored_level(cli: Cli) -> None:
    cli("set", "log.level", "debug")
    entries = json.loads(cli("set", "log.level", "--json", environ={"LOG_LEVEL": "error"}).stdout)[
        "entries"
    ]
    assert entries == [
        {"key": "log.level", "value": "error", "default": "info", "source": "environment"}
    ]


def test_an_invalid_environment_value_stops_the_start(cli: Cli) -> None:
    run = cli("status", environ={"LOG_LEVEL": "loud"})
    assert run.code == ExitCode.CONFIGURATION
    assert "loud is no valid value for log.level" in run.stderr


def test_health_fails_when_the_config_volume_is_not_writable(cli: Cli, paths: AppPaths) -> None:
    assert cli("health").stdout == "healthy\n"
    paths.config.chmod(0o500)
    try:
        run = cli("health", "--json")
    finally:
        paths.config.chmod(0o700)
    assert run.code == ExitCode.UNEXPECTED
    # `health` skips the start's volume check, which Docker would run every half minute, and checks
    # the folder itself (CTR-10, CTR-13).
    assert json.loads(run.stdout)["checks"][0] == {
        "name": "config_volume",
        "healthy": False,
        "required": True,
    }


def test_health_fails_when_the_data_volume_drops_out(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    marker = paths.data / ".aquarium"
    identity = marker.read_bytes()
    marker.unlink()  # as when the NAS share is no longer mounted
    try:
        run = cli("health", "--json")
    finally:
        marker.write_bytes(identity)
    assert run.code == ExitCode.UNEXPECTED
    assert {"name": "data_volume", "healthy": False, "required": True} in json.loads(run.stdout)[
        "checks"
    ]
    assert cli("health").stdout == "healthy\n"


def test_a_stored_value_the_definition_refuses_does_not_stop_the_program(
    cli: Cli, paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    with closing(sqlite3.connect(paths.core_db)) as connection, connection:
        connection.execute("INSERT INTO setting VALUES ('system', '', 'log.level', 'loud')")
    assert cli("status").code == ExitCode.SUCCESS
    ignored = [vars(r) for r in events.records if r.msg is Event.SETTINGS_KEY_IGNORED]
    assert [(r["key"], r["reason"]) for r in ignored] == [("log.level", "setting_invalid")]


def test_log_files_are_written_when_switched_on(cli: Cli, paths: AppPaths) -> None:
    cli("set", "log.files", "true")
    run = cli("set", "log.levl", "debug")
    assert run.code == ExitCode.CONFIGURATION
    app_log = (paths.logs / "app.log").read_text(encoding="utf-8")
    assert "event=command_rejected error=setting_unknown key=log.levl" in app_log
    assert "event=run_finished exit_code=3" in app_log


def test_health_on_a_fresh_unwritable_volume_is_unhealthy(cli: Cli, paths: AppPaths) -> None:
    paths.config.chmod(0o500)
    try:
        run = cli("health")
    finally:
        paths.config.chmod(0o700)
    assert run.code == ExitCode.UNEXPECTED
    assert run.stdout == "unhealthy: config_volume\n"


def test_help_and_version_work_without_a_writable_volume(cli: Cli, paths: AppPaths) -> None:
    paths.config.chmod(0o500)
    try:
        version, help_text = cli("--version"), cli("--help")
    finally:
        paths.config.chmod(0o700)
    assert (version.code, help_text.code) == (ExitCode.SUCCESS, ExitCode.SUCCESS)
    assert not paths.core_db.exists()


def test_unwritable_log_files_do_not_lock_the_user_out(cli: Cli, paths: AppPaths) -> None:
    cli("set", "log.files", "true")
    paths.logs.write_text("a file where the log folder should be", encoding="utf-8")
    run = cli("set", "log.files", "false")
    assert run.code == ExitCode.SUCCESS
    assert cli("status").code == ExitCode.SUCCESS


def test_a_secret_read_through_the_program_is_masked_in_the_log(
    paths: AppPaths, capfd: pytest.CaptureFixture[str]
) -> None:
    (paths.secrets / "api_token").write_text("hunter2-secret\n", encoding="utf-8")
    app = Bootstrap(paths, {}).start(StartOptions(None, logging.INFO))
    assert app.secrets.read("api_token") == "hunter2-secret"
    logging.getLogger("app.test").info(Event.RUN_STARTED, extra={"arguments": "x hunter2-secret"})
    err = capfd.readouterr().err
    assert "hunter2-secret" not in err
    assert 'arguments="x ***"' in err


def test_unknown_setting_keys_are_named_as_unknown(cli: Cli) -> None:
    run = cli("set", "log.levl")
    assert run.code == ExitCode.CONFIGURATION
    assert "There is no setting log.levl." in run.stderr
