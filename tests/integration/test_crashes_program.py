"""Crashes under the real `serve`: no caller hears an error, nothing changes twice (DAT-11, CTR-15).

`serve` runs on temporary volumes (tests/support/serving.py) with its real watcher, stewards and
and Granians. Callers read and write the whole time; each writer makes roles of its own names, so
that a request run twice would answer 409 and one lost would be missing. Meanwhile processes are
killed or frozen as a crash, the kernel or a fault would: a web worker while the capacity regulator
starts it, while it is drained and while `serve` ends it; a web worker frozen while it holds the
write lock of the database; the process that writes the documents. Afterward every answer was 200,
the roles are exactly those that were answered, and both databases pass SQLite's `integrity_check`.
"""

import json
import logging
import multiprocessing
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from itertools import count
from multiprocessing.process import BaseProcess
from pathlib import Path

import pytest
from writing_documents import send  # aquarium:variant reef

from app.bootstrap import paths_from
from app.entrypoints.web.steward_state import scribe_socket  # aquarium:variant reef
from app.kernel.paths import PATHS_VARIABLE, AppPaths
from app.platform.documents import decode, group_file  # aquarium:variant reef
from app.platform.serve_state import (
    SCRIBE,  # aquarium:variant reef
    ServeState,
    read_state,
    state_path,
)
from app.platform.watcher_state import (
    HALTED,
    STUCK,
    UNHEALTHY,
    WatcherState,
    read_watcher_state,
    state_file,
)
from conftest import ROOT
from databases import live
from load_test import PASSWORD, Browser
from ports import free_port

# Writers that queue behind SQLite's write lock fill the workers' short places without burning
# every CPU core on a 4-core host (which would legitimately trigger `cpu_full` before `web-4`).
READERS = 4
WRITERS = 24
# How long the load may take to bring each further worker, and the low load to drain one.
UP_SECONDS = 90.0
DOWN_SECONDS = 150.0
# How long the watcher may take to end a frozen worker: its `/health` fails twice (CTR-15).
FROZEN_SECONDS = 30.0
# How often the test freezes a worker until it caught one holding the write lock, how long writes
# must stay still to prove it holds the lock, and how long each try watches so responses already
# committed (or writers already ahead in the engine's FIFO turn queue) can drain before the stall.
FREEZE_TRIES = 120
STILL_SECONDS = 0.5
FREEZE_OBSERVE_SECONDS = 1.2
FREEZE_POLL_SECONDS = 0.05
FREEZE_PAUSE_STEP = 0.05
FREEZE_PAUSE_STEPS = 5
# aquarium:begin variant reef
# Documents through the scribe: writers and how many each sets.
DOCUMENT_WRITERS = 4
DOCUMENTS_EACH = 60
GROUP = "crashes"
CONTEXT = multiprocessing.get_context("forkserver")
# aquarium:end variant reef

logger = logging.getLogger(__name__)

pytestmark = [
    pytest.mark.serial,  # under load, with times that count
    pytest.mark.deep,  # a stress test of Aquarium Core: only with the package complete (QUA-14)
    pytest.mark.skipif(
        (os.process_cpu_count() or 1) < 4, reason="more web workers need more cores, and load"
    ),
]


@dataclass(frozen=True)
class Serving:
    """A running `serve`."""

    base: str
    config: Path
    paths: AppPaths
    process: subprocess.Popen[bytes]

    def state(self) -> ServeState:
        state = read_state(state_path(self.config))
        assert state is not None, "serve ended"
        return state

    def watcher(self) -> WatcherState:
        state = read_watcher_state(state_file(self.paths.watcher))
        assert state is not None, "the watcher wrote no state"
        return state

    def code(self) -> str:
        return (self.config / "web" / "setup_code").read_text(encoding="ascii").strip()


@pytest.fixture(scope="module")
def serving(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Serving]:
    root = tmp_path_factory.mktemp("crashes")
    folders = {name: root / name for name in ("config", "backups", "secrets", "data")}
    for folder in folders.values():
        folder.mkdir()
    port = free_port()
    paths = {"program": str(ROOT), **{name: str(path) for name, path in folders.items()}}
    environ = {**os.environ, PATHS_VARIABLE: json.dumps(paths)}
    command = [sys.executable, str(ROOT / "tests" / "support" / "serving.py"), str(port)]
    command.append(str(free_port()))  # aquarium:block external-access
    process = subprocess.Popen(command, env=environ)  # noqa: S603 - the test's own script
    try:
        serving = Serving(
            f"http://127.0.0.1:{port}", folders["config"], paths_from(environ), process
        )
        deadline = time.monotonic() + 60
        while not _answers(serving):
            assert process.poll() is None, "serve ended"
            assert time.monotonic() < deadline, "serve did not start"
            time.sleep(0.2)
        yield serving
    finally:
        process.send_signal(signal.SIGTERM)
        process.wait(60)


@pytest.fixture(scope="module")
def admin(serving: Serving) -> Browser:
    browser = Browser(serving.base)
    browser.set_up(serving.code())
    return browser


def _answers(serving: Serving) -> bool:
    """The steward answers, a web worker behind it, and the setup code is there."""
    if not (serving.config / "web" / "setup_code").exists():
        return False
    try:
        return Browser(serving.base).request("GET", "/setup").status == 200
    except OSError:
        return False


_PREFIXES = count(1)


class Load:
    """Readers and writers that call the program until stopped; every answer is counted.

    Each writer makes roles named `<prefix><writer>-<n>`; `made` holds those answered 200.
    """

    def __init__(self, browser: Browser, readers: int, writers: int, pause: float = 0.0) -> None:
        self._browser = browser
        self._pause = pause
        self.prefix = f"c{next(_PREFIXES)}w"
        # A role grants commands: its making asks for a fresh confirmation of the password (SEC-09).
        confirmed = browser.request("POST", "/api/v1/confirmation", body={"password": PASSWORD})
        assert confirmed.status == 204, confirmed.status
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.statuses: dict[int, int] = {}
        self.made: list[str] = []
        self.refused: dict[str, int] = {}
        self._pool = ThreadPoolExecutor(readers + writers)
        self._calls = [self._pool.submit(self._read) for _ in range(readers)]
        self._calls += [self._pool.submit(self._write, n) for n in range(writers)]

    @property
    def written(self) -> int:
        with self._lock:
            return len(self.made)

    def _count(self, status: int) -> None:
        with self._lock:
            self.statuses[status] = self.statuses.get(status, 0) + 1

    def _read(self) -> None:
        while not self._stop.is_set():
            self._count(self._browser.request("GET", "/api/v1/status").status)
            self._stop.wait(self._pause)

    def _write(self, writer: int) -> None:
        for n in count():
            if self._stop.is_set():
                return
            name = f"{self.prefix}{writer}-{n}"
            body = {"name": name, "like": "read"}
            answer = self._browser.request("POST", "/api/v1/new/role", body=body)
            self._count(answer.status)
            with self._lock:
                if answer.status == 200:
                    self.made.append(name)
                else:
                    self.refused[name] = answer.status
            self._stop.wait(self._pause)

    def stop(self) -> dict[int, int]:
        self._stop.set()
        for call in self._calls:
            call.result()
        self._pool.shutdown()
        return self.statuses


def _roles(serving: Serving, prefix: str) -> list[str]:
    with closing(live(serving.paths.core_db)) as connection:
        found = connection.execute(
            "SELECT name FROM auth_group WHERE name LIKE ? ORDER BY name", (f"{prefix}%",)
        )
        return [row[0] for row in found]


def _checked(serving: Serving, load: Load) -> None:
    """Every answer 200, each role made exactly once, and both databases whole."""
    statuses = load.stop()
    assert set(statuses) == {200}, (statuses, load.refused)
    assert load.made, "no writer got through"
    assert _roles(serving, load.prefix) == sorted(load.made)  # none lost, none twice
    for database in (serving.paths.core_db, serving.paths.program_db):
        with closing(live(database)) as connection:
            assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def _until(seconds: float, done: Callable[[], object], look: float = 0.5) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline
        time.sleep(look)


def _children(parent: int) -> list[int]:
    """The processes whose parent is `parent`."""
    found = []
    for status in Path("/proc").glob("[0-9]*/status"):
        try:
            if f"PPid:\t{parent}\n" in status.read_text(encoding="ascii"):
                found.append(int(status.parent.name))
        except OSError, UnicodeDecodeError:
            continue
    return found


def _worker_of(granian: int) -> int | None:
    """The worker process of a web worker's Granian, the one that runs Django; `None` yet."""
    for pid in _children(granian):
        try:
            if Path(f"/proc/{pid}/cmdline").read_bytes().startswith(b"granian "):
                return pid
        except OSError:
            continue
    return None


def _alive(pid: int) -> bool:
    """Whether a process runs, not a zombie that waits for its parent."""
    try:
        status = Path(f"/proc/{pid}/status").read_text(encoding="ascii")
    except OSError:
        return False
    return "\nState:\tZ" not in status


def _kill(pid: int) -> None:
    os.kill(pid, signal.SIGKILL)


def test_web_workers_killed_while_they_start_are_drained_and_end_lose_nothing(
    serving: Serving, admin: Browser
) -> None:
    """The regulator's steps with `kill -9` in each (CTR-16, DAT-11).

    Up: the worker process of the third web worker while it still builds Django; the Granian of
    the fourth before it answered (`serve` starts it again). Down: the worker process of the first
    one drained, while the steward may still have requests open at it (Granian starts it again,
    `serve` ends it once drained); the Granian of the second one drained, which `serve` is about to
    end, so that its worker process would live on as an orphan.
    """
    if serving.state().workers_by_cores < 4:
        pytest.skip("four web workers need four usable cores")
    # The two of the start: another test's load may have brought more, which the low load drains.
    _until(DOWN_SECONDS, lambda: serving.state().workers == 2 and not serving.state().draining)
    heavy = Load(admin, READERS, WRITERS)
    try:
        _kill_while_they_start(serving)
    finally:
        _checked(serving, heavy)
    grown = serving.state()
    light = Load(admin, 2, 2, pause=0.2)
    try:
        drained = _kill_while_they_are_drained(serving)
    finally:
        _checked(serving, light)
    after = serving.state()
    assert after.workers == grown.workers - 2 >= 2
    assert not after.failed
    assert drained.isdisjoint(after.pids)  # a drained worker is never started again


def _kill_while_they_start(serving: Serving) -> None:
    """Kills the third worker's process and the fourth's Granian as they start; waits for four."""
    _until(UP_SECONDS, lambda: "web-3" in serving.state().pids, look=0.01)
    third = serving.state().pids["web-3"]
    _until(10.0, lambda: _worker_of(third), look=0.005)
    starting = _worker_of(third)
    assert starting is not None
    _kill(starting)  # it builds Django still: a worker answers after a few seconds
    _until(UP_SECONDS, lambda: "web-4" in serving.state().pids, look=0.01)
    fourth = serving.state().pids["web-4"]
    _kill(fourth)  # its Granian, before it answered once
    _until(UP_SECONDS, lambda: serving.state().pids.get("web-4", fourth) != fourth)
    _until(UP_SECONDS, lambda: serving.state().workers >= 4)
    time.sleep(5)  # every one of them answers


def _kill_while_they_are_drained(serving: Serving) -> set[str]:
    """Kills the first drained worker's process, the second's Granian; returns their names."""
    _until(DOWN_SECONDS, lambda: serving.state().draining, look=0.01)
    (first,) = serving.state().draining
    drained = _worker_of(serving.state().pids[first])
    assert drained is not None
    _kill(drained)  # while it is drained
    _until(30.0, lambda: first not in serving.state().pids)
    _until(DOWN_SECONDS, lambda: set(serving.state().draining) - {first}, look=0.01)
    (second,) = set(serving.state().draining) - {first}
    granian = serving.state().pids[second]
    orphan = _worker_of(granian)
    assert orphan is not None
    _kill(granian)  # as `serve` ends it
    _until(30.0, lambda: second not in serving.state().pids)
    _until(30.0, lambda: not _alive(orphan))  # no orphan lives on with the database
    return {first, second}


def _live_workers(serving: Serving) -> list[int]:
    """The live worker process IDs of the web workers, sorted by worker name."""
    pids = serving.state().pids
    return [
        worker
        for name in sorted(pids)
        if name.startswith("web-") and (worker := _worker_of(pids[name])) is not None
    ]


def _writes_stopped(
    load: Load, *, still: float = STILL_SECONDS, within: float = FREEZE_OBSERVE_SECONDS
) -> bool:
    """Whether no write completes for `still` seconds in a row within `within` seconds.

    After `SIGSTOP` on a worker that holds the engine's turn or write lock, responses that already
    committed may still return over HTTP and writers already ahead of it in the engine's FIFO turn
    queue finish first; only then do all writes stall behind the frozen worker.
    """
    now = time.monotonic()
    deadline = now + within
    seen = load.written
    quiet_since = now
    while quiet_since + still <= deadline:
        time.sleep(FREEZE_POLL_SECONDS)
        now = time.monotonic()
        current = load.written
        if current != seen:
            seen = current
            quiet_since = now
        elif now - quiet_since >= still:
            return True
    return False


def _freeze_write_holder(serving: Serving, load: Load) -> int | None:
    """Freezes web workers in turn until one stops all writes for `STILL_SECONDS`; returns PID."""
    for attempt in range(FREEZE_TRIES):
        workers = _live_workers(serving)
        if not workers:
            time.sleep(0.1)
            continue
        candidate = workers[attempt % len(workers)]
        os.kill(candidate, signal.SIGSTOP)
        stopped = False
        try:
            stopped = _writes_stopped(load)
        finally:
            if not stopped and _alive(candidate):
                os.kill(candidate, signal.SIGCONT)
        if stopped:
            return candidate
        time.sleep(FREEZE_PAUSE_STEP * ((attempt % FREEZE_PAUSE_STEPS) + 1))
    return None


def test_a_web_worker_frozen_with_the_write_lock_costs_no_caller_an_error(
    serving: Serving, admin: Browser
) -> None:
    """A worker that froze in the middle of a commit holds the engine's write lock (CTR-15).

    The test freezes a web worker (SIGSTOP) until it caught one holding it: then no write gets
    through for a while. The other workers' commits wait behind it; the watcher ends the frozen one
    once its `/health` fails or its request runs beyond the limit, as frozen (`halted`), which is
    no fault of its requests; the engine takes the lock from the dead process, and every request
    the frozen worker had is sent again. A healthy worker whose commit waited behind the lock gets
    the watcher's grace and is never ended as `stuck`.
    """
    load = Load(admin, 8, 16)
    frozen = None
    try:
        _until(30.0, lambda: load.written > 50)
        frozen = _freeze_write_holder(serving, load)
        assert frozen is not None, f"no worker caught with the write lock in {FREEZE_TRIES} tries"
        _until(FROZEN_SECONDS, lambda: not _alive(frozen))  # the watcher ended it
        progressed = load.written
        _until(30.0, lambda: load.written > progressed + 50)  # the writes go on
    finally:
        if frozen is not None and _alive(frozen):
            os.kill(frozen, signal.SIGCONT)
        _checked(serving, load)
    watcher = serving.watcher()
    logger.info(  # for the report of a run
        "frozen worker %s; the watcher ended %s, generation %s, counts %s",
        frozen,
        watcher.killed,
        watcher.generation,
        watcher.counts,
    )
    # The watcher ended it, whatever it saw first; either way no fault of the requests it had.
    assert watcher.killed.get(str(frozen)) in {HALTED, UNHEALTHY}, watcher.killed
    assert STUCK not in watcher.killed.values(), watcher.killed  # no healthy worker
    assert not serving.state().failed


# aquarium:begin variant reef
def _senders(socket_path: Path) -> list[BaseProcess]:
    processes: list[BaseProcess] = [
        CONTEXT.Process(target=send, args=(str(socket_path), GROUP, n * 1000, DOCUMENTS_EACH))
        for n in range(1, DOCUMENT_WRITERS + 1)
    ]
    for process in processes:
        process.start()
    return processes


def test_the_scribe_killed_under_serve_loses_no_document(serving: Serving, admin: Browser) -> None:
    """DAT-07: `serve` starts the scribe again; its senders send again what got no answer."""
    load = Load(admin, 4, 2)
    try:
        scribe = serving.state().pids[SCRIBE]
        senders = _senders(scribe_socket(serving.paths))
        _until(30.0, lambda: group_file(serving.paths.documents, GROUP).exists(), look=0.01)
        _kill(scribe)
        _until(30.0, lambda: serving.state().pids.get(SCRIBE, scribe) != scribe)
        for sender in senders:
            sender.join(120)
        assert [sender.exitcode for sender in senders] == [0] * DOCUMENT_WRITERS
    finally:
        _checked(serving, load)
    path = group_file(serving.paths.documents, GROUP)
    stored = decode(path.read_bytes(), path).get("items", {})
    assert len(stored) == DOCUMENT_WRITERS * DOCUMENTS_EACH
    assert not serving.state().failed


# aquarium:end variant reef
