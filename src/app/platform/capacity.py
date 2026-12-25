"""What the container may use: cores for the web workers and the jobs, memory, pressure.

The usable cores are the CPU affinity and the cgroup quota, the smaller value, rounded up; a
hyperthread counts as a core. `serve` runs between 2 web workers and one per usable core, each with
up to 32 threads (UI-02); the capacity regulator in the watcher chooses the number by the load
(platform/regulator.py). These limits are constants, never settings. The job slots use the same
cores, the memory and the pressure of CPU and I/O. Everything is read from the container's own
cgroup, v2 and the older v1 of some NAS systems, so that the program sees what Docker gave it, not
the whole machine.

The memory used is what the container cannot give back: `anon` and `shmem` of its cgroup, so the
tmpfs of the rack cache and the database engine's files in `/dev/shm` count in full, the page cache
of files does not. The limit is the container's; a container without one has what it uses and what
the host has available (`MemAvailable`), at most the host's memory, so that the other services of
the host, such as those of a NAS, come first. The memory emergency mode (CTR-16) steps down when
memory runs short and the caches have nothing left to give (platform/memory_regulator.py), and back
up after lasting relief: stage 1 starts new jobs one at a time, stage 2 allows one web worker less
than run now, and one less with each further step (never below 2), stage 3 starts no new jobs.
`EmergencyMode` decides inside the regulator; `serve` acts.
"""

import math
import os
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

MIN_WORKERS = 2
# The threads of a web worker: the most requests it holds, long downloads and streams of events
# among them; the steward sends it one fewer, so that the watcher's `/health` always gets through.
THREADS = 32
THREADS_IDLE_SECONDS = 30
# The most short requests, whose answers do not flow yet, the steward sends one web worker at once:
# a worker runs Python one thread at a time, and more such requests only fight for it; the
# regulator adds a worker instead (platform/regulator.py).
SHORT_REQUESTS = 4
# The memory emergency mode, backed by the load test (QUA-14).
HIGH_SHARE = 0.85
LOW_SHARE = 0.70
# The percentage of time in the last 60 s that tasks waited for memory (PSI "some").
PRESSURE_HIGH = 10.0
HOLD_SECONDS = 60.0
RELIEF_SECONDS = 600.0
CHANGE_SECONDS = 600.0
LAST_STAGE = 3

CGROUP = Path("/sys/fs/cgroup")
_V1_CPU_FOLDERS = ("cpu", "cpu,cpuacct", "cpuacct,cpu")
PROC = Path("/proc")
MEMINFO = PROC / "meminfo"
PRESSURE = PROC / "pressure"
# cgroup v1 reports "no limit" as a number near the largest 64-bit value.
_V1_NO_LIMIT = 1 << 60
# The clock ticks of the CPU times in /proc.
_TICKS = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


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


def quota_cores(cpu_max: str | None) -> float | None:
    """The cgroup quota in cores, for example `"150000 100000"` → 1.5; `None` without a quota."""
    parts = (cpu_max or "").split()
    if len(parts) != 2 or parts[0] == "max" or int(parts[1]) <= 0:  # noqa: PLR2004 - quota, period
        return None
    return int(parts[0]) / int(parts[1])


def most_workers(cores: int) -> int:
    """The most web workers: one per usable core, and never fewer than the least, 2."""
    return max(MIN_WORKERS, cores)


def ceiling(text: str | None, *, least: int, most: int) -> int | None:
    """An optional cap from the environment (`WEB_MAX_WORKERS`, `JOBS_MAX_PARALLEL`).

    Empty or unset is no cap, `None`: the measurement alone decides. A number below `least` is
    `least`, one above `most` is `most`, both without a word: a cap only ever lowers the limit
    the program measured, and never below what it needs.

    Args:
        text: The variable's value, digits only (its pattern in settings.xml).
        least: The fewest it allows.
        most: The most the program would allow without it.
    """
    if not text:
        return None
    return max(least, min(most, int(text)))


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
    for folder in _V1_CPU_FOLDERS:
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
        pressure: Percentage of the last 60 seconds in which tasks waited for memory; 0 without PSI.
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

    Used is what the kernel cannot give back without the program: `anon` and `shmem` of
    `memory.stat` (the tmpfs and `/dev/shm` among it). The page cache of files does not count:
    SQLite and the backups fill it, and the kernel drops it when memory runs short. Without
    those fields, used is `memory.current` without the page cache the kernel drops at once
    (`inactive_file`). Without a limit of the container, the limit is what it uses and what the
    host has available, at most the host's memory (`_host_limit`).

    Returns:
        The reading, `None` when neither source can be read.
    """
    try:
        current = int((cgroup / "memory.current").read_text(encoding="ascii"))
        raw = (cgroup / "memory.max").read_text(encoding="ascii").strip()
    except OSError, ValueError:
        return _v1_memory(cgroup / "memory", meminfo)
    stat = cgroup / "memory.stat"
    anon, shmem = _stat_field(stat, "anon"), _stat_field(stat, "shmem")
    if anon is not None and shmem is not None:
        used = anon + shmem
    else:
        used = max(0, current - _inactive_file(stat))
    limit = _host_limit(used, meminfo) if raw == "max" else int(raw)
    return Memory(used, limit, _pressure(cgroup / "memory.pressure", "avg60") or 0.0)


def _v1_memory(folder: Path, meminfo: Path) -> Memory | None:
    """The memory of a cgroup v1 container; the machine's without a limit or without v1."""
    try:
        current = int((folder / "memory.usage_in_bytes").read_text(encoding="ascii"))
        limit = int((folder / "memory.limit_in_bytes").read_text(encoding="ascii"))
    except OSError, ValueError:
        return _machine_memory(meminfo)
    stat = folder / "memory.stat"
    rss, shmem = _stat_field(stat, "total_rss"), _stat_field(stat, "total_shmem")
    if rss is not None and shmem is not None:
        used = rss + shmem
    else:
        used = max(0, current - _inactive_file(stat, "total_inactive_file"))
    if limit >= _V1_NO_LIMIT:
        limit = _host_limit(used, meminfo) or limit
    return Memory(used, limit)


def read_oom_kills(cgroup: Path = CGROUP) -> int | None:
    """How many processes of the container the kernel's OOM killer ended since it started.

    `oom_kill` of `memory.events` (v2) or of `memory.oom_control` (v1) counts every process of
    the cgroup the kernel ended for want of memory, at the container's limit or the host's.

    Returns:
        The count, `None` when the kernel tells it nowhere.
    """
    count = _stat_field(cgroup / "memory.events", "oom_kill")
    if count is None:
        count = _stat_field(cgroup / "memory" / "memory.oom_control", "oom_kill")
    return count


def read_pressure(resource: str, cgroup: Path = CGROUP, machine: Path = PRESSURE) -> float:
    """Percentage of the last 10 seconds in which tasks waited for `cpu`, `io` or `memory`.

    PSI "some" of the container's cgroup (v2), else of the whole machine; 0 without PSI.
    """
    for path in (cgroup / f"{resource}.pressure", machine / resource):
        value = _pressure(path, "avg10")
        if value is not None:
            return value
    return 0.0


@dataclass(frozen=True, slots=True)
class Cpu:
    """One reading of the CPU.

    Attributes:
        pressure: Percentage of the last 10 seconds in which tasks waited for a core (PSI "some").
        periods: The quota's periods since the container started (`nr_periods`), 0 without one.
        throttled: In how many of them the quota held the container back (`nr_throttled`); it
            grows while the quota is used up.
        used: The CPU time of the whole container since it started, in seconds; `None` without
            a cgroup that counts it.
    """

    pressure: float
    periods: int = 0
    throttled: int = 0
    used: float | None = None


def read_cpu(cgroup: Path = CGROUP, machine: Path = PRESSURE) -> Cpu:
    """The pressure on the CPU, the quota's throttling and the CPU time used, cgroup v2 or v1."""
    pressure = read_pressure("cpu", cgroup, machine)
    used = _cpu_used(cgroup)
    for stat in (cgroup / "cpu.stat", *(cgroup / f / "cpu.stat" for f in _V1_CPU_FOLDERS)):
        throttled = _stat_field(stat, "nr_throttled")
        if throttled is not None:
            return Cpu(pressure, _stat_field(stat, "nr_periods") or 0, throttled, used)
    return Cpu(pressure, used=used)


def _cpu_used(cgroup: Path) -> float | None:
    """The container's CPU time in seconds: `usage_usec` of cgroup v2, `cpuacct.usage` of v1."""
    micro = _stat_field(cgroup / "cpu.stat", "usage_usec")
    if micro is not None:
        return micro / 1_000_000
    for folder in (*_V1_CPU_FOLDERS, "cpuacct"):
        try:
            return int((cgroup / folder / "cpuacct.usage").read_text(encoding="ascii")) / 1e9
        except OSError, ValueError:
            continue
    return None


def _stat_field(stat: Path, field: str) -> int | None:
    """One field of a file of lines `<name> <value>`; `None` without the file or the field."""
    try:
        for line in stat.read_text(encoding="ascii").splitlines():
            name, _, value = line.partition(" ")
            if name == field:
                return int(value)
    except OSError, ValueError:
        return None
    return None


@dataclass(frozen=True, slots=True)
class Usage:
    """What a process and every process below it use now.

    Attributes:
        rss: Resident memory in bytes, shared pages counted in each process: an upper bound.
        cpu_seconds: CPU time since each started, user and system.
    """

    rss: int
    cpu_seconds: float


def process_usage(pids: Iterable[int], proc: Path = PROC) -> Usage:
    """The memory and the CPU time of some processes together; one that ended counts nothing."""
    rss, ticks = 0, 0
    for pid in pids:
        folder = proc / str(pid)
        try:
            rss += _resident(folder / "status")
            fields = (folder / "stat").read_text(encoding="ascii").rsplit(")", 1)[-1].split()
            ticks += int(fields[11]) + int(fields[12])  # utime and stime, fields 14 and 15
        except OSError, IndexError, ValueError:
            continue
    return Usage(rss, ticks / _TICKS)


def _resident(status: Path) -> int:
    """`VmRSS` of a process's `status` in bytes; 0 for a kernel thread or a zombie."""
    for line in status.read_text(encoding="ascii").splitlines():
        words = line.split()
        if words[:1] == ["VmRSS:"] and len(words) >= 2:  # noqa: PLR2004 - name, number
            return int(words[1]) * 1024
    return 0


def _inactive_file(stat: Path, field: str = "inactive_file") -> int:
    try:
        for line in stat.read_text(encoding="ascii").splitlines():
            name, _, value = line.partition(" ")
            if name == field:
                return int(value)
    except OSError, ValueError:
        pass
    return 0


def memory_size(cgroup: Path = CGROUP, meminfo: Path = MEMINFO) -> int | None:
    """The memory the container has for good: its limit, or the host's memory without one.

    Unlike the limit of `read_memory`, it does not move with what the host has available; the
    system profile records it.

    Returns:
        The bytes, `None` when nothing can be read.
    """
    try:
        raw = (cgroup / "memory.max").read_text(encoding="ascii").strip()
    except OSError:
        raw = None
    if raw is None:
        try:
            limit = int((cgroup / "memory" / "memory.limit_in_bytes").read_text(encoding="ascii"))
        except OSError, ValueError:
            limit = _V1_NO_LIMIT
        raw = str(limit) if limit < _V1_NO_LIMIT else "max"
    if raw != "max":
        try:
            return int(raw)
        except ValueError:
            pass
    machine = _machine_memory(meminfo)
    return None if machine is None else machine.limit


def _host_limit(used: int, meminfo: Path) -> int:
    """The limit of a container without one: what it uses and what the host has available.

    At most the host's memory; 0 when the host's memory cannot be read.
    """
    machine = _machine_memory(meminfo)
    if machine is None:
        return 0
    available = machine.limit - machine.used
    return min(machine.limit, used + available)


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
        cap: The most web workers it allows, 0 for no cap of its own.
        reason: Why the stage changed, for the event; empty when it stayed.
    """

    stage: int
    cap: int
    reason: str = ""


@dataclass(frozen=True, slots=True)
class EmergencyMode:
    """The stages of the memory emergency mode (CTR-16), as an immutable state.

    Attributes:
        stage: The current stage.
        cap: The most web workers it allows, 0 while it allows as many as the regulator wants.
        short_since: Since when memory has been short, `None` while it is not.
        relief_since: Since when memory has been plentiful, `None` while it is not.
        changed_at: When the stage last changed.
    """

    stage: int = 0
    cap: int = 0
    short_since: float | None = None
    relief_since: float | None = None
    changed_at: float = -math.inf

    def observe(
        self, memory: Memory, now: float, workers: int, *, caches_exhausted: bool = True
    ) -> tuple[EmergencyMode, Decision]:
        """Takes one reading and returns the new state and what to do.

        A stage changes only after memory has been short for HOLD_SECONDS (or plentiful for
        RELIEF_SECONDS), one stage at a time, and at most once every CHANGE_SECONDS. Never fewer
        than MIN_WORKERS: while only that many run, stage 2 has no web worker to take, and stage
        1 steps down to 3 at once. Memory counts as short only while the caches have nothing
        left to give (platform/memory_regulator.py): they shrink first.

        Args:
            memory: The reading.
            now: Monotonic seconds.
            workers: The web workers that run now; stage 2 allows one less.
            caches_exhausted: Every cache holds its least and memory stays short.
        """
        high = memory.share >= HIGH_SHARE or memory.pressure >= PRESSURE_HIGH
        short = high and caches_exhausted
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
            return state, Decision(state.stage, state.cap)
        if short and state.short_since is not None and now - state.short_since >= HOLD_SECONDS:
            return state._step_down(now, workers)
        waited = state.relief_since is not None and now - state.relief_since >= RELIEF_SECONDS
        if plenty and self.stage and waited:
            return state._step_up(now)
        return state, Decision(state.stage, state.cap)

    def _step_down(self, now: float, workers: int) -> tuple[EmergencyMode, Decision]:
        base = min(self.cap or workers, workers)
        if self.stage == 0:
            stage, cap = 1, self.cap
        elif self.stage < LAST_STAGE and base > MIN_WORKERS:
            stage, cap = 2, base - 1
        elif self.stage < LAST_STAGE:
            stage, cap = LAST_STAGE, max(MIN_WORKERS, base)
        else:
            return self, Decision(self.stage, self.cap)
        state = replace(self, stage=stage, cap=cap, short_since=now, changed_at=now)
        return state, Decision(stage, cap, "memory_short")

    def _step_up(self, now: float) -> tuple[EmergencyMode, Decision]:
        """One stage back: from 3 jobs again one at a time, from 2 the cap lifted, then normal.

        The regulator adds web workers again only by the load, one at a time, and only while the
        memory has room for one more (platform/regulator.py).
        """
        if self.stage == LAST_STAGE:
            stage, cap = 2, self.cap
        elif self.stage == 2:  # noqa: PLR2004 - the stage of fewer web workers
            stage, cap = 1, 0
        else:
            stage, cap = 0, 0
        state = replace(self, stage=stage, cap=cap, relief_since=now, changed_at=now)
        return state, Decision(stage, cap, "memory_relieved")
