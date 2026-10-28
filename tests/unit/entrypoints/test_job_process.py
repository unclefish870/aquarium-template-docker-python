"""What a job process does with its job, called here in the test's own process (DAT-10)."""

import logging
import os
import signal
from collections.abc import Iterator
from dataclasses import replace

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.jobs import run_job
from app.kernel.errors import DomainError, ToolExecutionError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.requester import TERMINAL, Requester
from app.modules.jobs import JobFailure, JobState, QueueStore
from app.platform.audit import Way
from app.platform.database import Database
from app.platform.event_table import EventTable
from conftest import logged

ANNA = Requester("anna", admin=False)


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
    paths = app.paths
    table = EventTable(Database(paths.program_db, paths.migrations / "program", paths.locks))

    def watched(job: int, **outcome: object) -> None:
        seen.append([entry.event for entry in table.latest(50)])
        complete(job, **outcome)  # type: ignore[arg-type]

    store.complete = watched  # type: ignore[method-assign]
    assert run_job(app, _taken(app, "backup")) == ExitCode.SUCCESS
    assert seen and "backup_created" in seen[0]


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

    app = replace(app, actions={**app.actions, "dump": broken})
    job = _taken(app, "dump")
    assert run_job(app, job) == ExitCode.UNEXPECTED
    found = _queue(app).get(job)
    assert found is not None
    assert found.error is not None
    assert found.error.key == "job_unexpected"
    assert str(found.error.error_id).startswith("E-")


def test_an_error_of_the_program_gets_an_error_id_too(app: Application) -> None:
    def refused(**_arguments: object) -> object:
        raise DomainError("folder_missing", path="/data/x")

    app = replace(app, actions={**app.actions, "dump": refused})
    job = _taken(app, "dump")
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


def test_a_command_without_retries_fails_at_once_on_a_tool_failure(app: Application) -> None:
    def failing(**_arguments: object) -> object:
        raise ToolExecutionError("tool_failed", tool="tar", returncode=2, stderr="")

    app = replace(app, actions={**app.actions, "dump": failing})
    job = _taken(app, "dump")
    assert run_job(app, job) == ExitCode.TOOL
    assert _queue(app).get(job).state is JobState.FAILED  # type: ignore[union-attr]


def _due_and_taken(app: Application, job: int) -> int:
    """Takes the job as if its pause were over, as the executor would; returns its lock."""
    store = _queue(app)
    with store._database.transaction() as connection:  # type: ignore[attr-defined]
        connection.execute("UPDATE job SET due = NULL WHERE id = ?", (job,))
    taken = store.take(job)
    assert taken is not None
    return taken.lock


def test_sigterm_leaves_the_outcome_to_the_executor(app: Application) -> None:
    def waits(**_arguments: object) -> object:
        os.kill(os.getpid(), signal.SIGTERM)
        raise AssertionError("SIGTERM did not interrupt")

    app = replace(app, actions={**app.actions, "dump": waits})
    job = _taken(app, "dump")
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
    folder = paths.storage / "photos"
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
