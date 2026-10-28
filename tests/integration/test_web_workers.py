"""The web with several Granian workers (UI-02, ARC-01): any worker answers any request.

`serve` runs on temporary volumes (tests/serving.py), with 2 to 4 workers by the cores. The
requests of each test use a new connection each and run in parallel, so they spread over the
workers; the context switches of each worker's threads (`/proc/<pid>/task/*/status`, on every
kernel, unlike `/proc/<pid>/io`) show that at least two of them answered. A worker that kept a
session, a sign-in failure, an event or a job in its own memory would answer the others' requests
wrongly.
"""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pytest

from app.entrypoints.web.serve import PATHS_VARIABLE
from app.platform.serve_state import read_state, state_path
from conftest import ROOT
from load_test import PASSWORD, Browser

PARALLEL = 16
REQUESTS = 120


@dataclass(frozen=True)
class Serving:
    """A running `serve`."""

    base: str
    data: Path
    workers: tuple[int, ...]

    def code(self) -> str:
        return (self.data / "web" / "setup_code").read_text(encoding="ascii").strip()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _workers(parent: int) -> tuple[int, ...]:
    """Granian's worker processes; not its other children such as Python's resource tracker."""
    found = []
    for status in Path("/proc").glob("[0-9]*/status"):
        try:
            if f"PPid:\t{parent}\n" in status.read_text(encoding="ascii") and (
                (status.parent / "cmdline").read_bytes().startswith(b"granian ")
            ):
                found.append(int(status.parent.name))
        except OSError, UnicodeDecodeError:
            continue
    return tuple(sorted(found))


def _context_switches(pid: int) -> int:
    total = 0
    for status in Path(f"/proc/{pid}/task").glob("*/status"):
        try:
            lines = status.read_text(encoding="ascii").splitlines()
        except OSError:
            continue  # a thread that ended
        total += sum(int(line.split()[-1]) for line in lines if "ctxt_switches:" in line)
    return total


@pytest.fixture(scope="module")
def serving(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Serving]:
    root = tmp_path_factory.mktemp("workers")
    folders = {name: root / name for name in ("data", "backups", "secrets", "storage")}
    for folder in folders.values():
        folder.mkdir()
    port = _free_port()
    paths = {"program": str(ROOT), **{name: str(path) for name, path in folders.items()}}
    environ = {**os.environ, PATHS_VARIABLE: json.dumps(paths)}
    command = [sys.executable, str(ROOT / "tests" / "serving.py"), str(port)]
    process = subprocess.Popen(command, env=environ)  # noqa: S603 - the test's own script
    try:
        workers = _wait_for_workers(folders["data"], process)
        yield Serving(f"http://127.0.0.1:{port}", folders["data"], workers)
    finally:
        process.send_signal(signal.SIGTERM)
        process.wait(60)


def _wait_for_workers(data: Path, process: subprocess.Popen[bytes]) -> tuple[int, ...]:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        assert process.poll() is None, "serve ended"
        state = read_state(state_path(data))
        if state is not None and "web" in state.pids and (data / "web" / "setup_code").exists():
            workers = _workers(state.pids["web"])
            if len(workers) == state.workers >= 2:
                time.sleep(1)  # until every worker has built its application
                return workers
        time.sleep(0.2)
    raise AssertionError("serve did not start its web workers")


def _spread[T](serving: Serving, request: Callable[[int], T]) -> list[T]:
    """Runs the requests in parallel; asserts that two workers or more answered them."""
    before = {pid: _context_switches(pid) for pid in serving.workers}
    with ThreadPoolExecutor(PARALLEL) as pool:
        answers = list(pool.map(request, range(REQUESTS)))
    # An idle worker switches a few times in seconds, one that answered requests hundreds of times.
    busy = [pid for pid in serving.workers if _context_switches(pid) - before[pid] > REQUESTS]
    assert len(busy) >= 2, f"only workers {busy} of {serving.workers} answered"
    return answers


@pytest.fixture(scope="module")
def admin(serving: Serving) -> Browser:
    browser = Browser(serving.base)
    browser.set_up(serving.code())
    return browser


def test_a_session_from_one_worker_is_known_to_every_worker(
    serving: Serving, admin: Browser
) -> None:
    statuses = _spread(serving, lambda _n: admin.request("GET", "/api/v1/status").status)
    assert set(statuses) == {200}


def test_a_failed_sign_in_slows_down_the_next_on_every_worker(serving: Serving) -> None:
    attacker = Browser(serving.base)
    attacker.request("GET", "/login")
    token = attacker.csrf()
    form = {"csrfmiddlewaretoken": token, "username": "admin", "password": "wrong"}
    assert attacker.request("POST", "/login", form=form).status == 401
    # The first failure makes the next attempt wait a second; until then every worker refuses.
    started = time.monotonic()
    statuses = _spread(serving, lambda _n: attacker.request("POST", "/login", form=form).status)
    if time.monotonic() - started < 1:
        assert set(statuses) == {429}
    else:  # a slow machine: the wait ended meanwhile, and only the first one was checked
        assert statuses.count(429) >= REQUESTS - PARALLEL
    # Never a lockout: once the wait is over, the right password signs in.
    deadline = time.monotonic() + 20
    while attacker.request("POST", "/login", form=form | {"password": PASSWORD}).status != 302:
        assert time.monotonic() < deadline
        time.sleep(0.5)


def test_every_worker_sees_the_events_and_jobs_of_the_others(
    serving: Serving, admin: Browser
) -> None:
    started = {admin.request("POST", "/api/v1/backup", body={}).json()["job"] for _ in range(3)}
    deadline = time.monotonic() + 60
    for job in started:
        while admin.request("GET", f"/api/v1/jobs/{job}").json()["job"]["state"] != "finished":
            assert time.monotonic() < deadline
            time.sleep(0.2)

    def seen(_n: int) -> tuple[int, int]:
        events = admin.request("GET", "/api/v1/events?after=0&limit=1000").json()["events"]
        jobs = admin.request("GET", "/api/v1/dir/job").json()["jobs"]
        backups = [e for e in events if e["event"] == "backup_created"]
        return len(backups), len([j for j in jobs if j["id"] in started])

    assert set(_spread(serving, seen)) == {(len(started), len(started))}


def test_the_metrics_count_the_requests_of_every_worker(serving: Serving, admin: Browser) -> None:
    def metrics() -> int:
        text = admin.request("GET", "/metrics").body.decode()
        return sum(
            int(line.rsplit(" ", 1)[1])
            for line in text.splitlines()
            if line.split("{")[0].endswith("_requests_total") and "api/v1/texts" in line
        )

    before = metrics()
    _spread(serving, lambda _n: admin.request("GET", "/api/v1/texts").status)
    time.sleep(7)  # every worker writes its counts within five seconds (platform/metrics.py)
    assert metrics() - before == REQUESTS


def test_metrics_are_for_administrators_only(serving: Serving, admin: Browser) -> None:
    answer = admin.request("GET", "/metrics")
    assert answer.status == 200
    assert answer.headers["content-type"].startswith("text/plain; version=0.0.4")
    text = answer.body.decode()
    for name in ("_cores ", "_web_workers ", "_memory_stage ", '_jobs{state="waiting"}'):
        assert name in text
    assert Browser(serving.base).request("GET", "/metrics").status == 302  # to the login


def test_a_new_language_applies_in_every_worker_at_once(serving: Serving, admin: Browser) -> None:
    def change(language: str) -> None:
        read = admin.request("GET", "/api/v1/set?key=ui.language")
        body = {"key": "ui.language", "value": language}
        changed = admin.request(
            "POST", "/api/v1/set", body=body, headers={"If-Match": read.headers["etag"]}
        )
        assert changed.status == 200

    change("de")
    try:
        languages = _spread(
            serving, lambda _n: admin.request("GET", "/api/v1/texts").json()["language"]
        )
        assert set(languages) == {"de"}
    finally:
        change("en")
