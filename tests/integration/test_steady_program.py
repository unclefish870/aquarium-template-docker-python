"""A short steady run of the real `serve`: nothing the program keeps grows under constant load.

The long runs measured that every curve of the program goes flat over hours. This test keeps it
so in a minute and a half, for what grows with every request: the open files, threads and memory
of the processes that live as long as `serve`, the processes themselves, the files in the
program's folders, the rows of every table, the series of `/metrics` and the connections left
half closed. `serve` runs with its real watcher, stewards and Granians, its clean-up
shortened to seconds (tests/steady/sitecustomize.py); the load does what users, the command line
and agents do. After a warm-up, the first samples are compared with the last ones; every answer
was one of the expected ones. Slow growth over hours is not seen here.
"""

import base64
import http.client
import json
import os
import random
import re
import signal
import subprocess
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import closing, suppress
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

import pytest

from app.bootstrap import paths_from
from app.kernel.paths import PATHS_VARIABLE, AppPaths
from conftest import ROOT, secrets_in
from databases import live
from load_test import EXPECTED, Browser, _change_setting
from ports import free_port

# The warm-up, then the time measured, and how often it is sampled.
WARM_SECONDS = 20.0
MEASURED_SECONDS = 60.0
SAMPLE_SECONDS = 5.0
# The samples at the start and at the end of the measured time that are compared.
WINDOW = 3
# Users who read and change settings, and writers of the program's own data.
USERS = 6
WRITERS = 2
# How much may differ between the first and the last samples: a leak by request is far above.
MORE_FILES = 6
MORE_THREADS = 2
MORE_PROCESSES = 4
MORE_SERIES = 10
MORE_ROWS = 40
GROWN_ROWS = 1.5
MORE_RSS = 80 * 2**20
HALF_CLOSED = 5
# Tables that grow with time by design: sessions stay a day, one activity row a minute.
GROWING = frozenset({"core.django_session", "core.activity"})
ZOMBIE = -1  # the threads of a process that ended and was not waited for
# A database or a shard of a cache: each thread opens its own connection the first time it needs
# one, at most two to a database (DAT-14), so their count grows to a bound and stays there.
DATABASE = re.compile(r"\.(sqlite|db)(-wal|-shm|-journal)?$")
# aquarium:begin variant reef
# A segment of multiwriter's log; how many there are follows the load. A folded one is deleted, and
# every process lets go of it within about a second (docs/build.md, "Self-provided packages"): one
# that is still open at the next sample would keep its disk space.
SEGMENT = re.compile(r"^.+-mw\.\d+(?P<folded> \(deleted\))?$")
# aquarium:end variant reef
STEADY = ROOT / "tests" / "steady"
KINDS = {
    **EXPECTED,
    "schedule new": {200},
    "schedule del": {200},
    "dir backup": {200},
    "download": {200},
    "upload new": {201},
    "upload piece": {204},
    "sign in": {200},
    "logout": {200, 302},
    "cli": {0},
    "mcp": {200},  # aquarium:block external-access
}

pytestmark = [
    pytest.mark.serial,  # under load, with the machine for itself
    pytest.mark.deep,  # a stress test of Aquarium Core: only with the package complete (QUA-14)
]

# The program's command line, as `python -m app` runs it: the parent and its child.
_CHILD = """
import os, sys
from app.bootstrap import Bootstrap, paths_from
from app.entrypoints.cli.calls import CALL_VARIABLE, call_of
from app.entrypoints.cli.run import main
call = call_of(os.environ)
os.environ.pop(CALL_VARIABLE, None)
sys.exit(main(sys.argv[1:], Bootstrap(paths_from(os.environ)), call=call))
"""
_PARENT = """
import os, sys
from app.entrypoints.cli.parent import Parent
from app.bootstrap import paths_from
child = [sys.executable, "-c", os.environ["TEST_CHILD"]]
def here(words):
    raise SystemExit("runs at once: " + " ".join(words))
sys.exit(Parent(paths_from(os.environ), os.environ, child, here, terminal=False).run(sys.argv[1:]))
"""


@dataclass(frozen=True)
class Serving:
    """A running `serve` with shortened times."""

    base: str
    ports: list[int]  # the web's, then MCP's
    paths: AppPaths
    environ: dict[str, str]
    process: subprocess.Popen[bytes]


@pytest.fixture
def serving(tmp_path: Path) -> Iterator[Serving]:
    folders = {name: tmp_path / name for name in ("config", "backups", "data")}
    for folder in folders.values():
        folder.mkdir()
    folders["secrets"] = secrets_in(tmp_path / "secrets")
    ports = [free_port()]
    ports.append(free_port())  # aquarium:block external-access
    paths = {"program": str(ROOT), **{name: str(path) for name, path in folders.items()}}
    python_path = os.pathsep.join(filter(None, [str(STEADY), os.environ.get("PYTHONPATH")]))
    environ = {
        **os.environ,
        PATHS_VARIABLE: json.dumps(paths),
        "PYTHONPATH": python_path,
        "STEADY_SHORT": "1",
    }
    command = [sys.executable, str(ROOT / "tests" / "support" / "serving.py"), *map(str, ports)]
    process = subprocess.Popen(command, env=environ)  # noqa: S603 - the test's own script
    try:
        base = f"http://127.0.0.1:{ports[0]}"
        serving = Serving(base, ports, paths_from(environ), environ, process)
        deadline = time.monotonic() + 60
        while not _answers(serving):
            assert process.poll() is None, "serve ended"
            assert time.monotonic() < deadline, "serve did not start"
            time.sleep(0.2)
        yield serving
    finally:
        process.send_signal(signal.SIGTERM)
        process.wait(60)


def _answers(serving: Serving) -> bool:
    if not (serving.paths.web / "setup_code").exists():
        return False
    try:
        return Browser(serving.base).request("GET", "/setup").status == 200
    except OSError:
        return False


@dataclass
class Load:
    """Every kind of caller until stopped; every answer and failure is counted."""

    serving: Serving
    stop: threading.Event = field(default_factory=threading.Event)
    answers: dict[str, Counter[int]] = field(default_factory=dict)
    failures: Counter[str] = field(default_factory=Counter)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def count(self, kind: str, _seconds: float, status: int) -> None:
        with self.lock:
            self.answers.setdefault(kind, Counter())[status] += 1

    def unexpected(self) -> dict[str, dict[int, int]]:
        return {
            kind: {status: n for status, n in statuses.items() if status not in KINDS[kind]}
            for kind, statuses in self.answers.items()
            if any(status not in KINDS[kind] for status in statuses)
        }

    def browser(self) -> Browser:
        browser = Browser(self.serving.base, self.count)
        assert browser.sign_in().status == 200
        return browser

    def loop(self, step: Callable[[], None], pause: float) -> None:
        while not self.stop.is_set():
            try:
                step()
            except Exception as error:
                with self.lock:
                    self.failures[f"{step.__name__}: {type(error).__name__}: {error}"[:200]] += 1
            self.stop.wait(pause)

    def start(self, admin: Browser) -> list[threading.Thread]:
        steps: list[tuple[Callable[[], None], float]] = []
        for seed in range(USERS):
            steps.append((self._user(seed), 0.1))
        for writer in range(WRITERS):
            steps.append((self._writer(writer), 0.1))
        side = Side(self, admin)
        steps += [(side.backup, 4.0), (side.download, 3.0), (side.upload, 3.0)]
        steps += [(side.sign_in, 2.0), (side.cli, 4.0)]
        steps.append((side.mcp, 0.3))  # aquarium:block external-access
        threads = [
            threading.Thread(target=self.loop, args=step, daemon=True, name=step[0].__name__)
            for step in steps
        ]
        for thread in threads:
            thread.start()
        return threads

    def _user(self, seed: int) -> Callable[[], None]:
        chance = random.Random(seed)  # noqa: S311 - a test pattern, no secret
        browser = self.browser()
        after, etag = [0], [""]

        def user() -> None:
            headers = {"If-None-Match": etag[0]} if etag[0] else {}
            path = f"/api/v1/events?after={after[0]}"
            answer = browser.request("GET", path, kind="events", headers=headers)
            if answer.status == 200:
                after[0], etag[0] = answer.json()["last"], answer.headers["etag"]
            browser.request("GET", "/api/v1/status", kind="status")
            browser.request("GET", "/api/v1/dir/job?limit=20", kind="jobs")
            if chance.random() < 0.3:
                _change_setting(browser, chance)

        return user

    def _writer(self, writer: int) -> Callable[[], None]:
        browser = self.browser()
        made = iter(range(10**9))

        def write() -> None:
            name = f"steady-{writer}-{next(made)}"  # a schedule of Aquarium Core, made and deleted
            body = {"name": name, "when": "@daily", "command": "backup", "confirm": True}
            answer = browser.request("POST", "/api/v1/new/schedule", kind="schedule new", body=body)
            if answer.status == 200:
                version = {"If-Match": f'"{answer.json()["schedule"]["version"]}"'}
                path = f"/api/v1/del/schedule?name={name}&confirm=true"
                browser.request("DELETE", path, kind="schedule del", headers=version)

        return write


class Side:
    """The callers beside the users: backups and their downloads, uploads, sign-ins, CLI, MCP."""

    def __init__(self, load: Load, admin: Browser) -> None:
        self._load = load
        self._admin = admin
        self._uploads = 0
        self._token = _access(load.serving)  # aquarium:block external-access

    def backup(self) -> None:
        self._admin.request("POST", "/api/v1/backup", kind="backup", body={})

    def download(self) -> None:
        listing = self._admin.request("GET", "/api/v1/dir/backup?limit=1", kind="dir backup")
        items = next((v for v in listing.json().values() if isinstance(v, list)), [])
        if not items:
            return
        port = self._load.serving.ports[0]
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            headers = {"Host": "localhost", "Cookie": self._admin.cookies()}
            path = f"/api/v1/downloads/backup/{items[0]['name']}"
            connection.request("GET", path, headers=headers)
            response = connection.getresponse()
            self._load.count("download", 0.0, response.status)
            response.read(int(response.getheader("Content-Length") or 0) // 2)  # half, then gone
        finally:
            connection.close()

    def upload(self) -> None:
        self._uploads += 1
        size = 200_000
        meta = ",".join(
            f"{key} {base64.b64encode(value.encode()).decode()}"
            for key, value in (("purpose", "files"), ("filename", f"steady-{self._uploads}.bin"))
        )
        tus = {"Tus-Resumable": "1.0.0"}
        headers = {**tus, "Upload-Length": str(size), "Upload-Metadata": meta}
        made = self._admin.request("POST", "/api/v1/uploads", kind="upload new", headers=headers)
        if made.status != 201 or self._uploads % 2:
            return
        self._piece(made.headers["location"], size)

    def _piece(self, location: str, size: int) -> None:
        port = self._load.serving.ports[0]
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            sent = {
                "Tus-Resumable": "1.0.0",
                "Upload-Offset": "0",
                "Content-Type": "application/offset+octet-stream",
                "Host": "localhost",
                "Cookie": self._admin.cookies(),
                "X-CSRFToken": self._admin.csrf(),
                "Content-Length": str(size),
            }
            connection.request("PATCH", location, os.urandom(size), sent)
            response = connection.getresponse()
            response.read()
            self._load.count("upload piece", 0.0, response.status)
        finally:
            connection.close()

    def sign_in(self) -> None:
        browser = Browser(self._load.serving.base, self._load.count)
        if not browser.csrf():
            browser.request("GET", "/login")
        body = {"username": "admin", "password": "load test passphrase 1"}
        browser.request("POST", "/api/v1/sign-in", kind="sign in", body=body)
        browser.request("GET", "/api/v1/status", kind="status")
        browser.request("POST", "/logout", kind="logout")

    def cli(self) -> None:
        self._load.count("cli", 0.0, _cli(self._load.serving, "status").returncode)

    # aquarium:begin block external-access
    def mcp(self) -> None:
        connection = http.client.HTTPConnection(
            "127.0.0.1", self._load.serving.ports[1], timeout=30
        )
        try:
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
            headers = {
                "Host": "localhost",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Authorization": f"Bearer {self._token}",
            }
            connection.request("POST", "/mcp", body, headers)
            response = connection.getresponse()
            answer = response.read()
            status = response.status if b'"error"' not in answer[:200] else 299
            self._load.count("mcp", 0.0, status)
        finally:
            connection.close()

    # aquarium:end block external-access


def _cli(serving: Serving, *argv: str) -> subprocess.CompletedProcess[str]:
    environ = {**serving.environ, "TEST_CHILD": _CHILD}
    return subprocess.run(  # noqa: S603 - the test's own interpreter and code
        [sys.executable, "-c", _PARENT, *argv],
        env=environ,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


# aquarium:begin block external-access
def _access(serving: Serving) -> str:
    """The bearer token of a new access of an agent, made on the command line."""
    made = _cli(serving, "new", "access", "steady", "--user", "admin", "--role", "read", "--json")
    assert made.returncode == 0, made.stderr
    found = re.search(r'"(?:token|secret)[^"]*"\s*:\s*"([^"]{20,})"', made.stdout)
    assert found, made.stdout
    return found.group(1)


# aquarium:end block external-access
# A process: its command, open files, threads and anonymous memory.
type Process = tuple[str, int, int, int]


@dataclass(frozen=True)
class Sample:
    """What the program holds at one moment."""

    processes: dict[int, Process]
    opened: dict[int, Counter[str]]  # what the open files of each process are
    files: dict[str, int]
    rows: dict[str, int]
    series: int
    half_closed: int


def _tree(root: int) -> list[int]:
    parents: dict[int, int] = {}
    for entry in Path("/proc").iterdir():
        try:
            if entry.name.isdigit():
                stat = (entry / "stat").read_text().rsplit(")", 1)[1].split()
                parents[int(entry.name)] = int(stat[1])
        except OSError:
            continue
    found, todo = [], [root]
    while todo:
        pid = todo.pop()
        found.append(pid)
        todo += [child for child, parent in parents.items() if parent == pid]
    return found


def _process(pid: int) -> Process | None:
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode()
        status = Path(f"/proc/{pid}/status").read_text()
        fds = sum(1 for _ in Path(f"/proc/{pid}/fd").iterdir())
    except OSError:
        return None
    fields = dict(line.split(":", 1) for line in status.splitlines() if ":" in line)
    if fields["State"].strip().startswith("Z"):
        return (command or "zombie", fds, ZOMBIE, 0)
    threads = int(fields["Threads"])
    rss = int(fields.get("RssAnon", "0 kB").split()[0]) * 1024
    return (command[:160], fds, threads, rss)


def _opened(pid: int) -> Counter[str]:
    """The open files of a process by what they are: a path, or the kind, as `socket`."""
    found: Counter[str] = Counter()
    try:
        for entry in Path(f"/proc/{pid}/fd").iterdir():
            with suppress(OSError):
                found[re.sub(r":\[\d+\]$", "", str(entry.readlink()))] += 1
    except OSError:
        pass
    return found


def _files(serving: Serving) -> dict[str, int]:
    paths = serving.paths
    roots = {"config": paths.config, "backups": paths.backups, "run": paths.run}
    roots["cache"] = paths.rack_cache  # aquarium:part rack-cache
    counted: dict[str, int] = {}
    for name, root in roots.items():
        for folder, _dirs, names in os.walk(root):
            relative = Path(folder).relative_to(root).parts
            key = "/".join([name, *relative[:1]])
            counted[key] = counted.get(key, 0) + len(names)
    data = paths.data
    for entry in data.iterdir():
        if entry.name != "files":  # the working data the uploads add to, which may grow
            counted[f"data/{entry.name}"] = sum(len(n) for _d, _s, n in os.walk(entry))
    return counted


def _rows(serving: Serving) -> dict[str, int]:
    rows: dict[str, int] = {}
    for name, path in (("core", serving.paths.core_db), ("program", serving.paths.program_db)):
        with closing(live(path)) as connection:
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            for (table,) in tables:
                count = connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()  # noqa: S608 - a table name SQLite listed
                rows[f"{name}.{table}"] = int(count[0])
    return rows


def _half_closed(ports: set[int]) -> int:
    found = 0
    for name in ("/proc/net/tcp", "/proc/net/tcp6"):
        for line in Path(name).read_text().splitlines()[1:]:
            parts = line.split()
            port = int(parts[1].rsplit(":", 1)[1], 16)
            if parts[3] == "08" and port in ports:  # CLOSE_WAIT on the program's side
                found += 1
    return found


def _sample(serving: Serving, admin: Browser) -> Sample:
    processes = {pid: p for pid in _tree(serving.process.pid) if (p := _process(pid))}
    opened = {pid: _opened(pid) for pid in processes}
    metrics = admin.request("GET", "/metrics").body.decode()
    series = sum(1 for line in metrics.splitlines() if line and not line.startswith("#"))
    return Sample(
        processes,
        opened,
        _files(serving),
        _rows(serving),
        series,
        _half_closed(set(serving.ports)),
    )


def test_nothing_the_program_keeps_grows_under_constant_load(serving: Serving) -> None:
    admin = Browser(serving.base)
    code = (serving.paths.web / "setup_code").read_text(encoding="ascii").strip()
    admin.set_up(code)
    load = Load(serving)
    threads = load.start(admin)
    try:
        time.sleep(WARM_SECONDS)
        samples = []
        end = time.monotonic() + MEASURED_SECONDS
        while time.monotonic() < end:
            samples.append(_sample(serving, admin))
            time.sleep(SAMPLE_SECONDS)
        samples.append(_sample(serving, admin))
    finally:
        load.stop.set()
        for thread in threads:
            thread.join(60)
    assert not load.failures, dict(load.failures)
    assert not load.unexpected(), load.unexpected()
    assert sum(load.answers["status"].values()) > 500, load.answers
    _assert_steady(samples[:WINDOW], samples[-WINDOW:], samples)


def _assert_steady(first: list[Sample], last: list[Sample], every: list[Sample]) -> None:
    grown = _grown_processes(first, last, every)
    counts: list[tuple[str, Callable[[Sample], dict[str, int]], int]] = [
        ("files in", lambda s: s.files, MORE_FILES),
        ("series of", lambda s: {"/metrics": s.series}, MORE_SERIES),
    ]
    for what, read, more in counts:
        for name in sorted(read(last[-1])):
            before = max(read(s).get(name, 0) for s in first)
            after = min(read(s).get(name, 0) for s in last)
            if after > before + more:
                grown.append(f"{what} {name}: {before} -> {after}")
    for table in sorted(set(last[-1].rows) - GROWING):
        before = max(s.rows.get(table, 0) for s in first)
        after = min(s.rows.get(table, 0) for s in last)
        if after > max(before * GROWN_ROWS, before + MORE_ROWS):
            grown.append(f"rows of {table}: {before} -> {after}")
    if last[-1].half_closed > HALF_CLOSED:
        grown.append(f"connections half closed: {last[-1].half_closed}")
    assert not grown, "\n".join(grown)


def _grown_processes(first: list[Sample], last: list[Sample], every: list[Sample]) -> list[str]:
    grown = []
    lived = set.intersection(*(set(s.processes) for s in every))
    measures: list[tuple[str, Callable[[Sample, int], int], int]] = [
        ("open files beside the databases", lambda s, pid: _others(s.opened[pid]), MORE_FILES),
        ("threads", lambda s, pid: s.processes[pid][2], MORE_THREADS),
        ("memory", lambda s, pid: s.processes[pid][3], MORE_RSS),
    ]
    for pid in sorted(lived):
        command = every[0].processes[pid][0].split(" worker")[0]
        for name, read, more in measures:
            before = max(read(s, pid) for s in first)
            after = min(read(s, pid) for s in last)
            if after > before + more:
                new = _counted(last[-1].opened[pid]) - _counted(first[0].opened[pid])
                grown.append(
                    f"{name} of {pid} {command}: {before} -> {after}, new: {new.most_common(9)}"
                )
        most = 2 * last[-1].processes[pid][2] + 2
        grown += [
            f"{target} open {n} times in {pid} {command}, more than {most}"
            for target, n in last[-1].opened[pid].items()
            if DATABASE.search(target) and n > most
        ]
        # aquarium:begin variant reef
        kept = set[str]()
        for earlier, later in pairwise(every):
            kept |= _folded(earlier.opened[pid]) & _folded(later.opened[pid])
        if kept:
            grown.append(f"{len(kept)} folded segments kept by {pid} {command}: {sorted(kept)[:3]}")
        # aquarium:end variant reef
    processes = (max(len(s.processes) for s in first), min(len(s.processes) for s in last))
    if processes[1] > processes[0] + MORE_PROCESSES:
        grown.append(f"processes: {processes[0]} -> {processes[1]}")
    if all(any(p[2] == ZOMBIE for p in s.processes.values()) for s in last):
        grown.append(f"zombies: {[p[0] for p in last[-1].processes.values() if p[2] == ZOMBIE]}")
    return grown


def _counted(opened: Counter[str]) -> Counter[str]:
    """The open files without a bound of their own: no database, cache shard or log segment."""
    return Counter(
        {
            target: n
            for target, n in opened.items()
            if not DATABASE.search(target)
            if not SEGMENT.match(target)  # aquarium:variant reef
        }
    )


def _others(opened: Counter[str]) -> int:
    return _counted(opened).total()


# aquarium:begin variant reef
def _folded(opened: Counter[str]) -> set[str]:
    """The open segments of the log that were folded into the database and deleted."""
    return {name for name in opened if (found := SEGMENT.match(name)) and found["folded"]}


# aquarium:end variant reef


def _holding(opened: dict[str, int]) -> list[Sample]:
    """Samples of one process that holds these files, as `_grown_processes` compares them."""
    process = {7: ("web worker-1", 0, 4, 0)}
    return [Sample(process, {7: Counter(opened)}, {}, {}, 0, 0)]


# aquarium:begin variant reef
def test_a_folded_segment_kept_open_is_found_and_other_files_count_as_a_leak() -> None:
    before = _holding({"/config/core.sqlite": 4, "socket": 3, "/config/core.sqlite-mw.1": 1})
    live = {f"/config/core.sqlite-mw.{n}": 1 for n in range(2, 12)}
    log = {"/config/core.sqlite-mw.1 (deleted)": 1, **live}  # deleted since the last sample
    after = _holding({"/config/core.sqlite": 9, "socket": 3, **log})
    assert _grown_processes(before, after, before + after) == []

    assert _grown_processes(before, after, before + after + after) == [
        "1 folded segments kept by 7 web: ['/config/core.sqlite-mw.1 (deleted)']"
    ]

    after = _holding({"/config/core.sqlite": 9, "socket": 3 + MORE_FILES + 1, **log})
    assert _grown_processes(before, after, before + after) == [
        "open files beside the databases of 7 web: 3 -> 10, new: [('socket', 7)]"
    ]


# aquarium:end variant reef
