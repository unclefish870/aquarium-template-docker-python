"""Django Tasks on the program's queue: enqueue, run in a job process, read the result."""

import logging
import os
import signal
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from types import ModuleType

import pytest
from django.tasks import TaskResultStatus
from django.tasks.exceptions import InvalidTask, TaskResultDoesNotExist
from django.tasks.signals import task_enqueued, task_finished, task_started

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.jobs import run_job
from app.entrypoints.web import tasks as backend
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.requester import Requester
from app.modules.jobs import JobState
from conftest import Run

type Cli = Callable[..., Run]


@pytest.fixture
def app(paths: AppPaths, cli: Cli) -> Iterator[Application]:
    cli("status")  # migrates the core database
    program = Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))
    program.sessions["serve"].interface.ready(program)  # type: ignore[attr-defined]  # only the session of `serve` has it
    previous = signal.getsignal(signal.SIGTERM)
    yield program
    signal.signal(signal.SIGTERM, previous)
    backend.install(None)


@pytest.fixture
def fake_tasks(app: Application) -> ModuleType:
    from fakes import tasks  # noqa: PLC0415 - Django is set up only now

    assert app.queue is not None
    return tasks


def _run(app: Application, job: str) -> ExitCode:
    """The executor takes the job; its job process runs it (here in this process) and ends, which
    lets go of the job's lock: only then has the job ended for its result (DAT-10)."""
    assert app.queue is not None
    taken = app.queue.store.take(int(job))
    assert taken is not None
    try:
        return run_job(app, int(job))
    finally:
        os.close(taken.lock)


def test_a_task_becomes_a_job_and_its_result_comes_back(
    app: Application, fake_tasks: ModuleType
) -> None:
    sent: list[str] = []
    for name, signal_ in (("enqueued", task_enqueued), ("started", task_started),
                          ("finished", task_finished)):  # fmt: skip
        signal_.connect(lambda name=name, **_: sent.append(name), weak=False, dispatch_uid=name)
    try:
        result = fake_tasks.add.using(priority=7).enqueue(2, 3)
        assert result.status == TaskResultStatus.READY
        assert app.queue is not None
        job = app.queue.store.get(int(result.id))
        assert job is not None
        assert (job.command, job.priority, job.way, job.state) == (
            "fakes.tasks.add",
            7,
            "cli",
            JobState.QUEUED,
        )
        assert _run(app, result.id) == ExitCode.SUCCESS
        result.refresh()
        assert (result.status, result.return_value, result.attempts) == (
            TaskResultStatus.SUCCESSFUL,
            5,
            1,
        )
        assert result.args == [2, 3]
        assert result.finished_at is not None
    finally:
        for name in ("enqueued", "started", "finished"):
            for signal_ in (task_enqueued, task_started, task_finished):
                signal_.disconnect(dispatch_uid=name)
    assert sent == ["enqueued", "started", "finished"]


def test_a_failing_task_keeps_its_error_with_an_error_id(
    app: Application, fake_tasks: ModuleType
) -> None:
    result = fake_tasks.explode.enqueue()
    assert _run(app, result.id) == ExitCode.UNEXPECTED
    result.refresh()
    assert result.status == TaskResultStatus.FAILED
    (error,) = result.errors
    assert error.exception_class is ValueError
    assert "error ID E-" in error.traceback
    with pytest.raises(ValueError, match="failed"):
        _ = result.return_value


def test_a_task_queued_through_an_access_from_outside_keeps_the_access(
    app: Application, fake_tasks: ModuleType
) -> None:
    through = Requester("anna", "read", frozenset({"dir_job"}), access="script")
    with backend.on_behalf(through, "api"):
        result = fake_tasks.which_attempt.enqueue()
    assert app.queue is not None
    job = app.queue.store.get(int(result.id))
    assert job is not None
    assert (job.actor, job.way, job.access) == ("anna", "api", "script")


def test_a_task_gets_its_context_and_counts_against_the_account_that_queued_it(
    app: Application, fake_tasks: ModuleType
) -> None:
    with backend.on_behalf(Requester("anna", "operate", frozenset()), "web"):
        result = fake_tasks.which_attempt.enqueue()
    assert app.queue is not None
    job = app.queue.store.get(int(result.id))
    assert job is not None
    assert (job.actor, job.way, job.share) == ("anna", "web", "account:anna")
    assert _run(app, result.id) == ExitCode.SUCCESS
    result.refresh()
    assert result.return_value == 1


def test_a_deferred_task_waits_until_it_is_due(app: Application, fake_tasks: ModuleType) -> None:
    later = datetime.now(UTC) + timedelta(hours=1)
    result = fake_tasks.add.using(run_after=later).enqueue(1, 1)
    assert app.queue is not None
    assert app.queue.store.take(int(result.id)) is None
    assert app.queue.store.heads(datetime.now(UTC)) == ()


def test_identical_waiting_calls_are_one_job(fake_tasks: ModuleType) -> None:
    first = fake_tasks.add.enqueue(4, 4)
    second = fake_tasks.add.enqueue(4, 4)
    other = fake_tasks.add.enqueue(4, 5)
    assert first.id == second.id != other.id


def test_only_tasks_of_the_queue_are_results(fake_tasks: ModuleType) -> None:
    task_backend = fake_tasks.add.get_backend()
    with pytest.raises(TaskResultDoesNotExist):
        task_backend.get_result("999")
    with pytest.raises(TaskResultDoesNotExist):
        task_backend.get_result("not-a-number")
    with pytest.raises(InvalidTask):
        backend.load("app.bootstrap.Bootstrap")
    with pytest.raises(InvalidTask):
        backend.load("fakes.missing.task")
