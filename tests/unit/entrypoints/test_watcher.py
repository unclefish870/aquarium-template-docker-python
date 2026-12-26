"""The watcher (CTR-15, DAT-11): its four nets with a stand-in kernel, probe and Granians.

The registrations and marks are real files; the processes, their ends and the kills are the
stand-in's. tests/integration/test_watcher_program.py runs the real watcher with real processes.
"""

import gc
import json
import os
import signal
import subprocess
import sys
import threading
import time
import warnings
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import (
    asdict,
    replace,  # aquarium:part rack-cache
)
from pathlib import Path

import pytest

from app.entrypoints import watcher as watching
from app.entrypoints.watcher import (
    Gauges,
    Held,
    ProbeProcess,
    System,
    Verdict,
    Watcher,
    WatchPlaces,
    _awaited,
    _Beat,
    _Holdup,
)
from app.entrypoints.web.steward_state import Counts
from app.kernel.events import Event
from app.platform import watched
from app.platform.capacity import Cpu, Memory, Usage
from app.platform.log import context_fields
from app.platform.memory_regulator import (
    BLADE,
    KINDS,
    RACK,  # aquarium:part rack-cache
)
from app.platform.serve_state import ServeState
from app.platform.watcher_state import (
    FROZEN,
    HALTED,
    HARD,
    LIFETIME,
    MEMORY,
    RESTORING,
    STUCK,
    UNHEALTHY,
    read_watcher_state,
)
from conftest import logged

PARENT = 4000
SELF = 4001


class Kernel(System):
    """The processes as the watcher sees them: by start time, and the kills it sent."""

    def __init__(self) -> None:
        self.started: dict[int, int] = {}
        self.killed: list[int] = []
        self.asked_stacks: list[int] = []
        self.children: dict[int, list[int]] = {}
        self.refused: set[int] = set()
        self.oom: int | None = 0  # the processes the kernel's OOM killer ended
        self.halted: set[int] = set()  # stopped by a signal
        self.threads: dict[int, str] = {}  # the states of a process's threads

    def start_time(self, pid: int) -> int | None:
        return self.started.get(pid)

    def oom_kills(self) -> int | None:
        return self.oom

    def pidfd(self, pid: int) -> int | None:  # noqa: ARG002 - the second net alone
        return None

    def kill(self, pid: int) -> bool:
        if pid in self.refused:
            return False
        self.killed.append(pid)
        self.started.pop(pid, None)
        return True

    def signal_stacks(self, pid: int) -> None:
        self.asked_stacks.append(pid)

    def descendants(self, pid: int) -> list[int]:
        return self.children.get(pid, [])

    def stopped(self, pid: int) -> bool:
        return pid in self.halted

    def states(self, pid: int) -> str:
        return self.threads.get(pid, "S")

    def waits_in(self, pid: int) -> str:
        return f"thread {pid}: S futex_wait"


class Probe:
    """A probe that answers what the test says."""

    def __init__(self) -> None:
        self.verdicts: list[tuple[Verdict, str]] = []
        self.restarts = 0

    def check(self, timeout: float, held: Held | None = None) -> tuple[Verdict, str]:  # noqa: ARG002 - the port's signature
        return self.verdicts.pop(0) if self.verdicts else (Verdict.OK, "")

    def restart(self) -> None:
        self.restarts += 1

    def close(self) -> None:
        pass


class Meter(Gauges):
    """The measurements of the capacity regulator, as the test sets them."""

    def __init__(self) -> None:
        self.reading = Memory(1 << 30, 8 << 30)  # 1 GiB of 8 in use
        self.pressure = Cpu(0.0)
        self.memory_psi = 0.0
        self.used: dict[int, Usage] = {}

    def memory(self) -> Memory | None:
        return self.reading

    def cpu(self) -> Cpu:
        return self.pressure

    def memory_pressure(self) -> float:
        return self.memory_psi

    def usage(self, pids: Sequence[int]) -> Usage:
        found = [self.used[pid] for pid in pids if pid in self.used]
        return Usage(sum(u.rss for u in found), sum(u.cpu_seconds for u in found))

    def folder_bytes(self, folder: Path) -> int:  # noqa: ARG002 - the test sets it
        return self.shared

    def file_system_bytes(self, folder: Path) -> int | None:  # noqa: ARG002 - the port's signature
        return 1 << 30

    shared = 0


class Clock:
    """A clock that moves on only when the watcher waits."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def places(tmp_path: Path) -> WatchPlaces:
    found = WatchPlaces(
        registered=tmp_path / "processes",
        in_flight=tmp_path / "requests",
        sockets=tmp_path / "web",
        serve_state=tmp_path / "serve.json",
        state=tmp_path / "watcher" / "state.json",
        maintenance=tmp_path / "locks" / "maintenance",
        complaints=(tmp_path / "steward" / "web-complaint.json",),
        counts=tmp_path / "steward" / "web-counts.json",
    )
    for folder in (found.registered, found.in_flight, found.sockets, found.state.parent):
        folder.mkdir()
    (tmp_path / "steward").mkdir()
    return found


@pytest.fixture
def kernel() -> Kernel:
    return Kernel()


@pytest.fixture
def clock() -> Clock:
    return Clock()


def _watcher(
    places: WatchPlaces,
    kernel: Kernel,
    clock: Clock,
    *,
    gauges: Gauges | None = None,
    max_workers: int | None = None,  # aquarium:part worker-limit
) -> Watcher:
    """A watcher with stand-in PIDs: a container worker can land on a small test PID like 511."""
    found = Watcher(
        places,
        Probe(),
        system=kernel,
        clock=clock,
        wall=lambda: clock.now,
        sleep=clock.advance,
        parent=PARENT,
        gauges=gauges or Meter(),
        max_workers=max_workers,  # aquarium:part worker-limit
    )
    found.state.pid = SELF
    found._spared = {1, SELF, PARENT}
    return found


@pytest.fixture
def watcher(places: WatchPlaces, kernel: Kernel, clock: Clock) -> Iterator[Watcher]:
    found = _watcher(places, kernel, clock)
    yield found
    found._probe.close()


def _register(
    places: WatchPlaces, kernel: Kernel, pid: int, command: str = "python -m app"
) -> Path:
    kernel.started[pid] = 77 + pid
    path = watched.registration_path(places.registered, pid)
    path.write_text(json.dumps({"pid": pid, "started": 77 + pid, "command": command}))
    return path


def _probe(watcher: Watcher) -> Probe:
    probe = watcher._probe
    assert isinstance(probe, Probe)
    return probe


def _beat(
    watcher: Watcher,
    database: tuple[Verdict, str] | None = (Verdict.OK, ""),
    answers: dict[tuple[str, int], bool] | None = None,
) -> None:
    """One heartbeat as its thread would hand it over, then a round."""
    watcher._beats.append(_Beat(database, answers or {}))
    watcher.round(0)


def test_a_registered_process_that_ended_without_its_clean_exit_is_a_hard_end(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    path = _register(places, kernel, 101, "python -m app.processes job 7")
    watched.stacks_path(places.registered, 101).write_text("Fatal Python error: Segmentation fault")
    watcher.round(0)
    assert watcher.state.watched == 1
    del kernel.started[101]  # killed: its registration is still there
    watcher.round(0)
    fields = logged(events, Event.WATCHER_PROCESS_ENDED)
    assert (fields["pid"], fields["command"], fields["net"]) == (
        101,
        "python -m app.processes job 7",
        "look",
    )
    assert "Segmentation fault" in str(fields["stacks"])
    assert not path.exists() and not watched.stacks_path(places.registered, 101).exists()
    assert (watcher.state.counts.hard_ends, watcher.state.counts.crashes) == (1, 1)
    assert watcher._beat_now.is_set()  # the database is probed at once
    assert fields["memory"] is False
    assert watcher.state.ended == {"101": HARD}  # the stewards read it: the request's fault


def test_a_hard_end_the_oom_killer_explains_is_one_of_the_memory(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    _register(places, kernel, 104)
    watcher.round(0)
    kernel.oom = 1  # the kernel counts its kill, then the process ends
    del kernel.started[104]
    watcher.round(0)
    assert logged(events, Event.WATCHER_PROCESS_ENDED)["memory"] is True
    state = read_watcher_state(places.state)
    assert state is not None
    assert state.out_of_memory(104) and state.judged(104) and not state.excused(104)
    assert watcher.state.counts.hard_ends == 1


def test_one_kill_of_the_oom_killer_explains_one_hard_end_only(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    for pid in (105, 106):
        _register(places, kernel, pid)
    watcher.round(0)
    kernel.oom = 1
    del kernel.started[105], kernel.started[106]
    watcher.round(0)
    assert sorted(watcher.state.ended.values()) == [HARD, MEMORY]


def test_a_kill_of_a_process_the_watcher_does_not_watch_never_explains_a_later_crash(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    _register(places, kernel, 107)
    watcher.round(0)
    kernel.oom = 1  # another process of the container, not registered
    watcher.round(0)
    clock.now += watching.OOM_KEEP_SECONDS + 0.1
    watcher.round(0)
    del kernel.started[107]
    watcher.round(0)
    assert watcher.state.ended == {"107": HARD}


def test_without_the_count_of_the_kernel_a_hard_end_is_the_request_s_fault(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    kernel.oom = None  # neither cgroup v2 nor v1 tells it
    _register(places, kernel, 108)
    watcher.round(0)
    del kernel.started[108]
    watcher.round(0)
    assert watcher.state.ended == {"108": HARD}


def test_how_a_process_ended_is_forgotten_with_the_kills(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    _register(places, kernel, 109)
    watcher.round(0)
    del kernel.started[109]
    watcher.round(0)
    assert watcher.state.judged(109)
    clock.now += watching.KILLED_KEEP_SECONDS + 1
    watcher.round(0)
    assert watcher.state.ended == {}


def test_a_clean_end_removed_its_registration_and_is_no_event(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    path = _register(places, kernel, 102)
    watcher.round(0)
    path.unlink()
    del kernel.started[102]
    watcher.round(0)
    assert not [r for r in events.records if r.msg is Event.WATCHER_PROCESS_ENDED]
    assert watcher.state.counts.hard_ends == 0
    assert watcher.state.watched == 0


def test_a_registration_whose_process_no_longer_runs_is_a_hard_end_at_once(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    _register(places, kernel, 103)
    kernel.started[103] = 5  # the ID belongs to another process now
    watcher.round(0)
    assert logged(events, Event.WATCHER_PROCESS_ENDED)["net"] == "start"


def test_a_frozen_database_ends_every_registered_process_but_its_parent(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    for pid in (201, 202, PARENT):
        _register(places, kernel, pid)
    watcher.round(0)
    written: list[dict[str, object]] = []
    kill = kernel.kill

    def killing(pid: int) -> bool:
        written.append(json.loads(places.state.read_text()))  # why is written before the kill
        return kill(pid)

    kernel.kill = killing  # type: ignore[method-assign]  # the test replaces the method
    _beat(watcher, (Verdict.FROZEN, "no answer within 1 s"))
    assert sorted(kernel.killed) == [201, 202]
    assert written[0]["killed"] == {"201": FROZEN, "202": FROZEN}
    assert (watcher.state.generation, watcher.state.recovering) == (2, True)
    fields = logged(events, Event.WATCHER_FROZEN)
    assert fields == {"reason": "no answer within 1 s", "processes": 2, "generation": 2}
    # Their ends are the watcher's own: no event of their own, no further probe.
    assert not [r for r in events.records if r.msg is Event.WATCHER_PROCESS_ENDED]
    _beat(watcher)
    assert logged(events, Event.WATCHER_RECOVERED)["generation"] == 2
    state = read_watcher_state(places.state)
    assert state is not None
    assert (state.recovering, state.counts.freezes, state.counts.recoveries) == (False, 1, 1)
    assert state.excused(201)


def test_under_pressure_on_the_memory_only_a_second_late_probe_in_a_row_is_a_freeze(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    _register(places, kernel, 201)
    watcher.round(0)
    _meter(watcher).memory_psi = 35.0
    _beat(watcher, (Verdict.FROZEN, "no answer within 1 s"))
    assert kernel.killed == []
    assert logged(events, Event.WATCHER_PROBE_LATE) == {
        "detail": "no answer within 1 s",
        "memory_pressure": 35.0,
    }
    _beat(watcher)  # the next one answered: nothing froze
    _beat(watcher, (Verdict.FROZEN, "no answer within 1 s"))
    assert kernel.killed == []
    _beat(watcher, (Verdict.FROZEN, "no answer within 1 s"))  # the second in a row
    assert kernel.killed == [201]
    assert watcher.state.counts.freezes == 1
    assert watcher.state.counts.probe_failures == {"database": 3}


def test_without_pressure_on_the_memory_one_late_probe_is_a_freeze(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    _register(places, kernel, 201)
    watcher.round(0)
    _meter(watcher).memory_psi = watching.MEMORY_PRESSURE_LATE
    _beat(watcher, (Verdict.FROZEN, "no answer within 1 s"))
    assert kernel.killed == [201]


def test_an_answer_something_held_back_is_no_freeze_and_logged_once_in_a_row(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    _register(places, kernel, 201)
    watcher.round(0)
    late = "answered after 2.3 s, a process waited for the disk"
    for detail in (late, late, "", late):
        _beat(watcher, (Verdict.OK, detail))
    assert kernel.killed == []
    assert watcher.state.counts.probe_failures == {}
    said = [r for r in events.records if r.msg is Event.WATCHER_PROBE_LATE]
    assert [context_fields(r) for r in said] == [{"detail": late}] * 2


def test_a_probe_given_up_for_a_restore_s_switch_is_no_freeze(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    """The switch begins while the probe waits: its child is registered and must run."""
    _register(places, kernel, 302, "python -m app.processes switch-restore")
    ServeState(pids={}, restoring="switching").write(places.serve_state)
    _beat(watcher, (Verdict.FROZEN, "no answer within 1 s"))
    assert kernel.killed == []
    assert watcher.state.counts.freezes == 0


def test_too_many_freezes_make_the_watcher_give_up(
    watcher: Watcher, events: pytest.LogCaptureFixture, clock: Clock
) -> None:
    for _ in range(watching.MAX_FREEZES + 1):
        clock.now += 1
        _beat(watcher, (Verdict.FROZEN, "no answer"))
    assert watcher.state.failed
    assert logged(events, Event.WATCHER_FAILED)["freezes"] == watching.MAX_FREEZES + 1


def test_freezes_outside_the_window_are_forgotten(watcher: Watcher, clock: Clock) -> None:
    for _ in range(watching.MAX_FREEZES + 1):
        clock.now += watching.FREEZE_WINDOW_SECONDS / watching.MAX_FREEZES + 1
        _beat(watcher, (Verdict.FROZEN, "no answer"))
    assert not watcher.state.failed


def test_a_probe_that_fails_with_an_error_is_no_freeze(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    _register(places, kernel, 210)
    watcher.round(0)
    _beat(watcher, (Verdict.FAILED, "database is locked"))
    assert kernel.killed == []
    assert logged(events, Event.WATCHER_PROBE_FAILED) == {
        "check": "database",
        "detail": "database is locked",
    }
    assert watcher.state.counts.probe_failures == {"database": 1}


def test_while_a_restore_runs_the_database_is_not_probed(
    watcher: Watcher, places: WatchPlaces
) -> None:
    places.maintenance.parent.mkdir()
    places.maintenance.touch()
    probe = _probe(watcher)
    probe.verdicts = [(Verdict.FROZEN, "no answer")]
    watcher._beat_now.set()
    stop = threading.Event()
    beating = threading.Thread(target=watcher._heartbeat, args=(stop,))
    beating.start()
    deadline = time.monotonic() + 5
    while not watcher._beats and time.monotonic() < deadline:
        time.sleep(0.01)
    stop.set()
    watcher._beat_now.set()
    beating.join()
    assert watcher._beats[0].database is None
    assert probe.verdicts  # never asked


def _mark(places: WatchPlaces, name: str, *, age: float, content: str = "") -> Path:
    path = places.in_flight / name
    path.write_text(content)
    then = time.time() - age
    os.utime(path, (then, then))
    return path


def test_a_web_request_beyond_its_limit_has_its_stacks_logged_and_its_worker_ended(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    events: pytest.LogCaptureFixture,
    clock: Clock,
) -> None:
    clock.now = time.time()
    _register(places, kernel, 301)
    watcher.round(0)
    stacks = watched.stacks_path(places.registered, 301)
    stacks.write_text("old crash\n")

    def signal_stacks(pid: int) -> None:
        kernel.asked_stacks.append(pid)
        with stacks.open("a") as file:
            file.write('Thread 0x7f (most recent call first):\n  File "views.py", line 9 in slow\n')

    kernel.signal_stacks = signal_stacks  # type: ignore[method-assign]  # the test replaces the method
    _mark(places, "301-17-r1", age=watching.REQUEST_SECONDS + 1)
    _mark(places, "301-18-r2", age=watching.REQUEST_SECONDS - 1)  # still within its limit
    _mark(places, "301-19-r3", age=60, content="a")  # answering: a long download
    watcher.round(0)
    assert kernel.killed == [301]
    fields = logged(events, Event.WATCHER_REQUEST_STUCK)
    assert (fields["request_id"], fields["pid"], fields["limit"]) == (
        "r1",
        301,
        watching.REQUEST_SECONDS,
    )
    assert "views.py" in str(fields["stacks"]) and "old crash" not in str(fields["stacks"])
    assert "futex_wait" in str(fields["stacks"])
    assert watcher.state.why_ended(301) == STUCK
    assert not watcher.state.excused(301)  # the request's own fault: it counts for poison
    watcher.round(0)  # once only
    assert kernel.killed == [301]


def _stacks_written(places: WatchPlaces, kernel: Kernel, process: int) -> None:
    """The process writes its stacks when asked, as a running one does."""
    stacks = watched.stacks_path(places.registered, process)

    def signal_stacks(pid: int) -> None:
        kernel.asked_stacks.append(pid)
        with stacks.open("a") as file:
            file.write('Thread 0x7f (most recent call first):\n  File "orm.py", line 3 in commit\n')

    kernel.signal_stacks = signal_stacks  # type: ignore[method-assign]  # the test replaces the method


def test_a_stopped_process_beyond_the_limit_is_halted_and_no_fault_of_its_request(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    events: pytest.LogCaptureFixture,
    clock: Clock,
) -> None:
    """A worker stopped by a signal ran nothing of its request: excused, not toward poison."""
    clock.now = time.time()
    _register(places, kernel, 302)
    watcher.round(0)
    _stacks_written(places, kernel, 302)  # its stacks would come: the stop decides
    kernel.halted.add(302)
    _mark(places, "302-17-r1", age=watching.REQUEST_SECONDS + 1)
    watcher.round(0)
    assert kernel.killed == [302]
    assert logged(events, Event.WATCHER_REQUEST_STUCK)["halted"] is True
    assert watcher.state.why_ended(302) == HALTED
    assert watcher.state.excused(302)


def test_a_process_that_writes_no_stacks_when_asked_is_halted_too(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    events: pytest.LogCaptureFixture,
    clock: Clock,
) -> None:
    """It runs no code at all, as in an uninterruptible wait of the kernel: frozen, excused."""
    clock.now = time.time()
    _register(places, kernel, 303)
    watcher.round(0)
    _mark(places, "303-17-r1", age=watching.REQUEST_SECONDS + 1)
    watcher.round(0)  # the kernel fake writes no stacks
    assert kernel.killed == [303]
    assert kernel.asked_stacks == [303]
    assert logged(events, Event.WATCHER_REQUEST_STUCK)["halted"] is True
    assert watcher.state.why_ended(303) == HALTED
    assert watcher.state.excused(303)


def test_a_running_process_that_wrote_its_stacks_is_stuck_and_counts(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    events: pytest.LogCaptureFixture,
    clock: Clock,
) -> None:
    """Waiting behind another process's lock still runs: the request's own end, as before."""
    clock.now = time.time()
    _register(places, kernel, 304)
    watcher.round(0)
    _stacks_written(places, kernel, 304)
    _mark(places, "304-17-r1", age=watching.REQUEST_SECONDS + 1)
    watcher.round(0)
    assert logged(events, Event.WATCHER_REQUEST_STUCK)["halted"] is False
    assert watcher.state.why_ended(304) == STUCK
    assert not watcher.state.excused(304)


def _running(places: WatchPlaces, kernel: Kernel, *processes: int) -> None:
    """These processes run and write their stacks when asked; the others write none."""

    def signal_stacks(pid: int) -> None:
        kernel.asked_stacks.append(pid)
        if pid in processes:
            with watched.stacks_path(places.registered, pid).open("a") as file:
                file.write('Thread 0x7f (most recent call first):\n  File "orm.py" in commit\n')

    kernel.signal_stacks = signal_stacks  # type: ignore[method-assign]  # the test replaces the method


def _behind_a_frozen_one(watcher: Watcher, places: WatchPlaces, kernel: Kernel) -> Path:
    """Worker 311 froze with the write lock; 312's request waits behind it, overdue longer.

    Returns:
        The mark of the waiting request.
    """
    _register(places, kernel, 311)
    _register(places, kernel, 312)
    watcher.round(0)
    _running(places, kernel, 312)
    kernel.halted.add(311)
    _mark(places, "311-17-r1", age=watching.REQUEST_SECONDS + 1)
    return _mark(places, "312-17-r2", age=watching.REQUEST_SECONDS + 2)


def test_a_request_behind_a_frozen_process_gets_its_grace_and_is_never_stuck(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    events: pytest.LogCaptureFixture,
    clock: Clock,
) -> None:
    """The frozen one is ended first, also when the one behind it is overdue longer (CTR-15)."""
    clock.now = time.time()
    waiting = _behind_a_frozen_one(watcher, places, kernel)
    watcher.round(0)
    assert kernel.killed == [311]
    assert watcher.state.why_ended(311) == HALTED
    clock.advance(watching.FROZEN_GRACE_SECONDS - 1)
    watcher.round(0)
    assert kernel.killed == [311]  # within its grace
    waiting.unlink()  # the engine took the lock back: its commit got through
    clock.advance(watching.FROZEN_GRACE_SECONDS)
    watcher.round(0)
    assert kernel.killed == [311]
    assert watcher.state.why_ended(312) is None
    assert len([r for r in events.records if r.msg is Event.WATCHER_REQUEST_STUCK]) == 1


def test_a_request_still_overdue_after_its_grace_is_stuck_as_before(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    events: pytest.LogCaptureFixture,
    clock: Clock,
) -> None:
    clock.now = time.time()
    _behind_a_frozen_one(watcher, places, kernel)
    watcher.round(0)
    events.clear()
    clock.advance(watching.FROZEN_GRACE_SECONDS + 0.1)
    watcher.round(0)
    assert kernel.killed == [311, 312]
    fields = logged(events, Event.WATCHER_REQUEST_STUCK)
    assert (fields["pid"], fields["halted"], fields["graced"]) == (312, False, True)
    assert watcher.state.why_ended(312) == STUCK


def test_a_granian_ended_as_unhealthy_gives_the_overdue_requests_their_grace(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    clock.now = time.time()
    ServeState(pids={"web-1": 501}, workers=1).write(places.serve_state)
    _register(places, kernel, 312)
    watcher.round(0)
    _running(places, kernel, 312)
    _beat(watcher, answers={("web-1", 501): True})
    _beat(watcher, answers={("web-1", 501): False})
    _beat(watcher, answers={("web-1", 501): False})
    assert kernel.killed == [501]
    _mark(places, "312-17-r2", age=watching.REQUEST_SECONDS + 1)
    watcher.round(0)
    assert kernel.killed == [501]
    clock.advance(watching.FROZEN_GRACE_SECONDS)
    watcher.round(0)
    assert kernel.killed == [501, 312]


def test_a_granian_whose_frozen_worker_was_ended_counts_as_starting_anew(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    """A failure left from the freeze and one while its new worker starts end no web worker."""
    clock.now = time.time()
    ServeState(pids={"web-1": 501}, workers=1).write(places.serve_state)
    kernel.started[501] = 55  # its Granian
    path = _register(places, kernel, 511)
    content = json.loads(path.read_text())
    path.write_text(json.dumps({**content, "parent": [501, 55]}))
    watcher.round(0)
    _beat(watcher, answers={("web-1", 501): True})
    _beat(watcher, answers={("web-1", 501): False})  # its worker froze
    kernel.halted.add(511)
    _mark(places, "511-17-r1", age=watching.REQUEST_SECONDS + 1)
    watcher.round(0)
    assert kernel.killed == [511]
    for _ in range(3):  # Granian starts its worker again
        _beat(watcher, answers={("web-1", 501): False})
    assert kernel.killed == [511]
    _beat(watcher, answers={("web-1", 501): True})
    for _ in range(2):  # once it answered, it is watched as before
        _beat(watcher, answers={("web-1", 501): False})
    assert kernel.killed == [511, 501]
    assert watcher.state.why_ended(501) == UNHEALTHY


def test_frozen_ends_one_after_another_keep_no_request_beyond_one_grace(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    """A request that hangs itself is ended at most `FROZEN_GRACE_SECONDS` late."""
    clock.now = time.time()
    _register(places, kernel, 312)
    watcher.round(0)
    _running(places, kernel, 312)
    _mark(places, "312-17-r2", age=watching.REQUEST_SECONDS + 1)
    watcher._end([], HALTED)  # another process froze just now
    watcher.round(0)
    clock.advance(watching.FROZEN_GRACE_SECONDS - 1)
    watcher._end([], UNHEALTHY)  # and another one
    watcher.round(0)
    assert kernel.killed == []
    clock.advance(1.1)  # its own grace is over, the last end's is not
    watcher.round(0)
    assert kernel.killed == [312]


def test_a_command_beyond_its_own_limit_is_ended_and_one_waiting_for_its_person_never(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    events: pytest.LogCaptureFixture,
    clock: Clock,
) -> None:
    clock.now = time.time()
    _register(places, kernel, 401)
    _register(places, kernel, 402)
    _register(places, kernel, 403)
    watcher.round(0)
    since = clock.now - 700
    _mark(
        places,
        "401-0-c1",
        age=0,
        content=json.dumps({"kind": "command", "limit": 600, "since": since}),
    )
    _mark(
        places,
        "402-0-c2",
        age=0,
        content=json.dumps({"kind": "command", "limit": None, "since": None}),
    )
    _mark(
        places,
        "403-0-c3",
        age=0,
        content=json.dumps({"kind": "job", "limit": None, "since": since}),
    )
    watcher.round(0)
    assert kernel.killed == [401]
    assert logged(events, Event.WATCHER_REQUEST_STUCK)["limit"] == 600


def test_the_marks_of_a_worker_that_ended_hard_are_forgotten_and_never_reported(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    events: pytest.LogCaptureFixture,
    clock: Clock,
) -> None:
    """The OOM killer ends a worker amid its requests: no hanging request, no kill, ever after."""
    clock.now = time.time()
    _register(places, kernel, 301)
    watcher.round(0)
    first = _mark(places, "301-17-r1", age=0)
    second = _mark(places, "301-18-r2", age=0)
    del kernel.started[301]  # ended hard: its registration and its marks stay behind
    watcher.round(0)
    assert logged(events, Event.WATCHER_PROCESS_ENDED)["pid"] == 301
    assert first.exists() and second.exists()  # for the stewards, a while
    clock.advance(watching.MARKS_KEEP_SECONDS + 1)
    watcher.round(0)
    assert not first.exists() and not second.exists()
    clock.advance(watching.KILLED_KEEP_SECONDS + 10)
    watcher.round(0)
    assert kernel.killed == []
    assert not [r for r in events.records if r.msg is Event.WATCHER_REQUEST_STUCK]


def test_after_its_kill_is_forgotten_a_stuck_worker_is_neither_reported_nor_ended_again(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    events: pytest.LogCaptureFixture,
    clock: Clock,
) -> None:
    clock.now = time.time()
    _register(places, kernel, 301)
    watcher.round(0)
    _mark(places, "301-17-r1", age=watching.REQUEST_SECONDS + 1)
    _mark(places, "301-18-r2", age=0)  # another request of it, still within its limit
    watcher.round(0)
    assert kernel.killed == [301]
    watcher.round(0)  # it ended
    clock.advance(watching.KILLED_KEEP_SECONDS + 10)
    kernel.started[301] = 5  # the number belongs to another process by now
    watcher.round(0)
    watcher.round(0)
    assert kernel.killed == [301]
    assert len([r for r in events.records if r.msg is Event.WATCHER_REQUEST_STUCK]) == 1
    assert not list(places.in_flight.iterdir())


def test_the_marks_of_a_process_that_ended_hard_stay_for_the_stewards_then_go(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    _register(places, kernel, 302)
    watcher.round(0)
    left = _mark(places, "302-17-r1", age=0)
    del kernel.started[302]  # the kernel's OOM killer, a crash
    watcher.round(0)
    assert left.exists()  # a steward reads in it which request the process ran
    later = _mark(places, "302-21-r2", age=0)  # a new process with the same number
    clock.advance(watching.MARKS_KEEP_SECONDS + 1)
    watcher.round(0)
    assert not left.exists()
    assert later.exists()


def test_a_mark_no_watched_process_runs_is_removed_without_a_kill(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    """Left by a process that ended while the watcher did not run; its number is taken now."""
    clock.now = time.time()
    kernel.started[777] = 1
    old = _mark(places, "777-3-r5", age=watching.REQUEST_SECONDS + 1)
    young = _mark(places, "778-3-r6", age=0)  # perhaps a process that registers right now
    watcher.round(0)
    assert kernel.killed == []
    assert not old.exists() and young.exists()


def test_a_registered_process_that_ended_meanwhile_is_not_sent_a_kill(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    _register(places, kernel, 401)
    _register(places, kernel, 402)
    watcher.round(0)
    kernel.started[402] = 1  # ended, and its number belongs to another process
    watcher._end([401, 402], STUCK)
    assert kernel.killed == [401]


def test_a_granian_that_answered_once_and_then_twice_not_is_ended_with_its_workers(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    ServeState(pids={"web-1": 501, "web-2": 502}, workers=2).write(places.serve_state)
    kernel.children[501] = [511, 512]
    watcher.round(0)
    assert sorted(watcher._asking) == [("web-1", 501), ("web-2", 502)]
    _beat(watcher, answers={("web-1", 501): True, ("web-2", 502): False})
    # web-2 never answered: it still starts.
    _beat(watcher, answers={("web-1", 501): False, ("web-2", 502): False})
    assert kernel.killed == []
    _beat(watcher, answers={("web-1", 501): False, ("web-2", 502): False})
    assert kernel.killed == [501, 511, 512]
    assert logged(events, Event.WATCHER_UNHEALTHY) == {"child": "web-1", "pid": 501, "failures": 2}
    assert watcher.state.why_ended(501) == UNHEALTHY
    assert watcher.state.excused(511)
    # Only those of the one that answered once: web-2 still starts.
    assert watcher.state.counts.probe_failures == {"http": 2}


def test_a_granian_the_steward_gets_answers_from_is_alive_though_its_health_waits(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    """Under full load `/health` waits behind the requests the steward fills the worker with."""
    ServeState(pids={"web-1": 501}, workers=1).write(places.serve_state)
    watcher.round(0)
    _beat(watcher, answers={("web-1", 501): True})
    for answered in (10, 25, 40):
        _steward_counted(places, answers={"web-1": answered})
        _beat(watcher, answers={("web-1", 501): False})
    assert kernel.killed == []
    assert watcher.state.counts.probe_failures == {}
    # Without new answers through the steward either, it answers no more.
    for _ in range(2):
        _beat(watcher, answers={("web-1", 501): False})
    assert kernel.killed == [501]


def test_a_granian_full_of_downloads_that_flow_is_alive_though_its_health_waits(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    """Long downloads keep every thread: no answer begins, but their bytes flow."""
    ServeState(pids={"web-1": 501}, workers=1).write(places.serve_state)
    watcher.round(0)
    _beat(watcher, answers={("web-1", 501): True})
    for delivered in (1 << 20, 5 << 20, 9 << 20):
        _steward_counted(places, answers={"web-1": 8}, delivered={"web-1": delivered})
        _beat(watcher, answers={("web-1", 501): False})
    assert kernel.killed == []
    assert watcher.state.counts.probe_failures == {}
    # The downloads stall: no bytes, no new answer, no `/health`: it answers no more.
    for _ in range(2):
        _beat(watcher, answers={("web-1", 501): False})
    assert kernel.killed == [501]
    assert watcher.state.why_ended(501) == UNHEALTHY


def test_a_worker_serve_drains_and_ends_is_neither_unhealthy_nor_a_hard_end(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    """`serve` ends a drained worker while downloads flow; they continue on another one."""
    kernel.started[501] = 1  # the Granian of web-1
    worker = _register(places, kernel, 511)
    content = json.loads(worker.read_text())
    worker.write_text(json.dumps({**content, "parent": [501, 1]}))
    ServeState(pids={"web-1": 501, "web-2": 502}, workers=2).write(places.serve_state)
    watcher.round(0)
    _beat(watcher, answers={("web-1", 501): True, ("web-2", 502): True})
    ServeState(pids={"web-1": 501, "web-2": 502}, draining=["web-1"], workers=1).write(
        places.serve_state
    )
    # Its downloads fill it: `/health` waits, the bytes stall as it ends.
    for _ in range(3):
        _beat(watcher, answers={("web-1", 501): False, ("web-2", 502): True})
    assert kernel.killed == []
    # `serve` forgot it first, then its worker ended without its clean exit.
    ServeState(pids={"web-2": 502}, workers=1).write(places.serve_state)
    watcher.round(0)
    del kernel.started[511]
    watcher.round(0)
    assert not [r for r in events.records if r.msg is Event.WATCHER_PROCESS_ENDED]
    assert not [r for r in events.records if r.msg is Event.WATCHER_UNHEALTHY]
    assert (watcher.state.counts.hard_ends, watcher.state.counts.unhealthy) == (0, 0)
    assert not worker.exists()
    assert watcher._beat_now.is_set()  # the database is probed all the same


def test_a_web_worker_beyond_its_longest_life_is_ended_also_while_its_answers_flow(
    watcher: Watcher,
    places: WatchPlaces,
    kernel: Kernel,
    clock: Clock,
    events: pytest.LogCaptureFixture,
) -> None:
    """The last net: a fault that streams without end keeps a worker busy for ever."""
    ServeState(pids={"web-1": 501, "web-2": 502}, workers=2).write(places.serve_state)
    kernel.children[501] = [511]
    watcher.round(0)
    clock.advance(3600.0)
    ServeState(pids={"web-1": 501, "web-2": 502, "web-3": 503}, workers=3).write(places.serve_state)
    watcher.round(0)  # web-3 starts an hour later
    clock.advance(watching.LIFETIME_MOST_SECONDS - 3600.0 - 1.0)
    for delivered in (1, 2):
        _steward_counted(places, delivered={"web-1": delivered, "web-2": delivered})
        _beat(watcher, answers={("web-1", 501): False, ("web-2", 502): False})
    assert kernel.killed == []
    clock.advance(1.0)
    _steward_counted(places, delivered={"web-1": 3, "web-2": 3})
    _beat(watcher, answers={("web-1", 501): False, ("web-2", 502): False})
    assert sorted(kernel.killed) == [501, 502, 511]  # web-3 is an hour younger
    fields = [context_fields(r) for r in events.records if r.msg is Event.WATCHER_LIFETIME_ENDED]
    assert sorted((f["child"], f["pid"], f["hours"]) for f in fields) == [
        ("web-1", 501, 25.0),
        ("web-2", 502, 25.0),
    ]
    assert watcher.state.why_ended(511) == LIFETIME
    assert watcher.state.excused(511)  # no fault of the request it ran
    assert watcher.state.counts.expired == 2
    # `serve` starts them again: the new ones live their own life.
    ServeState(pids={"web-1": 601, "web-2": 602, "web-3": 503}, workers=3).write(places.serve_state)
    watcher.round(0)
    assert sorted(watcher._asking) == [("web-1", 601), ("web-2", 602), ("web-3", 503)]
    clock.advance(3600.0)
    watcher.round(0)
    assert sorted(kernel.killed) == [501, 502, 503, 511]
    assert watcher.state.counts.expired == 3


def test_a_drained_worker_is_left_to_serve_also_beyond_its_longest_life(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    ServeState(pids={"web-1": 501}, draining=["web-1"], workers=0).write(places.serve_state)
    watcher.round(0)
    clock.advance(watching.LIFETIME_MOST_SECONDS + 1.0)
    watcher.round(0)
    assert kernel.killed == []


def test_a_web_worker_whose_granian_was_killed_is_ended_as_an_orphan(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    kernel.started[900] = 55  # its Granian
    path = _register(places, kernel, 901)
    _register(places, kernel, 902)  # the worker process may outlive its parent
    watcher.round(0)
    # It names its parent after it registered, once its application is built.
    content = json.loads(path.read_text())
    path.write_text(json.dumps({**content, "parent": [900, 55]}))
    watcher.round(0)
    assert kernel.killed == []
    del kernel.started[900]
    watcher.round(0)
    assert kernel.killed == [901]
    assert logged(events, Event.WATCHER_ORPHAN_ENDED) == {"pid": 901, "parent": 900}
    assert watcher.state.excused(901)  # no fault of the request it ran
    assert watcher.state.counts.orphans == 1


def test_while_serve_stops_the_watcher_ends_nothing(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    ServeState(pids={"web-1": 501}, workers=1, stopping=True).write(places.serve_state)
    _register(places, kernel, 601)
    watcher.round(0)
    _mark(places, "601-1-r9", age=watching.REQUEST_SECONDS + 5)
    _meter(watcher).memory_psi = 35.0
    _beat(watcher, (Verdict.FROZEN, "no answer"), {("web-1", 501): False})
    watcher.round(0)
    assert kernel.killed == []
    # Nobody waited for the probe's answer any more: it is neither late nor a failure.
    assert not [r for r in events.records if r.msg is Event.WATCHER_PROBE_LATE]
    assert watcher.state.counts.probe_failures == {}


def test_a_complaint_of_a_steward_has_the_watcher_probe_at_once(
    watcher: Watcher, places: WatchPlaces, events: pytest.LogCaptureFixture
) -> None:
    complaint = places.complaints[0]
    complaint.write_text(json.dumps({"request_id": "r7", "seconds": 6.5}))
    watcher.round(0)
    assert logged(events, Event.WATCHER_COMPLAINT) == {
        "door": "web",
        "request_id": "r7",
        "seconds": 6.5,
    }
    assert watcher._beat_now.is_set()
    watcher._beat_now.clear()
    watcher.round(0)  # the same complaint once only
    assert not watcher._beat_now.is_set()
    assert watcher.state.counts.complaints == 1


def test_a_process_it_may_not_end_is_logged(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, events: pytest.LogCaptureFixture
) -> None:
    _register(places, kernel, 701)
    kernel.refused.add(701)
    watcher.round(0)
    _beat(watcher, (Verdict.FROZEN, "no answer"))
    assert logged(events, Event.WATCHER_KILL_REFUSED) == {"pid": 701, "why": FROZEN}


def test_what_it_ended_is_forgotten_after_a_while(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    _register(places, kernel, 801)
    watcher.round(0)
    _beat(watcher, (Verdict.FROZEN, "no answer"))
    assert watcher.state.why_ended(801) == FROZEN
    clock.now += watching.KILLED_KEEP_SECONDS + 1
    watcher.round(0)
    assert watcher.state.why_ended(801) is None


def test_the_watcher_runs_until_stopped_and_removes_its_state(
    watcher: Watcher, places: WatchPlaces, events: pytest.LogCaptureFixture
) -> None:
    stop = threading.Event()
    thread = threading.Thread(target=watcher.run, args=(stop,))
    thread.start()
    deadline = time.monotonic() + 5
    while not places.state.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert read_watcher_state(places.state) is not None
    stop.set()
    thread.join(5)
    assert not thread.is_alive()
    assert not places.state.exists()
    assert logged(events, Event.WATCHER_STARTED) == {"generation": 1}


def test_a_beat_that_fails_never_ends_the_heartbeat(
    watcher: Watcher, monkeypatch: pytest.MonkeyPatch, events: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(watching, "HEARTBEAT_SECONDS", 0.02)
    beats: list[int] = []

    def beat(_pool: object) -> None:
        beats.append(1)
        if len(beats) <= 2:  # such as a fork that fails under memory pressure
            raise OSError("Cannot allocate memory")

    monkeypatch.setattr(watcher, "_beat", beat)
    stop = threading.Event()
    beating = threading.Thread(target=watcher._heartbeat, args=(stop,))
    beating.start()
    deadline = time.monotonic() + 5
    while len(beats) < 4 and time.monotonic() < deadline:
        time.sleep(0.01)
    stop.set()
    watcher._beat_now.set()
    beating.join(5)
    assert len(beats) >= 4  # it went on beating
    failed = [r for r in events.records if r.msg is Event.WATCHER_HEARTBEAT_FAILED]
    assert len(failed) == 1  # once until a beat succeeds again


def test_an_error_of_a_round_ends_the_watcher_and_its_heartbeat_never_hangs(
    watcher: Watcher, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_wait: float) -> None:
        raise RuntimeError("a fault of the round")

    monkeypatch.setattr(watcher, "round", broken)
    ended: list[BaseException] = []

    def run() -> None:
        try:
            watcher.run(threading.Event())
        except RuntimeError as error:
            ended.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    thread.join(5)
    assert not thread.is_alive()  # serve starts it again
    assert [str(error) for error in ended] == ["a fault of the round"]
    assert not [t for t in threading.enumerate() if t.name == "heartbeat"]


PROBE = """
import sys, time
print("ready", flush=True)
for line in sys.stdin:
    if "{hang}" == "yes":
        time.sleep(60)
    print("{answer}", flush=True)
"""


def _probe_process(tmp_path: Path, *, answer: str = "ok", hang: str = "no") -> ProbeProcess:
    script = tmp_path / "probe.py"
    script.write_text(PROBE.format(answer=answer, hang=hang))
    return ProbeProcess([sys.executable, str(script)], dict(os.environ))


@pytest.mark.texts
def test_the_probe_process_answers_and_a_silent_one_counts_as_frozen(tmp_path: Path) -> None:
    answering = _probe_process(tmp_path)
    try:
        assert answering.check(5) == (Verdict.OK, "")
        assert answering.check(5) == (Verdict.OK, "")  # the same process again
    finally:
        answering.close()
    hanging = _probe_process(tmp_path, hang="yes")
    try:
        verdict, detail = hanging.check(0.3)
        assert verdict is Verdict.FROZEN and "0.3" in detail
        assert hanging._process is None  # ended; the next check starts a new one
    finally:
        hanging.close()


SLOW = """
import sys, time
print("ready", flush=True)
for line in sys.stdin:
    time.sleep({seconds})
    print("ok", flush=True)
"""


def _slow_probe(tmp_path: Path, seconds: float) -> ProbeProcess:
    script = tmp_path / "slow.py"
    script.write_text(SLOW.format(seconds=seconds))
    return ProbeProcess([sys.executable, str(script)], dict(os.environ))


DISK = "a process waited for the disk"
CORE = "the probe waited for a core"


@pytest.mark.texts
def test_a_probe_something_holds_back_is_waited_for(tmp_path: Path) -> None:
    probe = _slow_probe(tmp_path, 1.2)
    asked: list[int] = []

    def held(pid: int) -> str:
        asked.append(pid)
        return DISK

    try:
        verdict, detail = probe.check(0.3, held)
        assert probe._process is not None  # the same process goes on
        assert set(asked) == {probe._process.pid}
        assert verdict is Verdict.OK
        assert detail.startswith("answered after ")
        assert detail.endswith(f" s, {DISK}")
        assert probe.check(10, held) == (Verdict.OK, "")  # in time: nothing to say
    finally:
        probe.close()


@pytest.mark.texts
def test_a_probe_held_back_for_too_long_counts_as_frozen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(watching, "HELD_SECONDS", 0.5)
    probe = _probe_process(tmp_path, hang="yes")
    try:
        verdict, detail = probe.check(0.2, lambda _pid: CORE)
        assert verdict is Verdict.FROZEN
        assert detail.startswith("no answer within ")
        assert detail.endswith(f" s, {CORE}")
        assert probe._process is None
    finally:
        probe.close()


def _silent(timeout: float, look: Callable[[], str]) -> tuple[str | None, float, str]:
    """Waits for the answer of a probe that never comes."""
    reading, writing = os.pipe()
    with os.fdopen(reading, "rb") as stream, os.fdopen(writing, "wb"):
        return _awaited(stream, timeout, look)


def test_a_probe_is_waited_for_no_longer_than_the_most(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watching, "HELD_SECONDS", 1.0)
    line, waited, why = _silent(0.3, lambda: CORE)
    assert (line, why) == (None, CORE)
    assert 1.0 <= waited < 5.0


def test_the_time_begins_anew_with_each_reason_and_ends_without_one() -> None:
    """A database that freezes while something else held the probe back is found all the same."""
    reasons = iter((DISK,))
    line, waited, why = _silent(0.6, lambda: next(reasons, ""))
    assert (line, why) == (None, DISK)
    assert 0.8 <= waited < 5.0  # the first look, then the time from there


def test_what_holds_a_probe_back_as_its_time_ends_counts_too() -> None:
    reasons = iter((DISK,))
    timeout = watching.HELD_LOOK_SECONDS * 0.8  # over before the first of the usual looks
    line, waited, why = _silent(timeout, lambda: next(reasons, ""))
    assert (line, why) == (None, DISK)
    assert 2 * timeout <= waited < 5.0


def test_a_probe_nothing_holds_back_gets_its_time_and_no_more() -> None:
    assert _silent(0.3, lambda: "") == (None, 0.3, "")


# -- what holds a probe back ----------------------------------------------------------------------

PROBING = 900  # the process ID of the probe


class Late:
    """A probe that does not answer, beside two registered processes, right after its question."""

    def __init__(self, kernel: Kernel, clock: Clock) -> None:
        self.kernel = kernel
        self.clock = clock
        self.meter = Meter()
        self.holdup = _Holdup(kernel, self.meter, clock, lambda: (201, 202))
        kernel.threads[201] = "DS"  # not judged yet: the probe only begins
        assert self.holdup(PROBING) == ""
        kernel.threads[201] = "SS"

    def look(self, states: str, ran: float) -> str:
        """A look after the usual time, in which the probe ran that many seconds."""
        self.clock.advance(watching.HELD_LOOK_SECONDS)
        before = self.meter.used.get(PROBING, Usage(0, 0.0))
        self.meter.used[PROBING] = Usage(0, before.cpu_seconds + ran)
        self.kernel.threads[PROBING] = states
        return self.holdup(PROBING)


@pytest.fixture
def late(kernel: Kernel, clock: Clock) -> Late:
    return Late(kernel, clock)


@pytest.mark.parametrize(
    ("probe", "registered", "ran", "expected"),
    [
        pytest.param("SS", "SSD", 0.0, DISK, id="a thread of a registered process"),
        pytest.param("DS", "SS", 0.0, DISK, id="the probe itself"),
        pytest.param("RS", "SSD", 0.25, DISK, id="the probe loops behind the one that waits"),
        pytest.param("RS", "RR", 0.01, CORE, id="the probe hardly ran"),
        pytest.param("RS", "RR", 0.1, "", id="the probe loops: it waits for a lock"),
        pytest.param("SS", "RR", 0.0, "", id="the probe sleeps: it waits for a lock"),
        pytest.param("", "", 0.0, "", id="nobody runs any more"),
    ],
)
def test_the_states_of_the_processes_tell_what_holds_a_probe_back(
    late: Late, probe: str, registered: str, ran: float, expected: str
) -> None:
    late.kernel.threads[202] = registered
    assert late.look(probe, ran) == expected


def test_a_stopped_process_excuses_nothing(late: Late) -> None:
    """It may hold a lock of the engine for ever, whatever the others wait for."""
    late.kernel.threads[201] = "D"
    late.kernel.halted.add(202)
    assert late.look("RS", 0.0) == ""
    late.kernel.halted.clear()
    assert late.look("RS", 0.0) == DISK


def test_a_probe_waits_for_a_core_only_when_it_was_ready_at_two_looks_in_a_row(late: Late) -> None:
    assert late.look("S", 0.0) == ""
    assert late.look("R", 0.0) == ""  # it slept until now
    assert late.look("R", 0.0) == CORE
    late.clock.advance(watching.HELD_LOOK_SECONDS / 10)
    assert late.holdup(PROBING) == ""  # too short a time to tell


def test_nothing_holds_a_probe_back_once_the_watcher_waits_for_none(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    """`serve` stops or a restore needs the databases closed: a late probe is given up."""
    _register(places, kernel, 201)
    assert list(watcher._waited_for() or ()) == [201]
    for state in (ServeState(pids={}, stopping=True), ServeState(pids={}, restoring="stopping")):
        state.write(places.serve_state)
        watcher.round(0)
        assert watcher._waited_for() is None
    ServeState(pids={}).write(places.serve_state)
    watcher.round(0)
    assert watcher._waited_for() is not None
    watcher._over = True
    assert watcher._waited_for() is None
    holdup = _Holdup(kernel, Meter(), Clock(), watcher._waited_for)
    kernel.threads[201] = "D"
    assert [holdup(PROBING), holdup(PROBING)] == ["", ""]


@pytest.mark.texts
@pytest.mark.parametrize(
    ("threads", "halted", "killed"),
    [
        pytest.param("SD", False, [], id="its commit waits for the disk"),
        pytest.param("SS", False, [201], id="it hangs"),
        pytest.param("SD", True, [201], id="it is stopped"),
    ],
)
def test_a_late_probe_ends_the_processes_only_when_the_database_froze(  # noqa: PLR0913, PLR0917 - a case and the stand-ins
    tmp_path: Path,
    places: WatchPlaces,
    kernel: Kernel,
    monkeypatch: pytest.MonkeyPatch,
    events: pytest.LogCaptureFixture,
    threads: str,
    halted: bool,
    killed: list[int],
) -> None:
    """The first start on a slow disk (#112): the commits of the migrations take their time."""
    monkeypatch.setattr(watching, "DATABASE_SECONDS", 0.5)
    found = _watcher(places, kernel, Clock())
    found._probe = _probe_process(tmp_path, hang="yes") if killed else _slow_probe(tmp_path, 1.2)
    _register(places, kernel, 201, "python -m app.processes prepare")
    kernel.threads[201] = threads
    if halted:
        kernel.halted.add(201)
    try:
        with ThreadPoolExecutor(1) as pool:
            found._beat(pool)
        found.round(0)
    finally:
        found._probe.close()
    assert kernel.killed == killed
    said = {r.msg for r in events.records}
    if killed:
        assert logged(events, Event.WATCHER_FROZEN)["reason"] == "no answer within 0.5 s"
    assert (Event.WATCHER_PROBE_LATE in said, Event.WATCHER_FROZEN in said) == (
        not killed,
        bool(killed),
    )


@pytest.mark.texts
def test_an_error_of_the_probe_is_a_failure_and_no_freeze(tmp_path: Path) -> None:
    failing = _probe_process(tmp_path, answer="error database is locked")
    try:
        assert failing.check(5) == (Verdict.FAILED, "database is locked")
    finally:
        failing.close()


@pytest.mark.texts
def test_a_probe_that_does_not_start_is_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watching, "PROBE_START_SECONDS", 2.0)
    broken = ProbeProcess([sys.executable, "-c", "pass"], dict(os.environ))
    try:
        assert broken.check(1) == (Verdict.FAILED, "the probe process did not start")
    finally:
        broken.close()

    def no_fork(*_args: object, **_kwargs: object) -> subprocess.Popen[bytes]:
        raise OSError(12, "Cannot allocate memory")

    unforked = ProbeProcess([sys.executable, "-c", "pass"], dict(os.environ), start=no_fork)
    try:
        assert unforked.check(1) == (Verdict.FAILED, "the probe process did not start")
    finally:
        unforked.close()


ONCE = """
import sys
print("ready", flush=True)
sys.stdin.readline()
print("ok", flush=True)
"""


@pytest.mark.texts
def test_a_probe_that_ended_by_itself_has_its_pipes_closed_before_the_next_starts(
    tmp_path: Path,
) -> None:
    script = tmp_path / "once.py"
    script.write_text(ONCE)
    probe = ProbeProcess([sys.executable, str(script)], dict(os.environ))
    try:
        assert probe.check(5) == (Verdict.OK, "")
        first = probe._process
        assert first is not None
        first.wait(5)  # it answered once and ended
        assert probe.check(5) == (Verdict.OK, "")  # a new one answers
        assert probe._process is not first
        assert first.stdin is not None and first.stdin.closed
        assert first.stdout is not None and first.stdout.closed
    finally:
        probe.close()


class _SlowToEnd(subprocess.Popen[bytes]):
    """A process the kernel takes longer to end than the watcher waits for it at once."""

    waited = False

    def wait(self, timeout: float | None = None) -> int:
        if not self.waited:
            self.waited = True
            raise subprocess.TimeoutExpired(self.args, timeout or 0.0)
        return super().wait(timeout)


@pytest.mark.texts
def test_a_killed_probe_that_has_not_ended_is_kept_until_its_end_is_read(tmp_path: Path) -> None:
    script = tmp_path / "probe.py"
    script.write_text(PROBE.format(answer="ok", hang="yes"))
    probe = ProbeProcess([sys.executable, str(script)], dict(os.environ), start=_SlowToEnd)
    verdict, _ = probe.check(0.3)
    assert verdict is Verdict.FROZEN
    [killed] = probe._ending  # no zombie: the watcher still holds it
    assert killed.stdin is not None and killed.stdin.closed
    assert killed.returncode is None
    probe.close()
    assert killed.poll() is not None  # its end was read
    assert probe._ending == []


class _NeverEnds(subprocess.Popen[bytes]):
    """A process stuck in the kernel: a kill does not end it within any of the watcher's waits."""

    def kill(self) -> None:
        """It stays."""

    def wait(self, timeout: float | None = None) -> int:
        raise subprocess.TimeoutExpired(self.args, timeout or 0.0)


@pytest.mark.texts
def test_a_probe_that_never_ends_is_kept_and_never_dropped_while_it_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, events: pytest.LogCaptureFixture
) -> None:
    """`subprocess … is still running` as a `Popen` of a running process is collected, once seen
    as a rare warning under load: the watcher must never drop one."""
    monkeypatch.setattr(watching, "_END_SECONDS", 0.05)
    script = tmp_path / "probe.py"
    script.write_text(PROBE.format(answer="ok", hang="yes"))
    probe = ProbeProcess([sys.executable, str(script)], dict(os.environ), start=_NeverEnds)
    assert probe.check(0.3)[0] is Verdict.FROZEN
    pid = probe._ending[0].pid
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            probe.close()
            gc.collect()
        assert [str(w.message) for w in caught if "still running" in str(w.message)] == []
        assert logged(events, Event.WATCHER_PROBE_UNENDED) == {"pid": pid}
        assert [process.pid for process in watching._UNENDED] == [pid]
    finally:
        for process in watching._UNENDED:
            subprocess.Popen.kill(process)
            subprocess.Popen.wait(process, 5)
        watching._UNENDED.clear()


def test_the_heartbeat_asks_each_granian_over_its_socket(tmp_path: Path) -> None:
    assert not watching.answers_over(tmp_path / "missing.sock", 0.2)


def test_the_real_kernel_side_knows_running_processes() -> None:
    system = System()
    assert system.start_time(os.getpid()) == watched.start_time(os.getpid())
    assert system.start_time(2**22 + 1) is None
    assert os.getpid() not in system.descendants(os.getpid())
    assert "thread" in system.waits_in(os.getpid())
    assert not system.stopped(os.getpid())


@pytest.mark.texts
def test_the_real_kernel_side_sees_a_process_stopped_by_a_signal() -> None:
    system = System()
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        os.kill(child.pid, signal.SIGSTOP)
        deadline = time.monotonic() + 5
        while not system.stopped(child.pid):
            assert time.monotonic() < deadline
            time.sleep(0.01)
        os.kill(child.pid, signal.SIGCONT)
        while system.stopped(child.pid):
            assert time.monotonic() < deadline
            time.sleep(0.01)
    finally:
        child.kill()
        child.wait(10)
    assert not system.stopped(child.pid)  # gone: nothing stopped
    assert system.states(child.pid) == ""


def test_the_real_kernel_side_names_the_state_of_each_thread() -> None:
    system = System()
    done = threading.Event()
    sleeping = threading.Thread(target=done.wait)
    sleeping.start()
    deadline = time.monotonic() + 10
    try:
        states = system.states(os.getpid())
        while "S" not in states[1:]:  # it only just began
            assert time.monotonic() < deadline
            time.sleep(0.01)
            states = system.states(os.getpid())
        assert states[0] == "R"  # the main thread, which asks
    finally:
        done.set()
        sleeping.join()


def test_the_first_thread_comes_first_also_with_the_highest_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The kernel's IDs begin anew from below once they reach their highest."""
    tasks = []
    for thread, stat in (("12", "12 (a) b) S 1"), ("4100", "4100 (x) R 1"), ("13", "")):
        tasks.append(tmp_path / thread)
        tasks[-1].mkdir()
        (tasks[-1] / "stat").write_text(stat)
    tasks.append(tmp_path / "14")  # it ended meanwhile
    monkeypatch.setattr(Path, "iterdir", lambda _self: iter(tasks))
    assert System().states(4100) == "RS"


# -- the capacity regulator ---------------------------------------------------------------------


def _meter(watcher: Watcher) -> Meter:
    meter = watcher._gauges
    assert isinstance(meter, Meter)
    return meter


def _serving(
    places: WatchPlaces, *workers: int, draining: tuple[str, ...] = (), steward: int = 0
) -> None:
    pids = {f"web-{n}": 500 + n for n in workers}
    ServeState(
        pids=pids,
        draining=list(draining),
        workers=len(workers) - len(draining),
        cores=4,
        workers_by_cores=4,
        steward_requests=steward,
    ).write(places.serve_state)


def _steward_counted(places: WatchPlaces, **fields: object) -> None:
    assert places.counts is not None
    places.counts.write_text(json.dumps(asdict(Counts(**fields))))  # type: ignore[arg-type]  # keyword arguments from a dict


def _answered(watcher: Watcher, clock: Clock, *workers: int) -> None:
    """Every web worker answered `/health` once, and the regulator saw them ready."""
    _beat(watcher, answers={(f"web-{n}", 500 + n): True for n in workers})
    clock.advance(1.0)
    watcher.round(0)


def test_a_queue_with_room_in_the_cpu_and_the_memory_asks_serve_for_one_more_worker(
    watcher: Watcher, places: WatchPlaces, clock: Clock, events: pytest.LogCaptureFixture
) -> None:
    events.set_level("INFO")
    _serving(places, 1, 2)
    _answered(watcher, clock, 1, 2)
    clock.advance(15.0)  # beyond the pause after the start
    _steward_counted(places, busy=64, queue_seconds=3.0)
    watcher.round(0)
    capacity = read_watcher_state(places.state)
    assert capacity is not None
    decided = capacity.capacity
    assert decided.decided
    assert (decided.target, decided.status, decided.most) == (3, "starting", 4)
    assert decided.steps == {"up": 1}
    step = logged(events, Event.CAPACITY_STEP)
    assert (step["change"], step["reason"], step["workers"]) == ("up", "queue", 3)


# aquarium:begin part worker-limit
def test_web_max_workers_caps_the_most_workers_and_the_load_still_decides_below_it(
    places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    capped = _watcher(places, kernel, clock, max_workers=3)
    try:
        _serving(places, 1, 2)
        _answered(capped, clock, 1, 2)
        clock.advance(15.0)
        _steward_counted(places, busy=64, queue_seconds=3.0)
        capped.round(0)
        decided = capped.state.capacity
        assert (decided.target, decided.most, decided.ceiling) == (3, 3, 3)
        _serving(places, 1, 2, 3)
        _answered(capped, clock, 1, 2, 3)
        clock.advance(15.0)
        _steward_counted(places, busy=96, queue_seconds=3.0)
        capped.round(0)
        assert (capped.state.capacity.target, capped.state.capacity.status) == (3, "most")
    finally:
        capped._probe.close()


# aquarium:end part worker-limit


def test_the_cores_alone_decide_the_most_workers(
    watcher: Watcher, places: WatchPlaces, clock: Clock
) -> None:
    _serving(places, 1, 2)
    _answered(watcher, clock, 1, 2)
    assert watcher.state.capacity.most == 4
    assert watcher.state.capacity.ceiling == 0  # no cap  # aquarium:part worker-limit


def test_a_full_cpu_gets_no_further_worker_and_holds_the_jobs_back(
    watcher: Watcher, places: WatchPlaces, clock: Clock, events: pytest.LogCaptureFixture
) -> None:
    events.set_level("INFO")
    _meter(watcher).pressure = Cpu(80.0)
    _serving(places, 1, 2)
    _answered(watcher, clock, 1, 2)
    clock.advance(15.0)
    _steward_counted(places, busy=60, queue_seconds=5.0)
    watcher.round(0)
    decided = watcher.state.capacity
    assert (decided.target, decided.status, decided.web_first) == (2, "cpu_full", True)
    assert logged(events, Event.CAPACITY_LIMITED)["status"] == "cpu_full"
    clock.advance(1.0)
    watcher.round(0)
    # Logged once while it lasts.
    assert len([r for r in events.records if r.msg is Event.CAPACITY_LIMITED]) == 1


def test_the_throttling_of_the_quota_counts_as_a_full_cpu(
    watcher: Watcher, places: WatchPlaces, clock: Clock
) -> None:
    meter = _meter(watcher)
    meter.pressure = Cpu(0.0, periods=1000, throttled=10)
    _serving(places, 1, 2)
    _answered(watcher, clock, 1, 2)
    clock.advance(15.0)
    _steward_counted(places, busy=60, queue_seconds=5.0)
    meter.pressure = Cpu(0.0, periods=1010, throttled=15)  # half of the periods throttled
    watcher.round(0)
    assert watcher.state.capacity.throttled == 0.5
    assert watcher.state.capacity.status == "cpu_full"


def test_the_regulator_reads_the_cores_of_the_container_and_the_places_of_the_steward(
    watcher: Watcher, places: WatchPlaces, clock: Clock, events: pytest.LogCaptureFixture
) -> None:
    """CTR-16: the free cores from the cgroup's CPU time; the steward's places as the threads'."""
    events.set_level("INFO")
    meter = _meter(watcher)
    meter.pressure = Cpu(0.0, used=100.0)
    _serving(places, 1, 2, steward=32)
    _answered(watcher, clock, 1, 2)
    clock.advance(15.0)
    meter.pressure = Cpu(0.0, used=101.5)
    # 30 of the steward's 32 places: more than 80%, though two workers have 64 threads.
    _steward_counted(places, busy=30)
    watcher.round(0)
    decided = watcher.state.capacity
    assert decided.cpu_cores == pytest.approx(1.5 / 15.0)
    assert (decided.target, decided.ups) == (3, {"threads": 1})
    assert logged(events, Event.CAPACITY_STEP)["reason"] == "threads"


def test_the_jobs_get_the_cores_the_web_does_not_use(
    watcher: Watcher, places: WatchPlaces, clock: Clock, kernel: Kernel
) -> None:
    meter = _meter(watcher)
    kernel.children[501] = [601]
    meter.used = {501: Usage(0, 10.0), 601: Usage(0, 5.0), 502: Usage(0, 1.0)}
    _serving(places, 1, 2)
    _answered(watcher, clock, 1, 2)
    clock.advance(2.0)
    meter.used = {501: Usage(0, 11.0), 601: Usage(0, 6.5), 502: Usage(0, 1.5)}  # 3 s in 2 s
    watcher.round(0)
    assert watcher.state.capacity.web_cores == 1.5
    assert watcher.state.capacity.job_cores == 2  # 4 cores, 2 of them the web's now


def test_a_long_low_load_drains_a_worker_and_awaits_serve_s_drain(
    watcher: Watcher, places: WatchPlaces, clock: Clock
) -> None:
    _serving(places, 1, 2, 3)
    _answered(watcher, clock, 1, 2, 3)
    _steward_counted(places, busy=1)
    for _ in range(70):
        clock.advance(1.0)
        watcher.round(0)
    decided = watcher.state.capacity
    # All started together: the one with the highest number goes.
    assert decided.drain == ["web-3"]
    assert (decided.target, decided.status) == (2, "draining")
    _serving(places, 1, 2, 3, draining=("web-3",))
    clock.advance(1.0)
    watcher.round(0)
    assert watcher.state.capacity.drain == ["web-3"]  # until it ended
    _serving(places, 1, 2)
    clock.advance(1.0)
    watcher.round(0)
    assert watcher.state.capacity.drain == []
    assert watcher.state.capacity.steps == {"down": 1}


def _reported(places: WatchPlaces, pid: int, used: int, hits: int) -> None:
    values = {"used": used, "hits": hits, "misses": 1, "units": 1}
    content = {"pid": pid, "applied": [0, 0], "caches": {BLADE: values}}
    watched.memory_path(places.registered, pid).write_text(json.dumps(content))


def test_the_memory_regulator_reads_the_reports_and_writes_the_budget(
    places: WatchPlaces, kernel: Kernel, clock: Clock, events: pytest.LogCaptureFixture
) -> None:
    """CTR-16: what every process's caches hold, and what they share on the tmpfs."""
    events.set_level("INFO")
    meter = Meter()
    shared = 0
    # aquarium:begin part rack-cache
    shared = meter.shared = 30 << 20
    places = replace(places, rack_cache=places.state.with_name("cache"))
    # aquarium:end part rack-cache
    watcher = _watcher(places, kernel, clock, gauges=meter)
    for pid in (601, 602):
        _register(places, kernel, pid)
        _reported(places, pid, 16 << 20, 10)
    _serving(places, 1, 2)
    meter.reading = Memory(int(0.9 * (8 << 30)), 8 << 30)  # above 80%: the caches give
    watcher.round(0)
    state = read_watcher_state(places.state)
    assert state is not None
    memory = state.memory
    assert memory.generation == 1
    assert memory.budget[BLADE] == KINDS[BLADE].least
    assert memory.caches[BLADE] == {
        "used": 32 << 20,
        "budget": 2 * KINDS[BLADE].least,
        "units": 2,
        "hits": 20,
        "misses": 2,
    }
    assert memory.caches[RACK]["used"] == shared  # aquarium:part rack-cache
    assert memory.exhausted  # far more than the caches hold
    assert memory.need == int(0.9 * (8 << 30))
    assert memory.other == memory.need - (32 << 20) - shared
    assert memory.steps == {"shrink": 1}
    # aquarium:begin part rack-cache
    assert (memory.tmpfs, memory.rack_most) == (1 << 30, 512 << 20)  # half the ceiling
    # aquarium:end part rack-cache
    budget = logged(events, Event.MEMORY_BUDGET)
    assert (budget["change"], budget["exhausted"]) == ("shrink", True)
    assert state.capacity.caches_reclaimable == 0
    # A process that ended takes its report with it; the hits counted stay.
    _reported(places, 601, 2 << 20, 15)
    kernel.started.pop(602)
    clock.advance(1.0)
    watcher.round(0)
    assert not watched.memory_path(places.registered, 602).exists()
    assert watcher.state.memory.caches[BLADE]["hits"] == 25
    assert watcher.state.memory.caches[BLADE]["units"] == 1


# aquarium:begin part rack-cache
def test_a_rack_cache_near_its_ceiling_is_reported_once_until_it_fell_again(
    places: WatchPlaces,
    kernel: Kernel,
    clock: Clock,
    tmp_path: Path,
    events: pytest.LogCaptureFixture,
) -> None:
    """DAT-18: 80% of half the tmpfs (1 GiB here, so 512 MiB), again only after 70%."""
    meter = Meter()
    meter.reading = Memory(1 << 30, 8 << 30)  # plenty of memory: no step of the budget
    watcher = _watcher(replace(places, rack_cache=tmp_path / "cache"), kernel, clock, gauges=meter)
    _serving(places, 1, 2)

    def warned_after(shared: int) -> int:
        meter.shared = shared
        clock.advance(1.0)
        watcher.round(0)
        return len([r for r in events.records if r.msg is Event.CACHE_NEARLY_FULL])

    assert warned_after(400 << 20) == 0  # below 409.6 MiB
    assert warned_after(420 << 20) == 1
    assert logged(events, Event.CACHE_NEARLY_FULL) == {
        "used": 420 << 20,
        "most": 512 << 20,
        "tmpfs": 1 << 30,
    }
    assert warned_after(500 << 20) == 1  # once while it lasts
    assert warned_after(380 << 20) == 1  # above 70%: still the same fill
    assert warned_after(300 << 20) == 1  # below 70%: the next fill is reported again
    assert warned_after(450 << 20) == 2


# aquarium:end part rack-cache


def test_the_regulator_rests_while_serve_stops_or_the_database_recovers(
    watcher: Watcher, places: WatchPlaces, clock: Clock
) -> None:
    ServeState(pids={"web-1": 501, "web-2": 502}, workers=2, stopping=True).write(
        places.serve_state
    )
    watcher.round(0)
    assert not watcher.state.capacity.decided
    _serving(places, 1, 2)
    watcher.state.recovering = True
    clock.advance(1.0)
    watcher.round(0)
    assert not watcher.state.capacity.decided


def test_for_a_restore_every_registered_process_ends_after_the_grace(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    """BAK-04, DAT-11: what `serve` does not end itself, a command line and its job, ends hard."""
    _register(places, kernel, 301, "python -m app restore")
    _register(places, kernel, PARENT)  # its own parent, never ended
    ServeState(pids={"web-1": 501}, workers=1, restoring="stopping").write(places.serve_state)
    watcher.round(0)
    assert kernel.killed == []  # `serve`'s own children have the grace to end on SIGTERM
    clock.advance(watching.RESTORE_GRACE_SECONDS)
    watcher.round(0)
    assert kernel.killed == [301]
    assert watcher.state.why_ended(301) == RESTORING
    assert watcher.state.excused(301)  # no step toward a poison call
    assert watcher.state.counts.hard_ends == 0


def test_while_the_switch_runs_the_watcher_ends_and_probes_nothing(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel, clock: Clock
) -> None:
    """The switch's own child is registered: it must run."""
    ServeState(pids={}, restoring="switching").write(places.serve_state)
    watcher.round(0)
    clock.advance(watching.RESTORE_GRACE_SECONDS + 1)
    _register(places, kernel, 302, "python -m app.processes prepare")
    watcher.round(0)
    assert kernel.killed == []
    assert watcher._restoring() == "switching"
