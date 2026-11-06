"""The databases through the wired program: migrations at start, `dump` (block `program-db`)."""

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
from conftest import ROOT, Run
from next_version import TAG, NextVersion

type Cli = Callable[..., Run]


@pytest.fixture
def program(tmp_path: Path) -> AppPaths:
    """A copy of the program as in the dev container: a Git checkout with its own seeds."""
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


def test_the_start_migrates_the_program_database(
    program: AppPaths, events: pytest.LogCaptureFixture, later: NextVersion
) -> None:
    assert _run(program, "status").code == ExitCode.SUCCESS
    later.install()
    assert _run(program, "status").code == ExitCode.SUCCESS
    with closing(sqlite3.connect(program.program_db)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    assert "tag" in tables
    applied = [r for r in events.records if r.msg is Event.MIGRATION_APPLIED]
    assert [getattr(r, "migration", None) for r in applied][-1] == "later.0001_tag"


@pytest.mark.parametrize("argv", [("--help",), ("--version",), ("health",)])
def test_help_version_and_health_leave_the_database_alone(
    cli: Cli, paths: AppPaths, argv: tuple[str, ...]
) -> None:
    assert cli(*argv).code == ExitCode.SUCCESS
    assert not paths.program_db.exists()


def test_a_database_from_a_newer_version_stops_the_start(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    with closing(sqlite3.connect(paths.program_db)) as connection, connection:
        connection.execute(
            "INSERT INTO django_migrations (app, name, applied) VALUES (?, ?, '')", TAG
        )
    run = cli("status")
    assert run.code == ExitCode.VERSION
    assert "newer program version" in run.stderr


def test_dump_writes_the_user_tables_to_a_new_folder(program: AppPaths) -> None:
    assert _run(program, "status").code == ExitCode.SUCCESS
    with closing(sqlite3.connect(program.program_db)) as connection, connection:
        connection.execute("CREATE TABLE note (text TEXT)")
        connection.execute("INSERT INTO note VALUES ('Grüße')")
    planned = json.loads(_run(program, "dump", "--dry-run", "--json").stdout)
    assert not planned["written"]
    assert not program.dumps.exists()
    run = _run(program, "dump", "--json")
    assert run.code == ExitCode.SUCCESS, run.stderr
    folder = Path(json.loads(run.stdout)["folder"])
    assert folder.parent == program.dumps
    note = (folder / "program" / "note.csv").read_text(encoding="utf-8-sig")
    assert note == "text\nGrüße\n"
    second = Path(json.loads(_run(program, "dump", "--json").stdout)["folder"])
    assert second != folder  # two dumps never share a folder, also in the same second
    assert second.parent == program.dumps


# aquarium:begin block reference-db
def test_dump_writes_every_database_to_a_new_folder(program: AppPaths) -> None:
    planned = json.loads(_run(program, "dump", "--dry-run", "--json").stdout)
    assert not planned["written"]
    assert not program.dumps.exists()
    run = _run(program, "dump", "--json")
    assert run.code == ExitCode.SUCCESS, run.stderr
    report = json.loads(run.stdout)
    folder = Path(report["folder"])
    assert folder.parent == program.dumps
    reference = folder / "reference" / "media_type.csv"
    assert reference.read_bytes() == (program.seed / "media_type.csv").read_bytes()
    assert {table["database"] for table in report["tables"]} >= {"reference"}


def test_dump_reference_writes_the_seeds_back(program: AppPaths) -> None:
    _run(program, "status")  # builds the reference database in the dev container
    connection = sqlite3.connect(program.reference_db)
    connection.execute("INSERT INTO media_type VALUES ('gif', 'image/gif')")
    connection.commit()
    connection.close()
    run = _run(program, "dump", "--reference")
    assert run.code == ExitCode.SUCCESS, run.stderr
    seed = (program.seed / "media_type.csv").read_text(encoding="utf-8-sig")
    assert "gif,image/gif\n" in seed
    assert "Written to" in run.stdout


def test_dump_reference_is_refused_in_the_image(
    program: AppPaths, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(program, "status")
    (program.program / ".git").rmdir()
    # In the image the storage must be a mount of its own (CTR-13).
    mounts = tmp_path / "mounts"
    mounts.write_text(f"/dev/sdb1 {program.storage} ext4 rw 0 0\n", encoding="utf-8")
    monkeypatch.setattr("app.platform.storage.MOUNTS", mounts)
    run = _run(program, "dump", "--reference")
    assert run.code == ExitCode.BLOCKED
    assert "only in the dev container" in run.stderr


# aquarium:end block reference-db
