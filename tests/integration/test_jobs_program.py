"""Jobs through the wired program, with the example task `run checksum` (blocks jobs, example)."""

import hashlib
import json
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from app.entrypoints.cli import run as cli_run
from app.entrypoints.cli.calls import CALL_SECONDS
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import Answer, Run, program_with
from databases import live

type Cli = Callable[..., Run]


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    """The copies of `undo job` on the temporary data volume, reached by the file gateway."""
    return program_with(
        tmp_path, "originals: /data/originals", f"originals: {tmp_path / 'data' / 'originals'}"
    )


@pytest.fixture
def photos(paths: AppPaths, cli: Cli) -> Path:
    assert cli("status").code == ExitCode.SUCCESS  # the start sets up the empty data volume
    folder = paths.data / "files" / "photos"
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


def test_the_exclusions_leave_files_out_of_run_checksum(cli: Cli, photos: Path) -> None:
    (photos / "b.raw").write_bytes(b"r")
    assert cli("new", "exclusion", "raw", "*.raw").code == ExitCode.SUCCESS
    assert cli("new", "exclusion", "year", "2026/**").code == ExitCode.SUCCESS
    run = json.loads(cli("run", "checksum", str(photos), "--yes", "--json").stdout)
    assert run["counts"]["done"] == 1
    assert (photos / "a.jpg.sha256").exists()
    assert not (photos / "b.raw.sha256").exists()
    assert not (photos / "2026" / "b.jpg.sha256").exists()


def test_the_modules_settings_leave_files_out_of_run_checksum(cli: Cli, photos: Path) -> None:
    """FMT-07: `example.skip_hidden` and `example.extensions`, changed with `set`, apply at once."""
    (photos / ".hidden.jpg").write_bytes(b"h")
    (photos / "notes.TXT").write_bytes(b"n")
    assert cli("set", "example.skip_hidden", "true").code == ExitCode.SUCCESS
    shown = cli("set", "example.extensions", "jpg , png")
    assert shown.code == ExitCode.SUCCESS, shown.stderr
    assert "jpg,png" in cli("set", "example.extensions").stdout
    run = json.loads(cli("run", "checksum", str(photos), "--yes", "--json").stdout)
    assert run["counts"]["done"] == 2
    assert not (photos / ".hidden.jpg.sha256").exists()
    assert not (photos / "notes.TXT.sha256").exists()
    refused = cli("set", "example.extensions", ".jpg")
    assert refused.code == ExitCode.CONFIGURATION
    assert "a list separated by commas" in refused.stderr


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


def test_an_interrupted_job_is_continued(cli: Cli, photos: Path, paths: AppPaths) -> None:
    assert cli("run", "checksum", str(photos), "--yes").code == ExitCode.SUCCESS
    connection = live(paths.core_db)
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
    continued = cli("cont", "job", "1")
    assert continued.code == ExitCode.SUCCESS, continued.stderr
    assert "1 done" in continued.stdout
    assert (photos / "2026" / "b.jpg.sha256").exists()


def test_a_job_waits_for_its_approval_and_then_does_its_work(
    cli: Cli, photos: Path, paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """DAT-10: the question, a wrong answer, the right one; without `serve` the terminal runs it."""
    file = photos.parent / "report.pdf"
    file.write_bytes(b"report")
    asked = cli("archive", "file", str(file))
    assert asked.code == ExitCode.BLOCKED
    assert "Job 1 waits for an approval: Move report.pdf into the archive?" in asked.stderr
    listed = json.loads(cli("dir", "job", "--status", "waiting", "--json").stdout)["jobs"]
    assert [job["id"] for job in listed] == [1]
    question = listed[0]["approval"]["id"]
    assert f"approve job 1 --request {question} --input" in asked.stderr
    assert "waiting for approval" in cli("type", "job", "1").stdout

    missing = cli("approve", "job", "1", "--request", question)
    assert missing.code == ExitCode.INPUT
    assert "needs an input" in missing.stderr
    wrong = cli("approve", "job", "1", "--request", question, "--input", "rapport.pdf")
    assert wrong.code == ExitCode.SUCCESS, wrong.stderr
    assert "Move report.pdf into the archive?" in wrong.stdout  # it asks again
    assert file.exists()
    late = cli("approve", "job", "1", "--request", question, "--input", "report.pdf")
    assert late.code == ExitCode.INPUT
    assert "asks another question" in late.stderr

    question = json.loads(cli("type", "job", "1", "--json").stdout)["job"]["approval"]["id"]
    done = cli("approve", "job", "1", "--request", question, "--input", "report.pdf")
    assert done.code == ExitCode.SUCCESS, done.stderr
    assert "Job 1 is finished." in done.stdout
    assert not file.exists()
    assert (photos.parent / "archive" / "report.pdf").read_bytes() == b"report"
    assert cli("approve", "job", "1", "--request", question).code == ExitCode.INPUT
    # What was entered is nowhere: not in the event log, not in the database.
    assert "rapport.pdf" not in events.text
    with closing(live(paths.core_db)) as connection:
        assert "rapport.pdf" not in "\n".join(connection.iterdump())
        rows = connection.execute("SELECT arguments FROM audit WHERE command = 'approve_job'")
        assert {json.loads(row[0])["input"] for row in rows if "input" in row[0]} <= {"***", None}


def test_what_is_entered_with_an_approval_is_in_no_log_file(
    cli: Cli, paths: AppPaths, photos: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli("set", "log.files", "true")
    limits: list[float | None] = []
    monkeypatch.setattr(cli_run, "_working", lambda _app, _key, limit: limits.append(limit))
    file = photos.parent / "report.pdf"
    file.write_bytes(b"report")
    assert cli("archive", "file", str(file)).code == ExitCode.BLOCKED
    question = json.loads(cli("type", "job", "1", "--json").stdout)["job"]["approval"]["id"]
    limits.clear()
    given = cli("approve", "job", "1", "--request", question, "--input", "rapport.pdf", "-v")
    assert given.code == ExitCode.SUCCESS, given.stderr
    assert limits == [CALL_SECONDS, None]  # the job runs here, as long as its own limit lets it
    log = "\n".join(path.read_text(encoding="utf-8") for path in paths.logs.glob("*.log"))
    assert "arg_input=***" in log
    assert "rapport.pdf" not in log + given.stderr


def test_a_rejected_job_changes_nothing(cli: Cli, photos: Path) -> None:
    file = photos.parent / "report.pdf"
    file.write_bytes(b"report")
    assert cli("archive", "file", str(file)).code == ExitCode.BLOCKED
    assert "Job 1 is rejected and stopped." in cli("reject", "job", "1").stdout
    assert "A person rejected the job" in cli("type", "job", "1").stdout
    assert file.exists()
    preview = cli("archive", "file", str(file), "--dry-run")
    assert preview.code == ExitCode.SUCCESS
    assert "once approved" in preview.stdout
    assert file.exists()


def test_failed_items_are_shown_and_retried(cli: Cli, photos: Path) -> None:
    unreadable = photos / "a.jpg"
    unreadable.chmod(0o000)
    try:
        run = cli("run", "checksum", str(photos), "--yes")
        assert run.code == ExitCode.TOOL
        assert "a.jpg cannot be read" in run.stdout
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


def test_the_worker_processes_of_the_pool_write_the_undo_log(
    cli: Cli, photos: Path, paths: AppPaths
) -> None:
    """DAT-11, DAT-12: with `jobs.executor=process` each item records its change first."""
    for file in (photos / "a.jpg", photos / "2026" / "b.jpg"):
        (file.parent / f"{file.name}.sha256").write_text("old\n", encoding="utf-8")
    run = cli("run", "checksum", str(photos), "--yes", environ={"JOBS_EXECUTOR": "process"})
    assert run.code == ExitCode.SUCCESS, run.stderr
    with closing(live(paths.core_db)) as connection:
        changes = connection.execute("SELECT count(*) FROM undo_change").fetchone()[0]
    assert changes == 2
