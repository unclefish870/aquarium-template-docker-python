"""The watcher (CTR-15, DAT-11): its four nets with a stand-in kernel, probe and Granians.

The registrations and marks are real files; the processes, their ends and the kills are the
stand-in's. tests/integration/test_watcher_program.py runs the real watcher with real processes.
"""

import json
import os
import sys
import threading
import time
from collections.abc import Iterator, Sequence
from dataclasses import asdict
from pathlib import Path

import pytest

from app.entrypoints import watcher as watching
from app.entrypoints.watcher import (
    Gauges,
    ProbeProcess,
    System,
    Verdict,
    Watcher,
    WatchPlaces,
    _Beat,
)
from app.entrypoints.web.broker_state import Counts
from app.kernel.events import Event
from app.platform import watched
from app.platform.capacity import Cpu, Memory, Usage
from app.platform.serve_state import ServeState
from app.platform.watcher_state import (
    FROZEN,
    RESTORING,
    STUCK,
    UNHEALTHY,
    read_watcher_state,
)
from conftest import logged

PARENT = 4000


class Kernel(System):
    """The processes as the watcher sees them: by start time, and the kills it sent."""

    def __init__(self) -> None:
        self.started: dict[int, int] = {}
        self.killed: list[int] = []
        self.asked_stacks: list[int] = []
        self.children: dict[int, list[int]] = {}
        self.refused: set[int] = set()

    def start_time(self, pid: int) -> int | None:
        return self.started.get(pid)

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

    def waits_in(self, pid: int) -> str:
        return f"thread {pid}: S futex_wait"


class Probe:
    """A probe that answers what the test says."""

    def __init__(self) -> None:
        self.verdicts: list[tuple[Verdict, str]] = []
        self.restarts = 0

    def check(self, timeout: float) -> tuple[Verdict, str]:  # noqa: ARG002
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
        self.used: dict[int, Usage] = {}

    def memory(self) -> Memory | None:
        return self.reading

    def cpu(self) -> Cpu:
        return self.pressure

    def usage(self, pids: Sequence[int]) -> Usage:
        found = [self.used[pid] for pid in pids if pid in self.used]
        return Usage(sum(u.rss for u in found), sum(u.cpu_seconds for u in found))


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
        complaints=(tmp_path / "broker" / "web-complaint.json",),
        counts=tmp_path / "broker" / "web-counts.json",
    )
    for folder in (found.registered, found.in_flight, found.sockets, found.state.parent):
        folder.mkdir()
    (tmp_path / "broker").mkdir()
    return found


@pytest.fixture
def kernel() -> Kernel:
    return Kernel()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def watcher(places: WatchPlaces, kernel: Kernel, clock: Clock) -> Iterator[Watcher]:
    found = Watcher(
        places,
        Probe(),
        system=kernel,
        clock=clock,
        wall=lambda: clock.now,
        sleep=clock.advance,
        parent=PARENT,
        gauges=Meter(),
    )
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

    kernel.kill = killing  # type: ignore[method-assign]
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

    kernel.signal_stacks = signal_stacks  # type: ignore[method-assign]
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


def test_a_granian_the_broker_gets_answers_from_is_alive_though_its_health_waits(
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    """Under full load `/health` waits behind the requests the broker keeps the worker busy with."""
    ServeState(pids={"web-1": 501}, workers=1).write(places.serve_state)
    watcher.round(0)
    _beat(watcher, answers={("web-1", 501): True})
    for answered in (10, 25, 40):
        _broker_counted(places, answers={"web-1": answered})
        _beat(watcher, answers={("web-1", 501): False})
    assert kernel.killed == []
    assert watcher.state.counts.probe_failures == {}
    # Without new answers through the broker either, it answers no more.
    for _ in range(2):
        _beat(watcher, answers={("web-1", 501): False})
    assert kernel.killed == [501]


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
    watcher: Watcher, places: WatchPlaces, kernel: Kernel
) -> None:
    ServeState(pids={"web-1": 501}, workers=1, stopping=True).write(places.serve_state)
    _register(places, kernel, 601)
    watcher.round(0)
    _mark(places, "601-1-r9", age=watching.REQUEST_SECONDS + 5)
    _beat(watcher, (Verdict.FROZEN, "no answer"), {("web-1", 501): False})
    watcher.round(0)
    assert kernel.killed == []


def test_a_complaint_of_a_broker_has_the_watcher_probe_at_once(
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


def test_an_error_of_the_probe_is_a_failure_and_no_freeze(tmp_path: Path) -> None:
    failing = _probe_process(tmp_path, answer="error database is locked")
    try:
        assert failing.check(5) == (Verdict.FAILED, "database is locked")
    finally:
        failing.close()


def test_a_probe_that_does_not_start_is_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watching, "PROBE_START_SECONDS", 2.0)
    broken = ProbeProcess([sys.executable, "-c", "pass"], dict(os.environ))
    assert broken.check(1) == (Verdict.FAILED, "the probe process did not start")


def test_the_heartbeat_asks_each_granian_over_its_socket(tmp_path: Path) -> None:
    assert not watching.answers_over(tmp_path / "missing.sock", 0.2)


def test_the_real_kernel_side_knows_running_processes() -> None:
    system = System()
    assert system.start_time(os.getpid()) == watched.start_time(os.getpid())
    assert system.start_time(2**22 + 1) is None
    assert os.getpid() not in system.descendants(os.getpid())
    assert "thread" in system.waits_in(os.getpid())


# -- the capacity regulator ---------------------------------------------------------------------


def _meter(watcher: Watcher) -> Meter:
    meter = watcher._gauges
    assert isinstance(meter, Meter)
    return meter


def _serving(places: WatchPlaces, *workers: int, draining: tuple[str, ...] = ()) -> None:
    pids = {f"web-{n}": 500 + n for n in workers}
    ServeState(
        pids=pids,
        draining=list(draining),
        workers=len(workers) - len(draining),
        cores=4,
        workers_by_cores=4,
    ).write(places.serve_state)


def _broker_counted(places: WatchPlaces, **fields: object) -> None:
    assert places.counts is not None
    places.counts.write_text(json.dumps(asdict(Counts(**fields))))  # type: ignore[arg-type]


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
    _broker_counted(places, busy=64, queue_seconds=3.0)
    watcher.round(0)
    capacity = read_watcher_state(places.state)
    assert capacity is not None
    decided = capacity.capacity
    assert decided.decided
    assert (decided.target, decided.status, decided.most) == (3, "starting", 4)
    assert decided.steps == {"up": 1}
    step = logged(events, Event.CAPACITY_STEP)
    assert (step["change"], step["reason"], step["workers"]) == ("up", "queue", 3)


def test_a_full_cpu_gets_no_further_worker_and_holds_the_jobs_back(
    watcher: Watcher, places: WatchPlaces, clock: Clock, events: pytest.LogCaptureFixture
) -> None:
    events.set_level("INFO")
    _meter(watcher).pressure = Cpu(80.0)
    _serving(places, 1, 2)
    _answered(watcher, clock, 1, 2)
    clock.advance(15.0)
    _broker_counted(places, busy=60, queue_seconds=5.0)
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
    _broker_counted(places, busy=60, queue_seconds=5.0)
    meter.pressure = Cpu(0.0, periods=1010, throttled=15)  # half of the periods throttled
    watcher.round(0)
    assert watcher.state.capacity.throttled == 0.5
    assert watcher.state.capacity.status == "cpu_full"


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
    _broker_counted(places, busy=1)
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
    assert watcher.state.excused(301)  # no step towards a poison call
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
