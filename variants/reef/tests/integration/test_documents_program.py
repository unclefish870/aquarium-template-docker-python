"""The documents under load: many processes, the scribe's process, `kill -9`, a backup (DAT-07).

The scribe runs as `serve` runs it, `python -m app.scribing`; the writers and readers are
processes of their own (tests/support/writing_documents.py).
"""

import json
import multiprocessing
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import asdict
from multiprocessing.process import BaseProcess
from pathlib import Path

import pytest
from writing_documents import read_until, send

from app.bootstrap import Bootstrap
from app.entrypoints.web.steward_state import STEWARD_VARIABLE, scribe_socket
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.modules.backup.adapters.local_data import LocalData
from app.platform.config_files import ConfigFiles
from app.platform.document_record import Changeset, Delete, Put
from app.platform.document_writer import SCRIBE_VARIABLE, ScribeClient
from app.platform.documents import Documents, decode, group_file

GROUP = "load"
CONTEXT = multiprocessing.get_context("forkserver")

type Start = Callable[[], subprocess.Popen[bytes]]


@pytest.fixture
def scribe(paths: AppPaths) -> Iterator[Start]:
    """Starts the scribe's process and waits until it answers; each start a new one."""
    paths.sockets.mkdir(parents=True, exist_ok=True)
    log = asdict(Bootstrap(paths).shipped_log())  # as `serve` hands its settings over
    environ = {
        **os.environ,
        PATHS_VARIABLE: paths_variable(paths),
        STEWARD_VARIABLE: json.dumps({"threads": 32, "short": 4, "log": log}),
        SCRIBE_VARIABLE: str(scribe_socket(paths)),
    }
    started: list[subprocess.Popen[bytes]] = []

    def start() -> subprocess.Popen[bytes]:
        process = subprocess.Popen([sys.executable, "-m", "app.scribing"], env=environ)
        started.append(process)
        deadline = time.monotonic() + 30
        while not scribe_socket(paths).exists():
            assert process.poll() is None, "the scribe ended at its start"
            assert time.monotonic() < deadline, "the scribe did not start"
            time.sleep(0.02)
        return process

    yield start
    for process in started:
        if process.poll() is None:
            process.terminate()
            assert process.wait(30) == 0


def _processes(target: Callable[..., None], *arguments: tuple[object, ...]) -> list[BaseProcess]:
    processes: list[BaseProcess] = [
        CONTEXT.Process(target=target, args=given) for given in arguments
    ]
    for process in processes:
        process.start()
    return processes


def _joined(processes: list[BaseProcess], seconds: float = 120) -> list[int | None]:
    for process in processes:
        process.join(seconds)
    return [process.exitcode for process in processes]


def _stored(paths: AppPaths) -> dict[int, dict[str, object]]:
    tables = decode(group_file(paths.documents, GROUP).read_bytes(), Path(GROUP))
    return {int(k): v for k, v in tables.get("items", {}).items()}


def test_many_processes_write_and_read_at_once(paths: AppPaths, scribe: Start) -> None:
    scribe()
    socket = str(scribe_socket(paths))
    writers = _processes(send, *((socket, GROUP, n * 1000, 25) for n in range(1, 7)))
    readers = _processes(read_until, *((str(paths.documents), GROUP, 150) for _ in range(3)))
    assert _joined(writers + readers) == [0] * 9
    stored = _stored(paths)
    assert len(stored) == 150
    assert all(document["n"] == doc_id for doc_id, document in stored.items())


def test_a_scribe_killed_in_the_middle_loses_no_change(paths: AppPaths, scribe: Start) -> None:
    first = scribe()
    socket = str(scribe_socket(paths))
    writers = _processes(send, *((socket, GROUP, n * 1000, 40) for n in range(1, 5)))
    while not group_file(paths.documents, GROUP).exists():
        time.sleep(0.01)
    first.send_signal(signal.SIGKILL)
    assert first.wait(10) == -signal.SIGKILL
    scribe()  # as `serve` starts it again; the writers send again what got no answer
    assert _joined(writers) == [0] * 4
    assert len(_stored(paths)) == 160


def test_a_writer_killed_in_the_middle_leaves_the_file_whole(
    paths: AppPaths, scribe: Start
) -> None:
    scribe()
    socket = str(scribe_socket(paths))
    killed, *others = _processes(send, *((socket, GROUP, n * 1000, 200) for n in range(1, 4)))
    while not group_file(paths.documents, GROUP).exists():
        time.sleep(0.01)
    os.kill(killed.pid, signal.SIGKILL)  # type: ignore[arg-type]  # the process was started, so it has a pid
    assert _joined([killed, *others]) == [-signal.SIGKILL, 0, 0]
    stored = _stored(paths)
    mine = sorted(doc_id for doc_id, document in stored.items() if document["by"] == 1000)
    assert mine == list(range(1000, 1000 + len(mine)))  # each change whole, in its order
    assert len(stored) == len(mine) + 400


def test_a_backup_in_the_middle_of_the_writes_holds_a_whole_file(
    paths: AppPaths, scribe: Start
) -> None:
    scribe()
    socket = str(scribe_socket(paths))
    config = ConfigFiles(paths.config)
    backup = LocalData(config, paths.config / "outbox", (), paths.locks)
    writers = _processes(send, *((socket, GROUP, n * 1000, 60) for n in range(1, 4)))
    counts = []
    while any(writer.is_alive() for writer in writers):
        with backup.snapshot() as snapshot:
            copied = snapshot.folder / "documents" / f"{GROUP}.tinydb"
            if copied.exists():
                tables = decode(copied.read_bytes(), copied)  # never half a write
                counts.append(len(tables.get("items", {})))
    assert _joined(writers) == [0] * 3
    assert counts == sorted(counts)
    assert len(_stored(paths)) == 180


def test_a_change_sent_twice_is_written_once(paths: AppPaths, scribe: Start) -> None:
    scribe()
    client = ScribeClient(scribe_socket(paths))
    changes = Changeset([Put("items", 1, {"n": 1}), Put("items", 2, {"n": 2}), Delete("items", 2)])
    client.write(GROUP, changes)
    once = group_file(paths.documents, GROUP).read_bytes()
    client.write(GROUP, changes)
    assert group_file(paths.documents, GROUP).read_bytes() == once
    Documents.forget_all()
    assert Documents.of(group_file(paths.documents, GROUP)).all("items") == [{"n": 1}]


def test_the_scribe_ends_cleanly_on_sigterm(paths: AppPaths, scribe: Start) -> None:
    process = scribe()
    ScribeClient(scribe_socket(paths)).write(GROUP, Changeset([Put("items", 1, {"n": 1})]))
    process.terminate()
    assert process.wait(30) == 0
    assert not scribe_socket(paths).exists()
