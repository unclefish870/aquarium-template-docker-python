"""The rounds of the writers in the background (DAT-18), without a thread and without waiting.

test_background.py shows them with real threads. Here the test itself runs the thread's work: each
wait does the next step of the story instead of taking time, and a loop that never ends is
stopped. So a mistake shows in a millisecond and not in every test that stops a program, which
also keeps the mutation tests short: mutmut starts with the fastest test (QUA-11).
"""

import threading
from collections.abc import Callable
from types import SimpleNamespace

# Any (QUA-02): what a thread is given, whatever it is.
from typing import Any, Self

import pytest

from app.kernel import background
from app.kernel.background import PAUSE_SECONDS, WAIT_SECONDS, Batches, Periodic

ROUNDS = 20  # more than any story here has


class Thread:
    """Stands in for the thread: the test runs its work with `work`."""

    def __init__(self, **given: Any) -> None:
        self.given = given
        self.daemon = given.get("daemon")
        self.alive = False
        self.joined: list[float | None] = []

    def start(self) -> None:
        self.alive = True

    def is_alive(self) -> bool:
        return self.alive

    def join(self, timeout: float | None = None) -> None:
        self.joined.append(timeout)

    def work(self) -> None:
        self.given["target"](*self.given.get("args", ()))
        self.alive = False


class Stage:
    """The surroundings of a writer: its thread, its clock, its condition, a restore."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.threads: list[Thread] = []
        self.steps: list[Callable[[], object]] = []  # what happens while the writer waits
        self.after_a_round: Callable[[], object] | None = None  # before the thread looks again
        self.waits: list[float | None] = []
        self.sleeps: list[float] = []
        self.notified = 0
        self.rounds = 0
        self.closed = 0
        self.paused = False
        self.now = 1000.0
        monkeypatch.setattr(background, "ProgramThread", self._thread)
        monkeypatch.setattr(
            background,
            "threading",
            SimpleNamespace(Lock=threading.Lock, Condition=self._condition, Event=threading.Event),
        )
        clock = SimpleNamespace(monotonic=lambda: self.now, sleep=self._sleep)
        monkeypatch.setattr(background, "time", clock)
        monkeypatch.setattr(background, "unit", self._unit)
        monkeypatch.setattr(background, "ending", self._ending)

    def _thread(self, **given: Any) -> Thread:
        self.threads.append(Thread(**given))
        return self.threads[-1]

    def _condition(self, _lock: object) -> Stage:
        return self

    def __enter__(self) -> Self:
        if self.rounds and self.after_a_round is not None:
            step, self.after_a_round = self.after_a_round, None
            step()
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def notify(self) -> None:
        self.notified += 1

    def _next(self) -> None:
        assert self.steps, "the writer waits although nothing is left to happen"
        self.steps.pop(0)()

    def wait(self, seconds: float | None) -> None:
        self.waits.append(seconds)
        self._next()

    def _sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds
        self._next()

    def _unit(self) -> None:
        self.rounds += 1
        assert self.rounds <= ROUNDS, "the writer never ends"

    def _ending(self) -> None:
        self.closed += 1


@pytest.fixture
def stage(monkeypatch: pytest.MonkeyPatch) -> Stage:
    return Stage(monkeypatch)


def nothing() -> None:
    """A wait that just passes."""


def test_the_thread_waits_its_seconds_between_two_writes_and_ends_when_stopped(
    stage: Stage,
) -> None:
    written: list[list[int]] = []
    batches = Batches("counts", written.append, seconds=7, size=10).start()
    [thread] = stage.threads
    assert (thread.given["name"], thread.daemon, thread.alive) == ("counts", True, True)
    assert batches.start() is batches
    assert len(stage.threads) == 1  # one thread, however often it is started
    stage.steps = [lambda: batches.add(1, 2), nothing, batches.stop]
    thread.work()
    assert written == [[1, 2]]
    assert (stage.waits, stage.sleeps) == ([7, 7, 7], [])
    assert (stage.rounds, stage.closed) == (3, 0)
    assert thread.joined == [WAIT_SECONDS]


def test_the_rest_is_written_when_the_writer_stops(stage: Stage) -> None:
    written: list[list[int]] = []
    batches = Batches("t", written.append, seconds=7, size=10).start()
    batches.add(1)
    batches.stop(3)
    stage.threads[0].work()
    assert written == [[1]]
    assert (stage.waits, stage.sleeps) == ([], [])
    assert stage.threads[0].joined == [3]


def test_items_to_write_at_once_never_wait(stage: Stage) -> None:
    written: list[list[int]] = []

    def write(batch: list[int]) -> None:
        written.append(batch)
        if batch == [1]:
            batches.add(2)  # another thread adds while this one writes

    batches = Batches("t", write, seconds=7, size=10, at_once=True).start()
    batches.add(1)
    assert (stage.notified, written) == (1, [])
    stage.steps = [lambda: batches.add(3), batches.stop]
    stage.threads[0].work()
    assert written == [[1], [2], [3]]
    assert stage.waits == [7, 7]  # only with nothing to write


def test_items_that_come_at_the_end_of_a_round_are_written_without_a_wait(stage: Stage) -> None:
    written: list[list[int]] = []
    batches = Batches("t", written.append, seconds=7, size=10, at_once=True).start()
    batches.add(1)
    stage.after_a_round = lambda: batches.add(2)

    def stop() -> None:
        assert written == [[1], [2]]
        batches.stop()

    stage.steps = [stop]
    stage.threads[0].work()
    assert stage.waits == [7]


@pytest.mark.parametrize("wakes_when_full", [False, True])
def test_other_items_that_come_at_the_end_of_a_round_wait_for_the_next(
    stage: Stage, wakes_when_full: bool
) -> None:
    written: list[list[int]] = []
    batches = Batches(
        "t", written.append, seconds=7, size=10, wakes_when_full=wakes_when_full
    ).start()
    stage.after_a_round = lambda: batches.add(1)

    def stop() -> None:
        assert written == []
        batches.stop()

    stage.steps = [nothing, stop]
    stage.threads[0].work()
    assert written == [[1]]
    assert stage.waits == [7, 7]


def test_a_failed_write_waits_before_the_next_try_and_a_good_one_ends_that(stage: Stage) -> None:
    written: list[list[int]] = []
    failing = [True, True, False, False]

    def write(batch: list[int]) -> None:
        if failing.pop(0):
            raise OSError("the disk is gone")
        written.append(batch)

    batches = Batches("t", write, seconds=7, size=10, at_once=True).start()
    batches.add(1)

    def still_kept() -> None:
        assert batches.waiting() == (1,)

    stage.steps = [still_kept, still_kept, lambda: batches.add(2), batches.stop]
    stage.threads[0].work()
    assert written == [[1], [2]]
    assert stage.waits == [7, 7, 7, 7]


def test_a_write_that_fails_at_the_end_keeps_its_items_and_ends_the_thread(stage: Stage) -> None:
    def write(_batch: list[int]) -> None:
        raise OSError("the disk is gone")

    batches = Batches("t", write, seconds=7, size=10).start()
    batches.add(1)
    batches.stop()
    stage.threads[0].work()
    assert (stage.rounds, batches.waiting()) == (1, (1,))


def test_a_paused_writer_looks_often_and_closes_its_connections(stage: Stage) -> None:
    """BAK-04: it writes nothing during a restore and goes on when that has ended."""
    written: list[list[int]] = []
    batches = Batches(
        "t", written.append, seconds=7, size=10, paused=lambda: stage.paused, at_once=True
    ).start()
    batches.add(1)
    stage.paused = True

    def restored() -> None:
        assert written == []
        stage.paused = False

    stage.steps = [nothing, restored, batches.stop]
    stage.threads[0].work()
    assert written == [[1]]
    assert (stage.waits, stage.sleeps) == ([PAUSE_SECONDS, PAUSE_SECONDS, 7], [])
    assert stage.closed == 1


def test_a_writer_stopped_during_a_restore_keeps_the_rest_until_it_has_ended(stage: Stage) -> None:
    """BAK-04: the items go into the restored database, however long it takes."""
    written: list[list[int]] = []
    batches = Batches("t", written.append, seconds=7, size=10, paused=lambda: stage.paused).start()
    batches.add(1)
    stage.paused = True
    batches.stop()

    def restored() -> None:
        stage.paused = False

    stage.steps = [nothing, nothing, restored]
    stage.threads[0].work()
    assert written == [[1]]
    assert (stage.waits, stage.sleeps) == ([], [PAUSE_SECONDS] * 3)


def test_a_writer_with_nothing_left_ends_during_a_restore(stage: Stage) -> None:
    batches: Batches[int] = Batches(
        "t", lambda _: None, seconds=7, size=10, paused=lambda: True
    ).start()
    batches.stop()
    stage.threads[0].work()
    assert (stage.rounds, stage.waits, stage.sleeps) == (1, [], [])


def test_a_full_batch_wakes_the_thread_of_a_writer_that_never_blocks(stage: Stage) -> None:
    written: list[list[int]] = []
    failing = [True, False, False, False]

    def write(batch: list[int]) -> None:
        if failing.pop(0):
            raise OSError("the disk is gone")
        written.append(batch)

    batches = Batches("t", write, seconds=7, size=2, wakes_when_full=True).start()
    batches.add(1)
    assert stage.notified == 0
    batches.add(2)
    assert (stage.notified, written) == (1, [])  # not in the adding thread

    def one_more() -> None:
        batches.add(3)
        assert stage.notified == 1  # not while writes fail: that would be once per item

    def one_that_waits() -> None:
        assert written == [[1, 2], [3]]
        batches.add(4)
        assert stage.notified == 1  # not full

    stage.steps = [one_more, one_that_waits, batches.stop]
    stage.threads[0].work()
    assert written == [[1, 2], [3], [4]]
    assert stage.waits == [7, 7, 7]  # the full batch before any wait


def test_a_batch_of_exactly_its_size_is_full(stage: Stage) -> None:
    written: list[list[int]] = []
    batches = Batches("t", written.append, seconds=7, size=2)
    batches.add(1, 2)
    assert (written, stage.notified) == ([[1, 2]], 0)


def test_items_without_room_are_counted_and_their_gap_stands_where_they_were(stage: Stage) -> None:
    written: list[list[str]] = []
    batches = Batches(
        "t",
        written.append,
        seconds=7,
        size=10,
        most=2,
        at_once=True,
        gap=lambda number: f"{number} lost",
    )
    batches.add("a", "b", "c")
    batches.add("d")  # still no room: no gap yet
    batches.add("e")
    assert batches.waiting() == ("a", "b")
    batches.write_now()
    batches.add("f")
    assert batches.waiting() == ("3 lost", "f")
    assert batches.take_dropped() == 0
    batches.add("g")
    assert [batches.take_dropped(), batches.take_dropped()] == [1, 0]  # counted once
    assert stage.notified == 5


def test_a_flush_waits_exactly_until_everything_added_is_written(stage: Stage) -> None:
    batches: Batches[int] = Batches("t", lambda _: None, seconds=7, size=10)
    batches.add(1)
    batches.flush()  # no thread that could write it
    batches.start()
    stage.steps = [nothing, batches.write_now]
    batches.flush()
    assert len(stage.sleeps) == 2
    assert max(stage.sleeps) < 0.1  # a short look each time
    assert stage.notified == 2
    batches.add(2, 3)
    batches.write_now()
    batches.flush()  # everything is written, also after the second batch
    assert len(stage.sleeps) == 2
    batches.add(4)
    stage.steps = [batches.write_now]
    batches.flush()
    assert len(stage.sleeps) == 3
    batches.add(5)
    stage.threads[0].alive = False
    batches.flush()  # a dead thread writes nothing any more
    assert len(stage.sleeps) == 3


def test_periodic_steps_whenever_its_time_has_come_until_it_stops(stage: Stage) -> None:
    steps: list[int] = []
    periodic = Periodic("minutes", lambda: steps.append(stage.rounds), seconds=7, first=True)
    waits: list[float] = []
    stopped = threading.Event()

    def wait(seconds: float) -> bool:
        waits.append(seconds)
        return len(waits) == 3

    stop = SimpleNamespace(wait=wait, set=stopped.set, is_set=stopped.is_set)
    periodic.run(stop)  # type: ignore[arg-type]  # the part of an event the loop uses
    assert (steps, waits) == ([1, 2, 3], [7, 7, 7])


def test_periodic_waits_as_long_as_due_says_or_not_at_all(stage: Stage) -> None:
    waits: list[float] = []

    def wait(seconds: float) -> bool:
        waits.append(seconds)
        return True

    stop: Any = SimpleNamespace(wait=wait)
    Periodic("t", lambda: None, seconds=7, due=lambda: 3).run(stop)
    Periodic("t", lambda: None).run(stop)
    assert waits == [3, 0]
    assert stage.rounds == 0  # no step before the first wait


def test_periodic_ends_its_thread_and_does_the_last_step(stage: Stage) -> None:
    steps: list[str] = []
    periodic = Periodic("minutes", lambda: steps.append("step"), seconds=7)
    assert periodic.start() is periodic.start()
    [thread] = stage.threads
    assert (thread.given["name"], thread.daemon, thread.alive) == ("minutes", True, True)
    periodic.stop()
    assert thread.joined == [None]
    assert steps == ["step"]
    thread.work()  # it ends without another step
    assert steps == ["step"]
