"""The web with several Granian workers (UI-02, ARC-01): any worker answers any request.

`serve` runs on temporary volumes (tests/support/serving.py), with 2 to 4 workers by the cores, each
a Granian of its own behind the steward. The requests of each test use a new connection each and run
in parallel, so the steward spreads them over the workers; the context switches of each worker's
threads (`/proc/<pid>/task/*/status`, on every kernel, unlike `/proc/<pid>/io`) show that at
least two of them answered. A worker that kept a
session, a sign-in failure, an event or a job in its own memory would answer the others' requests
wrongly.
"""

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import pytest

from app.kernel.paths import PATHS_VARIABLE
from app.platform.serve_state import read_state, state_path
from conftest import ROOT, secrets_in
from databases import live
from load_test import PASSWORD, Browser
from ports import free_port

PARALLEL = 16
REQUESTS = 120

pytestmark = [
    pytest.mark.serial,  # several web workers under load, with times that count
    pytest.mark.deep,  # a stress test of Aquarium Core: only with the package complete (QUA-14)
]


@dataclass(frozen=True)
class Serving:
    """A running `serve`."""

    base: str
    config: Path

    def code(self) -> str:
        return (self.config / "web" / "setup_code").read_text(encoding="ascii").strip()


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
    folders = {name: root / name for name in ("config", "backups", "data")}
    for folder in folders.values():
        folder.mkdir()
    folders["secrets"] = secrets_in(root / "secrets")
    port = free_port()
    paths = {"program": str(ROOT), **{name: str(path) for name, path in folders.items()}}
    environ = {**os.environ, PATHS_VARIABLE: json.dumps(paths)}
    command = [sys.executable, str(ROOT / "tests" / "support" / "serving.py"), str(port)]
    command.append(str(free_port()))  # aquarium:block external-access
    process = subprocess.Popen(command, env=environ)  # noqa: S603 - the test's own script
    try:
        _wait_for_workers(folders["config"], process)
        yield Serving(f"http://127.0.0.1:{port}", folders["config"])
    finally:
        process.send_signal(signal.SIGTERM)
        process.wait(60)


def _wait_for_workers(config: Path, process: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        assert process.poll() is None, "serve ended"
        if (config / "web" / "setup_code").exists() and _running(config) is not None:
            time.sleep(1)  # until every worker has built its application
            return
        time.sleep(0.2)
    raise AssertionError("serve did not start its web workers")


def _running(config: Path) -> tuple[int, ...] | None:
    """The worker processes of the web workers `serve` runs now; `None` before it runs all."""
    state = read_state(state_path(config))
    if state is None or "steward" not in state.pids:
        return None
    # One Granian per web worker, each with its worker process (entrypoints/web/serve.py).
    instances = [pid for name, pid in state.pids.items() if name.startswith("web-")]
    workers = tuple(sorted(w for pid in instances for w in _workers(pid)))
    return workers if len(workers) == state.workers >= 2 else None


def _current(config: Path) -> tuple[int, ...]:
    """The worker processes that run now, once each web worker has its own.

    Never those of an earlier moment: a restore's switch starts them anew (BAK-04), and while
    the regulator starts one more, its Granian runs a moment before its worker process does.
    """
    deadline = time.monotonic() + 30
    while (workers := _running(config)) is None:
        assert time.monotonic() < deadline, "the web workers did not settle"
        time.sleep(0.1)
    return workers


def _spread[T](serving: Serving, request: Callable[[int], T]) -> list[T]:
    """Runs the requests in parallel; asserts that two workers or more answered them."""
    workers = _current(serving.config)
    before = {pid: _context_switches(pid) for pid in workers}
    with ThreadPoolExecutor(PARALLEL) as pool:
        answers = list(pool.map(request, range(REQUESTS)))
    # An idle worker switches a few times in seconds, one that answered requests hundreds of times.
    busy = [pid for pid in workers if _context_switches(pid) - before[pid] > REQUESTS]
    assert len(busy) >= 2, f"only workers {busy} of {workers} answered"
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


def test_signing_out_in_one_worker_counts_at_once_in_every_worker(
    serving: Serving, admin: Browser
) -> None:
    """DAT-18: the sessions are in the cache every worker shares; none keeps a copy of its own."""
    assert admin.request("GET", "/api/v1/session").status == 200  # the account is set up
    user = Browser(serving.base)
    assert user.sign_in().status == 200
    statuses = _spread(serving, lambda _n: user.request("GET", "/api/v1/session").status)
    assert set(statuses) == {200}
    copy = Browser(serving.base)
    copy._cookies.update(user._cookies)
    assert user.request("POST", "/logout").status in {200, 302}
    statuses = _spread(serving, lambda _n: copy.request("GET", "/api/v1/session").status)
    assert set(statuses) == {401}


def test_a_failed_sign_in_slows_down_the_next_on_every_worker(
    serving: Serving, admin: Browser
) -> None:
    assert admin.request("GET", "/api/v1/session").status == 200  # the account is set up
    attacker = Browser(serving.base)
    assert attacker.sign_in(password="wrong").status == 401
    # The first failure makes the next attempt wait a second; until then every worker refuses.
    started = time.monotonic()
    statuses = _spread(serving, lambda _n: attacker.sign_in(password="wrong").status)
    if time.monotonic() - started < 1:
        assert set(statuses) == {429}
    else:  # a slow machine: the wait ended meanwhile, and only the first one was checked
        assert statuses.count(429) >= REQUESTS - PARALLEL
    # Never a lockout: once the wait is over, the right password signs in.
    deadline = time.monotonic() + 20
    while attacker.sign_in().status != 200:
        assert time.monotonic() < deadline
        time.sleep(0.5)


def test_every_worker_sees_the_events_and_jobs_of_the_others(
    serving: Serving, admin: Browser
) -> None:
    def backups() -> int:
        events = admin.request("GET", "/api/v1/events?after=0&limit=1000").json()["events"]
        return len([e for e in events if e["event"] == "backup_created"])

    before = backups()  # another test of this module may have made one, in whatever order they run
    started = {admin.request("POST", "/api/v1/backup", body={}).json()["job"] for _ in range(3)}
    deadline = time.monotonic() + 60
    for job in started:
        while admin.request("GET", f"/api/v1/jobs/{job}").json()["job"]["state"] != "finished":
            assert time.monotonic() < deadline
            time.sleep(0.2)

    def seen(_n: int) -> tuple[int, int]:
        jobs = admin.request("GET", "/api/v1/dir/job").json()["jobs"]
        return backups() - before, len([j for j in jobs if j["id"] in started])

    assert set(_spread(serving, seen)) == {(len(started), len(started))}


def test_the_metrics_count_the_requests_of_every_worker(serving: Serving, admin: Browser) -> None:
    def metrics() -> int:
        text = admin.request("GET", "/metrics").body.decode()
        return sum(
            int(line.rsplit(" ", 1)[1])
            for line in text.splitlines()
            if line.split("{")[0].endswith("_requests_total") and "api/v1/texts" in line
        )

    # Every worker writes its counts within five seconds (platform/metrics.py): those of a test
    # before this one, in whatever order they run, are in first.
    time.sleep(7)
    before = metrics()
    _spread(serving, lambda _n: admin.request("GET", "/api/v1/texts").status)
    time.sleep(7)
    assert metrics() - before == REQUESTS


def test_metrics_are_for_administrators_only(serving: Serving, admin: Browser) -> None:
    answer = admin.request("GET", "/metrics")
    assert answer.status == 200
    assert answer.headers["content-type"].startswith("text/plain; version=0.0.4")
    text = answer.body.decode()
    for name in ("_cores ", "_web_workers ", "_memory_stage ", '_jobs{state="waiting"}'):
        assert name in text
    assert Browser(serving.base).request("GET", "/metrics").status == 302  # to the login


# aquarium:begin language de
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


# aquarium:end language de


def _finished(admin: Browser, job: int) -> None:
    """Waits for the job; during a restore the API answers 503 (maintenance)."""
    deadline = time.monotonic() + 120
    state = "queued"
    while state in {"queued", "running"}:
        assert time.monotonic() < deadline, f"job {job} still {state}"
        time.sleep(0.2)
        answer = admin.request("GET", f"/api/v1/jobs/{job}")
        if answer.status == 200:
            state = answer.json()["job"]["state"]
    assert state == "finished", f"job {job} {state}"


def _accounts(admin: Browser) -> tuple[str, ...]:
    answer = admin.request("GET", "/api/v1/dir/user")
    assert answer.status == 200, answer.status
    return tuple(account["name"] for account in answer.json()["accounts"])


def _log_level(admin: Browser) -> str:
    answer = admin.request("GET", "/api/v1/set?key=log.level")
    assert answer.status == 200, answer.status
    return str(answer.json()["entries"])  # without the version, which a restore makes jump


def test_after_a_restore_every_worker_uses_the_restored_database(
    serving: Serving, admin: Browser
) -> None:
    """BAK-04, DAT-11: the switch ends every process with a database and starts it anew.

    The web workers and the worker process keep their connections open; multiwriter shares the
    state of a file between all of them, so `serve` ends them for the switch, holds the requests
    meanwhile and starts them again. Each new one reads the restored file, and nothing writes
    into the replaced one.
    """
    _finished(admin, admin.request("POST", "/api/v1/backup", body={}).json()["job"])
    backups = admin.request("GET", "/api/v1/dir/backup").json()["backups"]
    name = max(backups, key=lambda backup: backup["created"])["name"]
    before = _log_level(admin)
    read = admin.request("GET", "/api/v1/set?key=log.level")
    body = {"key": "log.level", "value": "debug"}
    headers = {"If-Match": read.headers["etag"]}
    assert admin.request("POST", "/api/v1/set", body=body, headers=headers).status == 200
    assert set(_spread(serving, lambda _n: _log_level(admin))) != {before}
    assert admin.request("POST", "/api/v1/confirmation", body={"password": PASSWORD}).status == 204
    later = {"name": "later", "password": "not in the backup 1"}
    assert admin.request("POST", "/api/v1/new/user", body=later).status == 200
    # Every worker reads the accounts through its warm connection now.
    assert set(_spread(serving, lambda _n: _accounts(admin))) == {("admin", "later")}
    restore = {"name": name, "confirm": True}
    _finished(admin, admin.request("POST", "/api/v1/restore", body=restore).json()["job"])
    assert set(_spread(serving, lambda _n: _log_level(admin))) == {before}
    assert set(_spread(serving, lambda _n: _accounts(admin))) == {("admin",)}
    time.sleep(7)  # the workers' counts and events of the last seconds are written
    with closing(live(serving.config / "core.sqlite")) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        restored = connection.execute(
            "SELECT count(*) FROM event WHERE event = 'backup_restored'"
        ).fetchone()[0]
    assert restored == 1  # the restore's own event, written after the switch
