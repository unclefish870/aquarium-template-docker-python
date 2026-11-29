"""The databases through the wired program: migrations at start, `dump` (block `program-db`)."""

import io
import shutil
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
from app.platform import django_setup, multiwriter
from conftest import ROOT, Run
from databases import live
from next_version import TAG, NextVersion

type Cli = Callable[..., Run]
# The tables of the program database: Django's record of the migrations, and the program apps'.
PROGRAM_TABLES = {
    "django_migrations",
    "program_answer",  # the answers of requests that changed it (DAT-11)
    "program_audit",  # staged audit entries of changes of the program database (LOG-14)
    "exclude_pattern",  # aquarium:block example
    "file_fingerprint",  # aquarium:block example
    "pending_approval",  # aquarium:block example
}
# The databases the first start migrates something in.
MIGRATED = {"core.sqlite", "program.sqlite"}


@pytest.fixture
def program(tmp_path: Path) -> AppPaths:
    """A copy of the program as in the dev container: a Git checkout with its own seeds."""
    folder = tmp_path / "app"
    for name in ("config", "reference"):
        shutil.copytree(ROOT / name, folder / name, ignore=shutil.ignore_patterns("*.sqlite"))
    shutil.copy(ROOT / "pyproject.toml", folder)
    (folder / ".git").mkdir()
    for name in ("config", "data", "secrets"):
        (tmp_path / name).mkdir()
    return AppPaths(folder, tmp_path / "config", tmp_path / "data", tmp_path / "secrets")


def _tables(database: Path) -> set[str]:
    with closing(live(database)) as connection:
        rows = connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        return {row[0] for row in rows} - {"sqlite_sequence"}


def _migrations(database: Path) -> set[tuple[str, str]]:
    with closing(live(database)) as connection:
        return set(connection.execute("SELECT app, name FROM django_migrations"))


def _run(paths: AppPaths, *argv: str) -> Run:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = main(list(argv), Bootstrap(paths, {}), Terminal(io.StringIO(), stdout, stderr))
    return Run(code, stdout.getvalue(), stderr.getvalue())


def test_the_start_migrates_the_core_database(
    program: AppPaths, events: pytest.LogCaptureFixture, later: NextVersion
) -> None:
    assert _run(program, "status").code == ExitCode.SUCCESS
    later.install()
    assert _run(program, "status").code == ExitCode.SUCCESS
    with closing(live(program.core_db)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    assert "tag" in tables
    applied = [r for r in events.records if r.msg is Event.MIGRATION_APPLIED]
    assert [getattr(r, "migration", None) for r in applied][-1] == "later.0001_tag"


def test_the_start_creates_the_program_database_beside_the_core_database(
    program: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """DAT-03: the program's tables never land in the core database, and the other way round."""
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert {"web_account", "job", "django_migrations"} <= _tables(program.core_db)
    assert _tables(program.program_db) == PROGRAM_TABLES
    assert not (PROGRAM_TABLES - {"django_migrations"}) & _tables(program.core_db)
    # Django records every migration in both files, also those it skipped in one.
    assert _migrations(program.program_db) == _migrations(program.core_db)
    applied = [r for r in events.records if r.msg is Event.MIGRATION_APPLIED]
    assert {getattr(r, "database", None) for r in applied} == MIGRATED


def test_a_program_app_of_the_next_version_gets_its_tables_in_the_program_database(
    program: AppPaths, events: pytest.LogCaptureFixture, later: NextVersion
) -> None:
    assert _run(program, "status").code == ExitCode.SUCCESS
    later.install("fakes.later_program")
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert "later_program_note" in _tables(program.program_db)
    assert "later_program_note" not in _tables(program.core_db)
    assert ("later_program", "0001_note") in _migrations(program.core_db)
    applied = [r for r in events.records if r.msg is Event.MIGRATION_APPLIED]
    last = applied[-1]
    assert (getattr(last, "database", None), getattr(last, "migration", None)) == (
        "program.sqlite",
        "later_program.0001_note",
    )
    assert len(list(program.backups.glob("*.tar*"))) == 1  # the data existed: a backup first


def test_a_missing_program_database_is_created_after_a_backup(
    program: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """As after a restore of a backup that holds none: the migration makes it anew (BAK-04)."""
    from app.platform.sqlite_backend.base import forget  # noqa: PLC0415 - Django is set up

    assert _run(program, "status").code == ExitCode.SUCCESS
    # As a restore switches the files: once no connection of any thread holds the database, which
    # removes multiwriter's sidecars too; a log still open would bring the old file back.
    django_setup.close_connections()
    with multiwriter.exclusive([program.program_db], wait=30, again=django_setup.close_connections):
        for file in program.config.glob("program.sqlite*"):
            file.unlink()
    forget(program.program_db)  # as a new process, which never opened it
    events.clear()
    assert _run(program, "status").code == ExitCode.SUCCESS
    assert _tables(program.program_db) == PROGRAM_TABLES
    # What the start did instead, should the backup be missing: migrated, backed up, kept waiting.
    seen = [
        (record.msg, getattr(record, "file", None), getattr(record, "detail", None))
        for record in events.records
        if record.msg
        in {
            Event.MIGRATION_APPLIED,
            Event.BACKUP_CREATED,
            Event.BACKUP_FAILED,
            Event.OUTBOX_WAITING,
        }
    ]
    assert len(list(program.backups.glob("*.tar*"))) == 1, seen


@pytest.mark.parametrize("argv", [("--help",), ("--version",), ("health",)])
def test_help_version_and_health_leave_the_database_alone(
    cli: Cli, paths: AppPaths, argv: tuple[str, ...]
) -> None:
    assert cli(*argv).code == ExitCode.SUCCESS
    assert not paths.core_db.exists()
    assert not paths.program_db.exists()


def test_an_extension_that_is_not_the_tested_one_stops_every_start(tmp_path: Path) -> None:
    """DAT-11: no command runs and no database opens with a pair other than targets.toml names."""
    program = tmp_path / "app"
    shutil.copytree(ROOT / "config", program / "config")
    shutil.copy(ROOT / "pyproject.toml", program)
    targets = program / "config" / "build" / "targets.toml"
    version, _ = multiwriter.tested_pair(targets)
    text = targets.read_text(encoding="utf-8")
    old = f'version = "{version}"\nsqlite = '
    assert old in text
    targets.write_text(text.replace(old, 'version = "0.0.1"\nsqlite = '), encoding="utf-8")
    for name in ("config", "data", "secrets"):
        (tmp_path / name).mkdir()
    paths = AppPaths(program, tmp_path / "config", tmp_path / "data", tmp_path / "secrets")
    for argv in (["status"], ["--version"]):
        stdout, stderr = io.StringIO(), io.StringIO()
        code = main(argv, Bootstrap(paths, {}), Terminal(io.StringIO(), stdout, stderr))
        assert code == ExitCode.CONFIGURATION
        assert "tested with 0.0.1" in stderr.getvalue()
    assert not paths.core_db.exists()


def test_a_database_from_a_newer_version_stops_the_start(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    with closing(live(paths.core_db)) as connection, connection:
        connection.execute(
            "INSERT INTO django_migrations (app, name, applied) VALUES (?, ?, '')", TAG
        )
    run = cli("status")
    assert run.code == ExitCode.VERSION
    assert "newer program version" in run.stderr


def test_a_newer_program_database_stops_the_start(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    with closing(live(paths.program_db)) as connection, connection:
        connection.execute(
            "INSERT INTO django_migrations (app, name, applied) VALUES (?, ?, '')", TAG
        )
    run = cli("status")
    assert run.code == ExitCode.VERSION
    assert "program.sqlite" in run.stderr
