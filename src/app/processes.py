"""The child processes of `serve` (CTR-15) and of the job executor (DAT-10).

They build the program like the CLI does, with the paths their parent hands over in the
environment (`AQUARIUM_PATHS`, read only here), so that they belong to the composition root like
`__main__.py` (ARC-01).

- `python -m app.processes prepare`: the first child of `serve`; it brings the core database
  up to date and makes the one-time setup code, then it ends, so that `serve` itself never loads
  Django.
- `web()`: Granian calls it once per web worker; it returns Django's WSGI application behind the
  limit of the request body (SEC-08), below the base path of a reverse proxy (SEC-07).
- `mcp()`: Granian's factory of MCP over the network (MCP-05).  # aquarium:block external-access
- `python -m app.processes`: the worker process; it runs the job executor, the clock loop of the
  schedules (DAT-16), and at intervals the upkeep of the databases (DAT-14).
- `python -m app.processes job <id> [--console-level <n>]`: the process of one job; the executor
  starts it with the job's lock. It runs with a lower priority (`nice`), so that the web workers
  stay quick while jobs keep the cores busy.
"""

import atexit
import logging
import os
import signal
import sys
import threading
import time
from collections.abc import Callable, Sequence
from types import FrameType
from typing import cast
from wsgiref.types import WSGIApplication

from app.bootstrap import Bootstrap, paths_from
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.cli.output import Output
from app.entrypoints.cli.run import report_failure
from app.entrypoints.jobs import run_job
from app.entrypoints.web.base_path import wsgi_under_base_path
from app.entrypoints.web.limits import BodyLimit
from app.entrypoints.web.proxies import wsgi_behind_proxies
from app.entrypoints.web.serve import WebServer, read_setup_code
from app.kernel.background import Periodic
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.threads import ProgramThread, unit

logger = logging.getLogger(__name__)

# How often the worker process removes the program's old data and checkpoints the databases.
UPKEEP_SECONDS = 600
# The status page's chart has one measurement per minute.
MINUTE_SECONDS = 60
# aquarium:begin block external-connections
# How often the worker process posts the due deliveries of webhooks (UI-20).
WEBHOOK_SECONDS = 5
# aquarium:end block external-connections
# How much lower a job process's priority is than the web's; raising it needs no privilege.
JOB_NICENESS = 10


def _program(
    console_level: int | None = None,
    job: int | None = None,
    *,
    web: bool = False,
    preparing: bool = False,
) -> Application:
    os.umask(0o007)  # as __main__.py (CTR-13)
    # The parent checked the config volume before it started its children; only the preparing
    # child migrates the databases outside /config, the others start after it.
    options = StartOptions(
        None,
        console_level,
        check_volume=False,
        job=job,
        web_worker=web,
        manage_update=False,
        external_migrations=preparing,
    )
    return Bootstrap(paths_from(os.environ)).start(options)


def _serve(app: Application) -> WebServer:
    return cast("WebServer", app.sessions["serve"])


def prepare() -> int:
    """`serve`'s first child: the core database up to date and the setup code (CTR-15).

    An error is reported here, as a command reports it, and ends `serve` with its exit code.
    """
    signal.signal(signal.SIGTERM, _interrupted)  # a migration rolls back, the backup cleans up
    try:
        app = _program(preparing=True)
        try:
            _serve(app).prepare(app)
        except Exception as error:
            return report_failure(
                app, error, Output(sys.stdout, sys.stderr, app.translator, no_color=False)
            )
    except KeyboardInterrupt:
        return ExitCode.ABORTED
    return ExitCode.SUCCESS


def _interrupted(_number: int, _frame: FrameType | None) -> None:
    raise KeyboardInterrupt


def web() -> WSGIApplication:
    """Granian's factory: one web worker's application."""
    app = _program(web=True)
    serve = _serve(app)
    site = serve.site(app, read_setup_code(app))
    application = serve.interface.application(site)
    serve.parts.metrics.start()
    atexit.register(serve.parts.metrics.flush)  # a killed worker loses its last seconds (LOG-13)
    serve.parts.call_limit.start()
    atexit.register(serve.parts.call_limit.flush)  # the counts of the API calls (UI-18)
    pieces = app.settings.transfer.chunk_mb * 1024 * 1024
    limited = BodyLimit(application, app.settings.web.max_request_bytes, pieces=pieces)
    # The limit and Django see the path without the base path (SEC-07).
    under = wsgi_under_base_path(limited, site.base_path)
    # Outside the limit, so that a refused body is logged with the client's address too.
    return wsgi_behind_proxies(under, site.proxies)


# aquarium:begin block external-access
def mcp() -> object:
    """Granian's factory of MCP over the network (MCP-05): the door and the SDK's ASGI app."""
    from app.entrypoints.mcp.http import http_app  # noqa: PLC0415 - the SDK only in this process

    app = _program(web=True)
    serve = _serve(app)
    site = serve.site(app, read_setup_code(app))
    serve.interface.application(site)  # Django with the web's settings, as a web worker has it
    serve.parts.call_limit.start()
    atexit.register(serve.parts.call_limit.flush)  # the counts are shared with the API (UI-18)
    return http_app(site)


# aquarium:end block external-access
def work() -> None:
    """The worker process: runs until SIGTERM or SIGINT, then gives the jobs time to end."""
    app = _program()
    serve = _serve(app)
    stop = threading.Event()

    def stopped(_number: int, _frame: FrameType | None) -> None:
        stop.set()

    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, stopped)
    threads = []
    if app.queue is not None:
        executor = app.queue.executor(None)
        threads.append(ProgramThread(target=executor.run, args=(stop,), name="jobs"))
    clock = serve.parts.clock
    if clock is not None:
        threads.append(ProgramThread(target=clock.run, args=(stop,), name="schedules"))
    measure = serve.parts.record_activity
    threads.append(ProgramThread(target=every_minute, args=(measure, stop), name="activity"))
    tidy = serve.parts.tidy_exports
    threads.append(ProgramThread(target=every_minute, args=(tidy, stop), name="exports"))
    # aquarium:begin block external-connections
    webhooks = Periodic(
        "webhooks", serve.parts.deliver_webhooks, seconds=WEBHOOK_SECONDS, final=False
    )
    threads.append(ProgramThread(target=webhooks.run, args=(stop,), name="webhooks"))
    # aquarium:end block external-connections
    for thread in threads:
        thread.start()
    serve.parts.metrics.start()
    serve.parts.housekeeping()
    serve.parts.upkeep()
    while not stop.wait(UPKEEP_SECONDS):
        unit()
        serve.parts.housekeeping()
        serve.parts.upkeep()
    for thread in threads:
        thread.join()
    serve.parts.metrics.stop()


def every_minute(
    step: Callable[[], None], stop: threading.Event, clock: Callable[[], float] = time.time
) -> None:
    """Calls `step` at the start of every minute until `stop` is set (UI-13).

    A failing step is logged and the next minute tries again, so that a database locked for a
    while leaves a gap in the status page's chart, not an end.
    """

    def guarded() -> None:
        try:
            step()
        except Exception as error:  # the database too; the next minute tries again
            logger.warning(Event.UPKEEP_FAILED, extra={"detail": str(error)})

    def due() -> float:
        return MINUTE_SECONDS - clock() % MINUTE_SECONDS

    Periodic("activity", guarded, due=due, first=True, final=False).run(stop)


def job(arguments: Sequence[str]) -> int:
    """The process of one job: `job <id> [--console-level <n>]`."""
    number = int(arguments[0])
    level = int(arguments[2]) if arguments[1:2] == ["--console-level"] else None
    os.nice(JOB_NICENESS)
    app = _program(level, number)
    try:
        return run_job(app, number)
    finally:
        _serve(app).parts.metrics.flush()  # the job's waits for SQLite (LOG-13)


if __name__ == "__main__":
    if sys.argv[1:2] == ["job"]:
        sys.exit(job(sys.argv[2:]))
    if sys.argv[1:2] == ["prepare"]:
        sys.exit(prepare())
    work()
