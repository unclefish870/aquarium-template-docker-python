"""Backup and restore through the wired program (building block `backup`, BAK-09)."""

import io
import json
import re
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
from app.platform import locks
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


def test_restore_brings_back_an_empty_data_volume(cli: Cli, paths: AppPaths) -> None:
    """BAK-04: a new computer or a lost /data, next to the storage with the backups."""
    assert cli("set", "log.level", "debug").code == ExitCode.SUCCESS
    name = json.loads(cli("backup", "--json").stdout)["name"]
    shutil.rmtree(paths.data)
    paths.data.mkdir()
    run = cli("restore", name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert paths.storage_record.read_text(encoding="utf-8") == (
        paths.storage / ".aquarium"
    ).read_text(encoding="utf-8")
    assert "debug" in cli("set", "log.level").stdout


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


def test_restore_is_refused_while_a_job_runs(cli: Cli, paths: AppPaths) -> None:
    cli("status")  # migrates the program database
    name = json.loads(cli("backup", "--json").stdout)["name"]
    with closing(sqlite3.connect(paths.program_db)) as connection, connection:
        connection.execute(
            "INSERT INTO job (id, command, task, arguments, way, status, created, updated) "
            "VALUES (5, 'run_scan', 'scan', '{}', 'cli', 'running', ?, ?)",
            (MOMENT, MOMENT),
        )
    with locks.held(paths.locks / "job-5.lock"):
        run = cli("restore", name, "--yes")
    assert run.code == ExitCode.BLOCKED
    assert "jobs are running (5)" in run.stderr


@pytest.fixture
def program(tmp_path: Path) -> AppPaths:
    """A copy of the program whose migrations a test can extend."""
    folder = tmp_path / "app"
    for name in ("config", "data"):
        shutil.copytree(ROOT / name, folder / name, ignore=shutil.ignore_patterns("*.sqlite"))
    shutil.copy(ROOT / "pyproject.toml", folder)
    (folder / ".git").mkdir()
    for name in ("data", "storage", "secrets"):
        (tmp_path / name).mkdir()
    return AppPaths(folder, tmp_path / "data", tmp_path / "storage", tmp_path / "secrets")


def _run(paths: AppPaths, *argv: str) -> Run:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = main(list(argv), Bootstrap(paths, {}), Terminal(io.StringIO(), stdout, stderr))
    return Run(code, stdout.getvalue(), stderr.getvalue())


def test_a_backup_is_made_before_a_migration(
    program: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert list(program.backups.glob("*.tar.gz")) == []  # a new database needs no backup
    _update(program)
    assert _run(program, "status").code == ExitCode.SUCCESS
    (archive,) = program.backups.glob("*.tar.gz")
    created = next(r for r in events.records if r.msg is Event.BACKUP_CREATED)
    assert vars(created)["reason"] == "migration"
    old = json.loads(_run(program, "restore", archive.name, "--dry-run", "--json").stdout)
    assert old["restored"] is False
    run = _run(program, "restore", archive.name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    with closing(sqlite3.connect(program.program_db)) as connection:  # migrated after the restore
        assert connection.execute("PRAGMA user_version").fetchone()[0] == _NEXT


# The number of a migration one version later than this program.
_NEXT = len(list((ROOT / "data" / "migrations" / "program").glob("*.sql"))) + 1


def _update(program: AppPaths) -> Path:
    """A program version with one more migration."""
    step = program.migrations / "program" / f"{_NEXT:04d}_tag.sql"
    step.write_text("CREATE TABLE tag (name TEXT);\n", encoding="utf-8")
    return step


def _new_version(program: AppPaths, version: str = "99.0.0") -> None:
    """The program as the next release: another version in pyproject.toml."""
    path = program.program / "pyproject.toml"
    text = re.sub(
        r'^version = ".*"$', f'version = "{version}"', path.read_text(), count=1, flags=re.M
    )
    path.write_text(text, encoding="utf-8")


def _user_version(program: AppPaths) -> int:
    with closing(sqlite3.connect(program.program_db)) as connection:
        return int(connection.execute("PRAGMA user_version").fetchone()[0])


def test_a_new_version_backs_up_first_and_records_itself(
    program: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """DAT-04: the container never learns of an update; the version in /data tells it."""
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert program.program_version.read_text(encoding="utf-8") == "1.0.0\n"
    _new_version(program)
    _update(program)
    assert _run(program, "status").code == ExitCode.SUCCESS
    (archive,) = program.backups.glob("*.tar.gz")
    assert "-1.0.0-backup-" in archive.name  # named after the version of the data it holds
    listing = json.loads(_run(program, "dir", "backup", "--json").stdout)
    assert [b["version"] for b in listing["backups"]] == ["1.0.0"]
    reasons = [vars(r)["reason"] for r in events.records if r.msg is Event.BACKUP_CREATED]
    assert reasons == ["update"]  # no second backup for the migration
    assert _user_version(program) == _NEXT
    assert program.program_version.read_text(encoding="utf-8") == "99.0.0\n"
    assert not program.update.exists()
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert len(list(program.backups.glob("*.tar.gz"))) == 1  # the same version backs up nothing


def test_a_failed_update_leaves_the_data_as_it_was(program: AppPaths) -> None:
    assert _run(program, "status").code == ExitCode.SUCCESS
    before = _user_version(program)
    _new_version(program)
    step = program.migrations / "program" / f"{_NEXT:04d}_broken.sql"
    step.write_text("CREATE TABLE tag (name TEXT);\nINSERT INTO missing VALUES (1);\n")
    run = _run(program, "status")
    assert run.code == ExitCode.VERSION
    assert "version 1.0.0" in run.stderr
    assert _user_version(program) == before
    with closing(sqlite3.connect(program.program_db)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    assert "tag" not in tables
    assert program.program_version.read_text(encoding="utf-8") == "1.0.0\n"
    assert not program.update.exists()
    assert len(list(program.backups.glob("*.tar.gz"))) == 1  # the backup before the update stays
    step.unlink()
    _new_version(program, "1.0.0")  # nothing to do: the previous version again
    assert _run(program, "status").code == ExitCode.SUCCESS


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
