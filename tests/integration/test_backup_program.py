"""Backup and restore through the wired program (building block `backup`, BAK-09)."""

import io
import json
import re
import shutil
import sqlite3
import tomllib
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
from app.platform.django_setup import close_connections
from conftest import ROOT, Run, backup_members, backups_in, program_with, volumes_in
from databases import live
from next_version import TAG, NextVersion

type Cli = Callable[..., Run]
MOMENT = "2026-10-22T09:30:00+00:00"


def _note(paths: AppPaths, text: str) -> None:
    """A database of the test's own: every SQLite file on /config is backed up (BAK-02)."""
    with closing(sqlite3.connect(paths.config / "notes.sqlite")) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS note (text TEXT)")
        connection.execute("INSERT INTO note VALUES (?)", (text,))


def _notes(paths: AppPaths) -> list[str]:
    with closing(sqlite3.connect(paths.config / "notes.sqlite")) as connection, connection:
        return [row[0] for row in connection.execute("SELECT text FROM note ORDER BY rowid")]


def test_backup_and_restore_bring_back_the_same_state(cli: Cli, paths: AppPaths) -> None:
    assert cli("set", "ui.theme", "dark").code == ExitCode.SUCCESS
    _note(paths, "before")
    made = json.loads(cli("backup", "--json").stdout)
    assert made["created"]
    name = made["name"]
    assert json.loads(cli("dir", "backup", "--json").stdout)["backups"][0]["name"] == name
    assert cli("verify", name).code == ExitCode.SUCCESS
    _note(paths, "after")
    cli("set", "ui.theme", "system")
    preview = cli("restore", name, "--dry-run")
    assert preview.code == ExitCode.SUCCESS
    assert "notes.sqlite" in preview.stdout
    run = cli("restore", name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert _notes(paths) == ["before"]
    assert json.loads(cli("set", "ui.theme", "--json").stdout)["entries"][0]["value"] == "dark"
    assert len(backups_in(paths.backups)) == 2  # the backup and the safety backup


def test_a_backup_restores_from_the_standard_input_and_from_a_file_in_the_data_volume(
    cli: Cli, paths: AppPaths
) -> None:
    """A backup can be brought in from anywhere: piped in, or copied to /data by hand."""
    assert cli("set", "ui.theme", "dark").code == ExitCode.SUCCESS
    name = json.loads(cli("backup", "--json").stdout)["name"]
    archive = (paths.backups / name).read_bytes()
    (paths.backups / name).unlink()  # it may be gone from /data: the copy comes from elsewhere
    assert cli("set", "ui.theme", "system").code == ExitCode.SUCCESS
    asks = cli("restore", "-", stdin=io.TextIOWrapper(io.BytesIO(archive)))
    assert asks.code == ExitCode.USAGE
    assert "--yes" in asks.stderr
    piped = cli("restore", "-", "--yes", stdin=io.TextIOWrapper(io.BytesIO(archive)))
    assert piped.code == ExitCode.SUCCESS, piped.stderr
    assert json.loads(cli("set", "ui.theme", "--json").stdout)["entries"][0]["value"] == "dark"
    assert cli("set", "ui.theme", "system").code == ExitCode.SUCCESS
    copied = paths.data / "files" / "brought-by-hand.tar.gz"  # any name: the manifest names it
    copied.write_bytes(archive)
    run = cli("restore", "--from", str(copied), "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert json.loads(cli("set", "ui.theme", "--json").stdout)["entries"][0]["value"] == "dark"
    assert not [p for p in (paths.config / "inbox").iterdir() if p.is_file()]
    assert cli("restore", "--from", "/etc/passwd", "--yes").code == ExitCode.INPUT
    assert cli("restore", name, "--from", str(copied), "--yes").code == ExitCode.USAGE


def _versions(paths: AppPaths) -> dict[str, int]:
    with closing(live(paths.core_db)) as connection:
        return dict(connection.execute("SELECT name, value FROM version").fetchall())


def test_a_restore_makes_the_versions_jump(cli: Cli, paths: AppPaths) -> None:
    """DAT-18: the restored data counts from older numbers, which this data used for other
    values; a process that kept `settings` at that number would show the settings of before."""
    assert cli("set", "ui.theme", "dark").code == ExitCode.SUCCESS
    name = json.loads(cli("backup", "--json").stdout)["name"]
    assert cli("set", "ui.theme", "system").code == ExitCode.SUCCESS
    before = _versions(paths)
    assert cli("restore", name, "--yes").code == ExitCode.SUCCESS
    after = _versions(paths)
    assert all(after[kind] >= before[kind] + 2**32 for kind in before), (before, after)
    assert json.loads(cli("set", "ui.theme", "--json").stdout)["entries"][0]["value"] == "dark"


def test_a_backup_from_before_the_first_start_restores_to_new_data(cli: Cli) -> None:
    """BAK-04: such a backup holds no database; the restore creates a new one, also in a process
    that had the replaced one open."""
    name = json.loads(cli("backup", "--json").stdout)["name"]
    assert cli("set", "ui.theme", "dark").code == ExitCode.SUCCESS
    run = cli("restore", name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert json.loads(cli("set", "ui.theme", "--json").stdout)["entries"][0]["value"] == "system"


def test_restore_brings_back_an_empty_config_volume(cli: Cli, paths: AppPaths) -> None:
    """BAK-04: a new computer or a lost /config, next to the data volume with the backups.

    BAK-03 soft, the default: the new installation's new key asks nothing; it only warns.
    """
    assert cli("set", "log.level", "debug").code == ExitCode.SUCCESS
    name = json.loads(cli("backup", "--json").stdout)["name"]
    old = json.loads(cli("status", "--json").stdout)["backup_key"]
    shutil.rmtree(paths.config)
    paths.config.mkdir()
    run = cli("restore", name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert f"another key than this installation's signed it, fingerprint {old}" in run.stdout
    assert paths.data_record.read_text(encoding="utf-8") == (paths.data / ".aquarium").read_text(
        encoding="utf-8"
    )
    assert "debug" in cli("set", "log.level").stdout
    assert json.loads(cli("status", "--json").stdout)["backup_key"] != old  # the new key stays
    members = backup_members(paths.backups / name)
    assert "config/keys/backup_signing.key" not in members  # never in a backup


@pytest.mark.parametrize("name", ["core.sqlite", "program.sqlite"])
def test_restore_mends_a_damaged_database(cli: Cli, paths: AppPaths, name: str) -> None:
    """BAK-04: the commands a user needs then start without reading a database first."""
    assert cli("set", "ui.theme", "dark").code == ExitCode.SUCCESS
    backup = json.loads(cli("backup", "--json").stdout)["name"]
    close_connections()
    for left in paths.config.glob(f"{name}*"):
        left.unlink()
    (paths.config / name).write_bytes(b"not a database, really not" * 200)
    assert cli("verify", backup).code == ExitCode.SUCCESS
    run = cli("restore", backup, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert json.loads(cli("set", "ui.theme", "--json").stdout)["entries"][0]["value"] == "dark"


def test_strict_restores_another_keys_backup_once_its_fingerprint_is_confirmed(
    tmp_path: Path,
) -> None:
    """BAK-03 strict: the restore names the old key and how to confirm it, then restores."""
    paths = program_with(tmp_path, "signature: soft", "signature: strict")
    run = _cli(paths)
    name = json.loads(run("backup", "--json").stdout)["name"]
    noted = json.loads(run("status", "--json").stdout)["backup_key"]
    shutil.rmtree(paths.config)
    paths.config.mkdir()
    refused = run("restore", name, "--yes")
    assert refused.code == ExitCode.INPUT
    assert noted in refused.stderr
    assert f"--signed-by {noted.replace(' ', '')}" in refused.stderr
    restored = run("restore", name, "--yes", "--signed-by", noted.replace(" ", ":"))
    assert restored.code == ExitCode.SUCCESS, restored.stderr


def _cli(paths: AppPaths) -> Cli:
    def run(*argv: str) -> Run:
        stdout, stderr = io.StringIO(), io.StringIO()
        code = main(list(argv), Bootstrap(paths, {}), Terminal(io.StringIO(), stdout, stderr))
        return Run(code, stdout.getvalue(), stderr.getvalue())

    return run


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
    assert "is damaged" in run.stdout + run.stderr  # an encrypted one says so as an error


def test_an_unknown_backup_is_reported(cli: Cli) -> None:
    run = cli("verify", "myprog-1.0.0-backup-2026-01-01T00-00-00Z.tar.gz")
    assert run.code == ExitCode.INPUT
    assert "There is no backup" in run.stderr


def test_restore_is_refused_while_a_job_runs(cli: Cli, paths: AppPaths) -> None:
    cli("status")  # migrates the core database
    name = json.loads(cli("backup", "--json").stdout)["name"]
    with closing(live(paths.core_db)) as connection, connection:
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
    for name in ("config", "reference"):
        shutil.copytree(ROOT / name, folder / name, ignore=shutil.ignore_patterns("*.sqlite"))
    shutil.copy(ROOT / "pyproject.toml", folder)
    (folder / ".git").mkdir()
    return volumes_in(tmp_path, folder)


def _run(paths: AppPaths, *argv: str) -> Run:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = main(list(argv), Bootstrap(paths, {}), Terminal(io.StringIO(), stdout, stderr))
    return Run(code, stdout.getvalue(), stderr.getvalue())


def test_a_backup_is_made_before_a_migration(
    program: AppPaths, events: pytest.LogCaptureFixture, later: NextVersion
) -> None:
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert backups_in(program.backups) == []  # a new database needs no backup
    later.install()
    assert _run(program, "status").code == ExitCode.SUCCESS
    (archive,) = backups_in(program.backups)
    created = next(r for r in events.records if r.msg is Event.BACKUP_CREATED)
    assert vars(created)["reason"] == "migration"
    old = json.loads(_run(program, "restore", archive.name, "--dry-run", "--json").stdout)
    assert old["restored"] is False
    run = _run(program, "restore", archive.name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert TAG in _applied(program)  # migrated after the restore


def _applied(program: AppPaths) -> set[tuple[str, str]]:
    with closing(live(program.core_db)) as connection:
        return set(connection.execute("SELECT app, name FROM django_migrations").fetchall())


def _new_version(program: AppPaths, version: str = "99.0.0") -> None:
    """The program as the next release: another version in pyproject.toml."""
    path = program.program / "pyproject.toml"
    text = re.sub(
        r'^version = ".*"$', f'version = "{version}"', path.read_text(), count=1, flags=re.M
    )
    path.write_text(text, encoding="utf-8")


def test_a_new_version_backs_up_first_and_records_itself(
    program: AppPaths, events: pytest.LogCaptureFixture, later: NextVersion
) -> None:
    """DAT-04: the container never learns of an update; the version in /config tells it."""
    initial = str(
        tomllib.loads((program.program / "pyproject.toml").read_text(encoding="utf-8"))["project"][
            "version"
        ]
    )
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert program.program_version.read_text(encoding="utf-8") == f"{initial}\n"
    _new_version(program)
    later.install()
    assert _run(program, "status").code == ExitCode.SUCCESS
    (archive,) = backups_in(program.backups)
    assert f"-{initial}-backup-" in archive.name  # named after the version of the data it holds
    listing = json.loads(_run(program, "dir", "backup", "--json").stdout)
    assert [b["version"] for b in listing["backups"]] == [initial]
    reasons = [vars(r)["reason"] for r in events.records if r.msg is Event.BACKUP_CREATED]
    assert reasons == ["update"]  # no second backup for the migration
    assert TAG in _applied(program)
    assert program.program_version.read_text(encoding="utf-8") == "99.0.0\n"
    assert not program.update.exists()
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert len(backups_in(program.backups)) == 1  # the same version backs up nothing


def test_a_failed_update_leaves_the_data_as_it_was(program: AppPaths, later: NextVersion) -> None:
    initial = str(
        tomllib.loads((program.program / "pyproject.toml").read_text(encoding="utf-8"))["project"][
            "version"
        ]
    )
    assert _run(program, "status").code == ExitCode.SUCCESS
    before = _applied(program)
    _new_version(program)
    later.install("fakes.broken")
    run = _run(program, "status")
    assert run.code == ExitCode.VERSION
    assert f"version {initial}" in run.stderr
    assert _applied(program) == before
    with closing(live(program.core_db)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    assert "tag" not in tables
    assert program.program_version.read_text(encoding="utf-8") == f"{initial}\n"
    assert not program.update.exists()
    assert len(backups_in(program.backups)) == 1  # the backup before the update stays
    later.remove()
    _new_version(program, initial)  # nothing to do: the previous version again
    assert _run(program, "status").code == ExitCode.SUCCESS


def test_a_backup_from_a_newer_version_is_refused(program: AppPaths, later: NextVersion) -> None:
    assert _run(program, "status").code == ExitCode.SUCCESS
    later.install()
    assert _run(program, "status").code == ExitCode.SUCCESS
    name = json.loads(_run(program, "backup", "--json").stdout)["name"]
    later.remove()  # back to the older program, with the newer database
    assert _run(program, "status").code == ExitCode.VERSION
    run = _run(program, "restore", name, "--yes")
    assert run.code == ExitCode.VERSION
    assert "newer program version" in run.stderr


def test_after_a_failed_update_the_older_program_rolls_back(
    program: AppPaths, later: NextVersion
) -> None:
    """REL-09: the backup before the migration brings the older program back to work."""
    assert _run(program, "status").code == ExitCode.SUCCESS
    _run(program, "set", "ui.theme", "dark")
    assert _run(program, "export", "job").code == ExitCode.SUCCESS
    with closing(live(program.core_db)) as connection, connection:
        connection.execute("UPDATE job SET status = 'queued', exit_code = NULL, ended = NULL")
    later.install()
    assert _run(program, "status").code == ExitCode.SUCCESS  # migrates, after a backup
    later.remove()  # the update is taken back: the older program with the newer database
    listing = _run(program, "dir", "backup", "--json")
    assert listing.code == ExitCode.SUCCESS, listing.stderr
    (before,) = [b["name"] for b in json.loads(listing.stdout)["backups"]]
    run = _run(program, "restore", before, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    with closing(live(program.core_db)) as connection:  # no job of the backup runs by itself
        assert connection.execute("SELECT status, error FROM job").fetchall() == [
            ("stopped", "job_restored")
        ]
    status = _run(program, "status")
    assert status.code == ExitCode.SUCCESS
    assert (
        json.loads(_run(program, "set", "ui.theme", "--json").stdout)["entries"][0]["value"]
        == "dark"
    )
