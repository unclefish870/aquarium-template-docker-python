"""`/metrics` (LOG-13): the program's measurements as plain text, for administrators.

The text format is the one Prometheus reads (`# TYPE` lines, one sample per line), written by hand
without a metrics library. The counters of requests and SQLite waits come from the program database,
summed over every process (platform/metrics.py); the queue from the job table; cores, workers,
threads and the memory emergency mode from the state file of `serve` (CTR-15, CTR-16); what `/data`
holds is measured at each call (DAT-17). The load test (QUA-14) reads it. Names start with the
program's name, durations are in seconds.
"""

import re
from collections.abc import Iterator

from app.entrypoints.web.site import Site
from app.modules.jobs import QueueFigures
from app.platform import system
from app.platform.meter import Tally, labels
from app.platform.metrics import MetricStore
from app.platform.serve_state import ServeState, read_state, state_path

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

# What the counted series are called in /metrics, and what they measure.
_COUNTED = {
    "request": ("requests", "Requests answered, by URL pattern, method and status."),
    "sqlite_wait": ("sqlite_waits", "Write transactions and their wait for SQLite's write lock."),
}


def metrics_text(web: Site) -> str:
    """The whole text of `/metrics`.

    Raises:
        DatabaseError: The program database cannot be read.
    """
    prefix = re.sub(r"[^a-zA-Z0-9_]", "_", web.app.program.name)
    try:
        state = read_state(state_path(web.app.paths.data))
    except OSError, ValueError:
        state = None
    lines = [
        *_counted(prefix, web.parts.metrics.store),
        *_queue(prefix, web.parts.queue_figures()),
        *([] if state is None else _server(prefix, state)),
        *_data(prefix, system.part_sizes(web.app.paths.data)),
    ]
    return "\n".join(lines) + "\n"


def _counted(prefix: str, store: MetricStore) -> Iterator[str]:
    rows: dict[str, list[tuple[str, Tally]]] = {}
    for (name, series_labels), tally in store.read():
        rows.setdefault(name, []).append((series_labels, tally))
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
        ("cpu_quota_cores", "The cgroup CPU quota in cores.", _quota_cores(state.quota)),
        ("web_workers", "The web workers now.", state.workers),
        ("web_workers_by_cores", "The web workers the cores allow.", state.workers_by_cores),
        ("web_threads_limit", "The most threads per web worker.", state.threads_limit),
        ("web_threads", "The threads of all web workers now.", state.threads),
        ("memory_stage", "The stage of the memory emergency mode, 0 normal (CTR-16).", state.stage),
        ("memory_used_bytes", "Memory in use, without the page cache.", state.memory_used),
        ("memory_limit_bytes", "The memory limit of the container.", state.memory_limit),
        ("memory_pressure_percent", "PSI memory some, avg60.", state.memory_pressure),
    ]
    for name, description, value in values:
        if value is not None:
            yield from _header(f"{prefix}_{name}", "gauge", description)
            yield f"{prefix}_{name} {_number(value)}"


def _data(prefix: str, sizes: dict[str, int]) -> Iterator[str]:
    yield from _header(f"{prefix}_data_bytes", "gauge", "What /data holds, by entry (DAT-17).")
    yield from (
        f"{prefix}_data_bytes{{{labels(part=name)}}} {size}" for name, size in sizes.items()
    )


def _header(name: str, kind: str, description: str) -> Iterator[str]:
    yield f"# HELP {name} {description}"
    yield f"# TYPE {name} {kind}"


def _seconds(ms: float) -> str:
    return f"{ms / 1000:.6f}"


def _number(value: float) -> str:
    return str(value) if isinstance(value, int) else f"{value:.3f}"


def _quota_cores(quota: str | None) -> float | None:
    """`cpu.max` as cores, for example `"150000 100000"` → 1.5; `None` without a quota."""
    parts = (quota or "").split()
    if len(parts) != 2 or parts[0] == "max" or int(parts[1]) <= 0:  # noqa: PLR2004 - quota, period
        return None
    return int(parts[0]) / int(parts[1])
