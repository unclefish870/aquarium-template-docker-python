"""The watcher's process and its database probe (CTR-15, entrypoints/watcher.py).

- `python -m app.watching`: the watcher. `serve` starts it as its first child, before the
  migrations; the command line's core starts it beside its broker while `serve` does not run. It
  runs until SIGTERM or SIGINT, never loads Django and never opens a database.
- `python -m app.watching probe`: the watcher's probe, its own child. It reads both databases
  through multiwriter each time the watcher asks; when no answer comes in time, the database counts
  as frozen. It opens fresh connections for each probe and holds none in between.

Like the brokers, they find the program's paths in `AQUARIUM_PATHS` (app/brokers.py).
"""

import contextlib
import logging
import os
import signal
import sqlite3
import sys
import threading
from contextlib import closing
from pathlib import Path
from types import FrameType

from app.brokers import children_paths, log_settings, log_to_spool
from app.entrypoints.watcher import OK, READY, ProbeProcess, Watcher, WatchPlaces
from app.entrypoints.web.broker_state import (
    BROKER_VARIABLE,
    WEB,
    every_place,
    places_of,
    watcher_spool,
)
from app.platform import multiwriter, watched
from app.platform.database import reading
from app.platform.serve_state import state_path
from app.platform.watcher_state import state_file

# The folder of the watcher belongs to the program alone, as the other run folders.
FOLDER_MODE = 0o770
# How long the probe waits for a lock of SQLite: a database that is busy answers with an error,
# never with a freeze.
PROBE_BUSY_SECONDS = 0.2


def watch() -> int:
    """The watcher's process: watches until SIGTERM or SIGINT."""
    paths = children_paths(os.environ)
    paths.watcher.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(PermissionError):
        paths.watcher.chmod(FOLDER_MODE)
    # Without `serve`, the core of a command line: its stderr is the user's terminal.
    terminal = None if BROKER_VARIABLE in os.environ else logging.WARNING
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
    )
    Watcher(places, probe).run(stop)
    return 0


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
