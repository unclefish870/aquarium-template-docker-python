"""What `/metrics` shows of the watcher and its capacity regulator (LOG-13, CTR-15, CTR-16)."""

from app.entrypoints.web.metrics import _watcher
from app.platform.watcher_state import CapacityState, WatcherCounts, WatcherState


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
            steps={"up": 4, "down": 1},
            renewals={"lifetime": 1},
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


def test_before_the_regulator_decided_there_is_nothing_of_it() -> None:
    lines = list(_watcher("myprog", WatcherState(pid=9)))
    assert not [line for line in lines if "regulator" in line]
