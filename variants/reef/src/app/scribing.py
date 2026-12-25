"""The scribe's process: `python -m app.scribing` (DAT-07, platform/document_writer.py).

`serve` runs it as its child, the command line's deputy beside its steward while `serve` does not
run. It never loads Django and never opens a database: it writes the program's documents in
`/config/documents/` and nothing else. It registers itself for the watcher (platform/watched.py),
and runs until SIGTERM or SIGINT; then it writes what waits and ends. Like the stewards, it finds
the program's paths in `AQUARIUM_PATHS` and its socket in `AQUARIUM_SCRIBE` (app/stewards.py).
"""

import logging
import os
import signal
import sys
import threading
from pathlib import Path
from types import FrameType

from app.entrypoints.web.steward_state import (
    STEWARD_VARIABLE,
    scribe_counts,
    scribe_socket,
    scribe_spool,
)
from app.kernel.events import Event
from app.platform import watched
from app.platform.config_files import ConfigFiles
from app.platform.document_writer import SCRIBE_VARIABLE, DocumentFiles, Scribe
from app.stewards import children_paths, log_settings, log_to_spool

logger = logging.getLogger(__name__)


def plan() -> int:
    """The scribe's process: answers on its socket until SIGTERM or SIGINT."""
    os.umask(0o007)  # as __main__.py (CTR-13)
    paths = children_paths(os.environ)
    # Without `serve`, the deputy of a command line: its stderr is the user's terminal.
    terminal = None if STEWARD_VARIABLE in os.environ else logging.WARNING
    log_to_spool(paths, log_settings(paths), scribe_spool(paths), console_level=terminal)
    watched.register(paths.registered)
    stop = threading.Event()

    def stopped(_number: int, _frame: FrameType | None) -> None:
        stop.set()

    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, stopped)
    given = os.environ.get(SCRIBE_VARIABLE)
    socket = Path(given) if given else scribe_socket(paths)
    files = DocumentFiles(paths.documents, ConfigFiles(paths.config), paths.locks)
    scribe = Scribe(files, in_flight=paths.in_flight, counts=scribe_counts(paths))
    logger.info(Event.SCRIBE_STARTED, extra={"socket": str(socket)})
    scribe.serve(socket, stop)
    return 0


if __name__ == "__main__":
    sys.exit(plan())
