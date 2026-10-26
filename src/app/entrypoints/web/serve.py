"""`serve`: the container's main process, until `docker stop` or Ctrl+C (UI-02, CTR-15).

`serve` is PID 1. It holds the instance lock, brings Django's database up to date once, makes the
one-time setup code, measures the usable cores and then supervises two child processes: Granian with
Django (the web) and the worker process (the clock loop and, from M6 B4, the job runner). The web
workers build their `Site` through the factory in app/processes.py; the framework, Django, comes as
an `Interface`.
"""

import json
import logging
import os
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol
from wsgiref.types import WSGIApplication

from app.entrypoints.application import Application, Terminal
from app.entrypoints.web.protection import new_setup_code, secret_key
from app.entrypoints.web.site import Site, WebParts
from app.entrypoints.web.supervisor import Child, Supervisor
from app.kernel.errors import BlockedError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.platform import capacity, locks
from app.platform.capacity import EmergencyMode, Memory
from app.platform.log import ErrorIdFilter, RingBufferHandler, SecretFilter

logger = logging.getLogger(__name__)

PORT = 8080  # the container's port (CTR-10); the deployment maps it
# Events the status page keeps at any level; warnings and errors it keeps anyway (LOG-09).
KEPT_EVENTS = (
    Event.JOB_STARTED,
    Event.JOB_FINISHED,
    Event.JOB_STOP_REQUESTED,
    Event.BACKUP_CREATED,
    Event.BACKUP_RESTORED,
    Event.PASSWORD_CHANGED,
    Event.ACCOUNT_CREATED,
)
# How long the children may take to end; compose.yaml gives a stopping container 60 seconds.
STOP_SECONDS = 50.0
# Granian's web workers get less, so that Granian ends them itself before `serve` would have to kill
# Granian and leave its workers behind.
WORKER_STOP_SECONDS = 40
# Until the shared state lives in the database (M6 B1, B2, B4), one web worker serves; the rule
# max(2, min(cores, 4)) is measured and logged already, and this cap goes in M6 B6 (E184, E189).
INTERIM_WORKERS = 1
# Granian restarts a web worker whose memory stays above this (E189); the load test backs it.
WORKER_MAX_RSS_MB = 1024
INSTANCE_LOCK = ".instance.lock"
SETUP_CODE = "setup_code"
# Where the children find the program's paths, and the tests another port.
PATHS_VARIABLE = "AQUARIUM_PATHS"
PORT_VARIABLE = "AQUARIUM_PORT"
STATE_FILE = Path(tempfile.gettempdir()) / "aquarium-serve.json"


class Interface(Protocol):
    """What the web framework adds to `serve`: Django's application."""

    def application(self, web: Site) -> WSGIApplication:
        """Builds the WSGI application of the site; Django also brings its database up to date."""
        ...

    def needs_setup(self) -> bool:
        """Tells whether the first administrator account is still missing."""
        ...


class WebServer:
    """The session of `serve`; bootstrap.py builds it with the web's parts and the framework.

    Args:
        parts: What the web interface needs besides the wired program.
        interface: Django's interface.
        supervise: Runs the supervisor; tests replace it.
        memory: Measures the memory for the emergency mode.
        cores: Measures the usable cores and the cgroup quota.
    """

    def __init__(
        self,
        parts: WebParts,
        interface: Interface,
        supervise: Callable[[Supervisor], bool] = Supervisor.run,
        memory: Callable[[], Memory | None] = capacity.read_memory,
        cores: Callable[[], tuple[int, str | None]] = capacity.measured_cores,
    ) -> None:
        self.parts = parts
        self.interface = interface
        self._supervise = supervise
        self._memory = memory
        self._cores = cores

    def __call__(
        self,
        app: Application,
        terminal: Terminal,  # noqa: ARG002
        arguments: Sequence[str] = (),  # noqa: ARG002
    ) -> ExitCode:
        """Supervises the web and the worker process until SIGTERM or Ctrl+C."""
        with locks.held(app.paths.data / INSTANCE_LOCK, wait=False) as mine:
            if not mine:
                raise BlockedError("instance_running", folder=str(app.paths.data))
            recent = self.recent(app)
            try:
                web = self.site(app, recent)
                self.interface.application(web)  # Django's migrations, once, before any worker
                self._write_setup_code(app)
            finally:
                logging.getLogger().removeHandler(recent)
            cores, quota = self._cores()
            normal = capacity.web_workers(cores)
            workers = min(normal, INTERIM_WORKERS)
            port = int(os.environ.get(PORT_VARIABLE, PORT))
            supervisor = Supervisor(
                [
                    Child("web", lambda n: granian_command(n, port)),
                    Child("worker", lambda _n: worker_command()),
                ],
                workers=workers,
                # Until the background work runs in the worker (M6 B6), the mode never goes
                # above the interim number either.
                emergency=EmergencyMode(workers, workers=workers),
                environ={**os.environ, PATHS_VARIABLE: paths_variable(app)},
                state_file=STATE_FILE,
                memory=self._memory,
                stop_seconds=STOP_SECONDS,
            )
            logger.info(
                Event.WEB_STARTED,
                extra={
                    "port": port,
                    "cores": cores,
                    "quota": quota or "none",
                    "workers": workers,
                    "workers_by_cores": normal,
                    "threads": capacity.THREADS,
                },
            )
            healthy = self._supervise(supervisor)
            logger.info(Event.WEB_STOPPED)
        return ExitCode.SUCCESS if healthy else ExitCode.UNEXPECTED

    def recent(self, app: Application) -> RingBufferHandler:
        """The events of the status page (LOG-09), added to the root logger, masked like the log."""
        recent = RingBufferHandler(app.settings.web.recent_events, KEPT_EVENTS)
        recent.addFilter(ErrorIdFilter())
        recent.addFilter(SecretFilter(self.parts.registry))
        logging.getLogger().addHandler(recent)
        return recent

    def site(
        self, app: Application, recent: RingBufferHandler, setup_code: str | None = None
    ) -> Site:
        """Builds the shared state of the interface; the secret key is made at the first start."""
        from_secret = app.secrets.read("web_secret_key")
        key = secret_key(from_secret, app.paths.web / "secret_key")
        return Site(app, self.parts, key, recent, setup_code)

    def _write_setup_code(self, app: Application) -> None:
        """Makes the one-time code and logs it while the first setup is open and uses the code.

        The code is a warning in the container log, where Unraid, TrueNAS and Portainer show it,
        or an error when `log.level` hides warnings, so that it always shows; it is valid until the
        setup is done or the program restarts. The web workers read it from a file on /data.
        """
        path = app.paths.web / SETUP_CODE
        path.unlink(missing_ok=True)
        if app.settings.web.password_setup != "code" or not self.interface.needs_setup():  # noqa: S105
            return
        code = new_setup_code()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="ascii")
        path.chmod(0o640)
        level = max(logging.WARNING, logging.getLogger().getEffectiveLevel())
        logger.log(level, Event.WEB_SETUP_CODE, extra={"code": code})


def read_setup_code(app: Application) -> str | None:
    """The one-time code `serve` made, `None` without one."""
    try:
        return (app.paths.web / SETUP_CODE).read_text(encoding="ascii").strip() or None
    except FileNotFoundError:
        return None


def forget_setup_code(app: Application) -> None:
    """Removes the one-time code once the first account exists."""
    (app.paths.web / SETUP_CODE).unlink(missing_ok=True)


def paths_variable(app: Application) -> str:
    """The program's paths for the children, as JSON."""
    paths = app.paths
    return json.dumps(
        {
            "program": str(paths.program),
            "data": str(paths.data),
            "backups": str(paths.backups),
            "secrets": str(paths.secrets),
        }
    )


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
        "app.processes:web",
    ]  # fmt: skip


def worker_command() -> list[str]:
    """The worker process: the clock loop and the job runner."""
    return [sys.executable, "-m", "app.processes"]
