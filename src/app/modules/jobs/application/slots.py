"""Which waiting job runs next, and whether there is room for it (DAT-10).

Two pure decisions the executor makes whenever it looks for work:

- `fair_order`: the waiting jobs in the order they get a slot. Interactive work before
  schedules (a schedule that waited `SCHEDULE_PATIENCE` counts as interactive), then the
  priority from Django Tasks, then the share with the fewest running jobs, then the share that
  waited longest since its last start (round robin), then the oldest job. A share is an account,
  the terminal or the schedules; one share alone gets every slot.
- `admit`: whether the next job fits what the container offers now. Its demand is learned from
  earlier runs of its command (`Demand`); the offer is measured (`Supply`): the cores are those
  the web leaves now, and while the web wants more workers and the CPU is full, no job starts
  beside those that run (the web first, platform/regulator.py). An empty executor always starts
  the next job, except in stage 3 of the emergency mode, so that a job larger than the container
  still runs, alone.

The thresholds are constants, backed by the load test (QUA-14); there are no settings.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.modules.jobs.domain.job import QueuedJob

# A scheduled job that waited this long counts as interactive, so that it never starves.
SCHEDULE_PATIENCE = timedelta(minutes=15)
# Never more jobs at a time than this, whatever the container offers.
MAX_JOBS = 8
# A command without earlier runs is taken to need one core and this share of the memory limit.
UNKNOWN_CORES = 1.0
UNKNOWN_MEMORY_SHARE = 0.10
# A job that mostly waits still counts as this much of a core.
MIN_CORES = 0.1
# A new job starts only while memory stays below this share of the limit with it, the mark at
# which the emergency mode relaxes (CTR-16).
MEMORY_SHARE = 0.70
# Percentage of the last 10 seconds in which tasks of the container waited for a core or for I/O
# (PSI "some"); above it no further job starts.
CPU_PRESSURE = 25.0
IO_PRESSURE = 25.0
# The stages of the memory emergency mode that hold jobs back (CTR-16).
STAGE_ONE_AT_A_TIME = 1
STAGE_NO_JOBS = 3


@dataclass(frozen=True, slots=True)
class Demand:
    """What a command's job needs, learned from its earlier runs.

    Attributes:
        cores: Cores it keeps busy on average (CPU time divided by wall time).
        memory: Bytes of its largest process at the peak; `None` without earlier runs.
    """

    cores: float = UNKNOWN_CORES
    memory: int | None = None


@dataclass(frozen=True, slots=True)
class Supply:
    """What the container offers now.

    Attributes:
        cores: The cores the jobs may use: those of the container (affinity and quota, CTR-16,
            UI-02) the web does not use now, as the capacity regulator counts them.
        memory_used: Bytes in use (anon and shmem), less what the caches would give back; `None`
            when unknown.
        memory_limit: The container's limit, or the machine's memory; `None` when unknown.
        cpu_pressure: PSI "some" of the CPU, average of 10 seconds, in percent.
        io_pressure: PSI "some" of I/O, average of 10 seconds, in percent.
        stage: The stage of the memory emergency mode, 0 normal.
        web_first: The web wants more workers and the CPU is full.
        most_jobs: The most jobs at a time: `MAX_JOBS`, or less with `JOBS_MAX_PARALLEL`.
    """

    cores: int
    memory_used: int | None = None
    memory_limit: int | None = None
    cpu_pressure: float = 0.0
    io_pressure: float = 0.0
    stage: int = 0
    web_first: bool = False
    most_jobs: int = MAX_JOBS


@dataclass(frozen=True, slots=True)
class Load:
    """A job as the slots see it: its demand and whether it runs alone.

    Attributes:
        demand: What it needs.
        exclusive: It runs alone (`exclusive` in the catalog).
    """

    demand: Demand
    exclusive: bool = False


@dataclass(frozen=True, slots=True)
class Head:
    """The first waiting job of a share, and when that share last had a job started.

    Attributes:
        job: The job.
        last_start: When a job of its share started last; `None` if never.
    """

    job: QueuedJob
    last_start: datetime | None


def fair_order(
    heads: Iterable[Head], running: Iterable[QueuedJob], now: datetime
) -> tuple[QueuedJob, ...]:
    """The waiting jobs in the order they get the next slot.

    Args:
        heads: The first waiting job of each share.
        running: The jobs that run now.
        now: The current time, with time zone.

    Returns:
        The jobs, the one to start first at the front.
    """
    busy = Counter(job.share for job in running)
    never = datetime.min.replace(tzinfo=now.tzinfo)

    def key(head: Head) -> tuple[bool, int, int, datetime, int]:
        job = head.job
        created = job.created or now
        scheduled = job.way == "schedule" and now - created < SCHEDULE_PATIENCE
        return (scheduled, -job.priority, busy[job.share], head.last_start or never, job.id)

    return tuple(head.job for head in sorted(heads, key=key))


def admit(candidate: Load, running: Sequence[Load], supply: Supply) -> str | None:
    """Whether the job may start now; `None` if so, otherwise why it waits.

    Args:
        candidate: The job next in line.
        running: The jobs that run now.
        supply: What the container offers.

    Returns:
        `None`, or the reason: `emergency`, `exclusive`, `limit`, `web_first`, `cores`,
        `memory`, `cpu_pressure` or `io_pressure`.
    """
    if supply.stage >= STAGE_NO_JOBS:
        return "emergency"
    if not running:
        return None
    if supply.stage >= STAGE_ONE_AT_A_TIME:
        return "emergency"
    if candidate.exclusive or any(load.exclusive for load in running):
        return "exclusive"
    if len(running) >= min(MAX_JOBS, supply.most_jobs):
        return "limit"
    return _room(candidate, running, supply)


def _room(candidate: Load, running: Sequence[Load], supply: Supply) -> str | None:
    """Whether the web, the cores, the memory and the pressure leave room for one more job."""
    cores = sum(_cores(load.demand) for load in (*running, candidate))
    checks = (
        ("web_first", supply.web_first),
        ("cores", cores > supply.cores),
        ("memory", _memory_short(candidate.demand, supply)),
        ("cpu_pressure", supply.cpu_pressure >= CPU_PRESSURE),
        ("io_pressure", supply.io_pressure >= IO_PRESSURE),
    )
    return next((reason for reason, short in checks if short), None)


def _memory_short(demand: Demand, supply: Supply) -> bool:
    """Whether the job's peak would take memory above `MEMORY_SHARE` of the limit."""
    if not supply.memory_limit or supply.memory_used is None:
        return False
    memory = demand.memory
    if memory is None:
        memory = int(UNKNOWN_MEMORY_SHARE * supply.memory_limit)
    return supply.memory_used + memory > MEMORY_SHARE * supply.memory_limit


def learned(runs: Iterable[tuple[float, int, float]]) -> Demand:
    """A command's demand from its recent runs: the median of its cores, its largest peak.

    Args:
        runs: CPU seconds, peak bytes and wall seconds of each run.

    Returns:
        The demand; that of an unknown command without runs.
    """
    cores: list[float] = []
    memory = 0
    for cpu_seconds, max_rss, seconds in runs:
        cores.append(cpu_seconds / seconds if seconds > 0 else UNKNOWN_CORES)
        memory = max(memory, max_rss)
    if not cores:
        return Demand()
    cores.sort()
    middle = len(cores) // 2
    median = cores[middle] if len(cores) % 2 else (cores[middle - 1] + cores[middle]) / 2
    return Demand(max(MIN_CORES, median), memory or None)


def _cores(demand: Demand) -> float:
    return max(MIN_CORES, demand.cores)
