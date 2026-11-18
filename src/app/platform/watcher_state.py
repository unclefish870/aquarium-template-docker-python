"""The state file of the watcher: what it watches and what it ended, for the others (CTR-15).

The watcher (entrypoints/watcher.py) writes it at least every second into its folder of the run
folder. `serve` reads which of its children the watcher ended, to start them again at once instead
of after a pause, whether the watcher gave up after too many freezes, and what the capacity
regulator decided: how many web workers, which one to drain, the stage of the memory emergency mode
and the cores of the jobs (platform/regulator.py); the brokers read why a worker ended, so that a
request a freeze interrupted never counts as a poison request; `status` and `/metrics` read the
counts. It is gone while no watcher runs.
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from app.platform.files import parse_json

# Why the watcher ended a process.
FROZEN = "frozen"  # the database froze: every registered process ends
UNHEALTHY = "unhealthy"  # a web worker's Granian no longer answered over its socket
STUCK = "stuck"  # a request ran beyond its limit: the request's own fault
ORPHANED = "orphaned"  # a web worker whose Granian was killed lived on without it
RESTORING = "restoring"  # a restore switches the databases: every registered process ends
# The ends that are no fault of the request the process ran.
EXCUSED = frozenset({FROZEN, UNHEALTHY, ORPHANED, RESTORING})
STATE_FILE = "state.json"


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
        probe_failures: Heartbeats that failed, by check: `database` or `http`.
        complaints: Complaints of the brokers about requests that wait long.
    """

    hard_ends: int = 0
    crashes: int = 0
    freezes: int = 0
    recoveries: int = 0
    recovery_seconds: float = 0.0
    stuck: int = 0
    unhealthy: int = 0
    orphans: int = 0
    probe_failures: dict[str, int] = field(default_factory=dict)
    complaints: int = 0


@dataclass(slots=True)
class CapacityState:
    """What the capacity regulator decided and measured last (platform/regulator.py).

    Attributes:
        decided: It decided at least once; until then `serve` keeps the workers it started.
        target: The web workers that take requests.
        drain: The web workers `serve` drains and ends.
        most: The most web workers, one per usable core.
        cap: The most the emergency mode allows, 0 for none.
        status: What it does now (`steady`, `starting`, `draining`, `pausing`, `most`,
            `cpu_full`, `memory_short`).
        stage: The stage of the memory emergency mode, 0 for normal.
        job_cores: The cores the jobs may use now.
        web_first: The web wants more workers and the CPU is full: no job starts beside others.
        busy: The most requests open at the broker at once in the last second.
        queue_seconds: How long requests have waited for a free worker without a pause.
        cpu_pressure: PSI "some" of the CPU, percent over 10 seconds.
        throttled: The share of the quota's periods the container was held back in.
        web_cores: The cores the web workers used in the last second.
        memory_used: Bytes in use, `None` when they cannot be read.
        memory_limit: The limit of the container or the machine.
        memory_pressure: PSI "some" of memory, percent over 60 seconds.
        steps: The steps since the start, by `up`, `down` and `renew`.
        renewals: The renewals since the start, by why: `lifetime` or `memory`.
        last: The last step: `change`, `reason` and `worker`.
    """

    decided: bool = False
    target: int = 0
    drain: list[str] = field(default_factory=list)
    most: int = 0
    cap: int = 0
    status: str = ""
    stage: int = 0
    job_cores: int = 0
    web_first: bool = False
    busy: int = 0
    queue_seconds: float = 0.0
    cpu_pressure: float = 0.0
    throttled: float = 0.0
    web_cores: float = 0.0
    memory_used: int | None = None
    memory_limit: int | None = None
    memory_pressure: float | None = None
    steps: dict[str, int] = field(default_factory=dict)
    renewals: dict[str, int] = field(default_factory=dict)
    last: dict[str, str] = field(default_factory=dict)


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
        counts: What it counted since it started.
        capacity: What the capacity regulator decided last.
    """

    pid: int = 0
    generation: int = 1
    recovering: bool = False
    failed: bool = False
    watched: int = 0
    killed: dict[str, str] = field(default_factory=dict)
    counts: WatcherCounts = field(default_factory=WatcherCounts)
    capacity: CapacityState = field(default_factory=CapacityState)

    def why_ended(self, pid: int) -> str | None:
        """Why the watcher ended a process; `None` when it did not."""
        return self.killed.get(str(pid))

    def excused(self, pid: int) -> bool:
        """Whether the watcher ended the process for no fault of the request it ran."""
        return self.why_ended(pid) in EXCUSED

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
        state = WatcherState(**known)
    except TypeError:
        return None
    # JSON could bring any type; the readers rely on these.
    fits = (
        isinstance(raw.get("killed", {}), dict)
        and isinstance(raw.get("generation", 1), int)
        and isinstance(raw.get("pid", 0), int)
        and _fits(capacity)
    )
    return state if fits else None


def _known(raw: object, kind: type) -> dict[str, Any]:  # Any (QUA-02): JSON, checked after
    """The fields of a dataclass a JSON object brings; none from anything else."""
    fields = kind.__dataclass_fields__  # type: ignore[attr-defined]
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
