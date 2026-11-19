"""The planner's process: `python -m app.planning` (DAT-07, platform/planner.py).

`serve` runs it as its child, the command line's core beside its broker while `serve` does not
run. It never loads Django and never opens a database: it writes the program's documents in
`/config/documents/` and nothing else. It registers itself for the watcher (platform/watched.py),
and runs until SIGTERM or SIGINT; then it writes what waits and ends. Like the brokers, it finds the
program's paths in `AQUARIUM_PATHS` and its socket in `AQUARIUM_PLANNER` (app/brokers.py).
"""

import logging
import os
import signal
import sys
import threading
from pathlib import Path
from types import FrameType

from app.brokers import children_paths, log_settings, log_to_spool
from app.entrypoints.web.broker_state import (
    BROKER_VARIABLE,
    planner_counts,
    planner_socket,
    planner_spool,
)
from app.kernel.events import Event
from app.platform import watched
from app.platform.config_files import ConfigFiles
from app.platform.planner import PLANNER_VARIABLE, DocumentFiles, Planner

logger = logging.getLogger(__name__)


def plan() -> int:
    """The planner's process: answers on its socket until SIGTERM or SIGINT."""
    os.umask(0o007)  # as __main__.py (CTR-13)
    paths = children_paths(os.environ)
    # Without `serve`, the core of a command line: its stderr is the user's terminal.
    terminal = None if BROKER_VARIABLE in os.environ else logging.WARNING
    log_to_spool(paths, log_settings(paths), planner_spool(paths), console_level=terminal)
    watched.register(paths.registered)
    stop = threading.Event()

    def stopped(_number: int, _frame: FrameType | None) -> None:
        stop.set()

    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, stopped)
    given = os.environ.get(PLANNER_VARIABLE)
    socket = Path(given) if given else planner_socket(paths)
    files = DocumentFiles(paths.documents, ConfigFiles(paths.config), paths.locks)
    planner = Planner(files, in_flight=paths.in_flight, counts=planner_counts(paths))
    logger.info(Event.PLANNER_STARTED, extra={"socket": str(socket)})
    planner.serve(socket, stop)
    return 0


if __name__ == "__main__":
    sys.exit(plan())
