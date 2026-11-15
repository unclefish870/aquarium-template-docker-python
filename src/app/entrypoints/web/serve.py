"""`serve`: the container's main process, until `docker stop` or Ctrl+C (UI-02, CTR-15).

`serve` is PID 1. It holds the instance lock and runs a short-lived child first, which brings
the core database up to date and makes the one-time setup code, so that PID 1 itself never
loads Django. Then it measures the usable cores and supervises its child processes: Granian with
Django (the web, `--interface wsgi`), the worker process (the clock loop and the job runner), and
with the block `external-access` a second Granian with MCP over the network (`--interface asgi`,
MCP-05). Each Granian names its interface; Granian's own default would be neither. The web
workers build their `Site` through the factory in app/processes.py; the framework, Django, comes
as an `Interface`.

The children find the program's paths in `AQUARIUM_PATHS`; the program itself never reads it, so
that a variable set by hand cannot move the data (app/processes.py).
"""

import contextlib
import json
import logging
import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Protocol
from wsgiref.types import WSGIApplication

from app.entrypoints.application import Application, Terminal, call_command
from app.entrypoints.web import granian_log
from app.entrypoints.web.protection import new_setup_code, secret_key
from app.entrypoints.web.site import Site, WebParts
from app.entrypoints.web.supervisor import Child, Supervisor
from app.entrypoints.web.update_failed import serve_update_failed
from app.kernel.errors import AppError, BlockedError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.modules.backup import BackupList
from app.platform import capacity, locks
from app.platform.audit import Way
from app.platform.capacity import EmergencyMode, Memory
from app.platform.serve_state import ServeState, state_path

logger = logging.getLogger(__name__)

PORT = 8080  # the container's port (CTR-10); the deployment maps it
# aquarium:begin block external-access
# The port of MCP over the network (MCP-05): a second Granian process with ASGI; the deployment
# maps it, best through a reverse proxy with HTTPS that sends `/mcp` here.
MCP_PORT = 8081
# aquarium:end block external-access
# How long the children may take to end; compose.yaml gives a stopping container 60 seconds.
STOP_SECONDS = 50.0
# Granian's web workers get less, so that Granian ends them itself before `serve` would have to kill
# Granian and leave its workers behind.
WORKER_STOP_SECONDS = 40
# Granian restarts a web worker whose memory stays above this; the load test backs it.
WORKER_MAX_RSS_MB = 1024
# Whether the kernel hands the connections waiting at a restarting web worker to the others.
MIGRATE_REQ = Path("/proc/sys/net/ipv4/tcp_migrate_req")
SETUP_CODE = "setup_code"
# Where the children find the program's paths.
PATHS_VARIABLE = "AQUARIUM_PATHS"

type RunChild = Callable[[Sequence[str], Mapping[str, str]], int]
"""Runs a child process to its end and returns its exit code."""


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
        memory: Measures the memory for the emergency mode.
        cores: Measures the usable cores and the cgroup quota.
        port: The port of the web; tests choose a free one.
        mcp_port: The port of MCP; tests choose a free one.  # aquarium:block external-access
        run_child: Runs the preparing child; tests run it in their own process.
        handover: Tells whether the kernel hands over waiting connections (`tcp_migrate_req`).
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace
        self,
        parts: WebParts,
        interface: Interface,
        *,
        supervise: Callable[[Supervisor], bool] = Supervisor.run,
        memory: Callable[[], Memory | None] = capacity.read_memory,
        cores: Callable[[], tuple[int, str | None]] = capacity.measured_cores,
        port: int = PORT,
        mcp_port: int = MCP_PORT,  # aquarium:block external-access
        run_child: RunChild | None = None,
        handover: Callable[[], bool] = lambda: connections_handed_over(MIGRATE_REQ),
    ) -> None:
        self.parts = parts
        self.interface = interface
        self.port = port
        self.mcp_port = mcp_port  # aquarium:block external-access
        self._supervise = supervise
        self._memory = memory
        self._cores = cores
        self._run_child = run_child or run_to_end
        self._handover = handover

    def __call__(
        self,
        app: Application,
        terminal: Terminal,  # noqa: ARG002
        arguments: Sequence[str] = (),  # noqa: ARG002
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
        environ = children_environ(app.paths)
        # The migrations and the setup code, once, before any worker (CTR-15).
        prepared = self._run_child(prepare_command(), environ)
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
        self.parts.record_events()  # the database is migrated now (LOG-09)
        cores, quota = self._cores()
        workers = capacity.web_workers(cores)
        port = self.port
        children = [
            Child("web", lambda n: granian_command(n, port)),
            Child("worker", lambda _n: worker_command()),
        ]
        # aquarium:begin block external-access
        mcp_port = self.mcp_port
        children.append(Child("mcp", lambda _n: mcp_command(mcp_port)))
        # aquarium:end block external-access
        supervisor = Supervisor(
            children,
            workers=workers,
            emergency=EmergencyMode(workers),
            environ=environ,
            state_file=state_file,
            facts=ServeState(
                port=port,
                cores=cores,
                quota=quota,
                workers_by_cores=workers,
                threads_limit=capacity.THREADS,
            ),
            memory=self._memory,
            stop_seconds=STOP_SECONDS,
        )
        logger.info(
            Event.WEB_STARTED,
            extra={
                "port": port,
                "mcp_port": self.mcp_port,  # aquarium:block external-access
                "cores": cores,
                "quota": quota or "none",
                "workers": workers,
                "threads": capacity.THREADS,
                "tcp_migrate_req": "on" if self._handover() else "off",
            },
        )
        healthy = self._supervise(supervisor)
        self.parts.upkeep()  # the last checkpoint, once both children have stopped (DAT-14)
        logger.info(Event.WEB_STOPPED)
        return ExitCode.SUCCESS if healthy else ExitCode.UNEXPECTED

    def prepare(self, app: Application) -> None:
        """The preparing child's work: the database up to date, the secret key, the code.

        Raises:
            AppError: The database comes from a newer version, or a migration fails.
        """
        from app.platform import shared_cache  # noqa: PLC0415 - Django, which `serve` never loads

        shared_cache.remove(app.paths.shared_cache)  # every start begins with an empty one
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
        if app.settings.web.password_setup != "code" or self.parts.accounts_exist():  # noqa: S105
            return
        code = new_setup_code()
        files.write(path, code.encode("ascii"), mode=0o640)
        level = max(logging.WARNING, logging.getLogger().getEffectiveLevel())
        logger.log(level, Event.WEB_SETUP_CODE, extra={"code": code, "backups": _backups(app)})


def _backups(app: Application) -> int:
    """How many backups the setup page offers to restore, for example on a new computer.

    `dir backup` reads them through the file arm (DAT-01); none when they cannot be read.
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
    """The environment of the children: this one, with the program's paths."""
    return {**os.environ, PATHS_VARIABLE: paths_variable(paths)}


def run_to_end(command: Sequence[str], environ: Mapping[str, str]) -> int:
    """Runs a child and waits; SIGTERM meanwhile (as KeyboardInterrupt) is passed on to it.

    `serve` is PID 1: without its own handler the kernel would ignore SIGTERM, and `docker stop`
    would wait for the kill (CTR-15). app/entrypoints/cli/run.py installs the handler before the
    program's own migrations already.
    """
    # A fixed command line from the program itself; no shell.
    child = subprocess.Popen(command, env=environ)  # noqa: S603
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


def _exit_code(code: int) -> ExitCode:
    try:
        return ExitCode(code)
    except ValueError:  # ended by a signal, for example the kernel's out-of-memory kill
        return ExitCode.UNEXPECTED


def paths_variable(paths: AppPaths) -> str:
    """The program's paths for the children, as JSON."""
    return json.dumps(
        {
            "program": str(paths.program),
            "config": str(paths.config),
            "secrets": str(paths.secrets),
            "data": str(paths.data),
        }
    )


def connections_handed_over(setting: Path) -> bool:
    """Whether `net.ipv4.tcp_migrate_req` is on; False where the kernel does not know it."""
    try:
        return setting.read_text(encoding="ascii").strip() == "1"
    except OSError:
        return False


def granian_command(workers: int, port: int = PORT) -> list[str]:
    """Granian with Django: the measured workers, dynamic threads, no version in any header."""
    return [
        sys.executable,
        "-m",
        "granian",
        "--interface", "wsgi",
        "--factory",
        "--host", "0.0.0.0",  # noqa: S104 - the login is always on (UI-02, SEC-08)
        "--port", str(port),
        "--workers", str(workers),
        "--blocking-threads", str(capacity.THREADS),
        "--blocking-threads-idle-timeout", str(capacity.THREADS_IDLE_SECONDS),
        "--backpressure", str(capacity.THREADS),
        "--respawn-failed-workers",
        "--workers-max-rss", str(WORKER_MAX_RSS_MB),
        "--workers-kill-timeout", str(WORKER_STOP_SECONDS),
        "--no-ws",
        "--no-access-log",
        "--log-level", "warning",
        "--log-config", str(granian_log.CONFIG),
        "app.processes:web",
    ]  # fmt: skip


# aquarium:begin block external-access
def mcp_command(port: int = MCP_PORT) -> list[str]:
    """Granian with MCP over the network (MCP-05): ASGI, always named, one worker, no uvicorn."""
    return [
        sys.executable,
        "-m",
        "granian",
        "--interface", "asgi",
        "--factory",
        "--host", "0.0.0.0",  # noqa: S104 - every call needs a bearer token (MCP-05)
        "--port", str(port),
        "--workers", "1",
        "--respawn-failed-workers",
        "--workers-max-rss", str(WORKER_MAX_RSS_MB),
        "--workers-kill-timeout", str(WORKER_STOP_SECONDS),
        "--no-ws",
        "--no-access-log",
        "--log-level", "warning",
        "--log-config", str(granian_log.CONFIG),
        "app.processes:mcp",
    ]  # fmt: skip


# aquarium:end block external-access
def worker_command() -> list[str]:
    """The worker process: the clock loop and the job runner."""
    return [sys.executable, "-m", "app.processes"]


def prepare_command() -> list[str]:
    """The preparing child: Django's migrations and the setup code, then it ends."""
    return [sys.executable, "-m", "app.processes", "prepare"]
