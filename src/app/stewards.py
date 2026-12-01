"""Granian's factories of the stewards, apart from the program's wiring (DAT-11, CTR-15).

A steward never loads Django nor opens a database. It imports only what it needs, so that each of
its processes stays small: app/processes.py would bring the whole wiring of the program, the CLI
and the jobs along. The watcher's process sets up its log the same way (app/watching.py).

- `steward_web()`: the web's steward on the published port (entrypoints/web/steward.py);
- `steward_mcp()`: MCP's steward on the port of MCP (MCP-05);  # aquarium:block external-access
- `steward_cli()`: the command line's steward on its socket (entrypoints/cli/steward.py).
"""

import logging
import os
from collections.abc import Mapping
from pathlib import Path

from app.entrypoints.web.steward_state import CLI, STEWARD_VARIABLE, WEB, Places, places_of
from app.kernel.errors import AppError
from app.kernel.paths import PATHS_VARIABLE, AppPaths
from app.kernel.settings import LogSettings
from app.platform import log
from app.platform.event_table import KEPT_EVENTS, LEFT_OUT_EVENTS, EventSpool, EventTableHandler
from app.platform.files import parse_json, read_yaml
from app.platform.i18n import ENGLISH, Translator, load_texts
from app.platform.secrets import SecretRegistry


def children_paths(environ: Mapping[str, str]) -> AppPaths:
    """The paths a parent hands its children, or the container's; only children and tests use it."""
    given = environ.get(PATHS_VARIABLE)
    if not given:
        return AppPaths.container()
    values = parse_json(given)
    if not isinstance(values, dict):
        raise TypeError(f"{PATHS_VARIABLE} holds no paths")
    return AppPaths(
        Path(values["program"]), Path(values["config"]), Path(values["data"]),
        Path(values["secrets"]),
    )  # fmt: skip


def steward_web() -> object:
    """Granian's factory of the web's steward: the one listener on the published port (DAT-11)."""
    return _steward(WEB)


def _steward(role: str) -> object:
    """A steward: the one listener on its port (CTR-15, DAT-11)."""
    from app.entrypoints.web.steward import Steward  # noqa: PLC0415 - httpx2 only in this process

    paths = children_paths(os.environ)
    given = parse_json(os.environ[STEWARD_VARIABLE])
    if not isinstance(given, dict):
        raise TypeError(f"{STEWARD_VARIABLE} holds no settings")
    places = places_of(paths, role)
    log_to_spool(paths, LogSettings(**given["log"]), places.spool)
    for name in ("httpx2", "httpcore2"):  # a line per request would drown the program's own
        logging.getLogger(name).setLevel(logging.WARNING)
    texts = load_texts(paths.shipped_config / "frontend" / "i18n")
    # Only the web's workers have a limit for short requests: the regulator adds workers for them.
    short = int(given["short"]) if role == WEB else None
    return Steward(places, int(given["threads"]), Translator(texts, ENGLISH), short=short)


def steward_cli() -> object:
    """Granian's factory of the command line's steward on its socket (DAT-11).

    `serve` hands it the log settings; the command line's parent, which runs it while `serve` does
    not run, cannot read them without the program: they are read here, as `--version` does,
    without changing anything (entrypoints/cli/parent.py). Settings the program refuses, such as
    a wrong `LOG_LEVEL`, leave it its default log; the command reports them itself.
    """
    from app.entrypoints.cli.steward import CallSteward  # noqa: PLC0415 - only in this process

    paths = children_paths(os.environ)
    places: Places = places_of(paths, CLI)
    log_to_spool(paths, log_settings(paths), places.spool)
    return CallSteward(places)


def log_settings(paths: AppPaths) -> LogSettings:
    """The log settings `serve` hands its children, or, without `serve`, the stored ones."""
    given = os.environ.get(STEWARD_VARIABLE)
    if given:
        raw = parse_json(given)
        if not isinstance(raw, dict):
            raise TypeError(f"{STEWARD_VARIABLE} holds no settings")
        return LogSettings(**raw["log"])
    # The whole wiring only here, in the deputy of a command line while `serve` does not run.
    from app.bootstrap import Bootstrap  # noqa: PLC0415 - the whole wiring only here
    from app.entrypoints.application import StartOptions  # noqa: PLC0415 - the whole wiring only here

    peek = StartOptions(None, logging.WARNING, peek_settings=True, prepare_data=False,
                        check_volume=False, finish_update=False, django=False)  # fmt: skip
    try:
        return Bootstrap(paths).start(peek).settings.log
    except AppError:
        return Bootstrap(paths).shipped_log()


def log_to_spool(
    paths: AppPaths, settings: LogSettings, spool: Path, *, console_level: int | None = None
) -> None:
    """Sets up the log of a process that writes no database: its events go to a spool.

    The worker process of `serve` adds the spools to the event table (LOG-09), as the command
    line's deputy does while `serve` does not run.

    Args:
        paths: The program's paths.
        settings: The log settings.
        spool: The spool of its events.
        console_level: The level on stderr; `None` for the level of the settings, as in the
            container's log. The command line's deputy writes to the user's terminal, which shows
            warnings and errors only, as the command line itself (LOG-04).
    """
    registry = SecretRegistry()
    level = logging.getLevelNamesMapping()[settings.level.upper()]
    log.configure(
        read_yaml(paths.shipped_config / "backend" / "logging.yaml"),
        console_level=level if console_level is None else max(level, console_level),
        settings=settings,
        folder=paths.logs,
        registry=registry,
    )
    handler = EventTableHandler(EventSpool(spool), KEPT_EVENTS, LEFT_OUT_EVENTS)
    handler.addFilter(log.ErrorIdFilter())
    handler.addFilter(log.SecretFilter(registry))
    logging.getLogger().addHandler(handler)


# aquarium:begin block external-access
def steward_mcp() -> object:
    """Granian's factory of MCP's steward on the port of MCP over the network (MCP-05, DAT-11)."""
    from app.entrypoints.web.steward_state import MCP  # noqa: PLC0415 - in the block alone

    return _steward(MCP)


# aquarium:end block external-access
