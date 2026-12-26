"""`/metrics` (LOG-13): the program's measurements as plain text, for administrators.

The text format is the one Prometheus reads (`# TYPE` lines, one sample per line), written by hand
without a metrics library. The counters of requests, SQLite commits and the like come from the core
database, summed over every process (platform/metrics.py); the queue from the job table; cores,
workers, threads and the memory emergency mode from the state file of `serve` (CTR-15, CTR-16); what
each steward sent again, held and gave up on from its counts, by way in (DAT-11,
entrypoints/web/steward.py); what the watcher found and ended, and what its capacity and memory
regulators decided (CTR-15, CTR-16, entrypoints/watcher.py); what `/config` holds is measured at
each call (DAT-17); the Core Web Vitals come from the browsers through `/api/v1/vitals`. The load
test (QUA-14) reads it. Names start with the program's name, durations are in seconds. The
connections to services outside the program, such as the external database, are probed at each call.
"""

import re
from collections.abc import Callable, Iterator

from app.entrypoints.web.site import Site
from app.entrypoints.web.steward_state import (
    MCP,  # aquarium:block external-access
    WEB,
    Counts,
    Places,
    every_place,
    read_counts,
    scribe_counts,  # aquarium:variant reef
    waiting_seconds,
)
from app.modules.jobs import QueueFigures
from app.modules.system import ConnectionStatus, ServerStatus
from app.platform import system
from app.platform.capacity import MIN_WORKERS, quota_cores

# aquarium:begin variant reef
from app.platform.document_writer import ScribeCounts, read_scribe_counts

# aquarium:end variant reef
from app.platform.memory_regulator import HALO
from app.platform.meter import Tally, labels, parsed_labels
from app.platform.serve_state import ServeState, read_state, state_path
from app.platform.watcher_state import (
    CapacityState,
    MemoryState,
    WatcherState,
    read_watcher_state,
    state_file,
)

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

# What the counted series are called in /metrics, and what they measure.
_COUNTED = {
    "request": ("requests", "Requests answered, by URL pattern, method and status."),
    "sqlite_commit": (
        "sqlite_commits",
        "Write transactions and their time from the start to the commit, tries included.",
    ),
    "sqlite_retry": (
        "sqlite_retries",
        "Tries of write transactions lost against other writers, and the time they cost.",
    ),
    # aquarium:begin part rack-cache
    "cache_wait": (
        "cache_waits",
        "Operations of the rack cache that waited for a locked shard, and their time.",
    ),
    "cache_refused": (
        "cache_refused",
        "Entries of the rack cache the program never wrote, refused and removed (DAT-18).",
    ),
    # aquarium:end part rack-cache
}


def metrics_text(web: Site) -> str:
    """The whole text of `/metrics`.

    Raises:
        DatabaseError: The core database cannot be read.
    """
    prefix = re.sub(r"[^a-zA-Z0-9_]", "_", web.app.program.name)
    try:
        state = read_state(state_path(web.app.paths.config))
    except OSError, ValueError:
        state = None
    rows: dict[str, list[tuple[str, Tally]]] = {}
    for (name, series_labels), tally in web.parts.metrics.store.read():
        rows.setdefault(name, []).append((series_labels, tally))
    lines = [
        *_counted(prefix, rows),
        *_vitals(prefix, rows.get("web_vital", [])),
        *_queue(prefix, web.parts.queue_figures()),
        *([] if state is None else _server(prefix, state)),
        *_steward(prefix, every_place(web.app.paths)),
        *_watcher(prefix, read_watcher_state(state_file(web.app.paths.watcher))),
        *_scribe(prefix, read_scribe_counts(scribe_counts(web.app.paths))),  # aquarium:variant reef
        *_config(prefix, system.part_sizes(web.app.paths.config)),
        *_operation(prefix, None if web.parts.server is None else web.parts.server()),
        *_connections(prefix, web.parts.connections()),
    ]
    return "\n".join(lines) + "\n"


def _counted(prefix: str, rows: dict[str, list[tuple[str, Tally]]]) -> Iterator[str]:
    for name, (metric, description) in _COUNTED.items():
        series = rows.get(name, [])
        base = f"{prefix}_{metric}"
        yield from _header(f"{base}_total", "counter", description)
        yield from (f"{base}_total{{{found}}} {tally.count}" for found, tally in series)
        yield from _header(f"{base}_seconds_total", "counter", f"Seconds together. {description}")
        yield from (
            f"{base}_seconds_total{{{found}}} {_seconds(tally.total_ms)}" for found, tally in series
        )
        yield from _header(
            f"{base}_seconds_max", "gauge", f"The longest, in seconds. {description}"
        )
        yield from (
            f"{base}_seconds_max{{{found}}} {_seconds(tally.max_ms)}" for found, tally in series
        )


def _vitals(prefix: str, series: list[tuple[str, Tally]]) -> Iterator[str]:
    """The web vitals in their own units: seconds, and the layout shift score as it is."""
    values = [(found, tally, _vital_scale(found)) for found, tally in series]
    base = f"{prefix}_web_vitals"
    what = "Core Web Vitals the browsers measured, by metric and rating"
    yield from _header(f"{base}_total", "counter", f"{what}.")
    yield from (f"{base}_total{{{found}}} {tally.count}" for found, tally, _ in values)
    yield from _header(
        f"{base}_value_total", "counter", f"Values together: seconds, CLS its score. {what}."
    )
    yield from (
        f"{base}_value_total{{{found}}} {tally.total_ms * scale:.6f}"
        for found, tally, scale in values
    )
    yield from _header(f"{base}_value_max", "gauge", f"The largest value. {what}.")
    yield from (
        f"{base}_value_max{{{found}}} {tally.max_ms * scale:.6f}" for found, tally, scale in values
    )


def _vital_scale(series_labels: str) -> float:
    """What turns a counted value into the unit of /metrics: CLS has no unit, the rest is ms."""
    return 1.0 if parsed_labels(series_labels).get("name") == "CLS" else 0.001


def _queue(prefix: str, figures: QueueFigures) -> Iterator[str]:
    yield from _header(f"{prefix}_jobs", "gauge", "Jobs waiting in the queue and running now.")
    yield f'{prefix}_jobs{{state="waiting"}} {figures.waiting}'
    yield f'{prefix}_jobs{{state="running"}} {figures.running}'
    runs = [(labels(command=run.command), run) for run in figures.runs]
    yield from _header(f"{prefix}_job_runs", "gauge", "Finished runs in the job table, by command.")
    yield from (f"{prefix}_job_runs{{{found}}} {run.count}" for found, run in runs)
    yield from _header(f"{prefix}_job_run_seconds", "gauge", "Their wall time together.")
    yield from (f"{prefix}_job_run_seconds{{{found}}} {run.seconds:.3f}" for found, run in runs)
    yield from _header(f"{prefix}_job_run_seconds_max", "gauge", "The longest run.")
    yield from (f"{prefix}_job_run_seconds_max{{{found}}} {run.longest:.3f}" for found, run in runs)


def _server(prefix: str, state: ServeState) -> Iterator[str]:
    values: list[tuple[str, str, float | None]] = [
        ("cores", "The usable cores, measured at the start (UI-02).", state.cores),
        ("cpu_quota_cores", "The cgroup CPU quota in cores.", quota_cores(state.quota)),
        ("web_workers", "The web workers that take requests now.", state.workers),
        ("web_workers_min", "The fewest web workers.", MIN_WORKERS),
        (
            "web_workers_by_cores",
            "The most web workers: one per usable core.",
            state.workers_by_cores,
        ),
        ("web_workers_draining", "The web workers being drained now.", len(state.draining)),
        ("web_threads_limit", "The most threads per web worker.", state.threads_limit),
        ("web_threads", "The threads of all web workers now.", state.threads),
        ("memory_stage", "The stage of the memory emergency mode, 0 normal (CTR-16).", state.stage),
        ("job_cores", "The cores the web leaves the jobs now.", state.job_cores or None),
        (
            "web_first",
            "1 while the web wants more workers and the CPU is full.",
            int(state.web_first),
        ),
        ("memory_used_bytes", "Memory in use: anon and shmem.", state.memory_used),
        ("memory_limit_bytes", "The memory limit of the container.", state.memory_limit),
        ("memory_pressure_percent", "PSI memory some, avg60.", state.memory_pressure),
    ]
    for name, description, value in values:
        if value is not None:
            yield from _header(f"{prefix}_{name}", "gauge", description)
            yield f"{prefix}_{name} {_number(value)}"
    limits = [
        (WEB, state.steward_requests),
        (MCP, state.mcp_steward_requests),  # aquarium:block external-access
    ]
    limits = [(door, value) for door, value in limits if value]
    if limits:
        limit = f"{prefix}_steward_requests_limit"
        yield from _header(
            limit, "gauge", "The most requests a steward holds at once, by the memory."
        )
        yield from (f"{limit}{{{labels(door=door)}}} {value}" for door, value in limits)


def _steward(prefix: str, places: tuple[Places, ...]) -> Iterator[str]:
    """What each steward counted since it started, by way in (`door`); none that does not run."""
    counted = [(place, counts) for place in places if (counts := read_counts(place.counts))]
    if not counted:
        return
    totals: list[tuple[str, str, Callable[[Counts], float]]] = [
        ("steward_requests_total", "Requests the steward took.", lambda c: c.requests),
        ("steward_resent_total", "Requests it sent more than once (DAT-11).", lambda c: c.resent),
        ("steward_held_total", "Requests that waited for a worker.", lambda c: c.held),
        ("steward_gave_up_total", "Requests answered 503 after a minute.", lambda c: c.gave_up),
        ("steward_poison_total", "Requests that ended a worker twice.", lambda c: c.poison),
        (
            "steward_too_large_total",
            "Requests refused with 413 (over 8 MiB).",
            lambda c: c.too_large,
        ),
        ("steward_resumed_total", "Answers it continued on another worker.", lambda c: c.resumed),
        (
            "steward_wait_seconds_total",
            "Time requests waited in the steward.",
            lambda c: c.wait_seconds,
        ),
        ("steward_waited_total", "Requests that wait time is about.", lambda c: c.waited),
        ("steward_answered_total", "Answers that began.", lambda c: c.answered),
        (
            "steward_answer_seconds_total",
            "Time from taking a request to the start of its answer.",
            lambda c: c.answer_seconds,
        ),
    ]
    for name, description, value_of in totals:
        yield from _header(f"{prefix}_{name}", "counter", description)
        for place, counts in counted:
            yield f"{prefix}_{name}{{{labels(door=place.role)}}} {_number(value_of(counts))}"
    lost = f"{prefix}_steward_lost_total"
    yield from _header(lost, "counter", "Tries that brought no answer, by why.")
    for place, counts in counted:
        yield from (
            f"{lost}{{{labels(door=place.role, why=why)}}} {n}"
            for why, n in sorted(counts.lost.items())
        )
    workers = f"{prefix}_steward_workers"
    yield from _header(workers, "gauge", "The workers it sends to now.")
    yield from (f"{workers}{{{labels(door=p.role)}}} {c.workers}" for p, c in counted)
    waiting = f"{prefix}_steward_waiting_seconds"
    yield from _header(waiting, "gauge", "The longest wait now.")
    for place, _counts in counted:
        seconds = waiting_seconds(place.complaint)
        yield f"{waiting}{{{labels(door=place.role)}}} {_number(seconds)}"
    queue = f"{prefix}_steward_queue_seconds"
    yield from _header(queue, "gauge", "How long requests have waited for a free worker.")
    yield from (f"{queue}{{{labels(door=p.role)}}} {_number(c.queue_seconds)}" for p, c in counted)
    busy = f"{prefix}_steward_busy"
    yield from _header(busy, "gauge", "The most requests open at once in the last second.")
    yield from (f"{busy}{{{labels(door=p.role)}}} {c.busy}" for p, c in counted)
    short = f"{prefix}_steward_short_busy"
    yield from _header(short, "gauge", "Of those, the most whose answers did not flow yet.")
    yield from (f"{short}{{{labels(door=p.role)}}} {c.short_busy}" for p, c in counted)
    outside = f"{prefix}_steward_outside"
    yield from _header(
        outside, "gauge", "Threads of the workers that wait outside the program now."
    )
    yield from (f"{outside}{{{labels(door=p.role)}}} {sum(c.outside.values())}" for p, c in counted)


def _watcher(prefix: str, state: WatcherState | None) -> Iterator[str]:
    """What the watcher counted since it started (CTR-15); nothing while none runs."""
    if state is None:
        return
    counts = state.counts
    gauges: list[tuple[str, str, float]] = [
        ("watcher_processes", "Processes with a database the watcher watches now.", state.watched),
        ("watcher_generation", "Counts up with every recovery after a freeze.", state.generation),
        (
            "watcher_recovering",
            "1 while the database has not answered after a freeze.",
            int(state.recovering),
        ),
        ("watcher_recovery_seconds", "How long the last recovery took.", counts.recovery_seconds),
    ]
    for name, description, value in gauges:
        yield from _header(f"{prefix}_{name}", "gauge", description)
        yield f"{prefix}_{name} {_number(value)}"
    totals: list[tuple[str, str, int]] = [
        ("watcher_hard_ends_total", "Processes that ended without a clean exit.", counts.hard_ends),
        (
            "watcher_crashes_total",
            "Of those, the ones that left the stacks of a crash.",
            counts.crashes,
        ),
        (
            "watcher_freezes_total",
            "Times the database did not answer the probe in time.",
            counts.freezes,
        ),
        ("watcher_recoveries_total", "Times it answered again after a freeze.", counts.recoveries),
        (
            "watcher_stuck_total",
            "Requests that ran beyond their limit; their process ended.",
            counts.stuck,
        ),
        (
            "watcher_unhealthy_total",
            "Granian instances ended because they answered no more.",
            counts.unhealthy,
        ),
        (
            "watcher_orphans_total",
            "Web workers ended because their Granian was gone.",
            counts.orphans,
        ),
        (
            "watcher_expired_total",
            "Web workers ended after their longest life.",
            counts.expired,
        ),
        (
            "watcher_complaints_total",
            "Complaints of the stewards about long waits.",
            counts.complaints,
        ),
    ]
    for name, description, value in totals:
        yield from _header(f"{prefix}_{name}", "counter", description)
        yield f"{prefix}_{name} {value}"
    failures = f"{prefix}_watcher_probe_failures_total"
    yield from _header(failures, "counter", "Heartbeats that failed, by check.")
    yield from (
        f"{failures}{{{labels(check=check)}}} {n}"
        for check, n in sorted(counts.probe_failures.items())
    )
    yield from _regulator(prefix, state.capacity)
    yield from _memory(prefix, state.memory)


def _memory(prefix: str, memory: MemoryState) -> Iterator[str]:
    """What the memory regulator decided and measured (platform/memory_regulator.py)."""
    if memory.need is None:
        return
    gauges: list[tuple[str, str, float | None]] = [
        ("memory_budget_generation", "Counts up with every new budget.", memory.generation),
        ("memory_aim_bytes", "The need the memory regulator aims at.", memory.aim),
        ("memory_reserve_bytes", "Kept free for the web's steward.", memory.reserve),
        # aquarium:begin part rack-cache
        ("cache_tmpfs_bytes", "The tmpfs of the rack cache: its ceiling.", memory.tmpfs),
        ("cache_rack_most_bytes", "The most the rack cache may hold.", memory.rack_most),
        # aquarium:end part rack-cache
        (
            "memory_reclaimable_bytes",
            "What the caches hold above their least.",
            memory.reclaimable,
        ),
        ("memory_caches_exhausted", "1 while every cache holds its least.", int(memory.exhausted)),
        ("memory_other_bytes", "The need without what the caches hold.", memory.other),
    ]
    for name, description, value in gauges:
        if value is not None:
            yield from _header(f"{prefix}_{name}", "gauge", description)
            yield f"{prefix}_{name} {_number(value)}"
    per_kind: list[tuple[str, str, str, str]] = [
        ("memory_cache_bytes", "gauge", "What each kind of cache holds.", "used"),
        ("memory_cache_budget_bytes", "gauge", "The budget of each kind, all units.", "budget"),
        ("memory_cache_units", "gauge", "Processes or connections that hold one.", "units"),
        ("memory_cache_hits_total", "counter", "Hits of each kind of cache.", "hits"),
        ("memory_cache_misses_total", "counter", "Misses of each kind of cache.", "misses"),
    ]
    for name, kind, description, field in per_kind:
        yield from _header(f"{prefix}_{name}", kind, description)
        yield from (
            f"{prefix}_{name}{{{_cache_labels(cache)}}} {values.get(field, 0)}"
            for cache, values in sorted(memory.caches.items())
        )
    steps = f"{prefix}_memory_budget_steps_total"
    yield from _header(steps, "counter", "Changes of the budget, by change: grow, shrink.")
    yield from (
        f"{steps}{{{labels(change=change)}}} {memory.steps.get(change, 0)}"
        for change in ("grow", "shrink")
    )
    freed = f"{prefix}_memory_freed_bytes_total"
    yield from _header(freed, "counter", "Bytes the steps down took from the caches.")
    yield f"{freed} {memory.freed}"


# aquarium:begin variant reef
def _scribe(prefix: str, counts: ScribeCounts | None) -> Iterator[str]:
    """What the scribe of the documents counted since it started (DAT-07); nothing without one."""
    if counts is None:
        return
    gauges: list[tuple[str, str, float]] = [
        ("scribe_queue", "Changes of documents waiting for their write.", counts.queue),
        ("scribe_last_bundle", "Changes in the last bundle.", counts.last_bundle),
        ("scribe_largest_bundle", "Changes in the largest bundle.", counts.largest_bundle),
        ("scribe_last_write_seconds", "The last write of a file.", counts.last_write_seconds),
    ]
    for name, description, value in gauges:
        yield from _header(f"{prefix}_{name}", "gauge", description)
        yield f"{prefix}_{name} {_number(value)}"
    totals: list[tuple[str, str, float]] = [
        ("scribe_changes_total", "Changes of documents taken.", counts.changes),
        ("scribe_bundles_total", "Bundles written.", counts.bundles),
        ("scribe_writes_total", "Files written.", counts.writes),
        (
            "scribe_failed_total",
            "Changes not written: a file damaged or unwritable.",
            counts.failed,
        ),
        ("scribe_write_seconds_total", "Time spent writing files.", counts.write_seconds),
    ]
    for name, description, value in totals:
        yield from _header(f"{prefix}_{name}", "counter", description)
        yield f"{prefix}_{name} {_number(value)}"


# aquarium:end variant reef
def _regulator(prefix: str, capacity: CapacityState) -> Iterator[str]:
    """What the capacity regulator decided and measured (platform/regulator.py)."""
    if not capacity.decided:
        return
    gauges: list[tuple[str, str, float]] = [
        ("regulator_target", "The web workers the regulator wants.", capacity.target),
        ("regulator_cap", "The most the emergency mode allows, 0 for none.", capacity.cap),
        ("cpu_pressure_percent", "PSI cpu some, avg10.", capacity.cpu_pressure),
        ("cpu_throttled_share", "Share of the quota's periods throttled.", capacity.throttled),
        (
            "web_cores_used",
            "The cores the web workers used in the last second.",
            capacity.web_cores,
        ),
    ]
    if capacity.cpu_cores is not None:
        gauges.append(
            (
                "cpu_cores_used",
                "The cores the whole container used in the last second.",
                capacity.cpu_cores,
            )
        )
    for name, description, value in gauges:
        yield from _header(f"{prefix}_{name}", "gauge", description)
        yield f"{prefix}_{name} {_number(value)}"
    status = f"{prefix}_regulator_status"
    yield from _header(status, "gauge", "What the regulator does now: 1 for its status.")
    yield f"{status}{{{labels(status=capacity.status)}}} 1"
    steps = f"{prefix}_regulator_steps_total"
    yield from _header(steps, "counter", "Steps of the regulator, by change: up, down, renew.")
    yield from (
        f"{steps}{{{labels(change=change)}}} {capacity.steps.get(change, 0)}"
        for change in ("up", "down", "renew")
    )
    renewals = f"{prefix}_regulator_renewals_total"
    yield from _header(renewals, "counter", "Web workers renewed, by why: lifetime, memory.")
    yield from (
        f"{renewals}{{{labels(why=why)}}} {capacity.renewals.get(why, 0)}"
        for why in ("lifetime", "memory")
    )
    ups = f"{prefix}_regulator_ups_total"
    yield from _header(ups, "counter", "Web workers added, by why: queue, threads, cpu.")
    yield from (
        f"{ups}{{{labels(why=why)}}} {capacity.ups.get(why, 0)}"
        for why in ("queue", "threads", "cpu")
    )


def _operation(prefix: str, server: ServerStatus | None) -> Iterator[str]:
    """The caps of the environment, `/dev/shm` and the caches (CTR-16)."""
    if server is None:
        return
    values: list[tuple[str, str, float | None]] = [
        (
            "web_workers_most",
            "The most web workers the regulator starts: one per core, or fewer with a cap.",
            server.workers_most,
        ),
        # aquarium:begin part worker-limit
        ("web_workers_ceiling", "The cap of WEB_MAX_WORKERS.", server.workers_ceiling),
        # aquarium:end part worker-limit
        ("jobs_most", "The most jobs at a time: 8, or JOBS_MAX_PARALLEL.", server.jobs_most),
        ("jobs_ceiling", "The cap of JOBS_MAX_PARALLEL.", server.jobs_ceiling),
        ("shm_bytes", "The size of /dev/shm, where the database engine maps.", server.shm_size),
        ("shm_used_bytes", "What the database engine's files take of it.", server.shm_used),
        # aquarium:begin part rack-cache
        ("cache_rack_entries", "The entries of the rack cache.", server.cache_entries),
        # aquarium:end part rack-cache
    ]
    for name, description, value in values:
        if value is not None:
            yield from _header(f"{prefix}_{name}", "gauge", description)
            yield f"{prefix}_{name} {_number(value)}"


def _config(prefix: str, sizes: dict[str, int]) -> Iterator[str]:
    yield from _header(f"{prefix}_config_bytes", "gauge", "What /config holds, by entry (DAT-17).")
    yield from (
        f"{prefix}_config_bytes{{{labels(part=name)}}} {size}" for name, size in sizes.items()
    )


def _connections(prefix: str, connections: tuple[ConnectionStatus, ...]) -> Iterator[str]:
    configured = [c for c in connections if c.configured and c.reachable is not None]
    if not configured:
        return
    up = f"{prefix}_connection_up"
    yield from _header(up, "gauge", "A service outside the program answers (1) or not (0).")
    yield from (f"{up}{{{labels(name=c.name)}}} {1 if c.reachable else 0}" for c in configured)
    answered = [c for c in configured if c.reachable and c.seconds is not None]
    seconds = f"{prefix}_connection_seconds"
    yield from _header(seconds, "gauge", "How long connecting to it and its answer took.")
    yield from (f"{seconds}{{{labels(name=c.name)}}} {c.seconds:.6f}" for c in answered)


def _cache_labels(cache: str) -> str:
    """A kind of cache, and its level of Halo where it is one (DAT-18)."""
    return labels(cache=cache, halo=HALO[cache]) if cache in HALO else labels(cache=cache)


def _header(name: str, kind: str, description: str) -> Iterator[str]:
    yield f"# HELP {name} {description}"
    yield f"# TYPE {name} {kind}"


def _seconds(ms: float) -> str:
    return f"{ms / 1000:.6f}"


def _number(value: float) -> str:
    return str(value) if isinstance(value, int) else f"{value:.3f}"
