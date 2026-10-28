"""Cores, memory and pressure of the container, web workers, emergency mode (CTR-16)."""

import itertools
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.platform.capacity import (
    CHANGE_SECONDS,
    HOLD_SECONDS,
    MIN_WORKERS,
    RELIEF_SECONDS,
    EmergencyMode,
    Memory,
    measured_cores,
    read_memory,
    read_pressure,
    usable_cores,
    web_threads,
    web_workers,
)


@pytest.mark.parametrize(
    ("affinity", "cpu_max", "cores"),
    [
        (16, None, 16),
        (16, "max 100000", 16),
        (16, "150000 100000", 2),  # a quota of 1.5 cores, rounded up
        (2, "800000 100000", 2),  # the affinity is smaller than the quota
        (0, None, 1),
        (4, "50000 100000", 1),
    ],
)
def test_the_usable_cores_are_the_smaller_of_affinity_and_quota(
    affinity: int, cpu_max: str | None, cores: int
) -> None:
    assert usable_cores(affinity, cpu_max) == cores


@pytest.mark.parametrize(("cores", "workers"), [(1, 2), (2, 2), (3, 3), (4, 4), (16, 4)])
def test_the_web_workers_follow_the_cores_between_two_and_four(cores: int, workers: int) -> None:
    assert web_workers(cores) == workers


def test_a_project_may_raise_the_maximum_after_its_load_test() -> None:
    assert web_workers(16, maximum=8) == 8
    assert web_workers(1, maximum=8) == 2


def test_the_memory_comes_from_the_cgroup_with_its_pressure(tmp_path: Path) -> None:
    (tmp_path / "memory.current").write_text("600\n")
    (tmp_path / "memory.max").write_text("1000\n")
    (tmp_path / "memory.pressure").write_text(
        "some avg10=1.00 avg60=12.50 avg300=3.00 total=5\nfull avg10=0 avg60=0 avg300=0 total=0\n"
    )
    memory = read_memory(tmp_path, tmp_path / "meminfo")
    assert memory == Memory(600, 1000, 12.5)
    assert memory is not None and memory.share == 0.6


def test_the_page_cache_the_kernel_can_drop_does_not_count_as_used(tmp_path: Path) -> None:
    (tmp_path / "memory.current").write_text("600\n")
    (tmp_path / "memory.max").write_text("1000\n")
    (tmp_path / "memory.stat").write_text("anon 300\nfile 300\ninactive_file 250\n")
    memory = read_memory(tmp_path, tmp_path / "meminfo")
    assert memory is not None and memory.used == 350


def test_without_a_limit_the_machine_memory_counts(tmp_path: Path) -> None:
    (tmp_path / "memory.current").write_text("600\n")
    (tmp_path / "memory.max").write_text("max\n")
    (tmp_path / "meminfo").write_text("MemTotal: 4 kB\nMemAvailable: 1 kB\n")
    assert read_memory(tmp_path, tmp_path / "meminfo") == Memory(600, 4096, 0.0)
    assert read_memory(tmp_path / "none", tmp_path / "meminfo") == Memory(3072, 4096)
    assert read_memory(tmp_path / "none", tmp_path / "none") is None


def test_cgroup_v1_quota_and_memory_count_on_older_hosts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("os.process_cpu_count", lambda: 12)
    cpu = tmp_path / "cpu,cpuacct"
    cpu.mkdir()
    (cpu / "cpu.cfs_quota_us").write_text("250000\n")
    (cpu / "cpu.cfs_period_us").write_text("100000\n")
    assert measured_cores(tmp_path) == (3, "250000 100000")
    (cpu / "cpu.cfs_quota_us").write_text("-1\n")
    assert measured_cores(tmp_path) == (12, "max 100000")
    assert measured_cores(tmp_path / "none") == (12, None)
    memory = tmp_path / "memory"
    memory.mkdir()
    (memory / "memory.usage_in_bytes").write_text("700\n")
    (memory / "memory.limit_in_bytes").write_text("1000\n")
    (memory / "memory.stat").write_text("cache 300\ntotal_inactive_file 200\n")
    (tmp_path / "meminfo").write_text("MemTotal: 8 kB\nMemAvailable: 4 kB\n")
    assert read_memory(tmp_path, tmp_path / "meminfo") == Memory(500, 1000)
    (memory / "memory.limit_in_bytes").write_text("9223372036854771712\n")
    assert read_memory(tmp_path, tmp_path / "meminfo") == Memory(500, 8192)


def test_the_pressure_comes_from_the_container_else_from_the_machine(tmp_path: Path) -> None:
    machine = tmp_path / "proc"
    machine.mkdir()
    (machine / "io").write_text("some avg10=7.50 avg60=1.00 avg300=0.00 total=1\n")
    (tmp_path / "cpu.pressure").write_text("some avg10=31.25 avg60=2.00 avg300=0.00 total=9\n")
    assert read_pressure("cpu", tmp_path, machine) == 31.25
    assert read_pressure("io", tmp_path, machine) == 7.5
    assert read_pressure("memory", tmp_path, machine) == 0.0
    (tmp_path / "io.pressure").write_text("garbage\n")
    assert read_pressure("io", tmp_path, machine) == 7.5


SHORT = Memory(90, 100)
PLENTY = Memory(10, 100)


def _run(mode: EmergencyMode, readings: list[tuple[Memory, float]]) -> list[tuple[int, int]]:
    seen = []
    for memory, now in readings:
        mode, decision = mode.observe(memory, now)
        seen.append((decision.stage, decision.workers))
    return seen


def test_short_memory_steps_down_one_stage_at_a_time_and_never_below_two_workers() -> None:
    mode = EmergencyMode(4)
    step = CHANGE_SECONDS
    seen = _run(mode, [(SHORT, 0.0)] + [(SHORT, HOLD_SECONDS + i * step) for i in range(6)])
    assert seen == [(0, 4), (1, 4), (2, 3), (2, 2), (3, 2), (3, 2), (3, 2)]


def test_a_short_spike_changes_nothing() -> None:
    assert _run(EmergencyMode(4), [(SHORT, 0.0), (PLENTY, 30.0), (SHORT, 59.0)]) == [(0, 4)] * 3


def test_relief_steps_back_up_only_after_a_long_quiet_time() -> None:
    mode = EmergencyMode(4, stage=2, workers=2, changed_at=0.0)
    later = CHANGE_SECONDS
    seen = _run(
        mode,
        [
            (PLENTY, later),
            (PLENTY, later + RELIEF_SECONDS),
            (PLENTY, later + RELIEF_SECONDS + CHANGE_SECONDS),
            (PLENTY, later + RELIEF_SECONDS + 2 * CHANGE_SECONDS),
        ],
    )
    assert seen == [(2, 2), (2, 3), (1, 4), (0, 4)]


def test_relief_never_steps_above_the_normal_number_even_below_the_minimum() -> None:
    mode = EmergencyMode(1, workers=1)
    readings = [(SHORT, 0.0), (SHORT, HOLD_SECONDS), (SHORT, HOLD_SECONDS + CHANGE_SECONDS)]
    later = HOLD_SECONDS + 2 * CHANGE_SECONDS
    readings += [(PLENTY, later + i * (RELIEF_SECONDS + CHANGE_SECONDS)) for i in range(4)]
    assert all(workers == 1 for _, workers in _run(mode, readings))


@given(st.lists(st.tuples(st.integers(0, 100), st.floats(0, 100)), max_size=60))
def test_the_mode_never_goes_below_two_workers_and_changes_at_most_every_ten_minutes(
    readings: list[tuple[int, float]],
) -> None:
    mode = EmergencyMode(4)
    changes: list[float] = []
    for index, (used, pressure) in enumerate(readings):
        now = index * 60.0
        mode, decision = mode.observe(Memory(used, 100, pressure), now)
        assert MIN_WORKERS <= decision.workers <= 4
        if decision.reason:
            changes.append(now)
    assert all(b - a >= CHANGE_SECONDS for a, b in itertools.pairwise(changes))


def _process(proc: Path, pid: int, parent: int, threads: int) -> None:
    folder = proc / str(pid)
    folder.mkdir()
    (folder / "status").write_text(
        f"Name:\tpython3\nPid:\t{pid}\nPPid:\t{parent}\nThreads:\t{threads}\n", encoding="ascii"
    )


def test_the_threads_of_the_web_are_those_of_granians_workers(tmp_path: Path) -> None:
    _process(tmp_path, 10, 1, 3)  # Granian itself
    _process(tmp_path, 11, 10, 33)
    _process(tmp_path, 12, 10, 5)
    _process(tmp_path, 13, 1, 99)  # the worker process
    (tmp_path / "self").mkdir()
    (tmp_path / "14").mkdir()  # ended meanwhile: no status
    assert web_threads(10, tmp_path) == 38
    assert web_threads(77, tmp_path) is None
    assert web_threads(10, tmp_path / "missing") is None
