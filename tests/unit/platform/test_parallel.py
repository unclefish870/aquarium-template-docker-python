"""Parallel workers: order, stop, streaming, tuning and logging from processes (DAT-11)."""

import functools
import logging
import multiprocessing
import os
import signal
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from app.bootstrap import _django_core
from app.kernel.events import Event
from app.kernel.paths import AppPaths
from app.platform import django_setup
from app.platform.parallel import PoolWorkers, WorkerTuner, ceiling
from conftest import ROOT, shipped_config
from fakes.workers import django_database, log_and_square, slow_square, square

_SETTINGS = shipped_config().defaults


@pytest.mark.parametrize("kind", ["thread", "process"])
def test_results_come_in_the_items_order(kind: str) -> None:
    workers = PoolWorkers(kind, 3)  # type: ignore[arg-type]  # a parametrized kind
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
    for result in PoolWorkers("thread", 2).map(record, range(100), stop.is_set):
        results.append(result)
        if result == 3:
            stop.set()
    assert results == list(range(len(results)))
    assert len(started) == len(results) < 100


def test_only_as_many_items_as_the_tuner_allows_are_taken_ahead() -> None:
    taken: list[int] = []

    def source() -> Iterator[int]:
        for number in range(1000):
            taken.append(number)
            yield number

    results = PoolWorkers("thread", 2).map(square, source(), lambda: False)
    assert next(results) == 0
    assert len(taken) <= 3


def test_the_ceiling_is_the_cores_for_processes_and_more_for_threads() -> None:
    assert [ceiling("process", cores) for cores in (0, 1, 6)] == [1, 1, 6]
    assert [ceiling("thread", cores) for cores in (1, 6, 12)] == [4, 24, 32]


def _measure(tuner: WorkerTuner, per_item: Callable[[int], float], rounds: int) -> list[int]:
    """Feeds the tuner items whose time depends on the workers in flight; returns the workers."""
    seen = []
    for _ in range(rounds):
        setting = tuner.setting
        tuner.finished(setting, per_item(setting.workers))
        seen.append(tuner.workers)
    return seen


def test_the_tuner_adds_workers_while_they_raise_the_throughput() -> None:
    tuner = WorkerTuner(1, 8)
    seen = _measure(tuner, lambda _workers: 0.1, 400)  # each item takes as long, whatever runs
    assert max(seen) == 8
    assert seen[-1] >= 7


def test_the_tuner_keeps_few_workers_when_more_only_wait() -> None:
    tuner = WorkerTuner(1, 8)
    seen = _measure(tuner, lambda workers: 0.1 * workers, 400)  # one shared resource
    assert seen[-1] <= 2


def test_the_tuner_never_leaves_its_range() -> None:
    tuner = WorkerTuner(20, 3)
    assert tuner.workers == 3
    seen = _measure(tuner, lambda workers: 0.05 * workers**2, 300)
    assert min(seen) >= 1
    assert max(seen) <= 3


def test_worker_processes_log_through_the_parent(caplog: pytest.LogCaptureFixture) -> None:
    root = logging.getLogger()
    root.addHandler(caplog.handler)
    caplog.handler.setLevel(logging.DEBUG)
    try:
        list(PoolWorkers("process", 2).map(log_and_square, range(4), lambda: False))
    finally:
        root.removeHandler(caplog.handler)
    records = [r for r in caplog.records if r.msg is Event.JOB_ITEM_FAILED]
    assert sorted(vars(r)["item"] for r in records) == ["0", "1", "2", "3"]
    assert {vars(r)["pid"] for r in records} - {os.getpid()}


def test_ctrl_c_to_the_process_group_spares_the_worker_processes() -> None:
    """A terminal sends SIGINT to every process of the group; the workers ignore it (DAT-10)."""
    results = []
    working, stop = threading.Event(), threading.Event()

    def interrupt() -> None:
        working.wait(30)  # a worker ignores it from its start on, which takes longer under load
        time.sleep(0.3)
        for child in multiprocessing.active_children():
            os.kill(child.pid or 0, signal.SIGINT)
        stop.set()

    threading.Thread(target=interrupt).start()
    for result in PoolWorkers("process", 2).map(slow_square, range(40), stop.is_set):
        results.append(result)
        working.set()
    assert 0 < len(results) < 40
    assert results == [n * n for n in range(len(results))]


def test_each_worker_process_runs_the_initializer_first(tmp_path: Path) -> None:
    """DAT-11: a worker process sets Django up for the core database, like the job's."""
    paths = AppPaths(ROOT, tmp_path, tmp_path, tmp_path)
    setup = functools.partial(django_setup.setup, _django_core(paths, _SETTINGS, None))
    found = set(PoolWorkers("process", 2, setup).map(django_database, range(4), lambda: False))
    assert found == {str(paths.core_db)}
    assert set(PoolWorkers("process", 2).map(django_database, range(2), lambda: False)) == {""}
