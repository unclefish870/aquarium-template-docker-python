"""Django Tasks on the program's queue: `@task` functions become jobs of the executor.

Program code queues background work with Django's own API:

    from django.tasks import task

    @task(priority=10)
    def send_report(month: str) -> int: ...

    result = send_report.enqueue("2026-10")
    result.refresh(); result.status, result.return_value

`QueueBackend` puts each call into the queue in `core.sqlite` through the same `SubmitJob` as
the long-running catalog commands: it waits its turn by the fair order, starts when the
container has room, and runs in a job process of its own with a time limit. `run_after`
defers it, `priority` moves it forward, `get_result()` reads its job. The signals `task_enqueued`,
`task_started` and `task_finished` are sent as Django sends them.

The task function lives at module level, as Django requires, in code that speaks Django's task API
(a Django app, a library); a program function is a queued catalog command or a task with items
instead (DAT-10). Catalog commands do not go through here: the CLI queues `backup`, `verify` and
`restore` without Django (DAT-04).
"""

import json
import logging
import signal
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

# Any (QUA-02): Django's tasks take and return any value.
from typing import Any

from django.tasks import Task, TaskContext, TaskResult, TaskResultStatus
from django.tasks.backends.base import BaseTaskBackend
from django.tasks.base import TaskError
from django.tasks.exceptions import InvalidTask, TaskResultDoesNotExist
from django.tasks.signals import task_enqueued, task_finished, task_started
from django.utils.json import normalize_json
from django.utils.module_loading import import_string

from app.entrypoints.application import Application
from app.entrypoints.jobs import JobQueue, store_events
from app.kernel.errors import new_error_id
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.requester import Requester
from app.modules.jobs import JobAttempt, JobFailure, JobState, QueuedJob
from app.platform.files import parse_json

logger = logging.getLogger(__name__)

type AnyTask = Task[..., Any]
type AnyResult = TaskResult[..., Any]

# Seconds a task may run before it is stopped like `stop job` (DAT-10).
TIME_LIMIT = 6 * 60 * 60
# The argument under which a job keeps the task's positional and keyword arguments, as JSON.
CALL = "call"

_STATUS = {
    JobState.QUEUED: TaskResultStatus.READY,
    JobState.RUNNING: TaskResultStatus.RUNNING,
    JobState.INTERRUPTED: TaskResultStatus.FAILED,
    JobState.STOPPED: TaskResultStatus.FAILED,
    JobState.FAILED: TaskResultStatus.FAILED,
    JobState.FINISHED: TaskResultStatus.SUCCESSFUL,
}

# The queue of this process's program; set when Django is set up for it (startup.py).
_queue: JobQueue | None = None
# Who queues the tasks of the current request or command, and how; the program itself without one.
_behalf: ContextVar[tuple[Requester | None, str]] = ContextVar("task_behalf", default=(None, "cli"))


def install(queue: JobQueue | None) -> None:
    """Connects the backend to the queue of the program Django was set up for."""
    global _queue  # noqa: PLW0603 - one program per process, as Django's settings
    _queue = queue


@contextmanager
def on_behalf(requester: Requester, way: str) -> Iterator[None]:
    """Tasks queued in the block count against this account's share and way.

    A task queued by a call through an access from outside keeps that access (UI-18): the audit
    names it, and the job runs with the access's rights.
    """
    token = _behalf.set((requester, way))
    try:
        yield
    finally:
        _behalf.reset(token)


class QueueBackend(BaseTaskBackend):
    """The program's queue as a backend of Django Tasks."""

    supports_defer = True
    supports_priority = True
    supports_get_result = True
    supports_async_task = False

    def enqueue[**P, R](
        self, task: Task[P, R], args: list[Any], kwargs: dict[str, Any]
    ) -> TaskResult[P, R]:
        """Puts a call of the task into the queue as a job and returns its result."""
        self.validate_task(task)
        queue = _connected()
        call = json.dumps({"args": normalize_json(list(args)), "kwargs": normalize_json(kwargs)})
        requester, way = _behalf.get()
        job = queue.submitter(
            task.module_path,
            {CALL: call},
            actor=None if requester is None else requester.account,
            way=way,
            time_limit=TIME_LIMIT,
            priority=task.priority,
            due=task.run_after,
            requester=requester,
        )
        result = self.get_result(str(job))
        task_enqueued.send(type(self), task_result=result)
        return result  # type: ignore[return-value]  # the job holds a call of this task

    def get_result(self, result_id: str) -> AnyResult:
        """The job of a task call as Django's `TaskResult`."""
        queue = _connected()
        job = queue.store.get(int(result_id)) if result_id.isdecimal() else None
        if job is None:
            raise TaskResultDoesNotExist(result_id)
        if job.ended and not job.settled(queue.store.running()):
            job = job.as_running()  # its process still holds it (DAT-10)
        try:
            task = load(job.command)
        except InvalidTask as error:
            raise TaskResultDoesNotExist(result_id) from error
        return as_result(task, job, queue.store.attempts(job.id), self.alias)


def load(path: str) -> AnyTask:
    """The task at this path, which must be a task of this backend.

    Raises:
        InvalidTask: Nothing at the path is a task of the queue.
    """
    try:
        found = import_string(path)
    except ImportError as error:
        raise InvalidTask(f"{path!r} is not a task") from error
    if not isinstance(found, Task) or not isinstance(found.get_backend(), QueueBackend):
        raise InvalidTask(f"{path!r} is not a task of the program's queue")
    return found


def as_result(
    task: AnyTask, job: QueuedJob, attempts: tuple[JobAttempt, ...], backend: str
) -> AnyResult:
    """Django's view of a task's job: state, times, attempts, errors and return value."""
    call = parse_json(str(job.arguments.get(CALL) or '{"args": [], "kwargs": {}}'))
    failures = [attempt.failure for attempt in attempts]
    if job.error is not None:
        failures.append(job.error)
    started = job.state is not JobState.QUEUED or job.attempt > 1
    result: AnyResult = TaskResult(
        task=task,
        id=str(job.id),
        status=_STATUS[job.state],
        enqueued_at=job.created,
        started_at=job.started if job.attempt == 1 else (attempts[0].ended if attempts else None),
        finished_at=job.ended_at,
        last_attempted_at=job.started,
        args=call["args"],
        kwargs=call["kwargs"],
        backend=backend,
        errors=[_error(failure) for failure in failures],
        worker_ids=[f"job-{job.id}"] * (job.attempt if started else 0),
    )
    if job.state is JobState.FINISHED and job.result is not None:
        object.__setattr__(result, "_return_value", parse_json(job.result))
    return result


def run(app: Application, job: QueuedJob) -> ExitCode:
    """Runs one task call in this job process and stores how it ended (DAT-10).

    SIGTERM from the executor ends the task like Ctrl+C; the executor records why.
    """
    queue = app.queue
    if queue is None:  # pragma: no cover - run_job checks it first
        raise RuntimeError(job.id)
    _serve_interface(app).ready(app)
    install(queue)
    try:
        task = load(job.command)
    except InvalidTask:
        error_id = new_error_id()
        logger.error(
            Event.JOB_PROCESS_FAILED, extra={"job": job.id, "exit_code": "", "reason": "task"}
        )
        failure = JobFailure("task_unknown", {"task": job.command}, ExitCode.UNEXPECTED, error_id)
        store_events()
        queue.store.complete(job.id, status="finished", exit_code=failure.exit_code, error=failure)
        return ExitCode.UNEXPECTED
    backend = task.get_backend()
    result = as_result(task, job, queue.store.attempts(job.id), backend.alias)
    task_started.send(type(backend), task_result=result)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        if task.takes_context:
            value = task.call(TaskContext(task_result=result), *result.args, **result.kwargs)
        else:
            value = task.call(*result.args, **result.kwargs)
    except KeyboardInterrupt:
        return ExitCode.ABORTED
    except Exception as error:
        error_id = new_error_id()
        logger.critical(Event.UNEXPECTED_ERROR, exc_info=True, extra={"error_id": error_id})
        kind = type(error)
        params = {"task": job.command, "exception": f"{kind.__module__}.{kind.__qualname__}"}
        failure = JobFailure("task_failed", params, ExitCode.UNEXPECTED, error_id)
        store_events()
        queue.store.complete(job.id, status="finished", exit_code=failure.exit_code, error=failure)
        _finished(backend, task, queue, job.id)
        return ExitCode.UNEXPECTED
    stored = json.dumps(normalize_json(value), separators=(",", ":"))
    store_events()
    queue.store.complete(job.id, status="finished", exit_code=ExitCode.SUCCESS, result=stored)
    _finished(backend, task, queue, job.id)
    return ExitCode.SUCCESS


def _finished(backend: BaseTaskBackend, task: AnyTask, queue: JobQueue, job: int) -> None:
    ended = queue.store.get(job)
    if ended is not None:
        result = as_result(task, ended, queue.store.attempts(job), backend.alias)
        task_finished.send(type(backend), task_result=result)


def _error(failure: JobFailure) -> TaskError:
    """A failure as Django's `TaskError`; the traceback is in the error log, under its ID."""
    path = failure.params.get("exception")
    reference = f"error ID {failure.error_id}" if failure.error_id else failure.key
    return TaskError(
        exception_class_path=str(path) if path else "app.kernel.errors.AppError",
        traceback=f"{failure.key}: {reference}",
    )


def _connected() -> JobQueue:
    if _queue is None:
        raise InvalidTask("The program's queue is not set up in this process")
    return _queue


def _serve_interface(app: Application) -> Any:
    """The Django interface of `serve`, which sets Django up for this program."""
    return app.sessions["serve"].interface  # type: ignore[attr-defined]  # only the session of `serve` has the interface
