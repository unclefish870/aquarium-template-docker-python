"""The two child processes of `serve` (CTR-15): the web factory for Granian and the worker process.

Both build the program like the CLI does, with the paths `serve` hands over in the environment, so
that they belong to the composition root like `__main__.py` (ARC-01).

- `web()`: Granian calls it once per web worker; it returns Django's WSGI application behind the
  limit of the request body (SEC-08).
- `python -m app.processes`: the worker process; until M6 B4 and B5 it runs the daily backup.
"""

import atexit
import logging
import os
import signal
import threading
from types import FrameType
from typing import cast
from wsgiref.types import WSGIApplication

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.web.limits import BodyLimit
from app.entrypoints.web.serve import WORKER_STOP_SECONDS, WebServer, read_setup_code

logger = logging.getLogger(__name__)


def _program() -> tuple[Application, WebServer]:
    os.umask(0o007)  # as __main__.py (CTR-13)
    # `serve` checked the data volume before it started its children.
    app = Bootstrap().start(StartOptions(None, None, check_volume=False))
    return app, cast("WebServer", app.sessions["serve"])


def web() -> WSGIApplication:
    """Granian's factory: one web worker's application."""
    app, serve = _program()
    site = serve.site(app, serve.recent(app), read_setup_code(app))
    application = serve.interface.application(site)
    atexit.register(site.background.stop, WORKER_STOP_SECONDS)
    return BodyLimit(application, app.settings.web.max_request_bytes)


def work() -> None:
    """The worker process: runs until SIGTERM or SIGINT."""
    app, serve = _program()
    stop = threading.Event()

    def stopped(_number: int, _frame: FrameType | None) -> None:
        stop.set()

    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, stopped)
    schedule = serve.parts.backup_schedule
    if schedule is None:
        stop.wait()
    else:
        schedule.run(stop)
    del app


if __name__ == "__main__":
    work()
