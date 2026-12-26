"""What `/metrics` shows of the watcher, its regulator and the variant's services (LOG-13)."""

from app.entrypoints.web.metrics import (
    _operation,
    _scribe,  # aquarium:variant reef
    _server,
    _watcher,
)
from app.modules.system import ServerStatus
from app.platform.document_writer import ScribeCounts  # aquarium:variant reef
from app.platform.serve_state import ServeState
from app.platform.watcher_state import CapacityState, MemoryState, WatcherCounts, WatcherState


def test_the_watchers_counts_are_gauges_and_counters_by_check() -> None:
    state = WatcherState(
        pid=9,
        generation=3,
        recovering=True,
        watched=7,
        counts=WatcherCounts(
            hard_ends=4,
            freezes=2,
            recoveries=1,
            recovery_seconds=2.5,
            stuck=1,
            probe_failures={"http": 3, "database": 2},
        ),
    )
    lines = list(_watcher("myprog", state))
    samples = dict(line.rsplit(" ", 1) for line in lines if not line.startswith("#"))
    assert samples["myprog_watcher_processes"] == "7"
    assert samples["myprog_watcher_generation"] == "3"
    assert samples["myprog_watcher_recovering"] == "1"
    assert samples["myprog_watcher_recovery_seconds"] == "2.500"
    assert samples["myprog_watcher_hard_ends_total"] == "4"
    assert samples["myprog_watcher_freezes_total"] == "2"
    assert samples["myprog_watcher_stuck_total"] == "1"
    assert samples['myprog_watcher_probe_failures_total{check="database"}'] == "2"
    assert samples['myprog_watcher_probe_failures_total{check="http"}'] == "3"
    assert "# TYPE myprog_watcher_freezes_total counter" in lines


def test_without_a_watcher_there_is_nothing_of_it() -> None:
    assert list(_watcher("myprog", None)) == []


def test_the_regulator_shows_its_target_status_steps_and_the_cpu() -> None:
    state = WatcherState(
        pid=9,
        capacity=CapacityState(
            decided=True,
            target=3,
            status="cpu_full",
            cpu_pressure=42.5,
            throttled=0.25,
            web_cores=2.5,
            cpu_cores=3.25,
            steps={"up": 4, "down": 1},
            renewals={"lifetime": 1},
            ups={"threads": 1, "cpu": 3},
        ),
    )
    samples = dict(
        line.rsplit(" ", 1) for line in _watcher("myprog", state) if not line.startswith("#")
    )
    assert samples["myprog_regulator_target"] == "3"
    assert samples['myprog_regulator_status{status="cpu_full"}'] == "1"
    assert samples["myprog_cpu_pressure_percent"] == "42.500"
    assert samples["myprog_cpu_throttled_share"] == "0.250"
    assert samples['myprog_regulator_steps_total{change="up"}'] == "4"
    assert samples['myprog_regulator_steps_total{change="renew"}'] == "0"
    assert samples['myprog_regulator_renewals_total{why="lifetime"}'] == "1"
    assert samples['myprog_regulator_renewals_total{why="memory"}'] == "0"
    assert samples["myprog_cpu_cores_used"] == "3.250"
    assert samples['myprog_regulator_ups_total{why="cpu"}'] == "3"
    assert samples['myprog_regulator_ups_total{why="queue"}'] == "0"


def test_before_the_regulator_decided_there_is_nothing_of_it() -> None:
    lines = list(_watcher("myprog", WatcherState(pid=9)))
    assert not [line for line in lines if "regulator" in line]


# aquarium:begin variant reef
def test_the_scribes_queue_bundles_and_writes() -> None:
    counts = ScribeCounts(
        queue=2, changes=40, bundles=12, writes=15, failed=1, last_bundle=3, largest_bundle=9,
        write_seconds=0.75, last_write_seconds=0.004,
    )  # fmt: skip
    lines = list(_scribe("myprog", counts))
    samples = dict(line.rsplit(" ", 1) for line in lines if not line.startswith("#"))
    assert samples["myprog_scribe_queue"] == "2"
    assert samples["myprog_scribe_largest_bundle"] == "9"
    assert samples["myprog_scribe_last_write_seconds"] == "0.004"
    assert samples["myprog_scribe_changes_total"] == "40"
    assert samples["myprog_scribe_failed_total"] == "1"
    assert samples["myprog_scribe_write_seconds_total"] == "0.750"
    assert "# TYPE myprog_scribe_writes_total counter" in lines
    assert list(_scribe("myprog", None)) == []


# aquarium:end variant reef


def test_the_memory_regulator_shows_its_budget_caches_and_steps() -> None:
    """CTR-16: by kind of cache, what it holds, its budget, its hits; the steps down."""
    state = WatcherState(
        pid=9,
        memory=MemoryState(
            generation=4,
            budget={"blade": 1 << 20},
            need=900,
            aim=800,
            reserve=50,
            tmpfs=4000,  # aquarium:part rack-cache
            rack_most=2000,  # aquarium:part rack-cache
            reclaimable=30,
            exhausted=True,
            caches={"blade": {"used": 70, "budget": 80, "units": 2, "hits": 5, "misses": 1}},
            other=830,
            steps={"shrink": 2},
            freed=123,
        ),
    )
    samples = dict(
        line.rsplit(" ", 1) for line in _watcher("myprog", state) if not line.startswith("#")
    )
    assert samples["myprog_memory_budget_generation"] == "4"
    assert samples["myprog_memory_aim_bytes"] == "800"
    assert samples["myprog_memory_reserve_bytes"] == "50"
    # aquarium:begin part rack-cache
    assert samples["myprog_cache_tmpfs_bytes"] == "4000"
    assert samples["myprog_cache_rack_most_bytes"] == "2000"
    # aquarium:end part rack-cache
    assert samples["myprog_memory_reclaimable_bytes"] == "30"
    assert samples["myprog_memory_caches_exhausted"] == "1"
    assert samples["myprog_memory_other_bytes"] == "830"
    assert samples['myprog_memory_cache_bytes{cache="blade",halo="1"}'] == "70"
    assert samples['myprog_memory_cache_budget_bytes{cache="blade",halo="1"}'] == "80"
    assert samples['myprog_memory_cache_units{cache="blade",halo="1"}'] == "2"
    assert samples['myprog_memory_cache_hits_total{cache="blade",halo="1"}'] == "5"
    assert samples['myprog_memory_cache_misses_total{cache="blade",halo="1"}'] == "1"
    assert samples['myprog_memory_budget_steps_total{change="shrink"}'] == "2"
    assert samples['myprog_memory_budget_steps_total{change="grow"}'] == "0"
    assert samples["myprog_memory_freed_bytes_total"] == "123"
    assert not [line for line in _watcher("myprog", WatcherState(pid=9)) if "memory_" in line]


def _samples(lines: list[str]) -> dict[str, str]:
    return dict(line.rsplit(" ", 1) for line in lines if not line.startswith("#"))


def test_each_steward_s_limit_by_the_memory_has_its_door() -> None:
    samples = _samples(list(_server("myprog", ServeState(steward_requests=51))))
    assert samples['myprog_steward_requests_limit{door="web"}'] == "51"
    # aquarium:begin block external-access
    both = ServeState(steward_requests=51, mcp_steward_requests=12)
    assert (
        _samples(list(_server("myprog", both)))['myprog_steward_requests_limit{door="mcp"}'] == "12"
    )
    # aquarium:end block external-access
    assert not [
        line for line in _server("myprog", ServeState()) if "steward_requests_limit" in line
    ]


def test_the_caps_dev_shm_and_the_shared_entries_are_gauges() -> None:
    server = ServerStatus(
        True, 4, None, 2, 2, 4, 32, 40, 0, 900, 1000, 1.0,
        workers_most=3, jobs_most=8, shm_size=1 << 30, shm_used=4096,
        workers_ceiling=3,  # aquarium:part worker-limit
        cache_entries=12,  # aquarium:part rack-cache
    )  # fmt: skip
    lines = list(_operation("myprog", server))
    samples = _samples(lines)
    assert samples["myprog_web_workers_most"] == "3"
    assert samples["myprog_web_workers_ceiling"] == "3"  # aquarium:part worker-limit
    assert samples["myprog_jobs_most"] == "8"
    assert "myprog_jobs_ceiling" not in samples  # no JOBS_MAX_PARALLEL
    assert samples["myprog_shm_bytes"] == str(1 << 30)
    assert samples["myprog_shm_used_bytes"] == "4096"
    assert samples["myprog_cache_rack_entries"] == "12"  # aquarium:part rack-cache
    assert "# TYPE myprog_shm_bytes gauge" in lines
    assert list(_operation("myprog", None)) == []
