"""The queue through the wired program: CLI, worker process, job processes (DAT-10)."""

import io
import json
import logging
import os
import re
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.cli import run
from app.entrypoints.cli.output import Output
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.kernel.requester import TERMINAL, Requester
from app.kernel.threads import ProgramThread
from app.modules.jobs import JobExecutor, JobState
from app.platform import locks, restore_handover
from app.platform.audit import Way
from conftest import BACKUP_ENDINGS, Run
from databases import live

ANNA = Requester("anna", "operate", frozenset())
# A backup through the worker takes a few seconds, also under the load of all tests at once.
_PATIENCE_SECONDS = 60

type Cli = Callable[..., Run]


def _program(paths: AppPaths) -> Application:
    return Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))


def _rows(paths: AppPaths, query: str) -> list[tuple[object, ...]]:
    with closing(live(paths.core_db)) as connection:
        return connection.execute(query).fetchall()


@contextmanager
def _serve_runs(paths: AppPaths) -> Iterator[tuple[Application, JobExecutor]]:
    """`serve` holds the instance lock, and its worker process runs the queue."""
    app = _program(paths)
    assert app.queue is not None
    stop = threading.Event()
    executor = app.queue.executor(logging.WARNING)
    # As in the program (processes.py): the thread closes its connections when it ends.
    worker = ProgramThread(target=executor.run, args=(stop, 0.05))
    with locks.held(paths.instance_lock, wait=False) as mine:
        assert mine
        worker.start()
        try:
            yield app, executor
        finally:
            stop.set()
            worker.join()


def test_a_long_command_is_a_job_and_the_cli_shows_its_result(cli: Cli, paths: AppPaths) -> None:
    cli("status")  # migrates the core database; before, a backup runs at once (DAT-04)
    run = cli("backup", "--json")
    assert run.code == ExitCode.SUCCESS, run.stderr
    report = json.loads(run.stdout)
    assert report["name"].endswith(BACKUP_ENDINGS)
    listed = cli("dir", "job", "--json")
    (job,) = json.loads(listed.stdout)["jobs"]
    assert (job["command"], job["task"], job["state"], job["exit_code"]) == (
        "backup",
        None,
        "finished",
        0,
    )
    assert "backup  finished" in cli("dir", "job").stdout
    stored = _rows(paths, "SELECT way, actor, result FROM job")
    assert stored[0][:2] == ("cli", None)
    assert json.loads(str(stored[0][2]))["name"] == report["name"]
    # The job process recorded it once, with the way it came in (LOG-14).
    assert _rows(paths, "SELECT way, command, exit_code FROM audit") == [("cli", "backup", 0)]


def test_a_job_that_fails_keeps_its_error_and_the_cli_shows_it(cli: Cli) -> None:
    cli("status")
    run = cli("verify", "none.tar.gz")
    assert run.code == ExitCode.INPUT
    assert "none.tar.gz" in run.stderr
    shown = cli("type", "job", "1")
    assert "Job 1: verify" in shown.stdout
    assert "Error: " in shown.stdout
    # What its process used, from the kernel once it ended (UI-13).
    assert re.search(r"Used: \d+% of a core on average, at most \d+\.\d MB", shown.stdout)
    assert (
        json.loads(cli("type", "job", "1", "--json").stdout)["error"]["key"] == "backup_not_found"
    )


def test_with_serve_running_the_cli_waits_for_the_worker(cli: Cli, paths: AppPaths) -> None:
    cli("status")
    seen: list[object] = []
    with _serve_runs(paths) as (app, executor):
        assert app.queue is not None
        queue = app.queue
        ended = threading.Event()

        def watch() -> None:
            """A job that does not end says what the queue saw and stops, not the time limit."""
            if ended.wait(_PATIENCE_SECONDS):
                return
            jobs = _rows(paths, "SELECT id, status, attempt, due, error FROM job")
            seen.append((jobs, executor.running, executor.waiting))
            for job, *_ in jobs:
                queue.request_stop(int(str(job)))
                queue.store.cancel(int(str(job)))

        watchdog = ProgramThread(target=watch)
        watchdog.start()
        try:
            run = cli("backup")
        finally:
            ended.set()
            watchdog.join()
    assert not seen, f"the job did not end within {_PATIENCE_SECONDS} s: {seen}"
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert "Created " in run.stdout
    assert _rows(paths, "SELECT status, exit_code FROM job") == [("finished", 0)]


def test_before_the_first_migration_a_backup_runs_at_once(cli: Cli, paths: AppPaths) -> None:
    run = cli("backup")
    assert run.code == ExitCode.SUCCESS, run.stderr
    # Nothing was queued: there is no core database yet, or one without the job table.
    unqueued = not paths.core_db.exists()
    assert unqueued or _rows(paths, "SELECT name FROM sqlite_schema WHERE name = 'job'") == []


def test_a_dry_run_runs_at_once_and_queues_nothing(cli: Cli, paths: AppPaths) -> None:
    cli("status")
    assert cli("backup", "--dry-run").code == ExitCode.SUCCESS
    assert _rows(paths, "SELECT count(*) FROM job") == [(0,)]


def test_the_worker_process_runs_the_queue_until_sigterm(cli: Cli, paths: AppPaths) -> None:
    cli("status")
    app = _program(paths)
    assert app.queue is not None
    command = app.command_by_key("backup")
    environ = {**os.environ, PATHS_VARIABLE: paths_variable(paths)}
    with locks.held(paths.instance_lock, wait=False):
        job = app.queue.submit(command, {}, requester=ANNA, way=Way.API)
        worker = subprocess.Popen([sys.executable, "-m", "app.processes"], env=environ)
        try:
            deadline = time.monotonic() + 30
            while (found := app.queue.store.get(job)) is not None and not found.ended:
                assert time.monotonic() < deadline, found
                time.sleep(0.1)
            assert found is not None
            assert (found.state, found.actor, found.way) == (JobState.FINISHED, "anna", "api")
        finally:
            worker.send_signal(signal.SIGTERM)
            code = worker.wait(30)
    assert code == 0


def test_a_restore_job_is_entered_again_into_the_restored_data(cli: Cli, paths: AppPaths) -> None:
    cli("status")
    name = json.loads(cli("backup", "--json").stdout)["name"]
    run = cli("restore", name, "--yes")
    assert run.code == ExitCode.SUCCESS, run.stderr
    rows = _rows(paths, "SELECT id, command, status, error FROM job ORDER BY id")
    # The backup's own job was still running when the backup copied the database.
    assert rows == [(1, "backup", "stopped", "job_restored"), (2, "restore", "finished", None)]


def test_a_restore_whose_number_the_backup_holds_ends_under_its_new_number(
    cli: Cli, paths: AppPaths
) -> None:
    """BAK-04, DAT-10: the waiting command line finds its job where the restored data put it."""
    cli("status")
    cli("backup")
    name = json.loads(cli("backup", "--json").stdout)["name"]
    with closing(live(paths.core_db)) as connection:  # a fresh installation: its job 1 is new
        connection.execute("DELETE FROM job")
        connection.commit()
    restored = cli("restore", name, "--yes", "--json")
    assert restored.code == ExitCode.SUCCESS, restored.stderr
    assert json.loads(restored.stdout)["name"] == name
    rows = _rows(paths, "SELECT id, command, status FROM job ORDER BY id")
    assert rows == [(1, "backup", "finished"), (2, "backup", "stopped"), (3, "restore", "finished")]


def test_ctrl_c_while_waiting_takes_a_waiting_job_out(cli: Cli, paths: AppPaths) -> None:
    cli("status")
    app = _program(paths)
    assert app.queue is not None
    command = app.command_by_key("backup")
    job = app.queue.submit(command, {}, requester=TERMINAL, way=Way.CLI)
    stderr = io.StringIO()
    output = Output(io.StringIO(), stderr, app.translator, no_color=True)
    ended = run._wait(app, job, lambda: True, output)
    assert ended is not None
    assert ended.state is JobState.STOPPED
    code, outcome = run._job_outcome(app, command, job, ended, output, as_json=False)
    assert (code, outcome) == (ExitCode.ABORTED, None)
    assert "Job 1 was stopped." in stderr.getvalue()


def test_wait_stays_until_the_job_process_releases_its_lock(cli: Cli, paths: AppPaths) -> None:
    """A job process stores its end before exiting; `_wait` stays until its lock is free."""
    cli("status")
    app = _program(paths)
    assert app.queue is not None
    command = app.command_by_key("backup")
    job = app.queue.submit(command, {}, requester=TERMINAL, way=Way.CLI)
    taken = app.queue.store.take(job)
    assert taken is not None
    app.queue.store.complete(job, status="finished", exit_code=0, result='{"name":"x.tar.gz"}')
    released = threading.Event()

    def release_later() -> None:
        time.sleep(0.3)
        os.close(taken.lock)
        released.set()

    thread = threading.Thread(target=release_later)
    thread.start()
    try:
        output = Output(io.StringIO(), io.StringIO(), app.translator, no_color=True)
        ended = run._wait(app, job, lambda: False, output)
    finally:
        thread.join(5)
    assert released.is_set()
    assert ended is not None
    assert ended.state is JobState.FINISHED
    assert job not in app.queue.store.running()


def test_wait_stays_while_serve_still_switches_the_restore_its_job_handed_over(
    cli: Cli, paths: AppPaths
) -> None:
    """BAK-04, DAT-11: the restore's job process ended for the switch and let go of its lock;
    the command line waits for `serve`, which ends it and starts it again, and never reports the
    job interrupted while the switch is still to come."""
    cli("status")
    app = _program(paths)
    assert app.queue is not None
    command = app.command_by_key("restore")
    job = app.queue.submit(command, {"name": "x.tar.gz"}, requester=TERMINAL, way=Way.CLI)
    taken = app.queue.store.take(job)
    assert taken is not None
    serve = locks.take(paths.instance_lock)
    assert serve is not None
    restore_handover.write(
        paths.run,
        restore_handover.Handover(
            by=restore_handover.SERVE,
            pid=0,
            job=job,
            name="x.tar.gz",
            folder=".restore-1",
            loaded=None,
            part=None,
            files=1,
            safety="s.tar.gz",
            exit_code=0,
            result="{}",
        ),
    )
    os.close(taken.lock)  # the worker ended the job's process before the switch
    switched = threading.Event()

    def switch_later() -> None:
        time.sleep(1.0)
        switched.set()
        restore_handover.remove(paths.run)

    thread = threading.Thread(target=switch_later)
    thread.start()
    try:
        output = Output(io.StringIO(), io.StringIO(), app.translator, no_color=True)
        ended = run._wait(app, job, lambda: False, output)
        after_the_switch = switched.is_set()
    finally:
        thread.join(5)
        os.close(serve)
        restore_handover.remove(paths.run)
    assert after_the_switch
    assert ended is not None
