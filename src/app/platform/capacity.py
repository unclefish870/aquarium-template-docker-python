"""What the container may use: cores for the web workers and the jobs, memory, pressure.

`serve` measures the usable cores at every start (CPU affinity and the cgroup quota, the smaller
value, rounded up) and starts `max(2, min(cores, 4))` Granian workers, each with up to 32 threads
(UI-02). These limits are constants, never settings; a project raises MAX_WORKERS only when its load
test shows the benefit (ADR). The job slots use the same cores, the memory and the pressure of CPU
and I/O. Everything is read from the container's own cgroup, v2 and the older v1 of some NAS
systems, so that the program sees what Docker gave it, not the whole machine.

The memory emergency mode (CTR-16) steps down when memory runs short and back up after lasting
relief: stage 1 starts new jobs one at a time, stage 2 restarts Granian with one worker less (never
below 2), stage 3 starts no new jobs. `EmergencyMode` decides; `serve` measures and acts.
"""

import math
import os
from dataclasses import dataclass, replace
from pathlib import Path

MIN_WORKERS = 2
MAX_WORKERS = 4
THREADS = 32
THREADS_IDLE_SECONDS = 30
# The memory emergency mode, backed by the load test (QUA-14).
HIGH_SHARE = 0.85
LOW_SHARE = 0.70
PRESSURE_HIGH = 10.0  # percent of time in the last 60 s that tasks waited for memory (PSI "some")
HOLD_SECONDS = 60.0
RELIEF_SECONDS = 600.0
CHANGE_SECONDS = 600.0
LAST_STAGE = 3

CGROUP = Path("/sys/fs/cgroup")
PROC = Path("/proc")
MEMINFO = PROC / "meminfo"
PRESSURE = PROC / "pressure"
# cgroup v1 reports "no limit" as a number near the largest 64-bit value.
_V1_NO_LIMIT = 1 << 60


def usable_cores(affinity: int, cpu_max: str | None) -> int:
    """The cores the container may use: the affinity, lowered by a cgroup quota, rounded up.

    Args:
        affinity: The cores the process may run on (`os.process_cpu_count()`).
        cpu_max: The content of the cgroup file `cpu.max` (`"max 100000"` or `"150000 100000"`),
            `None` without one.

    Returns:
        At least 1.
    """
    cores = max(1, affinity)
    parts = (cpu_max or "").split()
    if len(parts) == 2 and parts[0] != "max" and int(parts[1]) > 0:  # noqa: PLR2004 - quota, period
        cores = min(cores, max(1, math.ceil(int(parts[0]) / int(parts[1]))))
    return cores


def web_workers(cores: int, maximum: int = MAX_WORKERS) -> int:
    """The number of Granian workers: the usable cores, at least 2, at most `maximum`."""
    return max(MIN_WORKERS, min(cores, maximum))


def measured_cores(cgroup: Path = CGROUP) -> tuple[int, str | None]:
    """The usable cores of this process and the cgroup quota it read, as `serve` logs them.

    The quota comes from cgroup v2 (`cpu.max`) or, on older hosts, from cgroup v1
    (`cpu.cfs_quota_us` and `cpu.cfs_period_us`), written as v2 writes it.
    """
    try:
        cpu_max: str | None = (cgroup / "cpu.max").read_text(encoding="ascii").strip()
    except OSError:
        cpu_max = _v1_quota(cgroup)
    return usable_cores(os.process_cpu_count() or 1, cpu_max), cpu_max


def _v1_quota(cgroup: Path) -> str | None:
    """The cgroup v1 quota as `"<quota> <period>"` or `"max <period>"`; `None` without one."""
    for folder in ("cpu", "cpu,cpuacct", "cpuacct,cpu"):
        try:
            quota = int((cgroup / folder / "cpu.cfs_quota_us").read_text(encoding="ascii"))
            period = int((cgroup / folder / "cpu.cfs_period_us").read_text(encoding="ascii"))
        except OSError, ValueError:
            continue
        return f"{'max' if quota < 0 else quota} {period}"
    return None


def web_threads(granian: int, proc: Path = PROC) -> int | None:
    """The threads of Granian's web workers now: the sum over the children of its process.

    Granian grows each worker's pool under load up to THREADS and shrinks it when idle, so the
    number shows how busy the web is.

    Args:
        granian: The process ID of Granian's main process.
        proc: The proc file system.

    Returns:
        The sum, `None` when no worker can be read (no /proc, or Granian has no workers yet).
    """
    total, found = 0, False
    try:
        folders = list(proc.iterdir())
    except OSError:
        return None
    for folder in folders:
        if not folder.name.isdigit():
            continue
        try:
            status = dict(
                line.split(":\t", 1)
                for line in (folder / "status").read_text(encoding="ascii").splitlines()
                if ":\t" in line
            )
            if int(status["PPid"]) != granian:
                continue
            total += int(status["Threads"])
        except OSError, KeyError, ValueError, UnicodeDecodeError:
            continue  # a process that ended meanwhile, or one we may not read
        found = True
    return total if found else None


@dataclass(frozen=True, slots=True)
class Memory:
    """One reading of the memory.

    Attributes:
        used: Bytes in use.
        limit: The limit of the container, or the machine's memory without one.
        pressure: Percent of the last 60 seconds in which tasks waited for memory; 0 without PSI.
    """

    used: int
    limit: int
    pressure: float = 0.0

    @property
    def share(self) -> float:
        """How much of the limit is used, 0 to 1."""
        return self.used / self.limit if self.limit else 0.0


def read_memory(cgroup: Path = CGROUP, meminfo: Path = MEMINFO) -> Memory | None:
    """Reads the container's memory from its cgroup, or the machine's from /proc/meminfo.

    The page cache the kernel can drop at once (`inactive_file`) does not count as used: SQLite
    and the backups fill it, and it would otherwise look like a shortage.

    Returns:
        The reading, `None` when neither source can be read.
    """
    try:
        used = int((cgroup / "memory.current").read_text(encoding="ascii"))
        raw = (cgroup / "memory.max").read_text(encoding="ascii").strip()
    except OSError, ValueError:
        return _v1_memory(cgroup / "memory", meminfo)
    if raw == "max":
        machine = _machine_memory(meminfo)
        limit = machine.limit if machine else 0
    else:
        limit = int(raw)
    used = max(0, used - _inactive_file(cgroup / "memory.stat"))
    return Memory(used, limit, _pressure(cgroup / "memory.pressure", "avg60") or 0.0)


def _v1_memory(folder: Path, meminfo: Path) -> Memory | None:
    """The memory of a cgroup v1 container; the machine's without a limit or without v1."""
    try:
        used = int((folder / "memory.usage_in_bytes").read_text(encoding="ascii"))
        limit = int((folder / "memory.limit_in_bytes").read_text(encoding="ascii"))
    except OSError, ValueError:
        return _machine_memory(meminfo)
    machine = _machine_memory(meminfo)
    if limit >= _V1_NO_LIMIT and machine is not None:
        limit = machine.limit
    used = max(0, used - _inactive_file(folder / "memory.stat", "total_inactive_file"))
    return Memory(used, limit)


def read_pressure(resource: str, cgroup: Path = CGROUP, machine: Path = PRESSURE) -> float:
    """Percent of the last 10 seconds in which tasks waited for `cpu`, `io` or `memory`.

    PSI "some" of the container's cgroup (v2), else of the whole machine; 0 without PSI.
    """
    for path in (cgroup / f"{resource}.pressure", machine / resource):
        value = _pressure(path, "avg10")
        if value is not None:
            return value
    return 0.0


def _inactive_file(stat: Path, field: str = "inactive_file") -> int:
    try:
        for line in stat.read_text(encoding="ascii").splitlines():
            name, _, value = line.partition(" ")
            if name == field:
                return int(value)
    except OSError, ValueError:
        pass
    return 0


def _machine_memory(meminfo: Path) -> Memory | None:
    try:
        fields = dict(
            line.split(":", 1) for line in meminfo.read_text(encoding="ascii").splitlines()
        )
        total = int(fields["MemTotal"].split()[0]) * 1024
        available = int(fields["MemAvailable"].split()[0]) * 1024
    except OSError, KeyError, ValueError:
        return None
    return Memory(total - available, total)


def _pressure(path: Path, average: str) -> float | None:
    """One average of the "some" line of a PSI file; `None` when it cannot be read."""
    try:
        line = path.read_text(encoding="ascii").splitlines()[0]
        return float(dict(part.split("=") for part in line.split()[1:])[average])
    except OSError, IndexError, KeyError, ValueError:
        return None


@dataclass(frozen=True, slots=True)
class Decision:
    """What the emergency mode wants now.

    Attributes:
        stage: 0 normal, 1 jobs one at a time, 2 fewer web workers, 3 no new jobs.
        workers: The number of Granian workers for this stage.
        reason: Why the stage changed, for the event; empty when it stayed.
    """

    stage: int
    workers: int
    reason: str = ""


@dataclass(frozen=True, slots=True)
class EmergencyMode:
    """The stages of the memory emergency mode (CTR-16), as an immutable state.

    Attributes:
        normal: The workers by cores, as `serve` started them.
        stage: The current stage.
        workers: The current number of workers.
        short_since: Since when memory has been short, `None` while it is not.
        relief_since: Since when memory has been plentiful, `None` while it is not.
        changed_at: When the stage last changed.
    """

    normal: int
    stage: int = 0
    workers: int = 0
    short_since: float | None = None
    relief_since: float | None = None
    changed_at: float = -math.inf

    def __post_init__(self) -> None:
        """Starts with the normal number of workers."""
        if not self.workers:
            object.__setattr__(self, "workers", self.normal)

    def observe(self, memory: Memory, now: float) -> tuple[EmergencyMode, Decision]:
        """Takes one reading and returns the new state and what to do.

        A stage changes only after memory has been short for HOLD_SECONDS (or plentiful for
        RELIEF_SECONDS), one stage at a time, and at most once every CHANGE_SECONDS. Never fewer
        than MIN_WORKERS.
        """
        short = memory.share >= HIGH_SHARE or memory.pressure >= PRESSURE_HIGH
        plenty = memory.share < LOW_SHARE and memory.pressure < PRESSURE_HIGH
        state = replace(
            self,
            short_since=(self.short_since if self.short_since is not None else now)
            if short
            else None,
            relief_since=(self.relief_since if self.relief_since is not None else now)
            if plenty
            else None,
        )
        if now - self.changed_at < CHANGE_SECONDS:
            return state, Decision(state.stage, state.workers)
        if short and state.short_since is not None and now - state.short_since >= HOLD_SECONDS:
            return state._step_down(now)
        waited = state.relief_since is not None and now - state.relief_since >= RELIEF_SECONDS
        if plenty and self.stage and waited:
            return state._step_up(now)
        return state, Decision(state.stage, state.workers)

    def _step_down(self, now: float) -> tuple[EmergencyMode, Decision]:
        if self.stage == 0:
            stage, workers = 1, self.workers
        elif self.workers > MIN_WORKERS:
            stage, workers = 2, self.workers - 1
        elif self.stage < LAST_STAGE:
            stage, workers = LAST_STAGE, self.workers
        else:
            return self, Decision(self.stage, self.workers)
        state = replace(self, stage=stage, workers=workers, short_since=now, changed_at=now)
        return state, Decision(stage, workers, "memory_short")

    def _step_up(self, now: float) -> tuple[EmergencyMode, Decision]:
        if self.stage == LAST_STAGE:
            stage, workers = (2 if self.workers < self.normal else 1), self.workers
        elif self.workers < self.normal:
            workers = self.workers + 1
            stage = 2 if workers < self.normal else 1
        else:
            stage, workers = 0, self.workers
        state = replace(self, stage=stage, workers=workers, relief_since=now, changed_at=now)
        return state, Decision(stage, workers, "memory_relieved")
