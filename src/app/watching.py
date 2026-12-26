"""The watcher's process and its database probe (CTR-15, entrypoints/watcher.py).

- `python -m app.watching`: the watcher. `serve` starts it as its first child, before the
  migrations; the command line's deputy starts it beside its steward while `serve` does not run. It
  runs until SIGTERM or SIGINT, never loads Django and never opens a database.
- `python -m app.watching probe`: the watcher's probe, its own child. It reads both databases
  through the database engine each time the watcher asks; when no answer comes in time, the database
  counts as frozen. It opens fresh connections for each probe and holds none in between.

Like the stewards, they find the program's paths in `AQUARIUM_PATHS` (app/stewards.py).
"""

import contextlib
import logging
import os
import signal
import sqlite3
import sys
import threading
from collections.abc import Mapping  # aquarium:part worker-limit
from contextlib import closing
from pathlib import Path
from types import FrameType

from app.entrypoints.watcher import OK, READY, ProbeProcess, Watcher, WatchPlaces
from app.entrypoints.web.steward_state import (
    STEWARD_VARIABLE,
    WEB,
    every_place,
    places_of,
    watcher_spool,
)
from app.kernel.errors import SettingsError  # aquarium:part worker-limit
from app.kernel.paths import AppPaths  # aquarium:part worker-limit
from app.platform import database_engine, watched
from app.platform.capacity import MIN_WORKERS, ceiling  # aquarium:part worker-limit
from app.platform.database import reading
from app.platform.serve_state import state_path
from app.platform.settings_definition import load_definition  # aquarium:part worker-limit
from app.platform.watcher_state import state_file
from app.stewards import children_paths, log_settings, log_to_spool

# The folder of the watcher belongs to the program alone, as the other run folders.
FOLDER_MODE = 0o770
# aquarium:begin part worker-limit
# The setting of the cap on the web workers (`WEB_MAX_WORKERS`).
MAX_WORKERS = "web.max_workers"
# aquarium:end part worker-limit
# How long the probe waits for a lock of SQLite: a database that is busy answers with an error,
# never with a freeze.
PROBE_BUSY_SECONDS = 0.2


def watch() -> int:
    """The watcher's process: watches until SIGTERM or SIGINT."""
    paths = children_paths(os.environ)
    paths.watcher.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(PermissionError):
        paths.watcher.chmod(FOLDER_MODE)
    # Without `serve`, the deputy of a command line: its stderr is the user's terminal.
    terminal = None if STEWARD_VARIABLE in os.environ else logging.WARNING
    log_to_spool(paths, log_settings(paths), watcher_spool(paths), console_level=terminal)
    stop = threading.Event()

    def stopped(_number: int, _frame: FrameType | None) -> None:
        stop.set()

    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, stopped)
    environ = {k: v for k, v in os.environ.items() if k != watched.WATCHED_VARIABLE}
    probe = ProbeProcess([sys.executable, "-m", "app.watching", "probe"], environ)
    places = WatchPlaces(
        registered=paths.registered,
        in_flight=paths.in_flight,
        sockets=paths.sockets,
        serve_state=state_path(paths.config),
        state=state_file(paths.watcher),
        maintenance=paths.locks / "maintenance",
        complaints=tuple(place.complaint for place in every_place(paths)),
        counts=places_of(paths, WEB).counts,
        rack_cache=paths.rack_cache,  # aquarium:part rack-cache
    )
    # aquarium:begin part worker-limit
    Watcher(places, probe, max_workers=max_workers(paths, os.environ)).run(stop)
    # aquarium:end part worker-limit
    # aquarium:without worker-limit Watcher(places, probe).run(stop)
    return 0


# aquarium:begin part worker-limit
def max_workers(paths: AppPaths, environ: Mapping[str, str]) -> int | None:
    """The cap of `WEB_MAX_WORKERS` on the web workers, as settings.xml defines it (UI-02).

    The watcher has no database and reads the variable itself; `serve` refused an invalid value
    at its start already, so one here is no cap. At least `MIN_WORKERS`, without a word.
    """
    setting = load_definition(paths.settings_definition).settings[MAX_WORKERS]
    try:
        value = setting.parse(environ.get(setting.environment or "", ""))
    except SettingsError:
        return None
    return ceiling(str(value), least=MIN_WORKERS, most=sys.maxsize)


# aquarium:end part worker-limit
def probe() -> int:
    """The probe: one answer per line the watcher writes, until its standard input ends."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C belongs to the watcher, which ends it
    paths = children_paths(os.environ)
    try:
        database_engine.load()
    except Exception as error:  # the watcher logs why its probe does not start
        _answer(f"error {error}")
        return 1
    _answer(READY)
    databases = (paths.core_db, paths.program_db)
    for _ in sys.stdin:
        _answer(_probed(databases))
    return 0


def _answer(line: str) -> None:
    """One line to the watcher, at once."""
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _probed(databases: tuple[Path, ...]) -> str:
    """Reads each database that exists through the database engine: `ok`, or `error` with why.

    One the program is making just now is not there yet: to open it would wait for the program.
    """
    try:
        for database in filter(database_engine.made, databases):
            with closing(reading(database, timeout=PROBE_BUSY_SECONDS)) as connection:
                connection.execute("SELECT count(*) FROM sqlite_schema").fetchone()
    except sqlite3.Error as error:
        return f"error {error}"
    return OK


if __name__ == "__main__":
    sys.exit(probe() if sys.argv[1:2] == ["probe"] else watch())
