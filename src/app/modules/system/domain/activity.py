"""The last day of the program, as the status page draws it (UI-13).

Once a minute the worker process measures the memory, the stage of the emergency mode, the jobs
and the requests; the job table tells how many jobs ended per hour and how. Both cover the last
24 hours and nothing older (DAT-17).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

# How far back the status page looks.
DAY = timedelta(hours=24)
# One measurement per minute: at most this many in the table.
SAMPLES_KEPT = 24 * 60


@dataclass(frozen=True, slots=True)
class Measurement:
    """What the worker process measures once a minute.

    Attributes:
        memory_used: Bytes in use, `None` when they cannot be read.
        memory_limit: The container's limit, or the machine's memory.
        memory_pressure: Percent of the last minute in which tasks waited for memory.
        stage: The stage of the memory emergency mode, 0 for normal, `None` without `serve`.
        jobs_running: Jobs whose process runs.
        jobs_waiting: Jobs in the queue.
        requests_total: Requests counted for `/metrics` so far, over all processes.
    """

    memory_used: int | None
    memory_limit: int | None
    memory_pressure: float | None
    stage: int | None
    jobs_running: int
    jobs_waiting: int
    requests_total: int


@dataclass(frozen=True, slots=True)
class ActivitySample:
    """One minute of the last day.

    Attributes:
        at: The start of the minute, UTC.
        memory_used: Bytes in use, `None` when they could not be read.
        memory_limit: The container's limit, or the machine's memory.
        memory_pressure: Percent of the minute in which tasks waited for memory.
        stage: The stage of the memory emergency mode, `None` without `serve`.
        jobs_running: Jobs whose process ran.
        jobs_waiting: Jobs in the queue.
        requests: Requests in this minute; `None` for the first minute after a gap.
    """

    at: datetime
    memory_used: int | None
    memory_limit: int | None
    memory_pressure: float | None
    stage: int | None
    jobs_running: int
    jobs_waiting: int
    requests: int | None


@dataclass(frozen=True, slots=True)
class ActivityList:
    """The measured minutes after a given one (`GET /api/v1/activity`).

    Attributes:
        samples: Oldest first; a minute without a measurement is missing, never invented.
        last: The last minute given, the `after` of the next call; when none followed, the
            `after` of this one; `None` while there is no measurement at all.
    """

    samples: tuple[ActivitySample, ...]
    last: datetime | None


@dataclass(frozen=True, slots=True)
class JobHour:
    """The jobs that ended in one hour, by how they ended.

    Attributes:
        hour: The start of the hour, UTC.
        finished: Ended without a failure.
        failed: Ended with a failed item or an exit code other than 0.
        stopped: Stopped by a user, a time limit or the queue.
    """

    hour: datetime
    finished: int = 0
    failed: int = 0
    stopped: int = 0


@dataclass(frozen=True, slots=True)
class LastDay:
    """The last 24 hours in a few figures, for `status` in a terminal.

    Attributes:
        minutes: Minutes with a measurement; fewer than 1440 while `serve` ran shorter.
        memory_peak: The highest share of the memory limit in use, in percent.
        stage_peak: The highest stage of the emergency mode.
        jobs_peak: The most jobs running at once.
        requests: The requests counted.
        jobs: The jobs that ended per hour, oldest first, 24 hours with the current one.
    """

    minutes: int
    memory_peak: float | None
    stage_peak: int | None
    jobs_peak: int
    requests: int
    jobs: tuple[JobHour, ...]


def minute_of(moment: datetime) -> datetime:
    """The start of the minute, UTC."""
    return moment.astimezone(UTC).replace(second=0, microsecond=0)


def hour_of(moment: datetime) -> datetime:
    """The start of the hour, UTC."""
    return minute_of(moment).replace(minute=0)


def hours(now: datetime, ended: Iterable[JobHour]) -> tuple[JobHour, ...]:
    """The 24 hours up to the current one, with the counted hours filled in and the rest zero."""
    counted = {entry.hour: entry for entry in ended}
    current = hour_of(now)
    starts = (current - timedelta(hours=back) for back in range(23, -1, -1))
    return tuple(counted.get(start, JobHour(start)) for start in starts)


def last_day(samples: Sequence[ActivitySample], jobs: tuple[JobHour, ...]) -> LastDay:
    """Sums up the last day's minutes and jobs."""
    shares = [
        100 * sample.memory_used / sample.memory_limit
        for sample in samples
        if sample.memory_used is not None and sample.memory_limit
    ]
    stages = [sample.stage for sample in samples if sample.stage is not None]
    return LastDay(
        minutes=len(samples),
        memory_peak=round(max(shares), 1) if shares else None,
        stage_peak=max(stages) if stages else None,
        jobs_peak=max((sample.jobs_running for sample in samples), default=0),
        requests=sum(sample.requests or 0 for sample in samples),
        jobs=jobs,
    )
