"""The helper for everything written in the background (DAT-18)."""

import threading
import time

import pytest

from app.kernel import background, threads
from app.kernel.background import Batches, Periodic


class Store:
    """Keeps what it is given; fails while `failing` is set."""

    def __init__(self) -> None:
        self.written: list[list[int]] = []
        self.failing = False
        self.threads: set[str] = set()

    def write(self, batch: list[int]) -> None:
        self.threads.add(threading.current_thread().name)
        if self.failing:
            raise OSError("the disk is gone")
        self.written.append(list(batch))

    def items(self) -> list[int]:
        return [item for batch in self.written for item in batch]


def test_items_are_written_at_intervals_and_the_rest_at_the_end() -> None:
    store = Store()
    batches = Batches("test", store.write, seconds=0.05, size=100).start()
    batches.add(1, 2)
    time.sleep(0.3)
    assert store.items() == [1, 2]  # by the thread, without a stop
    batches.add(3)
    batches.stop()
    assert store.items() == [1, 2, 3]
    assert store.threads == {"test"}


def test_a_full_batch_is_written_by_the_adding_thread_in_order() -> None:
    store = Store()
    batches = Batches("test", store.write, seconds=60, size=3).start()
    batches.add(1, 2)
    assert store.written == []
    batches.add(3, 4)
    assert store.items() == [1, 2, 3, 4]  # at once, one size at a time
    assert store.written[0] == [1, 2, 3]
    assert threading.current_thread().name in store.threads
    batches.stop()


def test_a_failed_write_keeps_its_items_and_the_caller_hears_of_it() -> None:
    store = Store()
    batches = Batches("test", store.write, seconds=0.02, size=100).start()
    store.failing = True
    batches.add(1)
    time.sleep(0.1)  # the thread tried and kept it, without spinning
    with pytest.raises(OSError, match="gone"):
        batches.write_now()
    assert list(batches.waiting()) == [1]
    store.failing = False
    batches.stop()
    assert store.items() == [1]


def test_nothing_is_written_during_a_restore() -> None:
    """BAK-04: the items wait and go into the restored database afterwards."""
    store = Store()
    restoring = threading.Event()
    restoring.set()
    batches = Batches("test", store.write, seconds=0.02, size=100, paused=restoring.is_set)
    batches.start().add(1)
    batches.write_now()
    time.sleep(0.1)
    assert store.written == []
    restoring.clear()
    batches.flush(5)
    assert store.items() == [1]
    batches.stop()


def test_a_paused_writer_with_a_limit_keeps_the_first_items_and_counts_the_rest() -> None:
    """DAT-17: a long restore with a flood of items does not fill the memory."""
    store = Store()
    restoring = threading.Event()
    restoring.set()
    batches = Batches(
        "test", store.write, seconds=0.02, size=100, paused=restoring.is_set, most=5
    ).start()
    batches.add(1, 2, 3)
    batches.add(4, 5, 6, 7)  # two find room, two do not
    batches.add(8)
    assert list(batches.waiting()) == [1, 2, 3, 4, 5]
    assert batches.take_dropped() == 3
    assert batches.take_dropped() == 0
    restoring.clear()
    batches.flush(5)
    assert store.items() == [1, 2, 3, 4, 5]
    batches.add(9)  # room again once they are written
    batches.stop()
    assert store.items() == [1, 2, 3, 4, 5, 9]


def test_a_writer_without_a_limit_loses_nothing() -> None:
    store = Store()
    batches = Batches("test", store.write, seconds=60, size=1000, paused=lambda: True)
    batches.add(*range(500))
    assert len(batches.waiting()) == 500
    assert batches.take_dropped() == 0


def test_at_once_writes_right_after_each_add_never_in_the_adding_thread() -> None:
    store = Store()
    batches = Batches("events", store.write, seconds=60, size=2, at_once=True).start()
    batches.add(1, 2, 3)
    batches.flush(5)
    assert store.items() == [1, 2, 3]
    assert store.threads == {"events"}  # a log call never writes inside its own transaction
    batches.stop()


def test_flush_gives_up_after_its_time() -> None:
    store = Store()
    batches = Batches("test", store.write, seconds=60, size=100, paused=lambda: True).start()
    batches.add(1)
    started = time.monotonic()
    batches.flush(0.2)
    assert 0.2 <= time.monotonic() - started < 2
    assert store.written == []


def test_periodic_steps_at_intervals_once_more_at_the_end_and_never_during_a_restore() -> None:
    steps: list[float] = []
    restoring = [False]
    periodic = Periodic(
        "test", lambda: steps.append(time.monotonic()), seconds=0.03, paused=lambda: restoring[0]
    )
    periodic.start()
    time.sleep(0.2)
    restoring[0] = True
    counted = len(steps)
    time.sleep(0.1)
    assert counted >= 2
    assert len(steps) <= counted + 1  # perhaps one that had begun
    restoring[0] = False
    periodic.stop()
    assert len(steps) >= counted + 1  # the last step


def test_a_paused_writer_closes_its_connections_when_nudged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """BAK-04: the switch of a restore wakes the writers of its process, which rest meanwhile."""
    ended = threading.Event()
    monkeypatch.setattr(threads.HOOKS, "ending", ended.set)
    store = Store()
    batches = Batches("t", store.write, seconds=60, size=10, paused=lambda: True).start()
    time.sleep(0.05)
    ended.clear()  # it may have looked once already
    background.nudge()
    assert ended.wait(5)
    assert store.items() == []
    batches.stop(0.1)
