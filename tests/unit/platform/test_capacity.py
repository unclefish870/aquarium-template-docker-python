"""Cores, memory and pressure of the container, web workers, emergency mode (CTR-16)."""

import itertools
import os
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.platform.capacity import (
    CHANGE_SECONDS,
    HOLD_SECONDS,
    MIN_WORKERS,
    RELIEF_SECONDS,
    Cpu,
    EmergencyMode,
    Memory,
    Usage,
    ceiling,
    measured_cores,
    memory_size,
    most_workers,
    process_usage,
    read_cpu,
    read_memory,
    read_oom_kills,
    read_pressure,
    usable_cores,
    web_threads,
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


@pytest.mark.parametrize(("cores", "workers"), [(1, 2), (2, 2), (3, 3), (4, 4), (16, 16), (64, 64)])
def test_the_most_web_workers_are_one_per_core_and_never_fewer_than_two(
    cores: int, workers: int
) -> None:
    assert most_workers(cores) == workers


@pytest.mark.parametrize(
    ("text", "capped"),
    [(None, None), ("", None), ("0", 2), ("1", 2), ("2", 2), ("3", 3), ("6", 6), ("9", 8)],
)
def test_a_cap_from_the_environment_only_lowers_the_limit_and_never_below_the_least(
    text: str | None, capped: int | None
) -> None:
    """Empty is no cap; below the least or above the most it is the least or the most, silently."""
    assert ceiling(text, least=2, most=8) == capped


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


def test_used_is_anon_and_shmem_the_memory_the_container_cannot_give_back(
    tmp_path: Path,
) -> None:
    """CTR-16: the tmpfs and /dev/shm count in full, the page cache of files not at all."""
    (tmp_path / "memory.current").write_text("900\n")
    (tmp_path / "memory.max").write_text("1000\n")
    (tmp_path / "memory.stat").write_text(
        "anon 300\nfile 500\nshmem 120\ninactive_file 100\nactive_file 280\n"
    )
    memory = read_memory(tmp_path, tmp_path / "meminfo")
    assert memory is not None and memory.used == 420
    v1 = tmp_path / "v1"
    (v1 / "memory").mkdir(parents=True)
    (v1 / "memory" / "memory.usage_in_bytes").write_text("900\n")
    (v1 / "memory" / "memory.limit_in_bytes").write_text("1000\n")
    (v1 / "memory" / "memory.stat").write_text("total_rss 300\ntotal_shmem 50\n")
    assert read_memory(v1, tmp_path / "meminfo") == Memory(350, 1000)


def test_without_a_limit_the_machine_memory_counts(tmp_path: Path) -> None:
    (tmp_path / "memory.current").write_text("600\n")
    (tmp_path / "memory.max").write_text("max\n")
    (tmp_path / "meminfo").write_text("MemTotal: 4 kB\nMemAvailable: 1 kB\n")
    # Without a limit of the container: what it uses and what the host has available.
    assert read_memory(tmp_path, tmp_path / "meminfo") == Memory(600, 600 + 1024, 0.0)
    assert read_memory(tmp_path / "none", tmp_path / "meminfo") == Memory(3072, 4096)
    assert read_memory(tmp_path / "none", tmp_path / "none") is None


def test_without_a_limit_the_other_services_of_the_host_come_first(tmp_path: Path) -> None:
    """CTR-16: the limit is what the container uses and what the host has available, at most all."""
    (tmp_path / "memory.current").write_text("900\n")
    (tmp_path / "memory.max").write_text("max\n")
    (tmp_path / "memory.stat").write_text("anon 2048\nshmem 1024\n")
    (tmp_path / "meminfo").write_text("MemTotal: 16 kB\nMemAvailable: 4 kB\n")
    assert read_memory(tmp_path, tmp_path / "meminfo") == Memory(3072, 3072 + 4096, 0.0)
    (tmp_path / "meminfo").write_text("MemTotal: 4 kB\nMemAvailable: 3 kB\n")
    assert read_memory(tmp_path, tmp_path / "meminfo") == Memory(3072, 4096, 0.0)


def test_the_memory_the_container_has_for_good_is_its_limit_or_the_hosts(tmp_path: Path) -> None:
    """The system profile records it: it never moves with what the host has available."""
    (tmp_path / "meminfo").write_text("MemTotal: 16 kB\nMemAvailable: 4 kB\n")
    (tmp_path / "memory.max").write_text("1000\n")
    assert memory_size(tmp_path, tmp_path / "meminfo") == 1000
    (tmp_path / "memory.max").write_text("max\n")
    assert memory_size(tmp_path, tmp_path / "meminfo") == 16 * 1024
    v1 = tmp_path / "v1"
    (v1 / "memory").mkdir(parents=True)
    (v1 / "memory" / "memory.limit_in_bytes").write_text("2000\n")
    assert memory_size(v1, tmp_path / "meminfo") == 2000
    (v1 / "memory" / "memory.limit_in_bytes").write_text("9223372036854771712\n")
    assert memory_size(v1, tmp_path / "meminfo") == 16 * 1024
    assert memory_size(tmp_path / "none", tmp_path / "none") is None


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
    assert read_memory(tmp_path, tmp_path / "meminfo") == Memory(500, 500 + 4096)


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


def test_the_cpu_brings_its_pressure_the_throttling_of_its_quota_and_its_time(
    tmp_path: Path,
) -> None:
    machine = tmp_path / "proc"
    machine.mkdir()
    (tmp_path / "cpu.pressure").write_text("some avg10=12.50 avg60=2.00 avg300=0.00 total=9\n")
    (tmp_path / "cpu.stat").write_text(
        "usage_usec 2500000\nnr_periods 400\nnr_throttled 30\nthrottled_usec 7\n"
    )
    assert read_cpu(tmp_path, machine) == Cpu(12.5, 400, 30, 2.5)
    (tmp_path / "cpu.stat").write_text("usage_usec 2500000\n")  # no quota: no throttling
    assert read_cpu(tmp_path, machine) == Cpu(12.5, used=2.5)
    older = tmp_path / "v1"
    (older / "cpu,cpuacct").mkdir(parents=True)
    (older / "cpu,cpuacct" / "cpu.stat").write_text("nr_periods 10\nnr_throttled 2\n")
    (older / "cpu,cpuacct" / "cpuacct.usage").write_text("3000000000\n")
    assert read_cpu(older, machine) == Cpu(0.0, 10, 2, 3.0)
    assert read_cpu(tmp_path / "none", machine) == Cpu(0.0)  # nothing counts the time


def test_the_kills_of_the_oom_killer_come_from_cgroup_v2_or_v1(tmp_path: Path) -> None:
    v2 = tmp_path / "v2"
    v2.mkdir()
    (v2 / "memory.events").write_text("low 0\nhigh 0\nmax 5\noom 2\noom_kill 2\noom_group_kill 0\n")
    assert read_oom_kills(v2) == 2
    v1 = tmp_path / "v1"
    (v1 / "memory").mkdir(parents=True)
    (v1 / "memory" / "memory.oom_control").write_text(
        "oom_kill_disable 0\nunder_oom 0\noom_kill 3\n"
    )
    assert read_oom_kills(v1) == 3
    assert read_oom_kills(tmp_path / "none") is None


def test_the_usage_of_processes_adds_their_memory_and_their_cpu_time(tmp_path: Path) -> None:
    for pid, rss, utime, stime in ((10, 1000, 300, 100), (11, 2000, 50, 50)):
        folder = tmp_path / str(pid)
        folder.mkdir()
        (folder / "status").write_text(f"Name:\tpython3\nVmRSS:\t  {rss} kB\nThreads:\t3\n")
        # The name may hold spaces and parentheses; the times are fields 14 and 15.
        (folder / "stat").write_text(
            f"{pid} (granian (x)) S 1 2 3 4 5 6 7 8 9 10 {utime} {stime} 0 0 20 0 3\n"
        )
    (tmp_path / "12").mkdir()  # ended meanwhile
    ticks = os.sysconf("SC_CLK_TCK")
    assert process_usage([10, 11, 12], tmp_path) == Usage(3000 * 1024, 500 / ticks)


SHORT = Memory(90, 100)
PLENTY = Memory(10, 100)


def _run(
    mode: EmergencyMode, readings: list[tuple[Memory, float]], workers: int = 4
) -> list[tuple[int, int]]:
    seen = []
    for memory, now in readings:
        mode, decision = mode.observe(memory, now, workers)
        seen.append((decision.stage, decision.cap))
    return seen


def test_the_emergency_mode_steps_only_once_the_caches_are_exhausted() -> None:
    mode = EmergencyMode()
    for now in (0.0, HOLD_SECONDS + 1):
        mode, decision = mode.observe(SHORT, now, 4, caches_exhausted=False)
    assert decision.stage == 0
    for now in (HOLD_SECONDS + 2, 2 * HOLD_SECONDS + 3):
        mode, decision = mode.observe(SHORT, now, 4, caches_exhausted=True)
    assert decision.stage == 1


def test_short_memory_steps_down_one_stage_at_a_time_and_never_below_two_workers() -> None:
    step = CHANGE_SECONDS
    readings = [(SHORT, 0.0)] + [(SHORT, HOLD_SECONDS + i * step) for i in range(6)]
    seen = _run(EmergencyMode(), readings)
    # Stage 2 allows one worker less than run, then one less with each step, never below 2.
    assert seen == [(0, 0), (1, 0), (2, 3), (2, 2), (3, 2), (3, 2), (3, 2)]


def test_with_two_web_workers_stage_one_steps_down_to_three_at_once() -> None:
    """Stage 2 would take a web worker, and two is the least: it has none to take."""
    readings = [(SHORT, 0.0)] + [(SHORT, HOLD_SECONDS + i * CHANGE_SECONDS) for i in range(3)]
    assert _run(EmergencyMode(), readings, workers=2) == [(0, 0), (1, 0), (3, 2), (3, 2)]


def test_stage_two_allows_one_less_than_run_now_however_many_the_cores_allow() -> None:
    mode = EmergencyMode(stage=1, changed_at=0.0)
    assert _run(mode, [(SHORT, CHANGE_SECONDS)], workers=9) == [(1, 0)]  # short since now
    seen = _run(mode, [(SHORT, CHANGE_SECONDS), (SHORT, CHANGE_SECONDS + HOLD_SECONDS)], workers=9)
    assert seen == [(1, 0), (2, 8)]
    # With the fewest workers already, stage 2 has nothing to take: stage 3 holds them at 2.
    two = _run(mode, [(SHORT, CHANGE_SECONDS), (SHORT, CHANGE_SECONDS + HOLD_SECONDS)], workers=2)
    assert two == [(1, 0), (3, 2)]


def test_a_short_spike_changes_nothing() -> None:
    assert _run(EmergencyMode(), [(SHORT, 0.0), (PLENTY, 30.0), (SHORT, 59.0)]) == [(0, 0)] * 3


def test_relief_steps_back_one_stage_at_a_time_and_lifts_the_cap_from_stage_two() -> None:
    mode = EmergencyMode(stage=3, cap=2, changed_at=0.0)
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
    # The regulator adds workers by the load once the cap is gone, each only with room.
    assert seen == [(3, 2), (2, 2), (1, 0), (0, 0)]


@given(st.lists(st.tuples(st.integers(0, 100), st.floats(0, 100), st.integers(2, 16)), max_size=60))
def test_the_mode_never_caps_below_two_workers_and_changes_at_most_every_ten_minutes(
    readings: list[tuple[int, float, int]],
) -> None:
    mode = EmergencyMode()
    changes: list[float] = []
    for index, (used, pressure, workers) in enumerate(readings):
        now = index * 60.0
        mode, decision = mode.observe(Memory(used, 100, pressure), now, workers)
        assert decision.cap == 0 or decision.cap >= MIN_WORKERS
        assert (decision.cap == 0) == (decision.stage < 2)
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
