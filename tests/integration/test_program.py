"""The wired program with its real adapters on temporary volumes (QUA-09)."""

import io
import json
import logging
import platform
import subprocess
import sys
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.modules.system.adapters.document_tool_directory import GROUP
from app.platform.documents import group_file
from conftest import Run
from databases import live

type Cli = Callable[..., Run]


def test_the_program_imports_without_a_warning() -> None:
    """LOG-08: a package that warns on import writes a bare line into the container log on every
    start, past the structured log. An update that brings one, such as asyncssh 2.24.2 with
    cryptography 51 (DSA), waits for the package's fixed release."""
    source = Path(__file__).resolve().parents[2] / "src"
    command = [sys.executable, "-W", "error", "-c", "import app.bootstrap"]
    done = subprocess.run(  # noqa: S603 - fixed arguments
        command, cwd=source, capture_output=True, text=True, check=False
    )
    assert (done.returncode, done.stderr) == (0, "")


def test_settings_persist_between_calls(cli: Cli, paths: AppPaths) -> None:
    assert cli("set", "ui.theme", "dark").code == ExitCode.SUCCESS
    shown = json.loads(cli("set", "ui.theme", "--json").stdout)["entries"][0]
    assert shown["value"] == "dark"
    with closing(live(paths.core_db)) as connection:
        stored = connection.execute("SELECT scope, subject, key, value FROM setting").fetchall()
    assert stored == [("system", "", "ui.theme", "dark")]
    assert cli("set", "ui.theme", "--reset").code == ExitCode.SUCCESS
    assert json.loads(cli("set", "ui.theme", "--json").stdout)["entries"][0]["value"] == "system"


# aquarium:begin language de
def test_switching_to_german_changes_the_output_language(cli: Cli) -> None:
    assert cli("set", "ui.language", "de").code == ExitCode.SUCCESS
    assert "Sprache: de" in cli("status").stdout
    assert cli("set", "ui.language", "--reset").code == ExitCode.SUCCESS
    assert "Language: en" in cli("status").stdout


# aquarium:end language de


def test_settings_go_out_as_a_document_and_come_back(cli: Cli, paths: AppPaths) -> None:
    assert cli("set", "ui.theme", "dark").code == ExitCode.SUCCESS
    exported = cli("export", "setting", "--name", "nas.json")
    assert exported.code == ExitCode.SUCCESS, exported.stderr
    document = json.loads((paths.data / "exports" / "nas.json").read_text(encoding="utf-8"))
    assert (document["format"], document["version"]) == ("aquarium-settings", 1)
    assert document["system"]["ui.theme"] == "dark"
    assert cli("set", "ui.theme", "--reset").code == ExitCode.SUCCESS
    asked = cli("import", "setting", "nas.json")  # no terminal: asks first, refuses (CLI-07)
    assert asked.code == ExitCode.USAGE
    imported = cli("import", "setting", "nas.json", "--yes")
    assert imported.code == ExitCode.SUCCESS, imported.stderr
    assert json.loads(cli("set", "ui.theme", "--json").stdout)["entries"][0]["value"] == "dark"


def test_the_terminal_moves_the_preferences_of_an_account_through_stdout_and_stdin(
    cli: Cli,
) -> None:
    assert cli("new", "user", "anna", stdin="geheim-passwort-7\n").code == ExitCode.SUCCESS
    assert cli("set", "ui.theme", "dark", "--user", "anna").code == ExitCode.SUCCESS
    unnamed = cli("export", "preference")
    assert unnamed.code == ExitCode.USAGE, unnamed.stderr  # the terminal has no account
    exported = cli("export", "preference", "--user", "anna")
    assert exported.code == ExitCode.SUCCESS, exported.stderr
    document = json.loads(exported.stdout)
    assert document["users"]["anna"]["ui.theme"] == "dark"
    assert set(document) == {"format", "version", "program", "created", "users"}
    assert cli("set", "ui.theme", "--reset", "--user", "anna").code == ExitCode.SUCCESS

    def piped() -> io.TextIOWrapper:
        return io.TextIOWrapper(io.BytesIO(exported.stdout.encode()))

    asked = cli("import", "preference", "-", "--user", "anna", stdin=piped())
    assert asked.code == ExitCode.USAGE  # the standard input holds the file: --yes or --dry-run
    imported = cli("import", "preference", "-", "--user", "anna", "--yes", stdin=piped())
    assert imported.code == ExitCode.SUCCESS, imported.stderr
    shown = json.loads(cli("set", "ui.theme", "--user", "anna", "--json").stdout)
    assert shown["entries"][0]["value"] == "dark"


def test_the_start_records_the_system_profile_and_writes_only_what_changed(
    cli: Cli, paths: AppPaths
) -> None:
    """DAT-07: the record is a document below /config/documents; a start that finds the same
    leaves it."""
    assert cli("--version").code == ExitCode.SUCCESS
    assert cli("health").code == ExitCode.SUCCESS
    assert not _system(paths).exists()  # they read, they never record
    assert cli("status").code == ExitCode.SUCCESS
    system = json.loads(cli("status", "--json").stdout)["system"]
    assert (system["python"], system["architecture"]) == (
        platform.python_version(),
        platform.machine(),
    )
    assert system["django"][:1].isdigit()
    assert system["granian"][:1].isdigit()
    assert system["base_image"].startswith("debian:13-slim@sha256:")
    assert system["cores"] >= 1
    record = _system(paths).stat()
    shown = cli("status")
    assert f"Recorded at the start: Django {system['django']}, Granian" in shown.stdout
    after = _system(paths).stat()
    assert (after.st_ino, after.st_mtime_ns) == (record.st_ino, record.st_mtime_ns)


def _system(paths: AppPaths) -> Path:
    return group_file(paths.documents, GROUP)


def test_a_damaged_documents_file_does_not_stop_the_start(
    cli: Cli, paths: AppPaths, capfd: pytest.CaptureFixture[str]
) -> None:
    """DAT-07: the record cannot be written; the log says so and `status` shows none."""
    assert cli("status").code == ExitCode.SUCCESS
    _system(paths).write_text("{", encoding="utf-8")
    capfd.readouterr()
    run = cli("status")
    assert run.code == ExitCode.SUCCESS
    assert "event=tools_not_recorded error=documents_damaged" in capfd.readouterr().err
    assert "Tool directory: nothing recorded yet" in run.stdout
    assert _system(paths).read_text(encoding="utf-8") == "{"  # never thrown away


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
    # Every process checks the config volume at its start, `health` too (CTR-10, CTR-13, DAT-18).
    (check,) = json.loads(run.stdout)["checks"]
    assert (check["name"], check["healthy"]) == ("start", False)
    assert "cannot write in the config folder" in run.stderr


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
    with closing(live(paths.core_db)) as connection, connection:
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
    assert run.stdout == "unhealthy: start\n"
    assert "cannot write in the config folder" in run.stderr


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
