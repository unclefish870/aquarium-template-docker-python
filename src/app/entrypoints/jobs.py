"""The queue as the entry points use it (DAT-10), and what a job process runs.

A long-running command (`queued` in the catalog) is not called where it arrives: the CLI, the API
and the pages put it into the queue, and a job process runs it. That process is started by the
executor in the worker process of `serve`, or by the CLI itself when no `serve` runs.
"""

import json
import logging
import signal
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.catalog.model import Command
from app.catalog.schema import to_json
from app.entrypoints.application import Application, perform
from app.kernel.approval import ApprovalNeededError
from app.kernel.errors import AdapterError, AppError, new_error_id
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode, ExitStatus
from app.kernel.requester import Requester
from app.modules.jobs import (
    ApprovalRequest,
    Counts,
    Interruption,
    JobExecutor,
    JobFailure,
    JobReport,
    JobState,
    QueuedJob,
    QueueStore,
    ReadOutput,
    SubmitJob,
    retried,
    retry_pause,
)
from app.platform import locks, restore_handover
from app.platform.audit import Way
from app.platform.log import as_fields

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class JobQueue:
    """What the entry points need of the queue; bootstrap.py builds it.

    Attributes:
        submitter: Queues a command (`SubmitJob`).
        store: The job table as the queue.
        request_stop: Asks a job to stop; its executor ends it.
        run_items: Runs the items of an item job in its job process (`RunItems`).
        executor: Builds an executor whose job processes log to the console at this level, `None`
            for `log.level`: the worker process's, or the CLI's own.
        instance_lock: Held while `serve` runs, and with it the worker process.
        ready: Tells whether the core database is at the program's version, so that a command
            that works on data of any version can go through the queue (DAT-04).
        interruption: Ctrl+C while the CLI waits.
        read_output: Reads a job's output for its account or an administrator (the API).
        requester_of: Who a job runs for, by the account that queued it (`None`: the terminal)
            and the access from outside it came through, for a command that gets the requester,
            such as `export <object>`.
        progress: The items of a job per state, for the bar in a terminal; `None` for a job
            without items.
    """

    submitter: SubmitJob
    store: QueueStore
    request_stop: Callable[[int], None]
    run_items: Callable[[int], JobReport]
    executor: Callable[[int | None], JobExecutor]
    instance_lock: Path
    ready: Callable[[], bool]
    interruption: Interruption
    read_output: ReadOutput
    requester_of: Callable[[str | None, str | None], Requester]
    progress: Callable[[int], Counts | None] = field(default=lambda _job: None)

    def submit(
        self,
        command: Command,
        arguments: Mapping[str, object],
        *,
        requester: Requester,
        way: Way,
    ) -> int:
        """Queues a command and returns its job.

        Args:
            command: The catalog entry; `queued`.
            arguments: The use case's arguments; `dry_run` and `requester` are left out.
            requester: Who asks; the terminal in a terminal.
            way: How the command reached the program.

        Raises:
            AppError: The arguments do not fit, the job to continue runs already, or it is
                another account's.
        """
        values = {k: v for k, v in arguments.items() if k not in {"dry_run", "requester"}}
        limit = None if command.time_limit is None else command.time_limit * 60
        return self.submitter(
            command.key,
            values,
            actor=requester.account,
            way=way.value,
            time_limit=limit,
            requester=requester,
        )

    def worker_runs(self) -> bool:
        """Whether `serve` runs, so that its worker process takes the job."""
        return locks.is_held(self.instance_lock)

    def usable(self, command: Command) -> bool:
        """Whether the command goes through the queue now.

        A command that works on data of any version (`prepares_data` off: backup, verify,
        restore) runs at once in the CLI while the core database is not at the program's
        version, so that a roll-back after a failed update always works.
        """
        return command.prepares_data or self.ready()


def run_job(app: Application, number: int) -> ExitCode:
    """Runs one job in this process, the job process (DAT-10); stores how it ended.

    SIGTERM from the executor ends the command like Ctrl+C; an item job instead finishes its
    current items first and saves its state. Who sent it, and why, the executor records.

    Args:
        app: The wired program, its `queue` included.
        number: The job; the executor took it and handed its lock to this process.

    Returns:
        The command's exit code.
    """
    queue = app.queue
    if queue is None:  # the core database is not prepared; the executor never does this
        raise RuntimeError(f"job {number} needs the queue of a prepared program")
    job = queue.store.get(number)
    if job is None or job.state is not JobState.RUNNING:
        fields = {"job": number, "exit_code": "", "reason": "state"}
        logger.error(Event.JOB_PROCESS_FAILED, extra=fields)
        return ExitCode.UNEXPECTED
    if all(command.key != job.command for command in app.commands):
        from app.entrypoints.web import tasks  # noqa: PLC0415 - Django only for a task's job

        return tasks.run(app, job)  # a call of a Django task
    command = app.command_by_key(job.command)
    arguments: dict[str, object] = dict(job.arguments)
    call = _call(app, queue, command, job, arguments)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        outcome = perform(
            app,
            command,
            call,
            way=Way(job.way),
            actor=job.actor,
            arguments=arguments,
            access=job.access,
        )
    except KeyboardInterrupt:
        return ExitCode.ABORTED
    except AppError as error:
        _refused(queue.store, job, command, error)
        return error.exit_code
    except Exception:
        error_id = new_error_id()
        logger.critical(Event.UNEXPECTED_ERROR, exc_info=True, extra={"error_id": error_id})
        failure = JobFailure("job_unexpected", {}, ExitCode.UNEXPECTED, error_id)
        store_events()
        queue.store.complete(number, status="finished", exit_code=failure.exit_code, error=failure)
        return ExitCode.UNEXPECTED
    store_events()
    code = outcome.exit_status() if isinstance(outcome, ExitStatus) else ExitCode.SUCCESS
    result = json.dumps(to_json(outcome, command.schema_version), separators=(",", ":"))
    # A restore's switch comes after this process ended, from `serve` or the caller, which
    # enters the job again into the backup's job table (`finish_restore`).
    if not command.replaces_data:
        stopped = isinstance(outcome, JobReport) and outcome.state is JobState.STOPPED
        status = "stopped" if stopped else "finished"
        queue.store.complete(number, status=status, exit_code=int(code), result=result)
    return code


def finish_restore(
    app: Application,
    by: str,
    finish: Callable[[str], object | None],
    checked: Callable[[object], str | None] = lambda _switched: None,
) -> int | None:
    """Switches a restore its job handed over to this process, and enters the job again (BAK-04).

    `serve`'s switch calls it before anything else, the caller of a job once the job's process
    ended (platform/restore_handover.py). The job table is the backup's afterward: the job is
    entered into it again with its result, under a new number when the backup's jobs hold its own;
    a command line that waits for it finds it there. Only then do the modules' checks of /data run
    (BAK-08), and their findings go into the job's result: a check that takes long or a process
    that ends meanwhile leaves the job table as the switch left it. A failed switch leaves the data
    as it was and ends the job with its error there; a failure after the switch, while migrating,
    enters the job again with its error into the backup's job table, never onto another job of the
    same number. The job's call was audited when it ran (LOG-14); the switch is no call of its own.

    Args:
        app: The wired program.
        by: Who this process is: `serve` or `caller`.
        finish: The restore's switch (module `backup`): the restore it switched, `None` when
            none was handed over to this process.
        checked: The job's result with what the checks found on the switched restore, `None`
            when it stays as it is.

    Returns:
        The job's number after the switch, `None` when no restore was handed over to this process.
    """
    queue = app.queue
    handover = restore_handover.read(app.paths.run)
    if queue is None or handover is None or handover.by != by:
        return None
    job = queue.store.get(handover.job)  # from the job table before the switch
    try:
        switched = finish(by)
        if switched is None:
            return None
    except AppError as error:
        return _failed_switch(queue.store, app.paths.run, handover.job, job, _failed(error))
    except Exception:
        error_id = new_error_id()
        logger.critical(Event.UNEXPECTED_ERROR, exc_info=True, extra={"error_id": error_id})
        failure = JobFailure("job_unexpected", {}, ExitCode.UNEXPECTED, error_id)
        return _failed_switch(queue.store, app.paths.run, handover.job, job, failure)
    store_events()
    if job is None:
        return handover.job
    result = getattr(switched, "result", None) or handover.result
    restored = queue.store.restored(job, exit_code=handover.exit_code, result=result)
    if restored != job.id:  # the command line `serve` starts again waits for the new number
        restore_handover.renumber_calls(app.paths.run, job.id, restored)
    found = checked(switched)
    if found is not None:
        store_events()
        queue.store.complete(
            restored, status="finished", exit_code=handover.exit_code, result=found
        )
    return restored


def _failed_switch(
    store: QueueStore, run: Path, number: int, job: QueuedJob | None, failure: JobFailure
) -> int:
    """Ends the job of a restore whose switch failed, in whichever job table holds it now.

    A switch that failed before the files changed leaves the job table as it was, with the job in
    it. One that failed afterward, while migrating, left the backup's job table, whose job of the
    same number, if any, is another one: the job is entered again there, with its error, and the
    command line that waits for it waits for its new number.
    """
    store_events()
    if job is None or _same_job(store.get(number), job):
        store.complete(number, status="finished", exit_code=failure.exit_code, error=failure)
        return number
    restored = store.restored(job, exit_code=failure.exit_code, result="")
    store.complete(restored, status="finished", exit_code=failure.exit_code, error=failure)
    if restored != number:
        restore_handover.renumber_calls(run, number, restored)
    return restored


def _same_job(found: QueuedJob | None, job: QueuedJob) -> bool:
    """Whether the job table still holds the job read before the switch."""
    return found is not None and (found.command, found.created, found.actor) == (
        job.command,
        job.created,
        job.actor,
    )


def store_events() -> None:
    """Waits until the job's events are in the event table, before its end is stored.

    The event table writes in a thread of its own (LOG-09); whoever sees the job ended, the Vue
    app polling for it for example, then finds its events too.
    """
    for handler in logging.getLogger().handlers:
        handler.flush()


def _call(
    app: Application,
    queue: JobQueue,
    command: Command,
    job: QueuedJob,
    arguments: dict[str, object],
) -> Callable[[], object]:
    """What the job process calls: the items of an item job, or the command's use case."""
    if job.task is not None:
        return lambda: queue.run_items(job.id)
    action = app.actions[command.key]
    if command.dry_run:
        arguments["dry_run"] = False
    if command.requester:
        arguments["requester"] = queue.requester_of(job.actor, job.access)
    if command.approval:  # it counts for this run alone (DAT-10)
        arguments["approval"] = queue.store.take_approval(job.id)
    return lambda: action(**arguments)


def _refused(store: QueueStore, job: QueuedJob, command: Command, error: AppError) -> None:
    """The command ended with an error of the program: it asks a person, tries again or failed."""
    if command.approval and isinstance(error, ApprovalNeededError):
        _asks(store, job, error)
        return
    store_events()
    temporary = isinstance(error, AdapterError) and error.temporary
    _failed_or_retried(store, job, command, _failed(error), temporary=temporary)


def _asks(store: QueueStore, job: QueuedJob, asked: ApprovalNeededError) -> None:
    """Lets the job wait for a person's approval; this process ends (DAT-10).

    The event names the question, never its values, such as the name of a file.
    """
    store_events()
    request = ApprovalRequest.ask(
        asked.question,
        asked.values,
        needs_input=asked.needs_input,
        now=datetime.now(UTC),
        valid_for=asked.valid_for,
    )
    if store.wait(job.id, request):  # else `stop job` came first
        fields = {"job": job.id, "command": job.command, "question": asked.question}
        logger.warning(Event.JOB_WAITING, extra=fields)
        store_events()


def _failed_or_retried(
    store: QueueStore, job: QueuedJob, command: Command, failure: JobFailure, *, temporary: bool
) -> None:
    """Stores the failure, or queues the job again when its command allows it.

    Only a temporary failure is tried again; a refusal that would come back the same way ends
    the job at once. The job process decides in the same transaction that ends the attempt, so
    that whoever waits for the job never sees it failed between two attempts.
    """
    if not (temporary and retried(failure, attempt=job.attempt, retries=command.retries)):
        store.complete(job.id, status="finished", exit_code=failure.exit_code, error=failure)
        return
    pause = retry_pause(job.attempt)
    if not store.retry(job.id, failure, datetime.now(UTC) + timedelta(seconds=pause)):
        return  # `stop job` came first: stopped with this failure
    fields = {
        "job": job.id,
        "command": job.command,
        "attempt": job.attempt,
        "seconds": pause,
        "error": failure.key,
        "error_id": failure.error_id or "",
    }
    logger.warning(Event.JOB_RETRY, extra=fields)


def _failed(error: AppError) -> JobFailure:
    """Logs a failed command as the CLI does (ARC-10, LOG-05) and returns it as data."""
    fields = {"error": error.message_key, **as_fields(error.params)}
    if error.caused_by_input:
        logger.info(Event.COMMAND_REJECTED, extra=fields)
        error_id = None
    else:
        error_id = new_error_id()
        logger.error(Event.COMMAND_FAILED, exc_info=error, extra={**fields, "error_id": error_id})
    params = {key: _plain(value) for key, value in error.params.items()}
    return JobFailure(error.message_key, params, int(error.exit_code), error_id)


def _plain(value: object) -> str | int | bool | None:
    return value if value is None or isinstance(value, bool | int | str) else str(value)
