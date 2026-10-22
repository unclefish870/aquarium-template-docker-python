"""Backup and restore through the wired program (building block `backup`, BAK-09)."""

import io
import json
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Terminal
from app.entrypoints.cli.run import main
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.platform import locks  # aquarium:block jobs
from conftest import ROOT, Run

type Cli = Callable[..., Run]
MOMENT = "2026-10-22T09:30:00+00:00"


def _note(paths: AppPaths, text: str) -> None:
    """A database of the test's own: every SQLite file on /data is backed up (BAK-02)."""
    with closing(sqlite3.connect(paths.data / "notes.sqlite")) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS note (text TEXT)")
        connection.execute("INSERT INTO note VALUES (?)", (text,))


def _notes(paths: AppPaths) -> list[str]:
    with closing(sqlite3.connect(paths.data / "notes.sqlite")) as connection, connection:
        return [row[0] for row in connection.execute("SELECT text FROM note ORDER BY rowid")]


def test_backup_and_restore_bring_back_the_same_state(cli: Cli, paths: AppPaths) -> None:
    assert cli("set", "ui.language", "de").code == ExitCode.SUCCESS
    _note(paths, "before")
    made = json.loads(cli("backup", "--json").stdout)
    assert made["created"]
    name = made["name"]
    assert json.loads(cli("dir", "backup", "--json").stdout)["backups"][0]["name"] == name
    assert cli("verify", name).code == ExitCode.SUCCESS
    _note(paths, "after")
    cli("set", "ui.language", "en")
    preview = cli("restore", name, "--dry-run")
    assert preview.code == ExitCode.SUCCESS
    assert "notes.sqlite" in preview.stdout
    run = cli("restore", name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert _notes(paths) == ["before"]
    assert "Sprache: de" in cli("status").stdout
    assert len(list(paths.backups.glob("*.tar.gz"))) == 2  # the backup and the safety backup


def test_restore_asks_and_refuses_without_a_terminal(cli: Cli) -> None:
    name = json.loads(cli("backup", "--json").stdout)["name"]
    run = cli("restore", name)
    assert run.code == ExitCode.USAGE
    assert "--yes" in run.stderr


def test_a_damaged_backup_fails_verification(cli: Cli, paths: AppPaths) -> None:
    name = json.loads(cli("backup", "--json").stdout)["name"]
    archive = paths.backups / name
    archive.write_bytes(archive.read_bytes()[:-60])
    run = cli("verify", name)
    assert run.code == ExitCode.INPUT
    assert "is damaged" in run.stdout


def test_an_unknown_backup_is_reported(cli: Cli) -> None:
    run = cli("verify", "myprog-1.0.0-backup-2026-01-01T00-00-00Z.tar.gz")
    assert run.code == ExitCode.INPUT
    assert "There is no backup" in run.stderr


# aquarium:begin block jobs
def test_restore_is_refused_while_a_job_runs(cli: Cli, paths: AppPaths) -> None:
    cli("status")  # migrates the user database
    name = json.loads(cli("backup", "--json").stdout)["name"]
    with closing(sqlite3.connect(paths.user_db)) as connection, connection:
        connection.execute(
            "INSERT INTO job (id, task, arguments, status, created, updated) "
            "VALUES (5, 'checksum', '{}', 'running', ?, ?)",
            (MOMENT, MOMENT),
        )
    with locks.held(paths.locks / "job-5.lock"):
        run = cli("restore", name, "--yes")
    assert run.code == ExitCode.BLOCKED
    assert "jobs are running (5)" in run.stderr


# aquarium:end block jobs


@pytest.fixture
def program(tmp_path: Path) -> AppPaths:
    """A copy of the program whose migrations a test can extend."""
    folder = tmp_path / "app"
    for name in ("config", "data"):
        shutil.copytree(ROOT / name, folder / name, ignore=shutil.ignore_patterns("*.sqlite"))
    shutil.copy(ROOT / "pyproject.toml", folder)
    (folder / ".git").mkdir()
    for name in ("data", "backups", "secrets"):
        (tmp_path / name).mkdir()
    return AppPaths(folder, tmp_path / "data", tmp_path / "backups", tmp_path / "secrets")


def _run(paths: AppPaths, *argv: str) -> Run:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = main(list(argv), Bootstrap(paths, {}), Terminal(io.StringIO(), stdout, stderr))
    return Run(code, stdout.getvalue(), stderr.getvalue())


def test_a_backup_is_made_before_a_migration(
    program: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert list(program.backups.iterdir()) == []  # a new database needs no backup
    (program.migrations / "user" / "0009_tag.sql").write_text(
        "CREATE TABLE tag (name TEXT);\n", encoding="utf-8"
    )
    assert _run(program, "status").code == ExitCode.SUCCESS
    (archive,) = program.backups.iterdir()
    created = next(r for r in events.records if r.msg is Event.BACKUP_CREATED)
    assert vars(created)["reason"] == "migration"
    old = json.loads(_run(program, "restore", archive.name, "--dry-run", "--json").stdout)
    assert old["restored"] is False
    run = _run(program, "restore", archive.name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    with closing(sqlite3.connect(program.user_db)) as connection:  # migrated after the restore
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 9


# aquarium:begin block user-db
def _update(program: AppPaths) -> Path:
    """A program version with one more migration."""
    step = program.migrations / "user" / "0009_tag.sql"
    step.write_text("CREATE TABLE tag (name TEXT);\n", encoding="utf-8")
    return step


def test_a_backup_from_a_newer_version_is_refused(program: AppPaths) -> None:
    step = _update(program)
    assert _run(program, "status").code == ExitCode.SUCCESS
    name = json.loads(_run(program, "backup", "--json").stdout)["name"]
    step.unlink()  # back to the older program, with the newer database
    assert _run(program, "status").code == ExitCode.VERSION
    run = _run(program, "restore", name, "--yes")
    assert run.code == ExitCode.VERSION
    assert "newer program version" in run.stderr


def test_after_a_failed_update_the_older_program_rolls_back(program: AppPaths) -> None:
    """REL-09: the backup before the migration brings the older program back to work."""
    assert _run(program, "status").code == ExitCode.SUCCESS
    _run(program, "set", "ui.language", "de")
    step = _update(program)
    assert _run(program, "status").code == ExitCode.SUCCESS  # migrates, after a backup
    step.unlink()  # the update is taken back: the older program with the newer database
    listing = _run(program, "dir", "backup", "--json")
    assert listing.code == ExitCode.SUCCESS, listing.stderr
    (before,) = [b["name"] for b in json.loads(listing.stdout)["backups"]]
    run = _run(program, "restore", before, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    status = _run(program, "status")
    assert status.code == ExitCode.SUCCESS
    assert "Sprache: de" in status.stdout


# aquarium:end block user-db
def test_an_invalid_schedule_time_stops_the_start(program: AppPaths) -> None:
    config = program.config / "backend" / "app_config.yaml"
    config.write_text(
        config.read_text(encoding="utf-8").replace('time: "03:00"', 'time: "3 Uhr"'),
        encoding="utf-8",
    )
    run = _run(program, "status")
    assert run.code == ExitCode.CONFIGURATION
    assert "backup.schedule.time" in run.stderr
