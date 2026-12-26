"""What a job process does with its job, called here in the test's own process (DAT-10)."""

import hashlib
import logging
import os
import signal
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path  # aquarium:block example

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.jobs import finish_restore, run_job
from app.kernel.approval import Approval, ApprovalNeededError
from app.kernel.errors import AdapterError, DomainError, RefusedError, ToolExecutionError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.requester import TERMINAL, Requester
from app.modules.jobs import JobFailure, JobState, QueueStore
from app.platform import restore_handover
from app.platform.audit import Way
from app.platform.event_table import EventTable
from app.platform.files import parse_json
from conftest import logged
from databases import live

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

ANNA = Requester("anna", "operate", frozenset())


@pytest.fixture
def app(paths: AppPaths) -> Iterator[Application]:
    previous = signal.getsignal(signal.SIGTERM)
    yield Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))
    signal.signal(signal.SIGTERM, previous)  # run_job turns SIGTERM into KeyboardInterrupt


def _taken(app: Application, key: str, **arguments: object) -> int:
    """A job the executor took and whose lock this process now holds."""
    assert app.queue is not None
    job = app.queue.submit(app.command_by_key(key), arguments, requester=ANNA, way=Way.API)
    taken = app.queue.store.take(job)
    assert taken is not None
    return job


def _queue(app: Application) -> QueueStore:
    assert app.queue is not None
    return app.queue.store


def test_a_job_stores_its_result_and_exit_code(app: Application) -> None:
    job = _taken(app, "backup")
    assert run_job(app, job) == ExitCode.SUCCESS
    found = _queue(app).get(job)
    assert found is not None
    assert (found.state, found.exit_code, found.error) == (JobState.FINISHED, 0, None)
    assert found.result is not None
    assert '"name":' in found.result


def test_once_a_job_ended_its_events_are_in_the_event_table(app: Application) -> None:
    """The table writes in a thread of its own; the job process waits for it before it ends."""
    seen: list[list[str]] = []
    store = _queue(app)
    complete = store.complete
    table = EventTable()

    def watched(job: int, **outcome: object) -> None:
        seen.append([entry.event for entry in table.latest(50)])
        complete(job, **outcome)  # type: ignore[arg-type]  # keyword arguments from a dict

    store.complete = watched  # type: ignore[method-assign]  # the test replaces the method
    assert run_job(app, _taken(app, "backup")) == ExitCode.SUCCESS
    assert seen and "backup_created" in seen[0]


def test_an_export_runs_for_the_account_that_queued_it(app: Application) -> None:
    """The job process gives the use case its requester: the file waits for that account."""
    job = _taken(app, "export_job")
    code = run_job(app, job)
    found = _queue(app).get(job)
    assert found is not None
    assert code == ExitCode.SUCCESS, found.error
    assert found.result is not None
    result = parse_json(found.result)
    assert result["list"] == "job"
    assert result["rows"] >= 1  # the export itself
    owner = hashlib.sha256(b"anna").hexdigest()[:32]
    assert (app.paths.config / "outbox" / "downloads" / owner / result["file"]).is_file()


def test_a_failed_command_stores_its_error(app: Application) -> None:
    job = _taken(app, "verify", name="none.tar.gz")
    assert run_job(app, job) == ExitCode.INPUT
    found = _queue(app).get(job)
    assert found is not None
    assert found.state is JobState.FAILED
    assert found.error == JobFailure("backup_not_found", {"name": "none.tar.gz"}, 5, None)


def test_an_unexpected_error_stores_its_error_id(app: Application) -> None:
    def broken(**_arguments: object) -> object:
        raise RuntimeError("bug")

    app = replace(app, actions={**app.actions, "export_job": broken})
    job = _taken(app, "export_job")
    assert run_job(app, job) == ExitCode.UNEXPECTED
    found = _queue(app).get(job)
    assert found is not None
    assert found.error is not None
    assert found.error.key == "job_unexpected"
    assert str(found.error.error_id).startswith("E-")


def test_an_error_of_the_program_gets_an_error_id_too(app: Application) -> None:
    def refused(**_arguments: object) -> object:
        raise DomainError("folder_missing", path="/data/x")

    app = replace(app, actions={**app.actions, "export_job": refused})
    job = _taken(app, "export_job")
    run_job(app, job)
    found = _queue(app).get(job)
    assert found is not None
    assert found.error is not None
    assert found.error.error_id is None  # a rejected input; an AdapterError would get one


def test_a_tool_failure_is_retried_twice_after_a_growing_pause(
    app: Application, events: pytest.LogCaptureFixture
) -> None:
    """`backup` may be retried: the job waits again, its attempt is kept."""

    def failing(**_arguments: object) -> object:
        raise ToolExecutionError("tool_failed", tool="tar", returncode=2, stderr="")

    app = replace(app, actions={**app.actions, "backup": failing})
    assert app.queue is not None
    job = app.queue.submit(app.command_by_key("backup"), {}, requester=ANNA, way=Way.API)
    pauses = []
    for attempt in (1, 2):
        lock = _due_and_taken(app, job)
        assert run_job(app, job) == ExitCode.TOOL
        os.close(lock)  # the job process ends
        found = _queue(app).get(job)
        assert found is not None
        assert (found.state, found.attempt, found.error) == (JobState.QUEUED, attempt + 1, None)
        pauses.append(logged(events, Event.JOB_RETRY)["seconds"])
        events.clear()
    assert pauses == [60, 300]
    _due_and_taken(app, job)
    assert run_job(app, job) == ExitCode.TOOL
    found = _queue(app).get(job)
    assert found is not None
    assert (found.state, found.attempt) == (JobState.FAILED, 3)
    assert [attempt.attempt for attempt in _queue(app).attempts(job)] == [1, 2]


def test_a_refusal_that_would_come_back_is_not_retried(
    app: Application, events: pytest.LogCaptureFixture
) -> None:
    """`backup` may be retried, but not when the other side would refuse it the same way again."""

    def failing(**_arguments: object) -> object:
        raise RefusedError("external_backup_failed", database="aquarium", detail="UndefinedTable")

    app = replace(app, actions={**app.actions, "backup": failing})
    job = _taken(app, "backup")
    assert run_job(app, job) == ExitCode.TOOL
    found = _queue(app).get(job)
    assert found is not None
    assert (found.state, found.attempt) == (JobState.FAILED, 1)
    assert found.error is not None
    assert found.error.key == "external_backup_failed"
    assert not [record for record in events.records if record.msg is Event.JOB_RETRY]


def test_a_command_without_retries_fails_at_once_on_a_tool_failure(app: Application) -> None:
    def failing(**_arguments: object) -> object:
        raise ToolExecutionError("tool_failed", tool="tar", returncode=2, stderr="")

    app = replace(app, actions={**app.actions, "export_job": failing})
    job = _taken(app, "export_job")
    assert run_job(app, job) == ExitCode.TOOL
    assert _queue(app).get(job).state is JobState.FAILED  # type: ignore[union-attr]  # the test made it, so it is there


def _due_and_taken(app: Application, job: int) -> int:
    """Takes the job as if its pause were over, as the executor would; returns its lock."""
    store = _queue(app)
    with closing(live(app.paths.core_db)) as connection, connection:
        connection.execute("UPDATE job SET due = NULL WHERE id = ?", (job,))
    taken = store.take(job)
    assert taken is not None
    return taken.lock


def test_sigterm_leaves_the_outcome_to_the_executor(app: Application) -> None:
    def waits(**_arguments: object) -> object:
        os.kill(os.getpid(), signal.SIGTERM)
        raise AssertionError("SIGTERM did not interrupt")

    app = replace(app, actions={**app.actions, "export_job": waits})
    job = _taken(app, "export_job")
    assert run_job(app, job) == ExitCode.ABORTED
    found = _queue(app).get(job)
    assert found is not None
    assert (found.exit_code, found.result, found.error) == (None, None, None)


def test_a_job_that_is_not_running_is_left_alone(app: Application) -> None:
    assert app.queue is not None
    job = app.queue.submit(app.command_by_key("backup"), {}, requester=TERMINAL, way=Way.CLI)
    assert run_job(app, job) == ExitCode.UNEXPECTED  # still waiting: nobody took it
    assert run_job(app, 99) == ExitCode.UNEXPECTED
    waiting = _queue(app).get(job)
    assert waiting is not None
    assert waiting.state is JobState.QUEUED


# aquarium:begin block example
def test_an_item_job_runs_its_items(app: Application, paths: AppPaths) -> None:
    folder = paths.data / "photos"
    folder.mkdir()
    (folder / "a.jpg").write_bytes(b"a")
    job = _taken(app, "run_checksum", folder=str(folder))
    assert run_job(app, job) == ExitCode.SUCCESS
    found = _queue(app).get(job)
    assert found is not None
    assert (found.state, found.task) == (JobState.FINISHED, "checksum")
    assert (folder / "a.jpg.sha256").exists()


# aquarium:end block example
def test_without_a_prepared_program_there_is_no_queue(app: Application) -> None:
    with pytest.raises(RuntimeError, match="queue"):
        run_job(replace(app, queue=None), 1)


class _Switched:
    """What a restore's switch hands back: the job's result as the job handed it over."""

    def __init__(self, result: str) -> None:
        self.result = result


def _switch(app: Application, result: str = '{"name": "a.tar.gz"}') -> object:
    """The switch as `finish_taken` ends it: the handover is gone, also after an error."""
    restore_handover.remove(app.paths.run)
    return _Switched(result)


def _handed_over(app: Application, job: int) -> None:
    """A restore of job `job` that waits for its switch by this process, the job's caller."""
    restore_handover.write(
        app.paths.run,
        restore_handover.Handover(
            by=restore_handover.CALLER,
            pid=os.getpid(),
            job=job,
            name="a.tar.gz",
            folder=".restore-a",
            loaded=None,
            part=None,
            files=1,
            safety="safety",
            exit_code=0,
            result='{"name": "a.tar.gz"}',
        ),
    )


def test_a_switched_restore_is_entered_again_before_the_checks_of_data_run(
    app: Application,
) -> None:
    """BAK-04, BAK-08: a check that takes long or ends the process leaves the job table whole."""
    store = _queue(app)
    job = _taken(app, "backup")
    assert app.queue is not None
    waiting = app.queue.submit(app.command_by_key("backup"), {}, requester=ANNA, way=Way.API)
    _handed_over(app, job)
    seen: list[tuple[int, JobState, str | None]] = []

    def checked(switched: object) -> str:
        assert isinstance(switched, _Switched)
        entered = store.get(waiting + 1)  # the next number: the restore's own is taken
        assert entered is not None
        seen.append((entered.id, entered.state, entered.result))
        return '{"name": "a.tar.gz", "checks": []}'

    number = finish_restore(app, restore_handover.CALLER, lambda _by: _switch(app), checked)
    assert number is not None
    assert seen == [(number, JobState.FINISHED, '{"name": "a.tar.gz"}')]
    found = store.get(number)
    assert found is not None
    assert (found.state, found.result) == (JobState.FINISHED, '{"name": "a.tar.gz", "checks": []}')
    left = store.get(waiting)
    assert left is not None
    assert left.state is JobState.STOPPED  # nothing from the backup's time runs by itself


def test_a_switch_that_failed_before_the_files_changed_ends_the_job_with_its_error(
    app: Application,
) -> None:
    store = _queue(app)
    job = _taken(app, "backup")
    _handed_over(app, job)

    def failing(_by: str) -> object:
        restore_handover.remove(app.paths.run)
        raise AdapterError("restore_failed", detail="busy")

    assert finish_restore(app, restore_handover.CALLER, failing) == job
    found = store.get(job)
    assert found is not None
    assert found.error is not None
    assert found.error.key == "restore_failed"


def test_a_switch_that_failed_after_the_files_changed_never_ends_another_job(
    app: Application, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The backup's job table may hold another job with the restore's number: it stays as it is."""
    store = _queue(app)
    job = _taken(app, "backup")
    _handed_over(app, job)
    before = store.get(job)
    assert before is not None
    other = replace(before, command="verify")
    read = store.get

    def migrating(_by: str) -> object:
        # The switch replaced the job table: the restore's number belongs to another job now.
        monkeypatch.setattr(store, "get", lambda number: other if number == job else read(number))
        restore_handover.remove(app.paths.run)
        raise AdapterError("restore_failed", detail="a revision failed")

    restore_handover.remember_call(app.paths.run, "waiting", job)
    number = finish_restore(app, restore_handover.CALLER, migrating)
    assert number is not None
    assert number != job
    # the command line started again waits for the job's new number, never for the other job
    assert restore_handover.job_of_call(app.paths.run, "waiting") == number
    entered = read(number)
    assert entered is not None
    assert (entered.command, entered.state) == ("backup", JobState.FAILED)
    assert entered.error is not None
    assert entered.error.key == "restore_failed"
    other_job = read(job)  # stopped as a job of the backup's time, never with the restore's error
    assert other_job is not None
    assert other_job.error is not None
    assert other_job.error.key == "job_restored"


# aquarium:begin block example
def _file(app: Application) -> Path:
    file = app.paths.data / "files" / "report.pdf"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(b"report")
    return file


def _run(app: Application, job: int) -> ExitCode:
    """One process of the job: the executor takes it, and its lock is free afterward."""
    taken = _queue(app).take(job)
    assert taken is not None
    try:
        return run_job(app, job)
    finally:
        os.close(taken.lock)


def _archives(app: Application, file: Path) -> int:
    assert app.queue is not None
    return app.queue.submit(
        app.command_by_key("archive_file"), {"path": str(file)}, requester=ANNA, way=Way.API
    )


def test_a_job_asks_waits_and_runs_with_its_approval(
    app: Application, events: pytest.LogCaptureFixture
) -> None:
    """DAT-10: nothing changes before the approval; the approved run does the work."""
    file = _file(app)
    job = _archives(app, file)
    assert _run(app, job) == ExitCode.BLOCKED
    assert file.is_file()
    waiting = _queue(app).get(job)
    assert waiting is not None
    assert waiting.approval is not None
    assert (waiting.approval.question, waiting.approval.params) == (
        "archive_file",
        {"file": "report.pdf"},
    )
    assert waiting.approval.needs_input
    entry = logged(events, Event.JOB_WAITING)
    assert (entry["job"], entry["command"], entry["question"]) == (
        job,
        "archive_file",
        "archive_file",
    )
    assert "report.pdf" not in str(entry)
    assert _queue(app).approve(job, waiting.approval.id, Approval("anna", "report.pdf"))
    assert _run(app, job) == ExitCode.SUCCESS
    assert not file.exists()
    assert (file.parent / "archive" / "report.pdf").read_bytes() == b"report"
    done = _queue(app).get(job)
    assert done is not None
    assert (done.state, done.approval) == (JobState.FINISHED, None)


def test_a_wrong_input_asks_again_with_a_new_question(app: Application) -> None:
    file = _file(app)
    job = _archives(app, file)
    assert _run(app, job) == ExitCode.BLOCKED
    first = _queue(app).get(job)
    assert first is not None
    assert first.approval is not None
    assert _queue(app).approve(job, first.approval.id, Approval("anna", "rapport.pdf"))
    assert _run(app, job) == ExitCode.BLOCKED
    again = _queue(app).get(job)
    assert again is not None
    assert again.approval is not None
    assert again.approval.id != first.approval.id
    assert file.is_file()


def test_a_stop_while_the_job_asks_ends_it(app: Application) -> None:
    file = _file(app)
    job = _taken(app, "archive_file", path=str(file))
    assert app.queue is not None
    app.queue.request_stop(job)
    assert run_job(app, job) == ExitCode.BLOCKED
    stopped = _queue(app).get(job)
    assert stopped is not None
    assert (stopped.state, stopped.approval) == (JobState.STOPPED, None)


# aquarium:end block example


def test_a_question_of_a_command_that_never_asks_is_an_error(app: Application) -> None:
    """The catalog says which commands ask; any other one fails, as a visible mistake."""

    def asking(**_arguments: object) -> object:
        raise ApprovalNeededError("any")

    app = replace(app, actions={**app.actions, "export_job": asking})
    job = _taken(app, "export_job")
    assert run_job(app, job) == ExitCode.BLOCKED
    failed = _queue(app).get(job)
    assert failed is not None
    assert (failed.state, failed.approval) == (JobState.FAILED, None)
    assert failed.error is not None
    assert failed.error.key == "approval_needed"
    assert not _queue(app).approve(job, "any", Approval("anna"))
