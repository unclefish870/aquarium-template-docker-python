"""Jobs through the wired program, with the example task `run checksum` (blocks jobs, example)."""

import hashlib
import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import Answer, Run

type Cli = Callable[..., Run]


@pytest.fixture
def photos(paths: AppPaths, cli: Cli) -> Path:
    assert cli("status").code == ExitCode.SUCCESS  # the start sets up the empty storage
    folder = paths.storage / "files" / "photos"
    (folder / "2026").mkdir(parents=True)
    (folder / "a.jpg").write_bytes(b"a")
    (folder / "2026" / "b.jpg").write_bytes(b"b")
    return folder


def _line(path: Path) -> str:
    return f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"


def test_run_checksum_writes_every_checksum_file(
    cli: Cli, photos: Path, events: pytest.LogCaptureFixture
) -> None:
    run = cli("run", "checksum", str(photos), "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert "Job 1 (checksum): finished" in run.stdout
    for file in (photos / "a.jpg", photos / "2026" / "b.jpg"):
        assert (file.parent / f"{file.name}.sha256").read_text(encoding="utf-8") == _line(file)
    finished = next(r for r in events.records if r.msg is Event.RUN_FINISHED)
    assert (vars(finished)["done"], vars(finished)["skipped"], vars(finished)["failed"]) == (
        2,
        0,
        0,
    )
    again = json.loads(cli("run", "checksum", str(photos), "--yes", "--json").stdout)
    assert (again["job"], again["counts"]["skipped"]) == (2, 2)


def test_without_a_terminal_and_without_yes_nothing_runs(cli: Cli, photos: Path) -> None:
    run = cli("run", "checksum", str(photos))
    assert run.code == ExitCode.USAGE
    assert "--yes" in run.stderr
    assert "a.jpg" not in run.stderr  # no preview that nobody can answer
    assert not (photos / "a.jpg.sha256").exists()
    assert "There are no jobs." in cli("dir", "job").stdout


def test_the_confirmation_shows_the_preview_first(cli: Cli, photos: Path) -> None:
    run = cli("run", "checksum", str(photos), stdin=Answer("y\n"))
    assert run.code == ExitCode.SUCCESS
    assert "would change" in run.stderr
    assert (photos / "a.jpg.sha256").exists()


def test_a_missing_folder_creates_no_job(cli: Cli, paths: AppPaths) -> None:
    run = cli("run", "checksum", str(paths.data / "missing"), "--yes")
    assert run.code == ExitCode.INPUT
    assert cli("dir", "job", "--json").stdout.count('"id"') == 0


def test_an_outdated_checksum_file_comes_back_with_undo(cli: Cli, photos: Path) -> None:
    old = photos / "a.jpg.sha256"
    old.write_text("outdated\n", encoding="utf-8")
    assert cli("run", "checksum", str(photos), "--yes").code == ExitCode.SUCCESS
    assert old.read_text(encoding="utf-8") == _line(photos / "a.jpg")
    preview = cli("undo", "job", "1", "--dry-run")
    assert f"Would restore: {old}" in preview.stdout
    assert "Would remove:" in preview.stdout
    undone = cli("undo", "job", "1", "--yes")
    assert undone.code == ExitCode.SUCCESS, undone.stderr
    assert old.read_text(encoding="utf-8") == "outdated\n"
    assert not (photos / "2026" / "b.jpg.sha256").exists()


def test_an_interrupted_job_is_resumed(cli: Cli, photos: Path, paths: AppPaths) -> None:
    assert cli("run", "checksum", str(photos), "--yes").code == ExitCode.SUCCESS
    connection = sqlite3.connect(paths.program_db)
    with connection:  # as if the process had died after the first item
        connection.execute("UPDATE job SET status = 'running'")
        connection.execute("UPDATE job_item SET state = 'pending' WHERE id = 2")
    connection.close()
    (photos / "2026" / "b.jpg.sha256").unlink()
    listing = json.loads(cli("dir", "job", "--json").stdout)
    assert listing["jobs"][0]["state"] == "interrupted"
    assert (
        "Job 1 of this task was interrupted" in cli("run", "checksum", str(photos), "--yes").stdout
    )
    resumed = cli("resume", "job", "1")
    assert resumed.code == ExitCode.SUCCESS, resumed.stderr
    assert "1 done" in resumed.stdout
    assert (photos / "2026" / "b.jpg.sha256").exists()


def test_failed_items_are_shown_and_retried(cli: Cli, photos: Path) -> None:
    unreadable = photos / "a.jpg"
    unreadable.chmod(0o000)
    try:
        run = cli("run", "checksum", str(photos), "--yes")
        assert run.code == ExitCode.TOOL
        assert "a.jpg: The program sha256sum failed" in run.stdout
        shown = cli("type", "job", "1")
        assert "Failed items:" in shown.stdout
        assert "folder: " in shown.stdout
    finally:
        unreadable.chmod(0o644)
    retried = cli("retry", "job", "1")
    assert retried.code == ExitCode.SUCCESS, retried.stderr
    assert (photos / "a.jpg.sha256").exists()


def test_stop_and_type_of_unknown_jobs(cli: Cli) -> None:
    assert cli("type", "job", "7").code == ExitCode.INPUT
    assert "There is no job 7." in cli("stop", "job", "7").stderr


# aquarium:begin block parallel
def test_the_worker_processes_of_the_pool_write_the_undo_log(
    cli: Cli, photos: Path, paths: AppPaths
) -> None:
    """DAT-11, DAT-12: with `jobs.executor=process` each item records its change first."""
    for file in (photos / "a.jpg", photos / "2026" / "b.jpg"):
        (file.parent / f"{file.name}.sha256").write_text("old\n", encoding="utf-8")
    run = cli("run", "checksum", str(photos), "--yes", environ={"JOBS_EXECUTOR": "process"})
    assert run.code == ExitCode.SUCCESS, run.stderr
    with closing(sqlite3.connect(paths.program_db)) as connection:
        changes = connection.execute("SELECT count(*) FROM undo_change").fetchone()[0]
    assert changes == 2


# aquarium:end block parallel
