"""`health` and `status` read the state file of `serve` (CTR-10, CTR-15, UI-02).

`health` checks the children and asks the web over HTTP; `status` shows the cores, workers, threads
and the memory emergency mode. It also reads the program database (DAT-03).
"""

import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import closing
from dataclasses import asdict, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app.modules.system import ServerStatus
from app.modules.system.adapters.machine import (
    Ceilings,
    DatabaseProbe,
    LocalVolumes,
    ServeProbe,
    ServerFiles,
    ServeStateServer,
    WebProbe,
    kept_entries,  # aquarium:part rack-cache
)
from app.platform import cache_store, versions  # aquarium:part rack-cache
from app.platform.cache_blade import BladeCache  # aquarium:part rack-cache
from app.platform.capacity import Memory
from app.platform.document_writer import ScribeCounts  # aquarium:variant reef
from app.platform.gateways.file_gateway import LocalArea
from app.platform.host import SharedMemory
from app.platform.serve_state import ServeState, state_path
from app.platform.watcher_state import WatcherState


def test_the_database_check_reads_without_creating_the_file(tmp_path: Path) -> None:
    database = tmp_path / "program.sqlite"
    probe = DatabaseProbe("program_database", database)
    assert probe.healthy()  # the next start makes it
    assert not database.exists()
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE note (text TEXT)")
    assert probe.healthy()
    database.write_bytes(b"not a database, " * 64)
    assert not probe.healthy()


def _state(path: Path, **state: object) -> ServeProbe:
    path.write_text(json.dumps({"children": ["web", "worker"], **state}), encoding="utf-8")
    return ServeProbe(path)


def test_without_serve_the_check_passes(tmp_path: Path) -> None:
    assert ServeProbe(tmp_path / "none.json").healthy()


def test_both_children_alive_is_healthy(tmp_path: Path) -> None:
    pid = os.getpid()
    assert _state(tmp_path / "s.json", pids={"web": pid, "worker": pid}, failed=False).healthy()


@pytest.mark.texts
def test_a_missing_or_ended_child_or_a_failed_serve_is_unhealthy(tmp_path: Path) -> None:
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    pid = os.getpid()
    path = tmp_path / "s.json"
    assert not _state(path, pids={"web": pid}, failed=False).healthy()
    assert not _state(path, pids={"web": pid, "worker": ended.pid}, failed=False).healthy()
    assert not _state(path, pids={"web": pid, "worker": pid}, failed=True).healthy()
    assert not _state(path, children=[], pids={"web": pid, "worker": pid}).healthy()
    path.write_text("not json", encoding="utf-8")
    assert not ServeProbe(path).healthy()


def test_a_state_file_with_wrong_types_is_unhealthy(tmp_path: Path) -> None:
    pid = os.getpid()
    path = tmp_path / "s.json"
    assert not _state(path, pids={"web": pid, "worker": "x"}).healthy()
    assert not _state(path, pids={"web": pid, "worker": pid}, failed="no").healthy()
    assert not _state(path, children="web", pids={"web": pid}).healthy()
    assert not _state(path, pids={"web": pid}, draining="web-2").healthy()
    assert not _state(path, pids={"web": pid}, job_cores="3").healthy()
    assert not _state(path, pids={"web": pid}, regulator=None).healthy()
    assert not _state(path, pids={"web": pid}, web_first=1).healthy()


def test_every_child_serve_supervises_must_run(tmp_path: Path) -> None:
    pid = os.getpid()
    path = tmp_path / "s.json"
    # a child of a block, as MCP over the network (MCP-05), the same as the others
    three = ["web", "worker", "other"]
    assert _state(path, children=three, pids={"web": pid, "worker": pid, "other": pid}).healthy()
    assert not _state(path, children=three, pids={"web": pid, "worker": pid}).healthy()


@pytest.mark.texts
def test_a_web_worker_that_is_drained_is_no_missing_child(tmp_path: Path) -> None:
    """CTR-10: the renewal of a worker is no fault, while it ends and the new one already runs."""
    pid = os.getpid()
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    path = tmp_path / "s.json"
    wanted = ["web-2", "web-3", "worker"]  # web-1 is drained: no longer wanted, still running
    running = {"web-1": pid, "web-2": pid, "web-3": pid, "worker": pid}
    drained = {"children": wanted, "draining": ["web-1"]}
    assert _state(path, pids=running, **drained).healthy()
    # it may end at any moment, which is what draining is for
    assert _state(path, pids={**running, "web-1": ended.pid}, **drained).healthy()
    assert _state(path, pids={"web-2": pid, "web-3": pid, "worker": pid}, **drained).healthy()
    # a child that is wanted must still run, and the drained one does not stand in for it
    short = {"web-1": pid, "web-2": pid, "worker": pid}
    assert not _state(path, pids=short, **drained).healthy()
    assert not _state(path, pids={**running, "web-3": ended.pid}, **drained).healthy()
    # nothing is drained, so a child that is in no list of the children is still a fault
    assert not _state(path, children=wanted, pids=running).healthy()


class _Health(BaseHTTPRequestHandler):
    """A web that answers `/health` with the status the test sets."""

    status = 200

    def do_GET(self) -> None:
        self.send_response(self.status if self.path == "/health" else 404)
        self.end_headers()

    def log_message(self, *_args: object) -> None:
        """Quiet."""


@pytest.fixture
def web() -> Iterator[ThreadingHTTPServer]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Health)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


def _web_state(path: Path, port: int) -> Path:
    pids = {"web-1": 1, "worker": 2, "steward": 3}
    path.write_text(json.dumps({"pids": pids, "port": port}), encoding="utf-8")
    return path


def test_health_asks_the_web_over_http(tmp_path: Path, web: ThreadingHTTPServer) -> None:
    path = _web_state(tmp_path / "s.json", web.server_address[1])
    _Health.status = 200
    assert WebProbe(path).healthy()
    _Health.status = 503
    assert not WebProbe(path).healthy()
    _Health.status = 200


def test_a_web_that_does_not_answer_is_unhealthy(tmp_path: Path) -> None:
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    assert not WebProbe(_web_state(tmp_path / "s.json", port), timeout=0.5).healthy()


def test_without_serve_the_web_is_not_asked(tmp_path: Path) -> None:
    assert WebProbe(tmp_path / "none.json").healthy()
    pids = {"web-1": 1, "worker": 2}
    (tmp_path / "s.json").write_text(json.dumps({"pids": pids}), encoding="utf-8")
    assert not WebProbe(tmp_path / "s.json").healthy()  # serve runs, but the steward does not


def test_the_status_shows_what_serve_measured(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    ServeState(
        pids={"web": 1, "worker": 2},
        port=8080,
        cores=3,
        quota="300000 100000",
        workers=2,
        workers_by_cores=3,
        threads_limit=32,
        threads=40,
        stage=2,
        memory_used=900,
        memory_limit=1000,
        memory_pressure=12.0,
        regulator="steady",
        regulator_change="down",
        regulator_why="low_load",
    ).write(path)
    server = ServeStateServer(path, shared_memory=_shm).server()
    assert server == ServerStatus(
        True, 3, "300000 100000", 2, 2, 3, 32, 40, 2, 900, 1000, 12.0, "steady",
        regulator_change="down", regulator_why="low_load",
        workers_most=3, shm_size=1024, shm_used=16,
    )  # fmt: skip


def _shm() -> SharedMemory:
    return SharedMemory(size=1024, free=1000, ours=16)


def test_without_serve_the_status_measures_the_container_now(tmp_path: Path) -> None:
    server = ServeStateServer(
        tmp_path / "none.json",
        cores=lambda: (1, None),
        memory=lambda: Memory(10, 100, 1.5),
        shared_memory=_shm,
    ).server()
    assert server == ServerStatus(
        False, 1, None, None, 2, 2, 32, None, None, 10, 100, 1.5,
        workers_most=2, shm_size=1024, shm_used=16,
    )  # fmt: skip


def test_the_status_shows_the_caps_the_helpers_and_what_they_counted(tmp_path: Path) -> None:
    """The caps from the environment, the watcher and the caches."""
    state = tmp_path / "s.json"
    ServeState(
        cores=8, workers=2, workers_by_cores=8, steward_requests=51, draining=["web-3"]
    ).write(state)
    watcher = WatcherState(pid=1, watched=7)
    watcher.counts.hard_ends, watcher.counts.freezes = 2, 1
    watcher.memory.caches = {"rack": {"used": 4096}}  # aquarium:part rack-cache
    watcher.write(tmp_path / "watcher.json")
    files = ServerFiles(tmp_path / "watcher.json")
    # aquarium:begin variant reef
    counts = tmp_path / "counts.json"
    counts.write_text(json.dumps(asdict(ScribeCounts(queue=3, failed=1))), encoding="utf-8")
    files = replace(files, scribe_counts=counts)
    # aquarium:end variant reef
    files = replace(files, rack_cache=tmp_path / "cache")  # aquarium:part rack-cache
    caps = Ceilings(jobs=3, jobs_capped=True)
    caps = replace(caps, workers=6)  # aquarium:part worker-limit
    server = ServeStateServer(state, files=files, ceilings=caps, shared_memory=_shm).server()
    assert (server.workers_most, server.workers_ceiling) == (6, 6)  # aquarium:part worker-limit
    assert server.draining == 1
    assert (server.jobs_most, server.jobs_ceiling, server.steward_requests) == (3, 3, 51)
    assert (server.watched, server.crashes, server.freezes) == (7, 2, 1)
    assert (server.scribe_queue, server.scribe_failed) == (3, 1)  # aquarium:variant reef
    # aquarium:begin part rack-cache
    assert (server.cache_rack, server.cache_entries) == (4096, None)  # no shard yet
    # aquarium:end part rack-cache
    uncapped = ServeStateServer(state, ceilings=Ceilings(jobs=8), shared_memory=_shm).server()
    assert (uncapped.workers_most, uncapped.jobs_most, uncapped.jobs_ceiling) == (8, 8, None)
    (tmp_path / "bad.json").write_text("[]", encoding="utf-8")
    unread = ServeStateServer(tmp_path / "bad.json", cores=lambda: (4, None), memory=lambda: None)
    assert unread.server().running is False


def test_each_data_folder_has_its_own_state_file(tmp_path: Path) -> None:
    first, second = state_path(Path("/config"), tmp_path), state_path(Path("/other"), tmp_path)
    assert first != second
    assert first.parent == tmp_path
    assert first == state_path(Path("/config"), tmp_path)


# aquarium:begin part rack-cache
def test_the_count_of_the_rack_cache_s_entries_is_kept_a_moment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DAT-18: counting opens every shard; a busy status page counts once in two seconds."""
    kept = BladeCache(f"test-entries-{tmp_path.name}", {"TIMEOUT": None})
    monkeypatch.setattr(versions, "blade", lambda: kept)
    counted: list[Path] = []

    def entries(folder: Path) -> int:
        counted.append(folder)
        return 12

    monkeypatch.setattr(cache_store, "entries", entries)
    assert [kept_entries(tmp_path), kept_entries(tmp_path)] == [12, 12]
    assert kept_entries(tmp_path / "other") == 12
    assert counted == [tmp_path, tmp_path / "other"]


# aquarium:end part rack-cache


def test_the_volumes_tell_what_the_file_gateways_area_in_a_folder_can_do(tmp_path: Path) -> None:
    area = LocalArea("data", tmp_path, own=True, writable=True)
    volumes = LocalVolumes({tmp_path: area})
    assert volumes.capabilities(tmp_path) == area.capabilities
    assert volumes.capabilities(tmp_path / "config") is None  # no area: `/config`
