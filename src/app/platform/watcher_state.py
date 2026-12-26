"""The state file of the watcher: what it watches and what it ended, for the others (CTR-15).

The watcher (entrypoints/watcher.py) writes it at least every second into its folder of the run
folder. `serve` reads which of its children the watcher ended, to start them again at once instead
of after a pause, whether the watcher gave up after too many freezes, and what the capacity
regulator decided: how many web workers, which one to drain, the stage of the memory emergency mode
and the cores of the jobs (platform/regulator.py); every process with caches reads the memory
regulator's budget (platform/memory_share.py, platform/memory_regulator.py); the stewards read why
a worker ended, so that a request a freeze interrupted never counts as a poison request; `status`
and `/metrics` read the counts. It is gone while no watcher runs.
"""

import asyncio
import json
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from app.platform.files import parse_json

# Why the watcher ended a process.
FROZEN = "frozen"  # the database froze: every registered process ends
UNHEALTHY = "unhealthy"  # a web worker's Granian no longer answered over its socket
STUCK = "stuck"  # a request ran beyond its limit: the request's own fault
# A request ran beyond its limit, but its process froze: stopped by a signal, or it wrote no stacks
# when asked (it runs no code at all, as in an uninterruptible wait of the kernel). No fault of the
# request.
HALTED = "halted"
ORPHANED = "orphaned"  # a web worker whose Granian was killed lived on without it
RESTORING = "restoring"  # a restore switches the databases: every registered process ends
LIFETIME = "lifetime"  # a web worker's Granian ran longer than the longest life, the last net
# The ends that are no fault of the request the process ran.
EXCUSED = frozenset({FROZEN, UNHEALTHY, ORPHANED, RESTORING, LIFETIME, HALTED})
# Why a registered process ended hard without the watcher.
MEMORY = "memory"  # the kernel's OOM killer ended it: memory ran short, no fault of one request
HARD = "hard"  # killed or crashed otherwise
DRAINED = "drained"  # `serve` ended a web worker after its drain
STATE_FILE = "state.json"
# How long a steward waits for the watcher to tell how a process ended, and how often it looks: the
# watcher hears of the end through the process's pidfd and writes it within its next round.
JUDGE_SECONDS = 1.0
JUDGE_LOOK_SECONDS = 0.05


@dataclass(slots=True)
class WatcherCounts:
    """What the watcher counted since it started, for `/metrics`.

    Attributes:
        hard_ends: Registered processes that ended without a clean exit.
        crashes: Of those, the ones that left the stacks of a crash.
        freezes: Times the database did not answer the probe in time.
        recoveries: Times every registered process was ended and the database answered again.
        recovery_seconds: The time of the last recovery, from the freeze to the answer.
        stuck: Requests that ran beyond their limit; their process was ended.
        unhealthy: Granian instances ended because they no longer answered.
        orphans: Web workers ended because their Granian was gone.
        expired: Granian instances of web workers ended because they ran longer than their
            longest life, also while their answers flowed.
        probe_failures: Heartbeats that failed, by check: `database` or `http`.
        complaints: Complaints of the stewards about requests that wait long.
    """

    hard_ends: int = 0
    crashes: int = 0
    freezes: int = 0
    recoveries: int = 0
    recovery_seconds: float = 0.0
    stuck: int = 0
    unhealthy: int = 0
    orphans: int = 0
    expired: int = 0
    probe_failures: dict[str, int] = field(default_factory=dict)
    complaints: int = 0


@dataclass(slots=True)
class CapacityState:
    """What the capacity regulator decided and measured last (platform/regulator.py).

    Attributes:
        decided: It decided at least once; until then `serve` keeps the workers it started.
        target: The web workers that take requests.
        drain: The web workers `serve` drains and ends.
        most: The most web workers: one per usable core, or fewer with a cap.
        # aquarium:begin part worker-limit
        ceiling: What `WEB_MAX_WORKERS` allows, 0 for no cap; above the cores it changes nothing.
        # aquarium:end part worker-limit
        cap: The most the emergency mode allows, 0 for none.
        status: What it does now (`steady`, `starting`, `draining`, `pausing`, `most`,
            `cpu_full`, `memory_short`).
        stage: The stage of the memory emergency mode, 0 for normal.
        job_cores: The cores the jobs may use now.
        web_first: The web wants more workers and the CPU is full: no job starts beside others.
        busy: The most requests open at the steward at once in the last second.
        short: Of those, the most short requests, whose answers did not flow yet.
        queue_seconds: How long requests have waited for a free worker without a pause.
        cpu_pressure: PSI "some" of the CPU, percent over 10 seconds.
        throttled: The share of the quota's periods the container was held back in.
        cpu_cores: The cores the whole container used in the last second; `None` when unknown.
        web_cores: The cores the web workers used in the last second.
        memory_used: Bytes in use, `None` when they cannot be read.
        memory_limit: The limit of the container or the machine.
        memory_pressure: PSI "some" of memory, percent over 60 seconds.
        caches_reclaimable: What the caches hold above their least: room they give back for a
            web worker or a job (platform/memory_regulator.py).
        steps: The steps since the start, by `up`, `down` and `renew`.
        renewals: The renewals since the start, by why: `lifetime` or `memory`.
        ups: The steps up since the start, by why: `queue`, `threads` or `cpu`.
        last: The last step: `change`, `reason` and `worker`.
    """

    decided: bool = False
    target: int = 0
    drain: list[str] = field(default_factory=list)
    most: int = 0
    ceiling: int = 0  # aquarium:part worker-limit
    cap: int = 0
    status: str = ""
    stage: int = 0
    job_cores: int = 0
    web_first: bool = False
    busy: int = 0
    short: int = 0
    queue_seconds: float = 0.0
    cpu_pressure: float = 0.0
    throttled: float = 0.0
    cpu_cores: float | None = None
    web_cores: float = 0.0
    memory_used: int | None = None
    memory_limit: int | None = None
    memory_pressure: float | None = None
    caches_reclaimable: int = 0
    steps: dict[str, int] = field(default_factory=dict)
    renewals: dict[str, int] = field(default_factory=dict)
    ups: dict[str, int] = field(default_factory=dict)
    last: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class MemoryState:
    """What the memory regulator decided and measured last (platform/memory_regulator.py).

    Attributes:
        generation: Counts up with every new budget; 0 until the first.
        budget: The budget per unit of each kind of cache, in bytes.
        need: `anon` and `shmem` of the container, `None` when they cannot be read.
        aim: The need the regulator aims at.
        reserve: What the stewards may hold at once, kept free (`steward_requests`).
        # aquarium:begin part rack-cache
        tmpfs: The size of the rack cache's tmpfs, its ceiling; `None` when unknown.
        rack_most: The most the rack cache may hold: half its tmpfs.
        # aquarium:end part rack-cache
        reclaimable: What the caches hold above their least.
        exhausted: Every cache holds its least and memory stays short.
        caches: By kind: `used`, `budget` (over every unit), `units`, `hits` and `misses` since
            the watcher started.
        other: The need without what the caches hold: the processes, the tmpfs, the stewards.
        steps: The changes since the start, by `grow` and `shrink`.
        freed: Bytes the steps down took from the caches since the start.
    """

    generation: int = 0
    budget: dict[str, int] = field(default_factory=dict)
    need: int | None = None
    aim: int = 0
    reserve: int = 0
    # aquarium:begin part rack-cache
    tmpfs: int | None = None
    rack_most: int = 0
    # aquarium:end part rack-cache
    reclaimable: int = 0
    exhausted: bool = False
    caches: dict[str, dict[str, int]] = field(default_factory=dict)
    other: int | None = None
    steps: dict[str, int] = field(default_factory=dict)
    freed: int = 0


@dataclass(slots=True)
class WatcherState:
    """One round of the watcher.

    Attributes:
        pid: The watcher's process ID.
        generation: Counts up with every recovery after a freeze; 1 from the start.
        recovering: Every registered process was ended after a freeze, and the database has not
            answered again yet.
        failed: The database froze too often within ten minutes; `serve` ends, Docker's restart
            policy takes over.
        watched: How many processes are registered now.
        killed: The processes the watcher ended lately, by process ID (as text), with why.
        ended: The registered processes that ended hard lately without the watcher, by process
            ID (as text): `memory` when the kernel's OOM killer ended it, `drained` when `serve`
            ended it after its drain, else `hard`.
        counts: What it counted since it started.
        capacity: What the capacity regulator decided last.
        memory: What the memory regulator decided last.
    """

    pid: int = 0
    generation: int = 1
    recovering: bool = False
    failed: bool = False
    watched: int = 0
    killed: dict[str, str] = field(default_factory=dict)
    ended: dict[str, str] = field(default_factory=dict)
    counts: WatcherCounts = field(default_factory=WatcherCounts)
    capacity: CapacityState = field(default_factory=CapacityState)
    memory: MemoryState = field(default_factory=MemoryState)

    def why_ended(self, pid: int) -> str | None:
        """Why the watcher ended a process; `None` when it did not."""
        return self.killed.get(str(pid))

    def excused(self, pid: int) -> bool:
        """Whether the watcher ended the process for no fault of the request it ran."""
        return self.why_ended(pid) in EXCUSED

    def out_of_memory(self, pid: int) -> bool:
        """Whether the kernel's OOM killer ended the process: memory ran short."""
        return self.ended.get(str(pid)) == MEMORY

    def judged(self, pid: int) -> bool:
        """Whether the watcher knows how the process ended: it ended it, or saw its hard end."""
        return str(pid) in self.killed or str(pid) in self.ended

    def write(self, path: Path) -> None:
        """Replaces the file atomically, so that a reader never sees half of it.

        Raises:
            OSError: The folder cannot be written.
        """
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(asdict(self), sort_keys=True), encoding="utf-8")
        temporary.replace(path)


def state_file(folder: Path) -> Path:
    """The state file in the watcher's folder."""
    return folder / STATE_FILE


def read_watcher_state(path: Path) -> WatcherState | None:
    """The state the watcher wrote last; `None` without one, or with a damaged one."""
    try:
        raw = parse_json(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(raw, dict):
        return None
    try:
        known = {k: v for k, v in raw.items() if k in WatcherState.__dataclass_fields__}
        known["counts"] = WatcherCounts(**_known(raw.get("counts"), WatcherCounts))
        capacity = CapacityState(**_known(raw.get("capacity"), CapacityState))
        known["capacity"] = capacity
        memory = MemoryState(**_known(raw.get("memory"), MemoryState))
        known["memory"] = memory
        state = WatcherState(**known)
    except TypeError:
        return None
    # JSON could bring any type; the readers rely on these.
    fits = (
        isinstance(raw.get("killed", {}), dict)
        and isinstance(raw.get("ended", {}), dict)
        and isinstance(raw.get("generation", 1), int)
        and isinstance(raw.get("pid", 0), int)
        and _fits(capacity)
        and _fits_memory(memory)
    )
    return state if fits else None


def _known(raw: object, kind: type) -> dict[str, Any]:  # Any (QUA-02): JSON, checked after
    """The fields of a dataclass a JSON object brings; none from anything else."""
    fields = kind.__dataclass_fields__  # type: ignore[attr-defined]  # `kind` is a dataclass, which `type` does not show
    return {k: v for k, v in raw.items() if k in fields} if isinstance(raw, dict) else {}


def _fits(capacity: CapacityState) -> bool:
    """Whether the regulator's decision has the types `serve` and the job slots act on."""
    return (
        isinstance(capacity.decided, bool)
        and all(
            isinstance(n, int) and not isinstance(n, bool)
            for n in (capacity.target, capacity.stage, capacity.job_cores, capacity.cap)
        )
        and isinstance(capacity.drain, list)
        and all(isinstance(name, str) for name in capacity.drain)
        and isinstance(capacity.web_first, bool)
    )


def _fits_memory(memory: MemoryState) -> bool:
    """Whether the budget has the types the processes act on."""
    return (
        isinstance(memory.generation, int)
        and not isinstance(memory.generation, bool)
        and isinstance(memory.budget, dict)
        and all(
            isinstance(kind, str) and isinstance(n, int) and not isinstance(n, bool) and n > 0
            for kind, n in memory.budget.items()
        )
    )


async def judged(
    path: Path,
    pids: Iterable[int],
    *,
    wait: float = JUDGE_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> WatcherState | None:
    """The watcher's state once it tells how each of the processes ended.

    A process the kernel's OOM killer ended ends before the watcher hears of it; a steward that
    read at once would take it for the request's fault. Without a watcher it does not wait; after
    `wait` it takes what the watcher wrote last.
    """
    wanted = list(pids)
    deadline = clock() + wait
    while True:
        state = read_watcher_state(path)
        if state is None or all(state.judged(pid) for pid in wanted) or clock() >= deadline:
            return state
        await asyncio.sleep(JUDGE_LOOK_SECONDS)
