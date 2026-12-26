"""`serve`: the container's main process, until `docker stop` or Ctrl+C (UI-02, CTR-15).

`serve` is PID 1. It holds the instance lock and runs a short-lived child first, which brings
the core database up to date and makes the one-time setup code, so that PID 1 itself never
loads Django. Then it measures the usable cores and supervises its child processes: one Granian
with Django per web worker, each with one worker on a Unix socket of its own (`--interface wsgi`),
the process that writes the program's documents, where the variant has one
(platform/document_writer.py), the worker process
(the clock loop and the job runner), with the block `external-access` a Granian with MCP over the
network on a Unix socket of its own (`--interface asgi`, MCP-05), and one steward
per way in, a Granian on its port that sends every request to its workers and sends it again until
an answer comes (entrypoints/web/steward.py, DAT-11): the web's on the published port, MCP's on the
port of MCP; and the command line's steward on a Unix socket, which the command lines, the jobs and
the schedules announce their calls to (entrypoints/cli/steward.py). Each Granian names its
interface; Granian's own default would be neither. The web workers build their `Site` through
the factory in app/processes.py; the framework, Django, comes as an `Interface`. It starts with
two web workers; the capacity regulator in the watcher adds more by the load, up to one per usable
core, and drains them again (platform/regulator.py, entrypoints/web/supervisor.py).

The children find the program's paths in `AQUARIUM_PATHS`; the program itself never reads it, so
that a variable set by hand cannot move the data (app/processes.py).
"""

import contextlib
import json
import logging
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Protocol
from wsgiref.types import WSGIApplication

from app.entrypoints.application import Application, Terminal, call_command
from app.entrypoints.cli.calls import CALLS_VARIABLE
from app.entrypoints.cli.calls import steward_command as steward_cli_command
from app.entrypoints.web import granian_log
from app.entrypoints.web.protection import new_setup_code, secret_key
from app.entrypoints.web.site import Site, WebParts
from app.entrypoints.web.steward_state import (
    STEWARD_VARIABLE,
    WEB,
    cli_socket,
    places_of,
    scribe_socket,  # aquarium:variant reef
    socket_path,
)
from app.entrypoints.web.supervisor import Child, RestoreStep, Supervisor
from app.entrypoints.web.update_failed import serve_update_failed
from app.kernel.errors import AppError, BlockedError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.kernel.settings import STEWARD_BODY_MB
from app.modules.backup import BackupList
from app.modules.connections import ConnectionsSettings
from app.platform import (
    cache_store,  # aquarium:part rack-cache
    capacity,
    database_engine,
    locks,
    restore_handover,
    watched,
)
from app.platform.audit import Way
from app.platform.document_writer import SCRIBE_VARIABLE  # aquarium:variant reef
from app.platform.memory_regulator import rack_most  # aquarium:part rack-cache
from app.platform.serve_state import (
    CLI_STEWARD,
    MCP_STEWARD,  # aquarium:block external-access
    SCRIBE,  # aquarium:variant reef
    STEWARD,
    WATCHER,
    WEB_PREFIX,
    ServeState,
    state_path,
)
from app.platform.watcher_state import read_watcher_state
from app.platform.watcher_state import state_file as state_file_of

logger = logging.getLogger(__name__)

PORT = 8080  # the container's port (CTR-10); the deployment maps it
# aquarium:begin block external-access
# The port of MCP over the network (MCP-05): its steward listens there and sends to MCP's Granian
# on its socket; the deployment maps it, best through a reverse proxy with HTTPS that sends `/mcp`
# here.
MCP_PORT = 8081
# The most requests MCP's steward holds at once: as many whole bodies as fit into
# `MCP_STEWARD_MEMORY_SHARE` of the container's memory, between the least and the most; the memory
# regulator keeps that much free beside the web's steward.
MCP_STEWARD_REQUESTS = 64
MCP_STEWARD_REQUESTS_LEAST = 8
MCP_STEWARD_MEMORY_SHARE = 0.025
# The socket of MCP's Granian, below the sockets of the web workers.
MCP_SOCKET = "mcp"
# aquarium:end block external-access
# How long the children may take to end; compose.yaml gives a stopping container 60 seconds.
STOP_SECONDS = 50.0
# The stewards' Granian workers get less, so that Granian ends them itself before `serve` would
# have to kill Granian and leave its workers behind; they hold the callers' connections.
WORKER_STOP_SECONDS = 40
# A web worker and MCP's get two seconds once Granian asked them to end: whatever they still run,
# their steward sends again with the same request ID, and the watcher sees the hard end (DAT-11).
WORKER_KILL_SECONDS = 2
# Granian restarts a web worker whose memory stays above this; the load test backs it.
WORKER_MAX_RSS_MB = 1024
# The most requests the web's steward holds at once; more wait in the kernel's queue of the port.
# Each may have a whole body in memory, so it holds as many as fit into `STEWARD_MEMORY_SHARE` of
# the container's memory, at least `STEWARD_REQUESTS_LEAST`; the memory regulator keeps that much
# free (platform/memory_regulator.py).
STEWARD_REQUESTS = 256
STEWARD_REQUESTS_LEAST = 32
STEWARD_MEMORY_SHARE = 0.10
STEWARD_BODY_BYTES = STEWARD_BODY_MB * 1024 * 1024
SETUP_CODE = "setup_code"
# How long the watcher may take to start, and how often `serve` looks meanwhile.
WATCHER_START_SECONDS = 30.0
WATCHER_LOOK_SECONDS = 0.05
# How often the preparing child runs when the watcher ended it after a freeze.
PREPARE_TRIES = 3
# The files of the run folders a new start keeps: the spools of events.
SPOOL_SUFFIX = "events.jsonl"
# The folders below the run folder belong to the program alone (CTR-13).
RUN_FOLDER_MODE = 0o770

type RunChild = Callable[[Sequence[str], Mapping[str, str]], int]
"""Runs a child process to its end and returns its exit code."""
type StartChild = Callable[[Sequence[str], Mapping[str, str]], subprocess.Popen[bytes]]
"""Starts a child process and returns it."""


class Interface(Protocol):
    """What the web framework adds to `serve`: Django's application."""

    def application(self, web: Site) -> WSGIApplication:
        """Builds the WSGI application of the site; Django also brings its database up to date."""
        ...


class WebServer:
    """The session of `serve`; bootstrap.py builds it with the web's parts and the framework.

    Args:
        parts: What the web interface needs besides the wired program.
        interface: Django's interface.
        supervise: Runs the supervisor; tests replace it.
        cores: Measures the usable cores and the cgroup quota.
        memory: Measures the container's memory, for the web's steward.
        port: The port of the web; tests choose a free one.
        mcp_port: The port of MCP; tests choose a free one.  # aquarium:block external-access
        run_child: Runs the preparing child; tests run it in their own process.
        start_child: Starts the watcher; tests pass their own.
        forbid: Forbids this process every database from the start on; tests, which run the
            preparing child in their own process, pass their own.
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace
        self,
        parts: WebParts,
        interface: Interface,
        *,
        supervise: Callable[[Supervisor], bool] = Supervisor.run,
        cores: Callable[[], tuple[int, str | None]] = capacity.measured_cores,
        memory: Callable[[], capacity.Memory | None] = capacity.read_memory,
        port: int = PORT,
        mcp_port: int = MCP_PORT,  # aquarium:block external-access
        run_child: RunChild | None = None,
        start_child: StartChild | None = None,
        forbid: Callable[[str], None] = database_engine.forbid,
    ) -> None:
        self.parts = parts
        self.interface = interface
        self.port = port
        self.mcp_port = mcp_port  # aquarium:block external-access
        self._supervise = supervise
        self._cores = cores
        self._memory = memory
        self._run_child = run_child or run_to_end
        self._start_child = start_child or _popen
        self._forbid = forbid

    def __call__(
        self,
        app: Application,
        terminal: Terminal,  # noqa: ARG002 - every session runner takes them
        arguments: Sequence[str] = (),  # noqa: ARG002 - every session runner takes them
    ) -> ExitCode:
        """Supervises the web and the worker process until SIGTERM or Ctrl+C."""
        with locks.held(app.paths.instance_lock, wait=False) as mine:
            if not mine:
                raise BlockedError("instance_running", folder=str(app.paths.config))
            state_file = state_path(app.paths.config)
            # From now on `health` sees that `serve` starts, and is unhealthy until both children
            # run; without the file it would take the container for one without `serve`.
            with contextlib.suppress(OSError):  # the supervisor tries again every round
                ServeState(port=self.port).write(state_file)
            try:
                return self._serve(app, state_file)
            finally:
                state_file.unlink(missing_ok=True)  # not /config: the state file in /tmp

    def _serve(self, app: Application, state_file: Path) -> ExitCode:
        paths = app.paths
        # From here on `serve` opens no database: the watcher cannot end PID 1, so PID 1 must never
        # hold one open when the watcher ends every process that does (CTR-15). Its own events go
        # to a spool, which the worker process adds to the event table (LOG-09).
        self._forbid("serve (PID 1) opens no database once it started")
        prepare_run_folders(paths)  # the spool's folder first
        self.parts.record_events()
        # aquarium:begin part rack-cache
        cache_store.empty(paths.rack_cache)  # every start begins with an empty one
        # aquarium:end part rack-cache
        environ = children_environ(paths)
        environ[STEWARD_VARIABLE] = json.dumps(
            {
                "threads": capacity.THREADS,
                "short": capacity.SHORT_REQUESTS,
                "log": asdict(app.settings.log),
                "events": app.settings.modules.of(ConnectionsSettings).webhook_events,
            }
        )
        # The command line's steward: the worker process announces its jobs and schedules there,
        # as does a command line in the container (entrypoints/cli/steward.py).
        calls = cli_socket(paths)
        environ[CALLS_VARIABLE] = str(calls)
        # aquarium:begin variant reef
        # The scribe: every child writes the program's documents through it (DAT-07).
        environ[SCRIBE_VARIABLE] = str(scribe_socket(paths))
        # aquarium:end variant reef
        # The watcher first, before the migrations, so that it watches them (CTR-15).
        watching = state_file_of(paths.watcher)
        watcher = Child(WATCHER, watcher_command)
        watcher.process = self._start_watcher(watcher, environ, watching)
        try:
            return self._serve_with(app, state_file, environ, watcher, watching)
        finally:
            _stop_child(watcher)

    def _serve_with(
        self,
        app: Application,
        state_file: Path,
        environ: dict[str, str],
        watcher: Child,
        watching: Path,
    ) -> ExitCode:
        paths = app.paths
        prepared = self._prepared(environ, watching)
        update = app.update
        if prepared != ExitCode.SUCCESS:
            if update is not None and update.running:  # the migrations of an update failed
                failed = update.fail(f"migrations, exit code {prepared}")
                return serve_update_failed(
                    app.paths.shipped_config / "frontend" / "i18n", failed, self.port, state_file
                )
            return _exit_code(prepared)  # the child reported why
        if update is not None:
            update.finish()
        cores, quota = self._cores()
        most = capacity.most_workers(cores)
        # aquarium:begin part rack-cache
        # Known from the start, before the memory regulator's first budget (DAT-18).
        tmpfs = cache_store.tmpfs_bytes(paths.rack_cache)
        # aquarium:end part rack-cache
        port = self.port
        calls = cli_socket(paths)
        children = [watcher, Child(CLI_STEWARD, partial(steward_cli_command, calls), socket=calls)]
        # aquarium:begin variant reef
        # The scribe ends for a restore's switch like the children with a database, so that no
        # document is written while the files are switched (BAK-04).
        children.append(Child(SCRIBE, scribe_command, socket=scribe_socket(paths), database=True))
        # aquarium:end variant reef
        web = partial(web_child, paths)
        children += [web(n) for n in range(1, capacity.MIN_WORKERS + 1)]
        children.append(Child("worker", worker_command, database=True))
        memory = self._memory()
        limit = None if memory is None else memory.limit
        requests = steward_requests(limit)
        held = requests
        # aquarium:begin block external-access
        mcp_requests = steward_requests(
            limit,
            share=MCP_STEWARD_MEMORY_SHARE,
            least=MCP_STEWARD_REQUESTS_LEAST,
            most=MCP_STEWARD_REQUESTS,
        )
        held += mcp_requests
        mcp_socket = socket_path(paths.sockets, MCP_SOCKET)
        children.append(
            Child(MCP_SOCKET, partial(mcp_command, mcp_socket), socket=mcp_socket, database=True)
        )
        children.append(
            Child(
                MCP_STEWARD,
                partial(steward_command, self.mcp_port, "steward_mcp", mcp_requests),
            )
        )
        # aquarium:end block external-access
        children.append(Child(STEWARD, partial(steward_command, port, requests=requests)))
        supervisor = Supervisor(
            children,
            environ=environ,
            state_file=state_file,
            watcher_state=watching,
            facts=ServeState(
                port=port,
                cores=cores,
                quota=quota,
                workers_by_cores=most,
                threads_limit=capacity.THREADS,
                # aquarium:begin part rack-cache
                rack_most=rack_most(tmpfs),
                cache_tmpfs=tmpfs,
                # aquarium:end part rack-cache
                steward_requests=requests,
                mcp_steward_requests=mcp_requests,  # aquarium:block external-access
                steward_reserve=held * STEWARD_BODY_BYTES,
            ),
            web=web,
            steward_counts=places_of(paths, WEB).counts,
            restore=restore_step(paths),
            stop_seconds=STOP_SECONDS,
        )
        logger.info(
            Event.WEB_STARTED,
            extra={
                "port": port,
                "mcp_port": self.mcp_port,  # aquarium:block external-access
                "cores": cores,
                "quota": quota or "none",
                "workers": capacity.MIN_WORKERS,
                "most_workers": most,
                "threads": capacity.THREADS,
                "steward_requests": requests,
                "mcp_steward_requests": mcp_requests,  # aquarium:block external-access
                # aquarium:begin part rack-cache
                "cache_tmpfs": tmpfs,
                "rack_cache_most": rack_most(tmpfs),
                # aquarium:end part rack-cache
            },
        )
        healthy = self._supervise(supervisor)
        logger.info(Event.WEB_STOPPED)
        return ExitCode.SUCCESS if healthy else ExitCode.UNEXPECTED

    def _start_watcher(
        self, watcher: Child, environ: Mapping[str, str], watching: Path
    ) -> subprocess.Popen[bytes]:
        """Starts the watcher and waits until it watches.

        Raises:
            WatcherError: It ended, or wrote no state within `WATCHER_START_SECONDS`.
        """
        process = self._start_child(list(watcher.command()), environ)
        deadline = time.monotonic() + WATCHER_START_SECONDS
        while True:
            state = read_watcher_state(watching)
            if state is not None and state.pid == process.pid:
                return process
            if process.poll() is not None or time.monotonic() >= deadline:
                _stop_process(process)
                raise WatcherError(f"the watcher did not start ({watching})")
            time.sleep(WATCHER_LOOK_SECONDS)

    def _prepared(self, environ: Mapping[str, str], watching: Path) -> int:
        """Runs the preparing child; again when the watcher ended it after a freeze."""
        for _ in range(PREPARE_TRIES):
            before = read_watcher_state(watching)
            code = self._run_child(prepare_command(), environ)
            after = read_watcher_state(watching)
            froze = (
                before is not None and after is not None and after.generation > before.generation
            )
            if code == ExitCode.SUCCESS or not froze:
                return code
        return code

    def prepare(self, app: Application) -> None:
        """The preparing child's work: the database up to date, the secret key, the code.

        Raises:
            AppError: The database comes from a newer version, or a migration fails.
        """
        # aquarium:begin part rack-cache
        from app.platform import cache_shards  # noqa: PLC0415 - diskcache loads Django

        # `serve` emptied the rack cache before it started this child.
        cache_shards.probe(app.paths.rack_cache)
        # aquarium:end part rack-cache
        self.interface.application(self.site(app))
        self.parts.call_limit.load()  # the counts of this minute survive a restart (UI-18)
        self._write_setup_code(app)

    def site(self, app: Application, setup_code: str | None = None) -> Site:
        """Builds the shared state of the interface; the secret key is made at the first start."""
        from_secret = app.secrets.read("web_secret_key")
        key = secret_key(from_secret, app.paths.web / "secret_key", app.files)
        return Site(app, self.parts, key, setup_code)

    def _write_setup_code(self, app: Application) -> None:
        """Makes the one-time code and logs it while the first setup is open and uses the code.

        The code is a warning in the container log, where Unraid, TrueNAS and Portainer show it,
        or an error when `log.level` hides warnings, so that it always shows; it is valid until the
        setup is done or the program restarts. The web workers read it from a file on /config.
        """
        files = app.files
        path = files.relative(app.paths.web / SETUP_CODE)
        files.remove(path)
        if app.settings.web.password_setup != "code" or self.parts.accounts_exist():  # noqa: S105 - a setting's value, no password
            return
        code = new_setup_code()
        files.write(path, code.encode("ascii"), mode=0o640)
        level = max(logging.WARNING, logging.getLogger().getEffectiveLevel())
        logger.log(level, Event.WEB_SETUP_CODE, extra={"code": code, "backups": _backups(app)})


def _backups(app: Application) -> int:
    """How many backups the setup page offers to restore, for example on a new computer.

    `dir backup` reads them through the file gateway (DAT-01); none when they cannot be read.
    """
    try:
        listing = call_command(app, "dir_backup", way=Way.WEB)
    except AppError:
        return 0
    return len(listing.backups) if isinstance(listing, BackupList) else 0


def read_setup_code(app: Application) -> str | None:
    """The one-time code `serve` made, `None` without one."""
    try:
        return (app.paths.web / SETUP_CODE).read_text(encoding="ascii").strip() or None
    except FileNotFoundError:
        return None


def forget_setup_code(app: Application) -> None:
    """Removes the one-time code once the first account exists."""
    app.files.remove(app.files.relative(app.paths.web / SETUP_CODE))


def children_environ(paths: AppPaths) -> dict[str, str]:
    """The environment of the children: this one, with the program's paths, and watched."""
    return {**os.environ, PATHS_VARIABLE: paths_variable(paths), watched.WATCHED_VARIABLE: "1"}


def run_to_end(command: Sequence[str], environ: Mapping[str, str]) -> int:
    """Runs a child and waits; SIGTERM meanwhile (as KeyboardInterrupt) is passed on to it.

    `serve` is PID 1: without its own handler the kernel would ignore SIGTERM, and `docker stop`
    would wait for the kill (CTR-15). app/entrypoints/cli/run.py installs the handler before the
    program's own migrations already.
    """
    # A fixed command line from the program itself; no shell.
    child = subprocess.Popen(command, env=environ)  # noqa: S603 - the program's own command line, no shell
    try:
        return child.wait()
    except KeyboardInterrupt:
        child.terminate()
        try:
            child.wait(STOP_SECONDS)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        raise


class WatcherError(AppError):
    """The watcher did not start; `serve` cannot run without it (CTR-15)."""

    def __init__(self, detail: str) -> None:
        super().__init__("watcher_not_started", detail=detail)


def _popen(command: Sequence[str], environ: Mapping[str, str]) -> subprocess.Popen[bytes]:
    # A fixed command line from the program itself; no shell.
    return subprocess.Popen(list(command), env=dict(environ))  # noqa: S603 - the program's own command line, no shell


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    """SIGTERM, and SIGKILL after `STOP_SECONDS`."""
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(STOP_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _stop_child(child: Child) -> None:
    """Ends a child the supervisor did not end, as when the start failed before it ran."""
    process, child.process = child.process, None
    if process is not None:
        _stop_process(process)


def _exit_code(code: int) -> ExitCode:
    try:
        return ExitCode(code)
    except ValueError:  # ended by a signal, for example the kernel's out-of-memory kill
        return ExitCode.UNEXPECTED


def prepare_run_folders(paths: AppPaths) -> None:
    """The folders `serve` shares with its children in memory, the program's and emptied.

    What a killed `serve` left there, a socket, the mark of a request, a state file, belongs to
    processes that no longer run. The spools of events stay: they hold events not stored yet,
    `serve`'s own from its start among them. The registrations stay too: the watcher takes those of
    ended processes for hard ends (entrypoints/watcher.py).
    """
    for folder in (paths.sockets, paths.in_flight, paths.steward, paths.watcher, paths.registered):
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(RUN_FOLDER_MODE)
        if folder == paths.registered:
            continue
        for entry in folder.iterdir():
            if not entry.name.endswith(SPOOL_SUFFIX):
                entry.unlink(missing_ok=True)


def socket_of(paths: AppPaths, number: int) -> Path:
    """The Unix socket of the web worker `web-<number>`."""
    return socket_path(paths.sockets, f"{WEB_PREFIX}{number}")


def web_child(paths: AppPaths, number: int) -> Child:
    """The web worker `web-<number>`: its own Granian on its own socket."""
    socket = socket_of(paths, number)
    return Child(
        f"{WEB_PREFIX}{number}",
        partial(granian_command, socket),
        web=number,
        socket=socket,
        database=True,
    )


def granian_command(socket: Path) -> list[str]:
    """Granian with Django: one worker on its socket, dynamic threads, no version in any header.

    One Granian per worker, so that the steward chooses the worker and knows which one runs which
    request (entrypoints/web/steward.py). The steward sends at most `THREADS - 1` requests at once,
    `SHORT_REQUESTS` of them short, and keeps at most `THREADS - 1` connections idle:
    `--backpressure` counts idle connections too, and the watcher's `/health` needs a place.
    """
    return [
        sys.executable,
        "-m",
        "granian",
        "--interface", "wsgi",
        "--factory",
        "--uds", str(socket),
        "--uds-permissions", f"0{RUN_FOLDER_MODE & 0o660:o}",  # octal only with its 0
        "--workers", "1",
        "--blocking-threads", str(capacity.THREADS),
        "--blocking-threads-idle-timeout", str(capacity.THREADS_IDLE_SECONDS),
        "--backpressure", str(capacity.THREADS),
        "--respawn-failed-workers",
        "--workers-max-rss", str(WORKER_MAX_RSS_MB),
        "--workers-kill-timeout", str(WORKER_KILL_SECONDS),
        "--no-ws",
        "--no-access-log",
        "--log-level", "warning",
        "--log-config", str(granian_log.CONFIG),
        "app.processes:web",
    ]  # fmt: skip


# aquarium:begin block external-access
def mcp_command(socket: Path) -> list[str]:
    """Granian with MCP over the network (MCP-05): ASGI, always named, one worker, no uvicorn.

    It listens on its socket; MCP's steward on the port sends every request there.
    """
    return [
        sys.executable,
        "-m",
        "granian",
        "--interface", "asgi",
        "--factory",
        "--uds", str(socket),
        "--uds-permissions", f"0{RUN_FOLDER_MODE & 0o660:o}",  # octal only with its 0
        "--workers", "1",
        "--respawn-failed-workers",
        "--workers-max-rss", str(WORKER_MAX_RSS_MB),
        "--workers-kill-timeout", str(WORKER_KILL_SECONDS),
        "--no-ws",
        "--no-access-log",
        "--log-level", "warning",
        "--log-config", str(granian_log.CONFIG),
        "app.processes:mcp",
    ]  # fmt: skip


# aquarium:end block external-access
def steward_requests(
    memory_limit: int | None,
    *,
    share: float = STEWARD_MEMORY_SHARE,
    least: int = STEWARD_REQUESTS_LEAST,
    most: int = STEWARD_REQUESTS,
) -> int:
    """The most requests a steward holds at once, by the container's memory.

    As many whole bodies as fit into `share` of the limit, between `least` and `most`; the most
    without a reading. The defaults are the web's steward.

    Args:
        memory_limit: The container's memory limit, `None` or 0 without one.
        share: The share of the limit its bodies may take.
        least: The fewest, however small the limit.
        most: The most, however large the limit.
    """
    if not memory_limit:
        return most
    fitting = int(memory_limit * share) // STEWARD_BODY_BYTES
    return max(least, min(most, fitting))


def steward_command(
    port: int = PORT, factory: str = "steward_web", requests: int = STEWARD_REQUESTS
) -> list[str]:
    """A steward: ASGI in one Granian worker on its port (CTR-10, DAT-11).

    Its own backpressure is the most requests it holds in memory at once, each with a body of up
    to 8 MiB (entrypoints/web/steward.py).

    Args:
        port: The port: the published one for the web's, MCP's for MCP's.
        factory: Its factory in app/processes.py, which names its way in.
        requests: The most requests it holds at once.
    """
    return [
        sys.executable,
        "-m",
        "granian",
        "--interface", "asgi",
        "--factory",
        "--host", "0.0.0.0",  # noqa: S104 - the login is always on (UI-02, SEC-08)
        "--port", str(port),
        "--workers", "1",
        "--backpressure", str(requests),
        "--respawn-failed-workers",
        "--workers-kill-timeout", str(WORKER_STOP_SECONDS),
        "--no-ws",
        "--no-access-log",
        "--log-level", "warning",
        "--log-config", str(granian_log.CONFIG),
        f"app.stewards:{factory}",
    ]  # fmt: skip


def watcher_command() -> list[str]:
    """The watcher: its own small process, without Django and without a database."""
    return [sys.executable, "-m", "app.watching"]


# aquarium:begin variant reef
def scribe_command() -> list[str]:
    """The scribe: the one writer of the program's documents (platform/document_writer.py)."""
    return [sys.executable, "-m", "app.scribing"]


# aquarium:end variant reef
def worker_command() -> list[str]:
    """The worker process: the clock loop and the job runner."""
    return [sys.executable, "-m", "app.processes"]


def restore_step(paths: AppPaths) -> RestoreStep:
    """How `serve` switches a restore's databases: the handover, and the preparing child."""

    def pending() -> bool:
        handover = restore_handover.read(paths.run)
        return handover is not None and handover.by == restore_handover.SERVE

    def emptied() -> None:
        """Nothing of the data before stays in what the processes share."""
        cache_store.empty(paths.rack_cache)  # aquarium:part rack-cache

    return RestoreStep(
        pending=pending,
        open_elsewhere=lambda: len(watched.running(paths.registered)),
        command=prepare_command,
        before=emptied,
        forget=lambda: restore_handover.remove(paths.run),
    )


def prepare_command() -> list[str]:
    """The preparing child: Django's migrations and the setup code, then it ends."""
    return [sys.executable, "-m", "app.processes", "prepare"]
