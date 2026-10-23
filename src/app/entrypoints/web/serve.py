"""`serve`: the web interface with Waitress, until `docker stop` or Ctrl+C (UI-02).

The process is PID 1 in the container, where Python ignores SIGTERM without a handler of its own;
`serve` installs one, so that `docker stop` ends it cleanly: the server stops taking requests,
resumed jobs save their state, the backup scheduler ends. The framework, Flask or Django, comes as
an `Interface`.
"""

import logging
import signal
import threading
import time
from collections.abc import Callable, Sequence
from types import FrameType
from typing import Protocol
from wsgiref.types import WSGIApplication

from waitress.server import create_server

from app.entrypoints.application import Application, Terminal
from app.entrypoints.web.protection import new_setup_code, secret_key
from app.entrypoints.web.site import Site, WebParts
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.platform.log import ErrorIdFilter, RingBufferHandler, SecretFilter

logger = logging.getLogger(__name__)

PORT = 8080  # the container's port (CTR-10); the deployment maps it
# Events the status page keeps at any level; warnings and errors it keeps anyway (LOG-09).
KEPT_EVENTS = (
    Event.JOB_STARTED,  # aquarium:block jobs
    Event.JOB_FINISHED,  # aquarium:block jobs
    Event.JOB_STOP_REQUESTED,  # aquarium:block jobs
    Event.BACKUP_CREATED,  # aquarium:block backup
    Event.BACKUP_RESTORED,  # aquarium:block backup
    Event.PASSWORD_CHANGED,
    Event.ACCOUNT_CREATED,  # aquarium:block web-django
)
# How long operations of the interface and the backup schedule may take together to end;
# compose.yaml gives a stopping container 60 seconds.
STOP_SECONDS = 50.0


class Interface(Protocol):
    """What a web framework adds to `serve`: Flask's or Django's application."""

    def application(self, web: Site) -> WSGIApplication:
        """Builds the WSGI application of the site; Django also brings its database up to date."""
        ...

    def needs_setup(self) -> bool:
        """Tells whether the first password or administrator account is still missing."""
        ...


class Server(Protocol):
    """What `serve` needs of a WSGI server; Waitress's server, or a fake in tests."""

    def run(self) -> None:
        """Serves until SystemExit or KeyboardInterrupt, which it catches."""
        ...

    def close(self) -> None:
        """Releases the socket."""
        ...


type ServerFactory = Callable[[WSGIApplication, int], Server]


# Waitress on every interface of the container, where the login is always on (UI-02, SEC-08);
# compose.yaml publishes the port on 127.0.0.1 only (SEC-10). No Server header names the software.
# The largest request body comes from `web.max_request_bytes` (waitress_server).
WAITRESS: dict[str, object] = {
    "host": "0.0.0.0",  # noqa: S104
    "port": PORT,
    "ident": "",
    "clear_untrusted_proxy_headers": True,
}


def waitress_server(application: WSGIApplication, max_request_bytes: int) -> Server:
    """Builds Waitress around the application, listening at once.

    Waitress reads a whole request body before the application sees it, so the size limit
    (SEC-08) must hold here: a larger body is refused with 413 before it fills memory or /tmp.
    """
    server: Server = create_server(application, **WAITRESS, max_request_body_size=max_request_bytes)
    return server


class WebServer:
    """The session of `serve`; bootstrap.py builds it with the web's parts and the framework.

    Args:
        parts: What the web interface needs besides the wired program.
        interface: Flask or Django.
        server: Builds the WSGI server around the application.
    """

    def __init__(
        self, parts: WebParts, interface: Interface, server: ServerFactory = waitress_server
    ) -> None:
        self.parts = parts
        self.interface = interface
        self._server = server

    def __call__(
        self,
        app: Application,
        terminal: Terminal,  # noqa: ARG002
        arguments: Sequence[str] = (),  # noqa: ARG002
    ) -> ExitCode:
        """Serves until SIGTERM or Ctrl+C; the terminal is not used, the log is the output."""
        recent = RingBufferHandler(app.settings.web.recent_events, KEPT_EVENTS)
        recent.addFilter(ErrorIdFilter())
        recent.addFilter(SecretFilter(self.parts.registry))
        root = logging.getLogger()
        root.addHandler(recent)
        try:
            web = self.site(app, recent)
            application = self.interface.application(web)
            web.setup_code = self._setup_code(app)
            self._serve(web, application, app.settings.web.max_request_bytes)
        finally:
            root.removeHandler(recent)
        return ExitCode.SUCCESS

    def _serve(self, web: Site, application: WSGIApplication, max_request_bytes: int) -> None:
        server = self._server(application, max_request_bytes)
        stop = threading.Event()
        scheduler = self._schedule(stop)
        previous = _on_sigterm()
        logger.info(Event.WEB_STARTED, extra={"port": PORT, "scheduler": scheduler is not None})
        try:
            server.run()
        finally:
            _restore_sigterm(previous)
            stop.set()
            deadline = time.monotonic() + STOP_SECONDS
            web.background.stop(STOP_SECONDS)
            if scheduler is not None:
                scheduler.join(max(0.0, deadline - time.monotonic()))
            server.close()
            logger.info(Event.WEB_STOPPED)

    def site(
        self, app: Application, recent: RingBufferHandler, setup_code: str | None = None
    ) -> Site:
        """Builds the shared state of the interface; the secret key is made at the first start."""
        from_secret = app.secrets.read("web_secret_key")
        key = secret_key(from_secret, app.paths.web / "secret_key")
        return Site(app, self.parts, key, recent, setup_code)

    def _setup_code(self, app: Application) -> str | None:
        """Makes the one-time code and logs it, while the first setup is open and uses the code.

        The code is a warning in the container log, where Unraid, TrueNAS and Portainer show it,
        or an error when `log.level` hides warnings, so that it always shows; it is valid until the
        setup is done or the program restarts.
        """
        if app.settings.web.password_setup != "code" or not self.interface.needs_setup():  # noqa: S105
            return None
        code = new_setup_code()
        level = max(logging.WARNING, logging.getLogger().getEffectiveLevel())
        logger.log(level, Event.WEB_SETUP_CODE, extra={"code": code})
        return code

    def _schedule(self, stop: threading.Event) -> threading.Thread | None:
        """Starts the daily backup in a thread of its own, if it is switched on (BAK-06)."""
        if self.parts.backup_schedule is None:
            return None
        thread = threading.Thread(
            target=self.parts.backup_schedule.run,
            args=(stop,),
            name="backup-schedule",
            daemon=True,
        )
        thread.start()
        return thread


type _Handler = Callable[[int, FrameType | None], object] | int | None


def _on_sigterm() -> _Handler:
    """Turns SIGTERM into SystemExit, which ends Waitress's loop; only the main thread can."""
    if threading.current_thread() is not threading.main_thread():
        return None
    return signal.signal(signal.SIGTERM, _exit)


def _restore_sigterm(previous: _Handler) -> None:
    if previous is not None:
        signal.signal(signal.SIGTERM, previous)


def _exit(_signum: int, _frame: FrameType | None) -> None:
    raise SystemExit(0)
