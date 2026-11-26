"""The watcher's process and its database probe (CTR-15, entrypoints/watcher.py).

- `python -m app.watching`: the watcher. `serve` starts it as its first child, before the
  migrations; the command line's deputy starts it beside its steward while `serve` does not run. It
  runs until SIGTERM or SIGINT, never loads Django and never opens a database.
- `python -m app.watching probe`: the watcher's probe, its own child. It reads both databases
  through multiwriter each time the watcher asks; when no answer comes in time, the database counts
  as frozen. It opens fresh connections for each probe and holds none in between.

Like the stewards, they find the program's paths in `AQUARIUM_PATHS` (app/stewards.py).
"""

import contextlib
import logging
import os
import signal
import sqlite3
import sys
import threading
from collections.abc import Mapping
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
from app.kernel.errors import SettingsError
from app.kernel.paths import AppPaths
from app.platform import multiwriter, watched
from app.platform.capacity import MIN_WORKERS, ceiling
from app.platform.database import reading
from app.platform.serve_state import state_path
from app.platform.settings_definition import load_definition
from app.platform.watcher_state import state_file
from app.stewards import children_paths, log_settings, log_to_spool

# The folder of the watcher belongs to the program alone, as the other run folders.
FOLDER_MODE = 0o770
# The setting of the cap on the web workers (`WEB_WORKERS_MAX`).
WORKERS_MAX = "web.workers_max"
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
        shared_cache=paths.shared_cache,
    )
    Watcher(places, probe, workers_max=workers_max(paths, os.environ)).run(stop)
    return 0


def workers_max(paths: AppPaths, environ: Mapping[str, str]) -> int | None:
    """The cap of `WEB_WORKERS_MAX` on the web workers, as settings.xml defines it (UI-02).

    The watcher has no database and reads the variable itself; `serve` refused an invalid value
    at its start already, so one here is no cap. At least `MIN_WORKERS`, without a word.
    """
    setting = load_definition(paths.settings_definition).settings[WORKERS_MAX]
    try:
        value = setting.parse(environ.get(setting.environment or "", ""))
    except SettingsError:
        return None
    return ceiling(str(value), least=MIN_WORKERS, most=sys.maxsize)


def probe() -> int:
    """The probe: one answer per line the watcher writes, until its standard input ends."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C belongs to the watcher, which ends it
    paths = children_paths(os.environ)
    try:
        multiwriter.load()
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
    """Reads each database that exists through multiwriter: `ok`, or `error` with why."""
    try:
        for database in (d for d in databases if d.exists()):
            with closing(reading(database, timeout=PROBE_BUSY_SECONDS)) as connection:
                connection.execute("SELECT count(*) FROM sqlite_schema").fetchone()
    except sqlite3.Error as error:
        return f"error {error}"
    return OK


if __name__ == "__main__":
    sys.exit(probe() if sys.argv[1:2] == ["probe"] else watch())
