"""The watcher: every process that uses a database, watched four ways (DAT-11, CTR-15).

`serve` starts it as its first child, before the migrations; while `serve` does not run, the deputy
of the command line starts it beside its steward (entrypoints/cli/parent.py). It never opens a
database itself and loads no Django. Every process with a database registers itself
(platform/watched.py); the watcher watches each:

1. `pidfd`: the kernel tells it at once that a registered process ended;
2. every `LOOK_SECONDS` it looks whether each still runs, a second net beside the first;
3. a heartbeat every `HEARTBEAT_SECONDS`: a probe process reads the databases through the database
   engine within `DATABASE_SECONDS`, and every web worker's Granian (and MCP's) answers `/health`
   over its own socket within `HTTP_SECONDS`; a web worker the steward got answers from since the
   last heartbeat, or whose answers delivered bytes since then (a long download begins no new one),
   counts as answering too, as its `/health` may wait behind a worker the steward keeps full;
4. the request watch: every request a worker runs has its mark (entrypoints/web/stewarded.py), every
   call of the command line its own (entrypoints/cli/steward.py); a request that runs longer than
   `REQUEST_SECONDS`, or a call longer than its limit, has its stacks written to the log, and
   exactly its process is ended hard. The steward sends the request again with the same request ID.
   A process that froze, stopped by a signal or writing no stacks when asked, ran nothing of the
   request meanwhile: its end is no fault of the request (`halted`), as a freeze is none. Once a
   process ended as frozen (`halted`, `unhealthy`, `frozen`), the other overdue requests get
   `FROZEN_GRACE_SECONDS` more: they may wait behind the write lock it held, which the database
   engine takes back from the dead process. Only one still overdue after that is `stuck`.

A registered process that ended without its clean exit (a signal, a crash) is a hard end: the
stacks a crash left are logged, and the database is probed at once. A probe that gets no answer in
time means a frozen database: the watcher ends every registered process (the database engine
finishes the commits of dead processes itself), and their owners start them again: `serve` its
children, Granian its worker, the command line's parent its child. On a slow disk, or with every
core taken, above all while a small machine starts, an answer takes longer without a freeze: the
kernel shows what holds the probe back (`_Holdup`), and the watcher waits on, `HELD_SECONDS` at
most. A stopped process excuses nothing, as it may hold a lock for ever. It ends a web worker's
Granian that answers no more, but never one that has not answered once since its start, nor one
`serve` drains: it ends that one itself, and its end is no fault. A Granian whose worker process the
watcher ended starts it again and counts as starting anew. As a last net, it ends a web worker's
Granian that runs longer than `LIFETIME_MOST_SECONDS`, also while its answers flow: the regulator
renews a worker after a day, but only while the load lets it, and a fault that streams without end
would otherwise keep a worker for ever. A complaint of a steward
(a request waits long) has it probe at once. Too many freezes within `FREEZE_WINDOW_SECONDS` end
`serve` (`failed`), so that Docker's restart policy takes over.

Beside it runs the capacity regulator (platform/regulator.py): every `REGULATE_SECONDS` the watcher
measures the steward's queue and open requests, the pressure on the CPU, the throttling of the
quota, the memory and what each web worker uses, and writes what the regulator decided: how many web
workers `serve` runs, which one it drains, the stage of the memory emergency mode, and the cores
left to the jobs. The watcher starts and ends no worker for it; `serve` does
(entrypoints/web/supervisor.py). Before it, the memory regulator (platform/memory_regulator.py)
reads what the caches of every registered process hold (their reports beside the registrations,
platform/memory_share.py), and writes the budget each process applies itself; only once the caches
have nothing left to give does the emergency mode step down.

What it ended and why, its counts and the regulator's decision go to its state file
(platform/watcher_state.py); its warnings and errors to a spool, which the worker process adds to
the event table (LOG-09). While a restore runs (the maintenance flag), the database probe pauses;
while `serve` stops, it ends nothing and regulates nothing. While `serve` switches the databases
of a restore (platform/restore_handover.py), the probe process ends, nothing is regulated or
probed, and once `serve`'s own children had `RESTORE_GRACE_SECONDS` to end, every other registered
process is ended (`restoring`): a command line's parent starts its child again once the switch is
over, as its steward holds it until then.
"""

import atexit
import contextlib
import http.client
import logging
import os
import select
import signal
import socket
import stat  # aquarium:part rack-cache
import subprocess
import threading
import time
from collections import deque
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from enum import Enum
from functools import partial
from pathlib import Path
from typing import IO, Protocol

from app.entrypoints.web.steward_state import (
    MCP,  # aquarium:block external-access
    WEB,
    read_counts,
    socket_path,
    targets,
)
from app.kernel.events import Event
from app.platform import capacity, memory_share, watched
from app.platform.capacity import MIN_WORKERS, Cpu, Memory, Usage
from app.platform.files import parse_json
from app.platform.memory_regulator import (
    KINDS,
    RACK,  # aquarium:part rack-cache
    SHRINK,
    CacheReading,
    MemoryReading,
    MemoryRegulator,
    MemoryStep,
    rack_most,  # aquarium:part rack-cache
)
from app.platform.regulator import (
    CPU_FULL,
    LIFETIME_SECONDS,
    MEMORY_SHORT,
    MOST,
    RENEW,
    UP,
    Reading,
    Regulator,
    Step,
    WebWorker,
)
from app.platform.serve_state import RESTORE_STOPPING, ServeState, read_state
from app.platform.watcher_state import (
    DRAINED,
    FROZEN,
    HALTED,
    HARD,
    LIFETIME,
    MEMORY,
    ORPHANED,
    RESTORING,
    STUCK,
    UNHEALTHY,
    WatcherState,
)

logger = logging.getLogger(__name__)

# How often the watcher looks at the processes and the marks (nets 2 and 4).
LOOK_SECONDS = 0.1
# How often the heartbeat probes the database and the web workers (net 3).
HEARTBEAT_SECONDS = 2.0
# How long the database probe may take before the database counts as frozen, while nothing holds it
# back.
DATABASE_SECONDS = 1.0
# How long the watcher waits at most for a probe that the disk or the processor holds back: with a
# disk of 5 MB/s, an answer took up to 9 s in the program's first start. Less than twice
# `REQUEST_SECONDS`: when a process hangs while another waits for the disk, no request behind it
# is ended a second time and taken for a poison request.
HELD_SECONDS = 15.0
# How often it looks what holds back a probe that has not answered yet.
HELD_LOOK_SECONDS = 0.25
# A probe that was ready to run at two looks in a row, but got less than this share of a core in
# between, waits for a core. One that waits for a lock of the database engine runs in a loop
# meanwhile.
STARVED_SHARE = 0.1
# Above this pressure on the memory (PSI "some", percent over 10 s) a late probe may be the memory's
# fault, not the database's: only the second late one in a row counts as a freeze.
MEMORY_PRESSURE_LATE = 10.0
# How long a Granian may take to answer `/health` over its socket.
HTTP_SECONDS = 2.0
# How often in a row a Granian may not answer before it is ended.
HTTP_FAILURES = 2
# How long `serve`'s own children may take to end for a restore's switch before the watcher ends
# every registered process that is left.
RESTORE_GRACE_SECONDS = 5.0
# How long a request of the web may run (long work runs as a job); a command line's call brings
# its own limit (`Command.long`).
REQUEST_SECONDS = 10.0
# How long the other overdue requests wait after a process ended as frozen, and the most any one
# waits so: a process that waits behind the write lock a frozen one held gets through once
# the database engine took the lock back from the dead process.
FROZEN_GRACE_SECONDS = 5.0
# The ends of a process that froze: what waited behind it is no fault of its request.
_FROZEN_ENDS = frozenset({HALTED, UNHEALTHY, FROZEN})
# How long the watcher waits for a process to write its stacks before it ends it.
STACKS_SECONDS = 0.5
# The longest stacks the log gets.
STACKS_CHARS = 16_000
# More freezes than this within the window end `serve`.
MAX_FREEZES = 5
FREEZE_WINDOW_SECONDS = 600.0
# How long a process the watcher ended stays in its state file, for its owner and the stewards.
KILLED_KEEP_SECONDS = 120.0
# How long a kill of the kernel's OOM killer waits for the hard end it explains: the counter rises
# when the kernel kills, the end comes a moment later; a kill of a process the watcher does not
# watch is forgotten then, so that it never explains a later crash. At most this many wait.
OOM_KEEP_SECONDS = 2.0
OOM_KEPT_MOST = 64
# How long the marks of a process that ended stay: a steward hears of the end when its connection
# breaks, a moment after the watcher, and reads in the marks which of its requests the process ran.
MARKS_KEEP_SECONDS = 30.0
# How long the watcher remembers a web worker `serve` drained, so that its end is no fault also
# when `serve` forgot it first.
DRAINED_KEEP_SECONDS = 120.0
# The longest a web worker's Granian runs, also while its answers flow: an hour beyond the renewal
# of the regulator, which renews the workers five minutes apart and so stays the usual way.
LIFETIME_MOST_SECONDS = LIFETIME_SECONDS + 3600.0
# How often the state file is written when nothing changed.
WRITE_SECONDS = 1.0
# How long the probe process may take to start.
PROBE_START_SECONDS = 30.0
# How long the end of a killed probe process is waited for at once.
_END_SECONDS = 5.0
# The answers of the probe process.
READY = "ready"
OK = "ok"
# How often the capacity regulator takes a reading.
REGULATE_SECONDS = 1.0
# aquarium:begin part rack-cache
# The share of its ceiling at which the rack cache is reported nearly full, and the share below
# which a later fill is reported again.
CACHE_FULL_SHARE = 0.80
CACHE_RELIEF_SHARE = 0.70
# aquarium:end part rack-cache
# The states of the regulator that hold the web back, logged once each time they begin.
_LIMITED = frozenset({MOST, CPU_FULL, MEMORY_SHORT})


class Verdict(Enum):
    """What a probe of the database found."""

    OK = "ok"
    FROZEN = "frozen"  # no answer in time
    FAILED = "failed"  # an answer with an error, or no probe process: not a freeze


type Held = Callable[[int], str]
"""What holds a probe back, by its process ID: a few words, empty when nothing does (`_Holdup`)."""


class Probe(Protocol):
    """Reads the databases through the database engine in a process of its own."""

    def check(self, timeout: float, held: Held | None = None) -> tuple[Verdict, str]:
        """Probes once.

        Args:
            timeout: How long the answer may take while nothing holds the probe back.
            held: Asked once before the probe and then every `HELD_LOOK_SECONDS` without an
                answer; each time it names something, the time begins anew, up to `HELD_SECONDS`
                in all.

        Returns:
            The verdict and, for a failure, why; for an answer after the time, what held it back.
        """
        ...

    def restart(self) -> None:
        """Ends the probe process; the next check starts a new one."""
        ...

    def close(self) -> None:
        """Ends the probe process for good."""
        ...


type HttpCheck = Callable[[Path, float], bool]
"""Whether the program answers over a Unix socket within the seconds."""


@dataclass(frozen=True, slots=True)
class WatchPlaces:
    """Where the watcher finds what it watches and leaves what the others read.

    Attributes:
        registered: The registrations of the processes (platform/watched.py).
        in_flight: The marks of the running requests and calls.
        sockets: The sockets of the Granian instances.
        serve_state: The state file of `serve`; none in the deputy.
        state: The watcher's own state file.
        maintenance: The flag of a running restore.
        complaints: The complaint files of the stewards.
        counts: The counts of the web's steward: its queue and open requests, for the regulator.
        # aquarium:begin part rack-cache
        rack_cache: The folder of the rack cache on its tmpfs, for the memory regulator.
        # aquarium:end part rack-cache
    """

    registered: Path
    in_flight: Path
    sockets: Path
    serve_state: Path
    state: Path
    maintenance: Path
    complaints: tuple[Path, ...]
    counts: Path | None = None
    rack_cache: Path | None = None  # aquarium:part rack-cache


class Gauges:
    """What the capacity regulator measures; tests pass their own."""

    def memory(self) -> Memory | None:
        """The container's memory."""
        return capacity.read_memory()

    def cpu(self) -> Cpu:
        """The pressure on the CPU and the throttling of the quota."""
        return capacity.read_cpu()

    def memory_pressure(self) -> float:
        """The pressure on the memory: PSI "some", percent over 10 seconds."""
        return capacity.read_pressure("memory")

    # aquarium:begin part rack-cache
    def folder_bytes(self, folder: Path) -> int:
        """What the shards of the rack cache's entries take on its tmpfs."""
        return _shards_bytes(folder)

    def file_system_bytes(self, folder: Path) -> int | None:
        """The size of the file system the folder is on; `None` when it cannot be read."""
        try:
            space = os.statvfs(folder)
        except OSError:
            return None
        return space.f_blocks * space.f_frsize

    # aquarium:end part rack-cache
    def usage(self, pids: Sequence[int]) -> Usage:
        """What some processes use together."""
        return capacity.process_usage(pids)


class System:
    """What the watcher asks the kernel; tests pass their own."""

    def start_time(self, pid: int) -> int | None:
        """The start time of a running process; `None` when it does not run."""
        return watched.start_time(pid)

    def pidfd(self, pid: int) -> int | None:
        """A pidfd of the process; `None` without one (it ended, or the kernel has none)."""
        try:
            return os.pidfd_open(pid)
        except OSError:
            return None

    def oom_kills(self) -> int | None:
        """How many processes of the container the kernel's OOM killer ended; `None` unknown."""
        return capacity.read_oom_kills()

    def kill(self, pid: int) -> bool:
        """Ends a process hard; `False` when it may not, as one of another user."""
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            return True
        except PermissionError:
            return False
        return True

    def signal_stacks(self, pid: int) -> None:
        """Asks a registered process for the stacks of its threads."""
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, watched.STACKS_SIGNAL)

    def descendants(self, pid: int) -> list[int]:
        """Every process below one, children first."""
        found: list[int] = []
        waiting = [pid]
        while waiting:
            for child in _children_of(waiting.pop()):
                if child not in found:
                    found.append(child)
                    waiting.append(child)
        return found

    def stopped(self, pid: int) -> bool:
        """Whether a process is stopped by a signal (`SIGSTOP`) or a debugger: it runs no code."""
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        except OSError:
            return False
        state = stat.rsplit(")", 1)[-1].split()
        return bool(state) and state[0] in {"T", "t"}

    def states(self, pid: int) -> str:
        """The states of a process's threads, a letter each, its first thread first.

        `R` runs or waits for a core, `D` waits in the kernel, as for the disk (proc(5)); empty
        when it does not run.
        """
        found = ""
        with contextlib.suppress(OSError):
            tasks = Path(f"/proc/{pid}/task").iterdir()
            # The first one has the process's ID; the others may have a lower one.
            for task in sorted(tasks, key=lambda p: (p.name != str(pid), p.name)):
                with contextlib.suppress(OSError):
                    stat = (task / "stat").read_text(encoding="ascii", errors="replace")
                    found += "".join(stat.rsplit(")", 1)[-1].split()[:1])
        return found

    def waits_in(self, pid: int) -> str:
        """Where each thread of a process waits in the kernel (`wchan`), one line each."""
        lines = []
        with contextlib.suppress(OSError):
            for task in sorted(Path(f"/proc/{pid}/task").iterdir(), key=lambda p: p.name):
                with contextlib.suppress(OSError):
                    wchan = (task / "wchan").read_text(encoding="ascii").strip() or "-"
                    state = (task / "stat").read_text(encoding="ascii").rsplit(")", 1)[-1].split()
                    lines.append(f"thread {task.name}: {state[0] if state else '?'} {wchan}")
        return "\n".join(lines)


def _children_of(pid: int) -> list[int]:
    """The children of a process, from each of its threads."""
    try:
        tasks = list(Path(f"/proc/{pid}/task").iterdir())
    except OSError:
        return []
    children: list[int] = []
    for task in tasks:
        with contextlib.suppress(OSError):
            words = (task / "children").read_text(encoding="ascii").split()
            children += [int(word) for word in words if word.isdigit()]
    return children


@dataclass(slots=True)
class _Watched:
    """A registered process the watcher watches."""

    registration: watched.Registration
    pidfd: int | None


@dataclass(slots=True)
class _Instance:
    """A Granian instance the heartbeat asks over its socket."""

    pid: int
    answered: bool = False
    failures: int = 0


@dataclass(slots=True)
class _WebSeen:
    """What the watcher saw of the web workers, to compare and to remember.

    Attributes:
        answers: The answers the steward got from each worker, by name, at the last heartbeat.
        delivered: The bytes of answers it got from each, by name, at the last heartbeat.
        born: When it first saw each web worker's Granian, by its pid.
        drained: When it last saw each Granian of a worker `serve` drains, by its pid.
    """

    answers: dict[str, int] = field(default_factory=dict)
    delivered: dict[str, int] = field(default_factory=dict)
    born: dict[int, float] = field(default_factory=dict)
    drained: dict[int, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class _Overdue:
    """A request or call that runs beyond its limit, by its mark."""

    name: str
    pid: int
    request_id: str
    seconds: float
    limit: float


@dataclass(slots=True)
class _Beat:
    """What one heartbeat found."""

    database: tuple[Verdict, str] | None
    answers: dict[tuple[str, int], bool] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class _Look:
    """What a look at the probe found: when, its CPU time so far, whether it was ready to run."""

    at: float
    cpu_seconds: float
    ready: bool


class _Holdup:
    """What holds a probe back that has not answered yet; one for each wait (`Held`).

    Every opening of a database waits while a commit is not finished: a commit that waits for the
    disk looks like one that hangs, and with every core taken no process answers in time. Neither
    is a freeze, and to end the processes would only make them begin again. The states of the
    processes tell them apart, as the kernel shows them.

    Args:
        system: The kernel's side.
        gauges: Measures the CPU time of the probe.
        clock: Monotonic seconds.
        watched: The registered processes; `None` once the watcher waits for no probe any more.
    """

    def __init__(
        self,
        system: System,
        gauges: Gauges,
        clock: Callable[[], float],
        watched: Callable[[], Collection[int] | None],
    ) -> None:
        self._system = system
        self._gauges = gauges
        self._clock = clock
        self._watched = watched
        self._last: _Look | None = None

    def __call__(self, probe: int) -> str:
        """A few words on what held the probe back since the last look; empty when nothing did."""
        states = self._system.states(probe)
        used = self._gauges.usage([probe]).cpu_seconds
        before = self._last
        # The question that follows the first look makes the probe ready to run.
        look = _Look(self._clock(), used, before is None or states.startswith("R"))
        self._last = look
        if before is None:
            return ""
        pids = self._watched()
        if pids is None or any(self._system.stopped(pid) for pid in pids):
            return ""  # a stopped process may hold a lock for ever: nothing excuses that
        if any("D" in found for found in (states, *map(self._system.states, pids))):
            return "a process waited for the disk"
        passed = look.at - before.at
        ran = look.cpu_seconds - before.cpu_seconds
        if look.ready and before.ready and passed > HELD_LOOK_SECONDS / 2:
            return "the probe waited for a core" if ran < STARVED_SHARE * passed else ""
        return ""


class Watcher:
    """Watches the registered processes until stopped.

    Args:
        places: Where it finds and leaves its files.
        probe: The database probe.
        http: Asks a Granian over its socket; tests pass their own.
        system: The kernel's side; tests pass their own.
        clock: Monotonic seconds.
        wall: Seconds since the epoch, as the marks have them.
        sleep: Waits, while the stacks are written.
        parent: The process that started the watcher, never ended by it.
        gauges: What the capacity regulator measures; tests pass their own.
        # aquarium:begin part worker-limit
        max_workers: The cap of `WEB_MAX_WORKERS` on the web workers, `None` for none.
        # aquarium:end part worker-limit
    """

    def __init__(  # noqa: PLR0913, PLR0915 - the parts tests replace, a line per part of its state
        self,
        places: WatchPlaces,
        probe: Probe,
        *,
        http: HttpCheck | None = None,
        system: System | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
        parent: int | None = None,
        gauges: Gauges | None = None,
        max_workers: int | None = None,  # aquarium:part worker-limit
    ) -> None:
        self.places = places
        self._max_workers = max_workers  # aquarium:part worker-limit
        self.state = WatcherState(pid=os.getpid())
        self._probe = probe
        self._http = http or answers_over
        self._system = system or System()
        self._clock = clock
        self._wall = wall
        self._sleep = sleep
        self._spared = {1, os.getpid(), os.getppid() if parent is None else parent}
        self._watched: dict[int, _Watched] = {}
        self._poll = select.poll()
        self._by_fd: dict[int, int] = {}
        self._instances: dict[str, _Instance] = {}
        self._killed_at: dict[int, float] = {}
        # The marks of processes that ended, kept for the stewards: by pid, when, which ones.
        self._ended_marks: dict[int, tuple[float, list[Path]]] = {}
        self._oom = _OomKills(self._system, clock)
        self._stuck: set[str] = set()
        # When a process last ended as frozen, and when each overdue request began its grace.
        self._frozen_end: float | None = None
        self._graced: dict[str, float] = {}
        self._complained: dict[Path, str] = {}
        self._freezes: deque[float] = deque()
        self._frozen_at: float | None = None
        self._late = False  # the last probe came too late under pressure on the memory
        self._slow = False  # the last answer came after the time, but held back: logged once
        self._over = False  # the loop ended: the heartbeat waits for no probe any more
        self._serve: ServeState | None = None
        self._written = -WRITE_SECONDS
        self._dirty = True
        self._beats: deque[_Beat] = deque()
        self._beat_now = threading.Event()
        self._beat_lock = threading.Lock()
        # The instances the heartbeat asks, as the loop saw them last: a tuple, never changed.
        self._asking: tuple[tuple[str, int], ...] = ()
        # The capacity regulator, made with the cores `serve` measured, and what it compares.
        self._gauges = gauges or Gauges()
        self._regulator: Regulator | None = None
        self._regulated = -REGULATE_SECONDS
        self._born: dict[str, tuple[int, float]] = {}  # web worker -> its pid, when first seen
        # When the CPU times of the web workers were read last, by the pid of each Granian.
        self._cpu_seconds: tuple[float, dict[int, float]] | None = None
        self._cpu: tuple[float, Cpu] | None = None  # the last reading, when, to compare
        self._web = _WebSeen()
        self._restore_seen: float | None = None  # when the switch of a restore was first seen
        self._limited = ""
        # The memory regulator, and the hits and misses of each process's caches it saw last.
        self._memory = MemoryRegulator()
        self._cache_counts: dict[int, dict[str, tuple[int, int]]] = {}
        self._cache_totals: dict[str, tuple[int, int]] = {}
        # aquarium:begin part rack-cache
        self._cache_full = False  # warned that the rack cache is near its ceiling
        # aquarium:end part rack-cache

    # -- the loop -----------------------------------------------------------------------------

    def run(self, stop: threading.Event) -> None:
        """Watches until `stop` is set; the heartbeat runs in a thread of its own.

        An error of a round ends the watcher with it, after the heartbeat: `serve` starts it again
        with a fresh state, as after any end (entrypoints/web/supervisor.py), instead of a
        watcher that lives on and watches nothing.
        """
        logger.info(Event.WATCHER_STARTED, extra={"generation": self.state.generation})
        beating = threading.Thread(  # no database: the probe reads in a process of its own
            target=self._heartbeat, args=(stop,), name="heartbeat"
        )
        beating.start()
        try:
            while not stop.is_set():
                self.round(LOOK_SECONDS)
        finally:
            self._over = True
            stop.set()  # the heartbeat ends with the loop, also after an error
            self._beat_now.set()
            beating.join()
            self._probe.close()
            for item in self._watched.values():
                if item.pidfd is not None:
                    os.close(item.pidfd)
            self.places.state.unlink(missing_ok=True)

    def round(self, wait: float) -> None:
        """One round: new and ended processes, marks, complaints, heartbeat, state file."""
        self._read_serve()
        self._discover()
        for pid, net in self._ended(wait):
            self._on_end(pid, net)
        self._oom.read()
        if self._restoring():
            self._end_for_restore()
        elif not self._stopping():
            self._restore_seen = None
            self._end_orphans()
            self._watch_requests()
            self._end_oldest()
            self._regulate()
        self._read_complaints()
        while True:
            with self._beat_lock:
                beat = self._beats.popleft() if self._beats else None
            if beat is None:
                break
            self._on_beat(beat)
        self._forget_old_kills()
        self._forget_marks()
        self._write()

    # -- nets 1 and 2 -------------------------------------------------------------------------

    def _discover(self) -> None:
        """Watches each new registration; one whose process no longer runs is a hard end."""
        for pid, registration in watched.registrations(self.places.registered).items():
            known = self._watched.get(pid)
            if known is not None:
                if registration.started == known.registration.started:
                    known.registration = registration  # it may name its parent later
                continue
            if self._system.start_time(pid) != registration.started:
                # It ended before the watcher saw it, or the ID belongs to another process now.
                self._watched[pid] = _Watched(registration, None)
                self._on_end(pid, "start")
                continue
            fd = self._system.pidfd(pid)
            self._watched[pid] = _Watched(registration, fd)
            if fd is not None:
                self._by_fd[fd] = pid
                self._poll.register(fd, select.POLLIN)
            self._dirty = True

    def _ended(self, wait: float) -> list[tuple[int, str]]:
        """The watched processes that ended: told by their pidfd, or found by looking."""
        ended: list[tuple[int, str]] = []
        if self._by_fd:
            for fd, _ in self._poll.poll(wait * 1000):
                pid = self._by_fd.get(fd)
                if pid is not None:
                    ended.append((pid, "pidfd"))
        elif wait > 0:
            self._sleep(wait)
        told = {pid for pid, _ in ended}
        for pid, item in self._watched.items():
            if pid not in told and self._system.start_time(pid) != item.registration.started:
                ended.append((pid, "look"))
        return ended

    def _on_end(self, pid: int, net: str) -> None:
        """A watched process ended; still registered, it is a hard end."""
        item = self._watched.pop(pid, None)
        if item is not None and item.pidfd is not None:
            self._by_fd.pop(item.pidfd, None)
            self._poll.unregister(item.pidfd)
            os.close(item.pidfd)
        self._dirty = True
        self._keep_marks(pid)
        path = watched.registration_path(self.places.registered, pid)
        stacks_file = watched.stacks_path(self.places.registered, pid)
        watched.memory_path(self.places.registered, pid).unlink(missing_ok=True)
        self._cache_counts.pop(pid, None)
        if not path.exists():
            stacks_file.unlink(missing_ok=True)
            return  # a clean end: it removed its registration itself
        stacks = _read_text(stacks_file)
        path.unlink(missing_ok=True)
        stacks_file.unlink(missing_ok=True)
        why = self.state.why_ended(pid)
        if why is not None:
            return  # the watcher ended it itself and logged why
        # The stewards wait for this, to tell a request's fault from one of the memory.
        self._killed_at[pid] = self._clock()
        if item is not None and self._of_drained(pid, item.registration):
            self.state.ended[str(pid)] = DRAINED
            self._beat_now.set()  # no fault, but the database is probed all the same
            return  # `serve` ended it after its drain, also with answers that flowed
        memory = self._oom.take()
        self.state.ended[str(pid)] = MEMORY if memory else HARD
        counts = self.state.counts
        counts.hard_ends += 1
        counts.crashes += bool(stacks)
        command = item.registration.command if item is not None else ""
        logger.warning(
            Event.WATCHER_PROCESS_ENDED,
            extra={
                "pid": pid,
                "command": command,
                "net": net,
                "memory": memory,
                "stacks": stacks or None,
            },
        )
        self._beat_now.set()  # did it leave the database frozen?

    def _keep_marks(self, pid: int) -> None:
        """Notes the marks a process left when it ended; `_forget_marks` removes them later.

        A process that ends cleanly removes its own; one that ended hard (the watcher, the
        kernel's OOM killer, a crash) leaves them, and they would look like requests that hang.
        Until then the stewards read them, to tell which request the process ran.
        """
        try:
            marks = list(self.places.in_flight.glob(f"{pid}-*"))
        except OSError:
            marks = []
        self._ended_marks[pid] = (self._clock(), marks)

    def _forget_marks(self) -> None:
        """Removes the marks of the processes that ended `MARKS_KEEP_SECONDS` ago.

        Only those noted at the end: a mark written later belongs to a new process with the same
        number.
        """
        now = self._clock()
        for pid, (ended, marks) in list(self._ended_marks.items()):
            if now - ended <= MARKS_KEEP_SECONDS:
                continue
            del self._ended_marks[pid]
            for mark in marks:
                with contextlib.suppress(OSError):
                    mark.unlink(missing_ok=True)

    def _end_orphans(self) -> None:
        """Ends a web worker that lives on without its Granian, which was killed."""
        for pid, item in list(self._watched.items()):
            parent = item.registration.parent
            if parent is None or self.state.why_ended(pid) is not None:
                continue
            if self._system.start_time(parent[0]) != parent[1]:
                self.state.counts.orphans += 1
                logger.warning(Event.WATCHER_ORPHAN_ENDED, extra={"pid": pid, "parent": parent[0]})
                self._end([pid], ORPHANED)

    # -- net 3: the heartbeat ----------------------------------------------------------------

    def _heartbeat(self, stop: threading.Event) -> None:
        """Probes every `HEARTBEAT_SECONDS`, and at once when the loop asks for it.

        An error of one beat never ends the heartbeat: it is logged once until a beat succeeds
        again (`watcher_heartbeat_failed`), and the next beat comes as usual.
        """
        failing = False
        with ThreadPoolExecutor(max_workers=8, thread_name_prefix="http") as pool:  # no database
            while not stop.is_set():
                self._beat_now.wait(HEARTBEAT_SECONDS)
                self._beat_now.clear()
                if stop.is_set():
                    return
                failing = self._beaten(pool, failing=failing)

    def _beaten(self, pool: ThreadPoolExecutor, *, failing: bool) -> bool:
        """Beats once; whether it failed, logged only as the first of a row."""
        try:
            self._beat(pool)
        except Exception:  # anything: the database's and the workers' watch go on
            if not failing:
                logger.exception(Event.WATCHER_HEARTBEAT_FAILED)
            return True
        return False

    def _beat(self, pool: ThreadPoolExecutor) -> None:
        """One beat: the database's probe and the workers' `/health`, for the loop to judge."""
        beat = _Beat(None)
        if self._restoring():  # no process may hold a database open now
            self._probe.close()
            return
        if not self.places.maintenance.exists():
            held = _Holdup(self._system, self._gauges, self._clock, self._waited_for)
            beat.database = self._probe.check(DATABASE_SECONDS, held)
        asked = {
            (name, pid): pool.submit(
                self._http, socket_path(self.places.sockets, name), HTTP_SECONDS
            )
            for name, pid in self._asking
        }
        for instance, future in asked.items():
            beat.answers[instance] = bool(future.result())
        with self._beat_lock:
            self._beats.append(beat)

    def _waited_for(self) -> Collection[int] | None:
        """The processes a late probe may wait for; `None` while no probe is to hold on longer.

        `serve` stops, or a restore's switch began: it needs every database closed.
        """
        if self._over or self._stopping() or self._restoring():
            return None
        return watched.registrations(self.places.registered)

    def _on_beat(self, beat: _Beat) -> None:
        if self._restoring():
            return  # the switch began during the probe: no freeze, and its child must run
        if beat.database is not None and not self._on_database(*beat.database):
            return
        if self.state.recovering or self._stopping():
            return
        self._on_answers(beat.answers)

    def _on_database(self, verdict: Verdict, detail: str) -> bool:
        """Acts on the database probe; `False` when the database froze.

        Under pressure on the memory every process waits for pages, the probe too: one late
        probe then waits for the next heartbeat, and only a second late one in a row is a freeze,
        so that a short squeeze does not end every process. An answer that came after the time,
        because something held the probe back (`_Holdup`), is an answer; the log names the first
        of a row.
        """
        if verdict is Verdict.FROZEN:
            if self._stopping():
                return False  # `serve` ends its processes itself, and nobody waited for the answer
            self._count_failure("database")
            if not self._late and not self.state.recovering:
                pressure = self._gauges.memory_pressure()
                if pressure > MEMORY_PRESSURE_LATE:
                    self._late = True
                    logger.warning(
                        Event.WATCHER_PROBE_LATE,
                        extra={"detail": detail, "memory_pressure": pressure},
                    )
                    return True
            self._late = False
            self._recover(detail or "the probe did not answer in time")
            return False
        self._late = False
        if verdict is Verdict.FAILED:
            self._count_failure("database")
            logger.warning(
                Event.WATCHER_PROBE_FAILED, extra={"check": "database", "detail": detail}
            )
        elif self.state.recovering:
            self._recovered()
        if detail and verdict is Verdict.OK and not self._slow:
            logger.warning(Event.WATCHER_PROBE_LATE, extra={"detail": detail})
        self._slow = bool(detail) and verdict is Verdict.OK
        return True

    def _on_answers(self, answers: Mapping[tuple[str, int], bool]) -> None:
        """Ends a Granian that did not answer `HTTP_FAILURES` times in a row."""
        through_steward = self._steward_answered()
        for (name, pid), answered in answers.items():
            instance = self._instances.get(name)
            if instance is None or instance.pid != pid:
                continue  # started anew meanwhile
            if pid in self._web.drained:  # `serve` ends it: its `/health` may wait behind downloads
                instance.failures = 0
                continue
            if answered or name in through_steward:
                instance.answered, instance.failures = True, 0
                continue
            if not instance.answered:
                continue  # still starting: no failure yet
            self._count_failure("http")
            instance.failures += 1
            if instance.failures >= HTTP_FAILURES:
                self._end_instance(name, instance)

    def _steward_answered(self) -> set[str]:
        """The web workers the steward got answers or answer bytes from since the last heartbeat.

        A worker full of long downloads begins no new answer, but its answers flow: that it
        delivers bytes shows it alive as well. One whose answers stall delivers none.
        """
        counts = None if self.places.counts is None else read_counts(self.places.counts)
        if counts is None:
            return set()
        web = self._web
        seen, web.answers = web.answers, dict(counts.answers)
        got, web.delivered = web.delivered, dict(counts.delivered)
        began = {name for name, n in counts.answers.items() if n and n != seen.get(name)}
        flowed = {name for name, n in counts.delivered.items() if n and n != got.get(name)}
        return began | flowed

    def _of_drained(self, pid: int, registration: watched.Registration) -> bool:
        """Whether a process is a drained web worker's Granian, or one of its workers."""
        parent = registration.parent
        return pid in self._web.drained or (parent is not None and parent[0] in self._web.drained)

    def _end_oldest(self) -> None:
        """Ends a web worker's Granian that ran `LIFETIME_MOST_SECONDS`, also while it answers.

        The regulator renews a worker after `LIFETIME_SECONDS`, gently, but only while the load
        wants no more workers; this is the net for a worker that a fault keeps busy for ever.
        `serve` starts it again; the steward continues its answers that flow on another worker.
        """
        if self.state.recovering:
            return
        now = self._clock()
        for name, instance in list(self._instances.items()):
            born = self._web.born.get(instance.pid)
            if born is None or instance.pid in self._web.drained:
                continue
            if now - born < LIFETIME_MOST_SECONDS:
                continue
            self.state.counts.expired += 1
            logger.warning(
                Event.WATCHER_LIFETIME_ENDED,
                extra={"child": name, "pid": instance.pid, "hours": round((now - born) / 3600, 1)},
            )
            pids = [instance.pid, *self._system.descendants(instance.pid)]
            self._end(pids, LIFETIME)
            del self._instances[name]
            del self._web.born[instance.pid]
        self._asking = tuple((n, i.pid) for n, i in self._instances.items())

    def _count_failure(self, check: str) -> None:
        failures = self.state.counts.probe_failures
        failures[check] = failures.get(check, 0) + 1
        self._dirty = True

    def _end_instance(self, name: str, instance: _Instance) -> None:
        """Ends a Granian that answers no more, with its workers; its owner starts it again."""
        self.state.counts.unhealthy += 1
        logger.warning(
            Event.WATCHER_UNHEALTHY,
            extra={"child": name, "pid": instance.pid, "failures": instance.failures},
        )
        pids = [instance.pid, *self._system.descendants(instance.pid)]
        self._end(pids, UNHEALTHY)
        del self._instances[name]
        self._asking = tuple((n, i.pid) for n, i in self._instances.items())

    # -- freezes ------------------------------------------------------------------------------

    def _recover(self, reason: str) -> None:
        """The database froze: every registered process ends, their owners start them again."""
        now = self._clock()
        counts = self.state.counts
        counts.freezes += 1
        self._freezes.append(now)
        while self._freezes and now - self._freezes[0] > FREEZE_WINDOW_SECONDS:
            self._freezes.popleft()
        self.state.generation += 1
        self.state.recovering = True
        if self._frozen_at is None:
            self._frozen_at = now
        pids = [
            pid for pid in watched.registrations(self.places.registered) if pid not in self._spared
        ]
        logger.error(
            Event.WATCHER_FROZEN,
            extra={"reason": reason, "processes": len(pids), "generation": self.state.generation},
        )
        if len(self._freezes) > MAX_FREEZES:
            self.state.failed = True
            logger.error(
                Event.WATCHER_FAILED,
                extra={"freezes": len(self._freezes), "seconds": FREEZE_WINDOW_SECONDS},
            )
        # The probe that did not answer was ended and starts anew with the next check.
        self._end(pids, FROZEN)
        self._instances.clear()
        self._asking = ()

    def _recovered(self) -> None:
        began = self._frozen_at if self._frozen_at is not None else self._clock()
        seconds = self._clock() - began
        self._frozen_at = None
        self.state.recovering = False
        counts = self.state.counts
        counts.recoveries += 1
        counts.recovery_seconds = seconds
        self._dirty = True
        logger.warning(
            Event.WATCHER_RECOVERED,
            extra={"seconds": round(seconds, 3), "generation": self.state.generation},
        )

    # -- net 4: the request watch -------------------------------------------------------------

    def _watch_requests(self) -> None:
        """Ends the process of a request or call that runs beyond its limit.

        A stopped process comes first, then the longest overdue request: the ones behind a frozen
        process's lock came later, and get their grace once it ended (`FROZEN_GRACE_SECONDS`).
        """
        try:
            marks = list(self.places.in_flight.iterdir())
        except OSError:
            return
        now = self._wall()
        found: list[_Overdue] = []
        for mark in marks:
            parts = mark.name.split("-", 2)
            if len(parts) != 3 or not parts[0].isdigit() or mark.name in self._stuck:  # noqa: PLR2004 - pid, thread, ID
                continue
            pid = int(parts[0])
            if pid in self._spared or pid in self._ended_marks or self.state.why_ended(pid):
                continue
            overdue = _overdue(mark, call=parts[1] == "0", now=now)
            if overdue is None:
                continue
            if pid not in self._watched:
                # No process the watcher knows runs it: left behind by one that ended while the
                # watcher did not run. Its number may belong to another process by now.
                mark.unlink(missing_ok=True)
                continue
            found.append(_Overdue(mark.name, pid, parts[2], *overdue))
        found.sort(key=lambda o: (not self._system.stopped(o.pid), -o.seconds))
        for item in found:
            if self.state.why_ended(item.pid) or self._in_grace(item.name):
                continue  # ended for another request meanwhile, or looked at again next round
            self._stuck.add(item.name)
            self._on_stuck(item, graced=item.name in self._graced)
        names = {mark.name for mark in marks}
        self._stuck &= names
        for name in [n for n in self._graced if n not in names]:
            del self._graced[name]

    def _in_grace(self, name: str) -> bool:
        """Whether an overdue request waits out the grace after a process ended as frozen.

        The grace runs `FROZEN_GRACE_SECONDS` from each such end, but no request waits longer than
        that in all: ends that follow each other never keep a hanging request alive.
        """
        now = self._clock()
        if self._frozen_end is None or now - self._frozen_end >= FROZEN_GRACE_SECONDS:
            return False
        return now - self._graced.setdefault(name, now) < FROZEN_GRACE_SECONDS

    def _on_stuck(self, overdue: _Overdue, *, graced: bool) -> None:
        """Ends the process of a request beyond its limit.

        A process that froze, stopped by a signal or so still that it writes no stacks when asked,
        ran no code of the request meanwhile: its end is no fault of the request (`HALTED`), and the
        steward does not count it toward a poison request. Otherwise it is `STUCK`, which counts.
        """
        pid = overdue.pid
        stopped = self._system.stopped(pid)
        stacks, answered = self._stacks_of(pid)
        halted = stopped or not answered
        self.state.counts.stuck += 1
        logger.error(
            Event.WATCHER_REQUEST_STUCK,
            extra={
                "request_id": overdue.request_id,
                "pid": pid,
                "seconds": round(overdue.seconds, 1),
                "limit": overdue.limit,
                "halted": halted,
                "graced": graced,
                "stacks": stacks,
            },
        )
        self._end([pid], HALTED if halted else STUCK)

    def _stacks_of(self, pid: int) -> tuple[str, bool]:
        """The stacks of a registered process's threads, and where each waits in the kernel.

        Returns:
            The text, and whether the process wrote its stacks when asked.
        """
        waits = self._system.waits_in(pid)
        if pid not in self._watched:
            return waits[:STACKS_CHARS], False
        path = watched.stacks_path(self.places.registered, pid)
        before = _size(path)
        self._system.signal_stacks(pid)
        deadline = self._clock() + STACKS_SECONDS
        size = before
        while self._clock() < deadline:
            self._sleep(0.05)
            now = _size(path)
            if now > before and now == size:
                break  # written and no longer growing
            size = now
        text = _read_text(path)[before:] if size > before else ""
        return f"{text}\n{waits}".strip()[:STACKS_CHARS], size > before

    # -- the capacity regulator ----------------------------------------------------------------

    def _regulate(self) -> None:
        """One reading for the capacity regulator, every `REGULATE_SECONDS`, while `serve` runs."""
        now = self._clock()
        serve = self._serve
        if now - self._regulated < REGULATE_SECONDS or serve is None or self.state.recovering:
            return
        if serve.update_failed or serve.failed or not serve.workers_by_cores:
            return  # before `serve` measured the cores and supervises its children
        self._regulated = now
        if self._regulator is None:
            most = max(MIN_WORKERS, serve.workers_by_cores)
            # aquarium:begin part worker-limit
            if self._max_workers is not None:
                most = min(most, self._max_workers)
            # aquarium:end part worker-limit
            self._regulator = Regulator(
                most=most,
                cores=max(1, serve.cores),
                target=max(MIN_WORKERS, serve.workers),
            )
        reading = self._reading(serve, now)
        if reading.memory is not None:
            memory = self._memory_reading(serve, reading.memory, now)
            self._memory, budget = self._memory.observe(memory)
            self._record_memory(budget, memory)
            reading = replace(
                reading,
                caches_reclaimable=budget.reclaimable,
                caches_exhausted=budget.exhausted,
            )
        self._regulator, step = self._regulator.observe(reading)
        self._record(step, reading)

    def _reading(self, serve: ServeState, now: float) -> Reading:
        web = targets(WEB, serve)
        for name in [n for n, (pid, _) in self._born.items() if web.get(n) != pid]:
            del self._born[name]
        workers: list[WebWorker] = []
        cpu_seconds: dict[int, float] = {}
        for name, pid in web.items():
            usage = self._gauges.usage([pid, *self._system.descendants(pid)])
            cpu_seconds[pid] = usage.cpu_seconds
            if name in serve.draining:
                continue
            born = self._born.setdefault(name, (pid, now))[1]
            instance = self._instances.get(name)
            ready = instance is not None and instance.pid == pid and instance.answered
            workers.append(WebWorker(name, ready, now - born, usage.rss))
        reading = Reading(
            now,
            tuple(workers),
            tuple(serve.draining),
            memory=self._gauges.memory(),
            web_cores=self._web_cores(cpu_seconds, now),
        )
        counts = None if self.places.counts is None else read_counts(self.places.counts)
        if counts is not None:
            reading = replace(
                reading,
                busy=counts.busy,
                short=counts.short_busy,
                queue_seconds=counts.queue_seconds,
            )
        cpu = self._gauges.cpu()
        last, self._cpu = self._cpu, (now, cpu)
        throttled, cores = 0.0, None
        if last is not None:
            at, before = last
            periods = cpu.periods - before.periods
            if periods > 0:
                throttled = max(0.0, (cpu.throttled - before.throttled) / periods)
            if cpu.used is not None and before.used is not None and now > at:
                cores = max(0.0, (cpu.used - before.used) / (now - at))
        return replace(
            reading,
            cpu_pressure=cpu.pressure,
            throttled=throttled,
            cpu_cores=cores,
            steward_requests=serve.steward_requests,
        )

    def _memory_reading(self, serve: ServeState, memory: Memory, now: float) -> MemoryReading:
        """The memory with what the caches of every registered process hold."""
        used: dict[str, int] = {}
        units: dict[str, int] = {}
        for pid in list(self._watched):
            report = memory_share.read_report(watched.memory_path(self.places.registered, pid))
            if report is None:
                continue
            before = self._cache_counts.setdefault(pid, {})
            for kind, (held, hits, misses, count) in report.items():
                used[kind] = used.get(kind, 0) + held
                units[kind] = units.get(kind, 0) + count
                last_hits, last_misses = before.get(kind, (0, 0))
                total_hits, total_misses = self._cache_totals.get(kind, (0, 0))
                self._cache_totals[kind] = (
                    total_hits + max(0, hits - last_hits),
                    total_misses + max(0, misses - last_misses),
                )
                before[kind] = (hits, misses)
        for pid in [p for p in self._cache_counts if p not in self._watched]:
            del self._cache_counts[pid]
        # aquarium:begin part rack-cache
        folder = self.places.rack_cache
        tmpfs = None
        if folder is not None:
            used[RACK], units[RACK] = self._gauges.folder_bytes(folder), 1
            tmpfs = self._gauges.file_system_bytes(folder)
        # aquarium:end part rack-cache
        caches = {
            kind: CacheReading(used.get(kind, 0), *self._cache_totals.get(kind, (0, 0)), count)
            for kind, count in units.items()
            if kind in KINDS
        }
        return MemoryReading(
            now,
            memory.used,
            memory.limit,
            memory.pressure,
            reserve=serve.steward_reserve,
            caches=caches,
            # aquarium:begin part rack-cache
            rack_most=rack_most(tmpfs),
            tmpfs=tmpfs,
            # aquarium:end part rack-cache
        )

    def _record_memory(self, step: MemoryStep, reading: MemoryReading) -> None:
        """Writes the budget to the state and logs a step down."""
        state = self.state.memory
        if step.generation != state.generation:
            self._dirty = True
        state.generation = step.generation
        state.budget = dict(step.budget)
        state.need = reading.need
        state.aim = step.aim
        state.reserve = reading.reserve
        # aquarium:begin part rack-cache
        state.tmpfs = reading.tmpfs
        state.rack_most = reading.rack_most
        # aquarium:end part rack-cache
        state.reclaimable = step.reclaimable
        state.exhausted = step.exhausted
        state.caches = {
            kind: {
                "used": cache.used,
                "budget": step.budget.get(kind, 0) * max(1, cache.units),
                "units": cache.units,
                "hits": cache.hits,
                "misses": cache.misses,
            }
            for kind, cache in reading.caches.items()
        }
        state.other = max(0, reading.need - sum(c.used for c in reading.caches.values()))
        self._watch_cache_fill(reading)  # aquarium:part rack-cache
        if not step.change:
            return
        state.steps[step.change] = state.steps.get(step.change, 0) + 1
        if step.change != SHRINK:
            return
        state.freed += step.freed
        logger.info(
            Event.MEMORY_BUDGET,
            extra={
                "change": step.change,
                "freed": step.freed,
                "need": reading.need,
                "aim": step.aim,
                "limit": reading.limit,
                "pressure": reading.pressure,
                "exhausted": step.exhausted,
                "budget": dict(step.budget),
            },
        )

    # aquarium:begin part rack-cache
    def _watch_cache_fill(self, reading: MemoryReading) -> None:
        """Warns once when the rack cache reaches `CACHE_FULL_SHARE` of its ceiling (DAT-18).

        Its budget is the memory regulator's and it fills that by design; near its ceiling, half
        the tmpfs, it can grow no further whatever the memory allows.
        """
        shared, most = reading.caches.get(RACK), reading.rack_most
        if shared is None or not most:
            return
        if shared.used >= CACHE_FULL_SHARE * most and not self._cache_full:
            self._cache_full = True
            logger.warning(
                Event.CACHE_NEARLY_FULL,
                extra={"used": shared.used, "most": most, "tmpfs": reading.tmpfs},
            )
        elif shared.used < CACHE_RELIEF_SHARE * most:
            self._cache_full = False

    # aquarium:end part rack-cache
    def _web_cores(self, cpu_seconds: dict[int, float], now: float) -> float:
        """The cores the web workers used since the last reading."""
        before, self._cpu_seconds = self._cpu_seconds, (now, cpu_seconds)
        if before is None or now <= before[0]:
            return 0.0
        used = sum(
            max(0.0, value - before[1].get(pid, value)) for pid, value in cpu_seconds.items()
        )
        return used / (now - before[0])

    def _record(self, step: Step, reading: Reading) -> None:
        """Writes the decision to the state and logs a step, a limit, a stage of the memory."""
        regulator = self._regulator
        state = self.state.capacity
        before = (state.target, list(state.drain), state.stage, state.web_first)
        memory = reading.memory
        state.decided = True
        state.target = step.target
        state.drain = list(step.drain)
        state.most = 0 if regulator is None else regulator.most
        state.ceiling = self._max_workers or 0  # aquarium:part worker-limit
        state.cap = 0 if regulator is None else regulator.emergency.cap
        state.status = step.status
        state.stage = step.stage
        state.job_cores = step.job_cores
        state.web_first = step.web_first
        state.busy = reading.busy
        state.short = reading.short
        state.queue_seconds = reading.queue_seconds
        state.cpu_pressure = reading.cpu_pressure
        state.throttled = reading.throttled
        state.cpu_cores = reading.cpu_cores
        state.web_cores = reading.web_cores
        state.memory_used = None if memory is None else memory.used
        state.memory_limit = None if memory is None else memory.limit
        state.memory_pressure = None if memory is None else memory.pressure
        state.caches_reclaimable = reading.caches_reclaimable
        if before != (state.target, state.drain, state.stage, state.web_first):
            self._dirty = True
        if step.change:
            self._log_step(step, reading)
        if step.emergency is not None and memory is not None:
            logger.warning(
                Event.MEMORY_STAGE,
                extra={
                    "stage": step.emergency.stage,
                    "workers": step.target,
                    "reason": step.emergency.reason,
                    "used": memory.used,
                    "limit": memory.limit,
                    "pressure": memory.pressure,
                },
            )
        if step.status in _LIMITED and step.status != self._limited:
            logger.info(
                Event.CAPACITY_LIMITED,
                extra={
                    "status": step.status,
                    "workers": len(reading.workers),
                    "most": state.most,
                    "cap": state.cap or None,
                    "cpu_pressure": reading.cpu_pressure,
                    "throttled": round(reading.throttled, 3),
                    "cpu_cores": None if reading.cpu_cores is None else round(reading.cpu_cores, 2),
                    "memory_used": state.memory_used,
                    "memory_limit": state.memory_limit,
                },
            )
        self._limited = step.status if step.status in _LIMITED else ""

    def _log_step(self, step: Step, reading: Reading) -> None:
        state = self.state.capacity
        state.steps[step.change] = state.steps.get(step.change, 0) + 1
        if step.change == RENEW:
            state.renewals[step.reason] = state.renewals.get(step.reason, 0) + 1
        if step.change == UP:
            state.ups[step.reason] = state.ups.get(step.reason, 0) + 1
        state.last = {"change": step.change, "reason": step.reason, "worker": step.worker}
        self._dirty = True
        logger.info(
            Event.CAPACITY_STEP,
            extra={
                "change": step.change,
                "reason": step.reason,
                "worker": step.worker or None,
                "workers": step.target,
                "busy": reading.busy,
                "short": reading.short,
                "queue_seconds": round(reading.queue_seconds, 3),
                "cpu_pressure": reading.cpu_pressure,
                "web_cores": round(reading.web_cores, 2),
                "cpu_cores": None if reading.cpu_cores is None else round(reading.cpu_cores, 2),
            },
        )

    # -- complaints ---------------------------------------------------------------------------

    def _read_complaints(self) -> None:
        """A steward's request that waits long: probe at once, whatever the rhythm."""
        for path in self.places.complaints:
            try:
                raw = parse_json(path.read_text(encoding="utf-8"))
            except OSError, ValueError:
                self._complained.pop(path, None)
                continue
            if not isinstance(raw, dict):
                continue
            request_id = str(raw.get("request_id", ""))
            if self._complained.get(path) == request_id:
                continue
            self._complained[path] = request_id
            self.state.counts.complaints += 1
            logger.warning(
                Event.WATCHER_COMPLAINT,
                extra={
                    "door": path.name.split("-", 1)[0],
                    "request_id": request_id,
                    "seconds": raw.get("seconds"),
                },
            )
            self._beat_now.set()

    # -- ending processes ---------------------------------------------------------------------

    def _end(self, pids: Sequence[int], why: str) -> None:
        """Writes why first, so that the owners and the stewards read it, then ends each hard."""
        now = self._clock()
        ending = [pid for pid in pids if pid not in self._spared and not self._gone(pid)]
        for pid in ending:
            self.state.killed[str(pid)] = why
            self._killed_at[pid] = now
        if why in _FROZEN_ENDS:
            self._frozen_end = now  # what waited behind it gets its grace
        self._restarting(ending)
        self._dirty = True
        self._write(force=True)
        for pid in ending:
            if not self._system.kill(pid):
                logger.error(Event.WATCHER_KILL_REFUSED, extra={"pid": pid, "why": why})

    def _restarting(self, pids: Sequence[int]) -> None:
        """A Granian whose worker process it ends starts it again: it counts as starting anew.

        A `/health` its frozen worker left unanswered and one while the new worker builds Django
        would otherwise end the whole web worker as unhealthy.
        """
        for pid in pids:
            item = self._watched.get(pid)
            parent = None if item is None else item.registration.parent
            if parent is None:
                continue
            for instance in self._instances.values():
                if instance.pid == parent[0]:
                    instance.answered, instance.failures = False, 0

    def _gone(self, pid: int) -> bool:
        """A registered process that no longer runs: its number may belong to another one now."""
        item = self._watched.get(pid)
        return item is not None and self._system.start_time(pid) != item.registration.started

    def _forget_old_kills(self) -> None:
        now = self._clock()
        for pid, at in list(self._killed_at.items()):
            if now - at > KILLED_KEEP_SECONDS:
                del self._killed_at[pid]
                self.state.killed.pop(str(pid), None)
                self.state.ended.pop(str(pid), None)
                self._dirty = True

    # -- serve's state and the Watcher's own state file -------------------------------------------

    def _read_serve(self) -> None:
        """Which Granian instances `serve` runs now; none in the deputy."""
        try:
            state = read_state(self.places.serve_state)
        except OSError, ValueError:
            return
        self._serve = state
        wanted: dict[str, int] = {}
        if state is not None:
            wanted = targets(WEB, state)
            self._note_web(state, wanted)
            wanted |= targets(MCP, state)  # aquarium:block external-access
        for name in list(self._instances):
            if self._instances[name].pid != wanted.get(name):
                del self._instances[name]
        for name, pid in wanted.items():
            self._instances.setdefault(name, _Instance(pid))
        self._asking = tuple((name, i.pid) for name, i in self._instances.items())

    def _note_web(self, state: ServeState, web: Mapping[str, int]) -> None:
        """Notes when it first saw each web worker's Granian, and which ones `serve` drains."""
        now = self._clock()
        for pid in web.values():
            self._web.born.setdefault(pid, now)
        for pid in [p for p in self._web.born if p not in web.values()]:
            del self._web.born[pid]
        for name in state.draining:
            granian = state.pids.get(name)
            if granian is not None:
                self._web.drained[granian] = now
        for granian, at in list(self._web.drained.items()):
            if now - at > DRAINED_KEEP_SECONDS:
                del self._web.drained[granian]

    def _stopping(self) -> bool:
        return self._serve is not None and self._serve.stopping

    def _restoring(self) -> str:
        """The step of a restore's switch `serve` is in; empty while none runs."""
        return "" if self._serve is None or self._serve.stopping else self._serve.restoring

    def _end_for_restore(self) -> None:
        """Ends every registered process for the switch of a restore, after a grace period.

        `serve` ends its own children with SIGTERM; what is left after `RESTORE_GRACE_SECONDS`,
        the command lines and their jobs among them, ends hard. Once the switch runs, nothing
        is ended any more: the switch's child is registered itself.
        """
        now = self._clock()
        if self._restore_seen is None:
            self._restore_seen = now
            self._instances.clear()
            self._asking = ()
        waited = now - self._restore_seen
        if self._restoring() != RESTORE_STOPPING or waited < RESTORE_GRACE_SECONDS:
            return
        self._read_serve()  # the switch may have begun since the round began
        if self._restoring() != RESTORE_STOPPING:
            return
        pids = [
            pid
            for pid in watched.registrations(self.places.registered)
            if pid not in self._spared and self.state.why_ended(pid) is None
        ]
        if pids:
            self._end(pids, RESTORING)

    def _write(self, *, force: bool = False) -> None:
        now = self._clock()
        if not force and not self._dirty and now - self._written < WRITE_SECONDS:
            return
        self.state.watched = len(self._watched)
        try:
            self.state.write(self.places.state)
        except OSError:
            logger.debug("watcher state not written", exc_info=True)
            return
        self._written = now
        self._dirty = False


def _overdue(mark: Path, *, call: bool, now: float) -> tuple[float, float] | None:
    """How long a marked request runs and its limit, when it runs beyond; `None` otherwise.

    A web worker's mark is empty while its request runs and gets a byte once the answer begins
    (entrypoints/web/stewarded.py): a download that streams for minutes is no hanging request. A
    call's mark holds its limit and when its work began; one without either waits for the person
    at its terminal, or is a job, which its executor watches.
    """
    if not call:
        return _request_overdue(mark, now)
    try:
        raw = parse_json(mark.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(raw, dict):
        return None
    limit, since = raw.get("limit"), raw.get("since")
    if not isinstance(limit, int | float) or not isinstance(since, int | float):
        return None
    seconds = now - since
    return (seconds, float(limit)) if seconds > limit else None


def _request_overdue(mark: Path, now: float) -> tuple[float, float] | None:
    """A web worker's request, by its mark's time: beyond `REQUEST_SECONDS` before its answer."""
    try:
        status = mark.stat()
    except OSError:
        return None
    seconds = now - status.st_mtime
    if status.st_size > 0 or seconds <= REQUEST_SECONDS:
        return None
    return seconds, REQUEST_SECONDS


# aquarium:begin part rack-cache
def _shards_bytes(folder: Path) -> int:
    """What the shards of the entries take, on the tmpfs, with their logs; not the counts."""
    try:
        shards = [entry for entry in folder.iterdir() if entry.name.isdigit()]
    except OSError:
        return 0
    return sum(_blocks(file) for shard in shards for file in shard.rglob("*"))


def _blocks(path: Path) -> int:
    """The bytes a file takes in its file system; 0 for a folder or one that went meanwhile."""
    try:
        info = path.lstat()
    except OSError:
        return 0
    return info.st_blocks * 512 if stat.S_ISREG(info.st_mode) else 0


# aquarium:end part rack-cache
def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


class _UnixConnection(http.client.HTTPConnection):
    """HTTP over a Unix socket."""

    def __init__(self, path: Path, timeout: float) -> None:
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self) -> None:
        """Connects to the socket instead of a host."""
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connection.settimeout(self.timeout)
            connection.connect(str(self._path))
        except BaseException:
            connection.close()
            raise
        self.sock = connection


def answers_over(path: Path, timeout: float) -> bool:
    """Whether the program behind a socket answers `/health` within the seconds.

    Any answer the program marked as its own counts, also 503: the instance serves, whatever the
    health of the rest (entrypoints/web/stewarded.py).
    """
    connection = _UnixConnection(path, timeout)
    try:
        connection.request("GET", "/health", headers={"Accept": "text/plain"})
        response = connection.getresponse()
        response.read()
    except OSError, http.client.HTTPException:
        return False
    finally:
        connection.close()
    return response.getheader("X-Aquarium-Answer") == "program"


class _OomKills:
    """The kills of the kernel's OOM killer that no hard end took yet, by when they were seen.

    The kernel counts a kill when it ends a process, the watcher hears of the end a moment later:
    a hard end that comes while a kill waits is the memory's. A kill no end comes for, as of a
    process the watcher does not watch, is forgotten after `OOM_KEEP_SECONDS`.
    """

    def __init__(self, system: System, clock: Callable[[], float]) -> None:
        self._system = system
        self._clock = clock
        self._seen = system.oom_kills()
        self._waiting: deque[float] = deque(maxlen=OOM_KEPT_MOST)

    def read(self) -> None:
        """Notes the new kills; forgets those no end came for."""
        now = self._clock()
        count = self._system.oom_kills()
        if count is not None:
            if self._seen is not None and count > self._seen:
                self._waiting.extend([now] * min(count - self._seen, OOM_KEPT_MOST))
            self._seen = count
        while self._waiting and now - self._waiting[0] > OOM_KEEP_SECONDS:
            self._waiting.popleft()

    def take(self) -> bool:
        """Whether a kill explains a hard end now; it explains no other one."""
        self.read()
        if not self._waiting:
            return False
        self._waiting.popleft()
        return True


# Probe processes that outlived `ProbeProcess.close`, kept until they end: a `Popen` dropped
# while its process runs leaves a zombie and warns as it is collected.
_UNENDED: list[subprocess.Popen[bytes]] = []


@atexit.register
def _wait_unended() -> None:
    for process in _UNENDED:
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(_END_SECONDS)


class ProbeProcess:
    """The database probe in a process of its own (`python -m app.watching probe`).

    It reads both databases through the database engine whenever asked and answers `ok`, or `error`
    with why. The watcher counts the database as frozen when no answer comes within the time and
    nothing held the probe back; a probe that hangs is ended and started anew at the next check.

    Args:
        command: Its command line.
        environ: Its environment, with the program's paths.
        start: Starts it; tests pass their own.
    """

    def __init__(
        self,
        command: Sequence[str],
        environ: Mapping[str, str],
        start: Callable[..., subprocess.Popen[bytes]] | None = None,
    ) -> None:
        self._command = list(command)
        self._environ = dict(environ)
        self._start = start or subprocess.Popen
        self._process: subprocess.Popen[bytes] | None = None
        # Killed ones that had not ended yet: kept until their end is read, so that none stays a
        # zombie of the watcher, which runs as long as the container.
        self._ending: list[subprocess.Popen[bytes]] = []

    def check(self, timeout: float, held: Held | None = None) -> tuple[Verdict, str]:
        """Probes once: `ok`, frozen when no answer comes in time, failed on an error."""
        process = self._running()
        if process is None:
            return Verdict.FAILED, "the probe process did not start"
        stdin, stdout = process.stdin, process.stdout
        if stdin is None or stdout is None:  # pragma: no cover - started with pipes
            return Verdict.FAILED, "the probe process has no pipes"
        why, waited = "", timeout
        try:
            if held is not None:
                held(process.pid)
            stdin.write(b"?\n")
            stdin.flush()
            look = None if held is None else partial(held, process.pid)
            line, waited, why = _awaited(stdout, timeout, look)
        except OSError:
            line = ""
        if line is None:
            self.restart()
            return Verdict.FROZEN, f"no answer within {waited:g} s" + (why and f", {why}")
        if line == OK:
            return Verdict.OK, why and f"answered after {waited:g} s, {why}"
        if not line:  # its pipe ended: it ended
            self.restart()
            return Verdict.FAILED, "the probe process ended"
        return Verdict.FAILED, line.removeprefix("error ")

    def _running(self) -> subprocess.Popen[bytes] | None:
        if self._process is not None and self._process.poll() is None:
            return self._process
        self.restart()  # one that ended by itself: its pipes are closed too
        self._ending = [process for process in self._ending if process.poll() is None]
        try:  # a fixed command line of the program itself; no shell
            process = self._start(
                self._command,
                env=self._environ,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
        except OSError:  # no fork under memory pressure or at the limit of processes
            return None
        if process.stdout is None or _line(process.stdout, PROBE_START_SECONDS) != READY:
            self._end(process)
            return None
        self._process = process
        return process

    def restart(self) -> None:
        """Ends the probe process; the next check starts a new one."""
        process, self._process = self._process, None
        if process is not None:
            self._end(process)

    def close(self) -> None:
        """Ends the probe process for good, and reads the end of every one killed before.

        One that has still not ended (stuck in the kernel, such as on a page of `/dev/shm` under
        memory pressure) is never dropped while it runs: it waits in `_UNENDED` for a later
        close or the end of the watcher, and `watcher_probe_unended` says so.
        """
        self.restart()
        for process in self._ending:
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(_END_SECONDS)
        left = [process for process in self._ending if process.poll() is None]
        for process in left:
            logger.warning(Event.WATCHER_PROBE_UNENDED, extra={"pid": process.pid})
        _UNENDED[:] = [process for process in (*_UNENDED, *left) if process.poll() is None]
        self._ending = []

    def _end(self, process: subprocess.Popen[bytes]) -> None:
        """Kills a probe process and closes its pipes; keeps it while it has not ended yet."""
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        try:
            process.wait(_END_SECONDS)
        except subprocess.TimeoutExpired:
            self._ending.append(process)
        for stream in (process.stdin, process.stdout):
            if stream is not None:
                with contextlib.suppress(OSError):
                    stream.close()


def _awaited(
    stream: IO[bytes], timeout: float, look: Callable[[], str] | None
) -> tuple[str | None, float, str]:
    """The answer of a probe, waited for as long as something holds it back (`Probe.check`).

    Returns:
        Its line, `None` when none came in time; and for one that took longer than the plain time
        how long it was waited for and what held it back, else the plain time and nothing.
    """
    began = last = time.monotonic()
    end = began + max(timeout, HELD_SECONDS)
    why = ""
    while True:
        until = min(last + timeout, end)
        left = max(0.0, until - time.monotonic())
        line = _line(stream, left if look is None else min(left, HELD_LOOK_SECONDS))
        now = time.monotonic()
        # The last look comes when the time is over: what holds the probe back then counts too.
        found = look() if look is not None and line is None and now < end else ""
        if found:
            last, why = now, found
        elif line is not None or now >= until:
            longer = bool(why) and now - began > timeout
            return line, round(now - began, 1) if longer else timeout, why if longer else ""


def _line(stream: IO[bytes], timeout: float) -> str | None:
    """One line of a pipe within the seconds; `None` when none came, `""` at its end."""
    ready, _, _ = select.select([stream], [], [], timeout)
    if not ready:
        return None
    return stream.readline().decode("utf-8", errors="replace").strip()
