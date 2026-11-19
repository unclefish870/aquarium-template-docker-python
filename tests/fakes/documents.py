"""Processes for the tests of the documents (DAT-07): a process imports them by module name."""

import signal
import threading
from pathlib import Path

from app.platform.config_files import ConfigFiles
from app.platform.document_record import transaction
from app.platform.documents import Documents, group_file
from app.platform.planner import DocumentFiles, Planner, PlannerClient


def send(socket: str, group: str, first: int, count: int) -> None:
    """Sets `count` documents through the planner, one changeset each, IDs from `first`."""
    client = PlannerClient(Path(socket))
    for doc_id in range(first, first + count):
        with transaction(lambda changes: client.write(group, changes)) as change:
            change.put("items", doc_id, {"n": doc_id, "by": first})


def read_until(folder: str, group: str, count: int) -> None:
    """Reads a group until it holds `count` documents; every version it sees is whole."""
    documents = Documents.of(group_file(Path(folder), group))
    while True:
        found = documents.all("items")
        assert all(d["n"] == d.doc_id for d in found)
        if len(found) >= count:
            return


def plan(config: str, socket: str) -> None:
    """A planner on `config`/documents until SIGTERM, as app/planning.py runs one."""
    root = Path(config)
    files = DocumentFiles(root / "documents", ConfigFiles(root), root / "locks")
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda _n, _f: stop.set())
    Planner(files).serve(Path(socket), stop)
