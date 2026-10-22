"""Parallel workers: order, stop, streaming and logging from processes (DAT-11, LOG-07)."""

import logging
import multiprocessing
import os
import signal
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.platform.parallel import PoolWorkers, worker_count
from fakes.workers import log_and_square, slow_square, square


@pytest.mark.parametrize("kind", ["thread", "process"])
def test_results_come_in_the_items_order(kind: str) -> None:
    workers = PoolWorkers(3, kind)  # type: ignore[arg-type]
    assert list(workers.map(square, range(20), lambda: False)) == [n * n for n in range(20)]


def test_no_item_starts_after_a_stop_and_running_ones_finish() -> None:
    started: list[int] = []
    lock = threading.Lock()

    def record(number: int) -> int:
        with lock:
            started.append(number)
        time.sleep(0.01)
        return number

    stop = threading.Event()
    results = []
    for result in PoolWorkers(2, "thread").map(record, range(100), stop.is_set):
        results.append(result)
        if result == 3:
            stop.set()
    assert results == list(range(len(results)))
    assert len(started) == len(results) < 100


def test_at_most_twice_as_many_items_as_workers_are_taken_ahead() -> None:
    taken: list[int] = []

    def source() -> Iterator[int]:
        for number in range(1000):
            taken.append(number)
            yield number

    results = PoolWorkers(2, "thread").map(square, source(), lambda: False)
    assert next(results) == 0
    assert len(taken) <= 5


def test_worker_processes_log_through_the_parent(caplog: pytest.LogCaptureFixture) -> None:
    root = logging.getLogger()
    root.addHandler(caplog.handler)
    caplog.handler.setLevel(logging.DEBUG)
    try:
        list(PoolWorkers(2, "process").map(log_and_square, range(4), lambda: False))
    finally:
        root.removeHandler(caplog.handler)
    records = [r for r in caplog.records if r.msg is Event.JOB_ITEM_FAILED]
    assert sorted(vars(r)["item"] for r in records) == ["0", "1", "2", "3"]
    assert {vars(r)["pid"] for r in records} - {os.getpid()}


def test_zero_workers_means_the_available_cores(tmp_path: Path) -> None:
    assert worker_count(3) == 3
    assert worker_count(0, tmp_path / "no-quota") == (os.process_cpu_count() or 1)


@pytest.mark.parametrize(
    ("content", "count"),
    [("200000 100000\n", 2), ("150000 100000\n", 2), ("max 100000\n", 12), ("50000 100000", 1)],
)
def test_the_cpu_quota_of_the_container_limits_the_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str, count: int
) -> None:
    monkeypatch.setattr(os, "process_cpu_count", lambda: 12)
    quota = tmp_path / "cpu.max"
    quota.write_text(content, encoding="ascii")
    assert worker_count(0, quota) == count
    assert worker_count(0, tmp_path / "missing") == 12
    assert worker_count(5, quota) == 5


def test_ctrl_c_to_the_process_group_spares_the_worker_processes() -> None:
    """A terminal sends SIGINT to every process of the group; the workers ignore it (DAT-10)."""
    results = []
    stop = threading.Event()

    def interrupt() -> None:
        time.sleep(0.3)
        for child in multiprocessing.active_children():
            os.kill(child.pid or 0, signal.SIGINT)
        stop.set()

    threading.Thread(target=interrupt).start()
    for result in PoolWorkers(2, "process").map(slow_square, range(40), stop.is_set):
        results.append(result)
    assert 0 < len(results) < 40
    assert results == [n * n for n in range(len(results))]
