"""The supervisor of `serve` (CTR-15, CTR-16) with real child processes and a fast clock.

The web workers follow the capacity regulator, whose decision the tests write as the watcher would
(platform/watcher_state.py); the regulator's own rules are tested in test_regulator.py.
"""

import json
import logging
import os
import sys
import time
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

from app.entrypoints.web import supervisor as supervision
from app.entrypoints.web.steward_state import Counts
from app.entrypoints.web.supervisor import Child, RestoreStep, Supervisor
from app.kernel.events import Event
from app.modules.system.adapters.machine import ServeProbe
from app.platform.serve_state import ServeState
from app.platform.watcher_state import FROZEN, CapacityState, MemoryState, WatcherState
from conftest import logged

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]
CRASHER = [sys.executable, "-c", "raise SystemExit(3)"]


class Clock:
    """A clock that each round moves on by `step` seconds."""

    def __init__(self, step: float = 1.0) -> None:
        self.now = 0.0
        self.step = step

    def __call__(self) -> float:
        return self.now


def _supervisor(  # noqa: PLR0913 - every part a test may set
    tmp_path: Path,
    children: list[Child],
    *,
    rounds: int,
    clock: Clock,
    watcher_state: Path | None = None,
    web: Callable[[int], Child] | None = None,
    steward_counts: Path | None = None,
    restore: RestoreStep | None = None,
    facts: ServeState | None = None,
    threads: Callable[[int], int | None] = lambda _pid: 7,
) -> Supervisor:
    supervisor: Supervisor

    def sleep(_seconds: float) -> None:
        nonlocal rounds
        time.sleep(0.02)  # the children need real time to start and end
        clock.now += clock.step
        rounds -= 1
        if rounds <= 0:
            supervisor.stop()

    supervisor = Supervisor(
        children,
        environ={},
        state_file=tmp_path / "serve.json",
        facts=facts or ServeState(port=8080, cores=4, workers_by_cores=4, threads_limit=32),
        web=web,
        steward_counts=steward_counts,
        threads=threads,
        watcher_state=watcher_state,
        restore=restore,
        clock=clock,
        sleep=sleep,
        stop_seconds=5.0,
    )
    return supervisor


def test_the_children_run_until_stopped_and_end_with_it(tmp_path: Path) -> None:
    clock = Clock()
    children = [
        Child("watcher", lambda: SLEEPER),
        Child("steward-cli", lambda: SLEEPER),
        Child("web-1", lambda: SLEEPER, web=1),
        Child("web-2", lambda: SLEEPER, web=2),
        Child("worker", lambda: SLEEPER),
        Child("steward", lambda: SLEEPER),
    ]
    supervisor = _supervisor(tmp_path, children, rounds=3, clock=clock)
    states: list[dict[str, Any]] = []
    original = supervisor._write_state

    def write_state() -> None:
        original()
        states.append(json.loads((tmp_path / "serve.json").read_text()))

    supervisor._write_state = write_state  # type: ignore[method-assign]
    ended: list[list[str]] = []
    terminate = supervisor._terminate

    def terminating(children: list[Child]) -> None:
        ended.append([child.name for child in children])
        terminate(children)

    supervisor._terminate = terminating  # type: ignore[method-assign]
    assert supervisor.run()
    names = ["watcher", "steward-cli", "web-1", "web-2", "worker", "steward"]
    assert set(states[-1]["pids"]) == set(names)
    assert states[-1]["children"] == names
    # Written once more as the stop begins: the watcher ends nothing from then on.
    assert states[-1]["stopping"] is True
    assert not states[-2]["stopping"]
    # What `status`, `/metrics` and `health` read: the facts of the start and the measurements.
    assert {k: states[-1][k] for k in ("port", "cores", "workers", "threads", "stage")} == {
        "port": 8080,
        "cores": 4,
        "workers": 2,
        "threads": 14,  # 7 of each web worker
        "stage": 0,
    }
    # The steward first, the workers next, the watcher and the command line's steward last.
    assert ended == [["steward"], ["web-1", "web-2", "worker"], ["watcher", "steward-cli"]]
    assert all(child.process is None for child in supervisor.children)
    assert not (tmp_path / "serve.json").exists()


def test_a_crashed_child_starts_again_after_a_growing_pause(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    clock = Clock(step=0.5)
    starts: list[float] = []

    def crash() -> list[str]:
        starts.append(clock.now)
        return CRASHER

    supervisor = _supervisor(tmp_path, [Child("worker", crash)], rounds=40, clock=clock)
    events.set_level(logging.WARNING)
    assert supervisor.run()
    restarts = [record for record in events.records if record.msg is Event.PROCESS_RESTARTED]
    first = restarts[0].__dict__
    assert (first["child"], first["exit_code"], first["pause"]) == ("worker", 3, 1.0)
    assert len(starts) >= 2
    assert starts[1] - starts[0] >= 1.0


def test_too_many_restarts_end_the_supervision_as_failed(
    tmp_path: Path, events: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(supervision, "MAX_PAUSE_SECONDS", 0.0)
    clock = Clock(step=1.0)
    supervisor = _supervisor(tmp_path, [Child("worker", lambda: CRASHER)], rounds=300, clock=clock)
    assert not supervisor.run()
    assert logged(events, Event.PROCESS_FAILED)["child"] == "worker"


def _states(supervisor: Supervisor, tmp_path: Path) -> list[dict[str, Any]]:
    """Every state the supervisor writes from now on."""
    states: list[dict[str, Any]] = []
    original = supervisor._write_state

    def write_state() -> None:
        original()
        states.append(json.loads((tmp_path / "serve.json").read_text()))

    supervisor._write_state = write_state  # type: ignore[method-assign]
    return states


def _web(starts: list[str]) -> Callable[[int], Child]:
    def make(number: int) -> Child:
        def command() -> list[str]:
            starts.append(f"web-{number}")
            return SLEEPER

        return Child(f"web-{number}", command, web=number)

    return make


def test_the_regulator_s_number_starts_new_web_workers_under_the_lowest_free_numbers(
    tmp_path: Path,
) -> None:
    watching = tmp_path / "watcher" / "state.json"
    capacity = CapacityState(
        decided=True, target=4, status="starting", stage=1, job_cores=3, caches_reclaimable=7,
        last={"change": "up", "reason": "cpu", "worker": ""},
    )  # fmt: skip
    caches = {"blade": {"used": 10, "budget": 30}, "documents": {"used": 5, "budget": 8}}
    memory = MemoryState(generation=2, caches=caches)
    memory.tmpfs, memory.rack_most = 900, 450  # aquarium:part rack-cache
    _watcher_wrote(watching, capacity=capacity, memory=memory)
    starts: list[str] = []
    make = _web(starts)
    children = [make(1), make(3)]  # web-2 ended for good before
    supervisor = _supervisor(
        tmp_path, children, rounds=3, clock=Clock(), watcher_state=watching, web=make
    )
    states = _states(supervisor, tmp_path)
    assert supervisor.run()
    assert sorted(starts) == ["web-1", "web-2", "web-3", "web-4"]
    last = states[-2]  # the last round before the stop
    assert sorted(last["children"]) == ["web-1", "web-2", "web-3", "web-4"]
    assert last["workers"] == 4
    # What the regulator decided goes on to the job slots, `status` and `/metrics`.
    assert (last["regulator"], last["stage"], last["job_cores"]) == ("starting", 1, 3)
    assert (last["regulator_change"], last["regulator_why"]) == ("up", "cpu")
    # And the memory regulator's: what the caches give back for a job, what they hold.
    assert (last["memory_reclaimable"], last["caches_used"], last["caches_budget"]) == (7, 15, 38)
    assert (last["cache_tmpfs"], last["rack_most"]) == (900, 450)  # aquarium:part rack-cache


def test_a_drained_worker_ends_once_the_steward_has_nothing_open_at_it_and_never_again(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    watching = tmp_path / "watcher" / "state.json"
    _watcher_wrote(
        watching, capacity=CapacityState(decided=True, target=1, drain=["web-2"], status="draining")
    )
    counts = tmp_path / "web-counts.json"
    starts: list[str] = []
    make = _web(starts)
    supervisor = _supervisor(
        tmp_path,
        [make(1), make(2)],
        rounds=40,
        clock=Clock(step=0.5),
        watcher_state=watching,
        web=make,
        steward_counts=counts,
    )
    states = _states(supervisor, tmp_path)
    original = supervisor._round
    terms: list[int] = []
    healthy: list[bool] = []
    seen_open = 0

    def round_() -> None:
        nonlocal seen_open
        drained = next((c for c in supervisor.children if c.name == "web-2"), None)
        # The steward drains it: two requests open first, the counts echo the drain, then none.
        open_now = 2 if seen_open < 4 else 0
        seen_open += 1
        if drained is not None:
            terms.append(int(drained.ending is not None))
        counts.write_text(
            json.dumps({"open": {"web-1": 5, "web-2": open_now}, "draining": ["web-2"]})
        )
        original()
        # `health` reads what this round wrote, as the container's health check does (CTR-10).
        healthy.append(ServeProbe(tmp_path / "serve.json").healthy())

    supervisor._round = round_  # type: ignore[method-assign]
    events.set_level(logging.INFO)
    assert supervisor.run()
    assert starts == ["web-1", "web-2"]  # never started again, and no new one
    assert [c.name for c in supervisor.children] == ["web-1"]
    # Not ended while requests were open at it.
    assert terms[:4] == [0, 0, 0, 0]
    ended = [r.__dict__ for r in events.records if r.msg is Event.WORKER_DRAINED]
    assert [(e["child"], e["step"]) for e in ended] == [("web-2", "begun"), ("web-2", "ended")]
    assert ended[1]["open"] == 0
    # The steward sends it nothing new from the first round on; health does not want it.
    assert states[0]["draining"] == ["web-2"]
    assert "web-2" not in states[0]["children"]
    assert states[0]["workers"] == 1
    assert "web-2" not in states[-1]["pids"]
    assert any("web-2" in state["pids"] for state in states[:4])  # it ran while it drained
    assert healthy and all(healthy), healthy  # the renewal of a worker is never a fault


def test_a_drain_ends_the_worker_after_its_time_even_with_requests_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(supervision, "DRAIN_SECONDS", 3.0)
    watching = tmp_path / "watcher" / "state.json"
    _watcher_wrote(watching, capacity=CapacityState(decided=True, target=1, drain=["web-2"]))
    counts = tmp_path / "web-counts.json"
    counts.write_text(json.dumps(asdict(Counts(open={"web-2": 1}, draining=["web-2"]))))
    make = _web([])
    supervisor = _supervisor(
        tmp_path,
        [make(1), make(2)],
        rounds=20,
        clock=Clock(step=1.0),
        watcher_state=watching,
        web=make,
        steward_counts=counts,
    )
    assert supervisor.run()
    assert [c.name for c in supervisor.children] == ["web-1"]


def test_a_child_that_ends_after_the_stop_does_not_start_again(tmp_path: Path) -> None:
    starts: list[int] = []

    def crash() -> list[str]:
        starts.append(1)
        return CRASHER

    supervisor = _supervisor(tmp_path, [Child("worker", crash)], rounds=1, clock=Clock())
    supervisor._start(supervisor.children[0])  # SIGTERM in the middle of a round
    process = supervisor.children[0].process
    assert process is not None
    os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)  # ended, not yet collected
    supervisor.stop()
    supervisor._round()
    assert starts == [1]
    assert supervisor.children[0].process is None


def _watcher_wrote(path: Path, **fields: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    WatcherState(pid=1, **fields).write(path)  # type: ignore[arg-type]


def test_a_child_the_watcher_ended_starts_again_at_once_and_counts_as_no_crash(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    clock = Clock(step=0.5)
    watching = tmp_path / "watcher" / "state.json"
    starts: list[float] = []

    def sleep_long() -> list[str]:
        starts.append(clock.now)
        return SLEEPER

    supervisor = _supervisor(
        tmp_path, [Child("worker", sleep_long)], rounds=6, clock=clock, watcher_state=watching
    )
    original = supervisor._round
    ended = False

    def round_() -> None:
        nonlocal ended
        process = supervisor.children[0].process
        if not ended and process is not None:
            ended = True
            _watcher_wrote(
                watching, generation=2, recovering=True, killed={str(process.pid): FROZEN}
            )
            process.kill()
            os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)  # the supervisor collects
        original()

    supervisor._round = round_  # type: ignore[method-assign]
    events.set_level(logging.WARNING)
    assert supervisor.run()
    restarted = logged(events, Event.PROCESS_RESTARTED)
    assert (restarted["child"], restarted["pause"], restarted["why"]) == ("worker", 0.0, FROZEN)
    assert len(starts) == 2
    assert starts[1] - starts[0] < 1.0  # at once, not after a pause
    assert not supervisor.children[0].restarts  # no crash of its own


def test_a_watcher_that_gave_up_ends_the_supervision_as_failed(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    watching = tmp_path / "watcher" / "state.json"
    _watcher_wrote(watching, failed=True)
    supervisor = _supervisor(
        tmp_path,
        [Child("worker", lambda: SLEEPER)],
        rounds=50,
        clock=Clock(),
        watcher_state=watching,
    )
    assert not supervisor.run()
    assert logged(events, Event.PROCESS_FAILED)["child"] == "watcher"


def test_the_state_carries_the_watchers_generation_and_its_recovery(tmp_path: Path) -> None:
    watching = tmp_path / "watcher" / "state.json"
    _watcher_wrote(watching, generation=3, recovering=True)
    supervisor = _supervisor(
        tmp_path,
        [Child("worker", lambda: SLEEPER)],
        rounds=2,
        clock=Clock(),
        watcher_state=watching,
    )
    states: list[dict[str, Any]] = []
    original = supervisor._write_state

    def write_state() -> None:
        original()
        states.append(json.loads((tmp_path / "serve.json").read_text()))

    supervisor._write_state = write_state  # type: ignore[method-assign]
    assert supervisor.run()
    assert (states[0]["generation"], states[0]["recovering"]) == (3, True)


def test_the_threads_are_counted_every_round_until_granian_has_workers_then_every_ten_seconds(
    tmp_path: Path,
) -> None:
    counted: list[int | None] = [None, None, 5, 6]

    def threads(_pid: int) -> int | None:
        return counted.pop(0) if counted else 9

    supervisor = _supervisor(
        tmp_path,
        [Child("web-1", lambda: SLEEPER, web=1)],
        rounds=5,
        clock=Clock(step=supervision.TICK_SECONDS),
        threads=threads,
    )
    states = _states(supervisor, tmp_path)
    assert supervisor.run()
    # No "?" for ten seconds after the start: counted again each round until there is a number,
    # then only after THREADS_SECONDS.
    assert [state["threads"] for state in states[:5]] == [None, None, 5, 5, 5]
    assert counted == [6]


# aquarium:begin part rack-cache
def test_the_rack_cache_s_ceiling_is_known_from_the_start_before_the_first_budget(
    tmp_path: Path,
) -> None:
    watching = tmp_path / "watcher" / "state.json"
    _watcher_wrote(watching, memory=MemoryState(generation=0))  # no budget yet
    facts = ServeState(
        port=8080, cores=4, workers_by_cores=4, threads_limit=32, rack_most=450, cache_tmpfs=900
    )
    supervisor = _supervisor(
        tmp_path,
        [Child("worker", lambda: SLEEPER)],
        rounds=2,
        clock=Clock(),
        watcher_state=watching,
        facts=facts,
    )
    states = _states(supervisor, tmp_path)
    assert supervisor.run()
    assert (states[0]["cache_tmpfs"], states[0]["rack_most"]) == (900, 450)
    assert states[0]["caches_used"] is None  # what the caches hold waits for the first budget


# aquarium:end part rack-cache


def test_a_child_started_before_the_supervisor_runs_is_taken_as_it_is(tmp_path: Path) -> None:
    starts: list[int] = []

    def counted() -> list[str]:
        starts.append(1)
        return SLEEPER

    watcher = Child("watcher", counted)
    supervisor = _supervisor(tmp_path, [watcher], rounds=2, clock=Clock())
    supervisor._start(watcher)  # as `serve` starts the watcher before the migrations
    assert supervisor.run()
    assert starts == [1]


def test_a_socket_a_killed_child_left_behind_is_removed_before_it_starts_again(
    tmp_path: Path,
) -> None:
    socket = tmp_path / "4.sock"
    socket.write_text("")  # Granian would refuse to bind it
    seen: list[bool] = []

    def command() -> list[str]:
        seen.append(socket.exists())
        return SLEEPER

    supervisor = _supervisor(
        tmp_path, [Child("web-4", command, web=1, socket=socket)], rounds=1, clock=Clock()
    )
    assert supervisor.run()
    assert seen == [False]


def test_the_waiting_board_of_a_web_worker_that_ended_is_removed(tmp_path: Path) -> None:
    """One board per Granian ever started would pile up in memory (platform/waiting_board.py)."""
    socket = tmp_path / "4.sock"
    leaves_its_board = (
        "import os, pathlib; "
        f"pathlib.Path({str(tmp_path)!r}, f'{{os.getpid()}}.board').write_bytes(bytes(1)); "
        "raise SystemExit(3)"
    )
    supervisor = _supervisor(
        tmp_path,
        [Child("web-4", lambda: [sys.executable, "-c", leaves_its_board], web=1, socket=socket)],
        rounds=12,
        clock=Clock(step=0.5),
    )
    supervisor.run()
    assert list(tmp_path.glob("*.board")) == []


class Switch:
    """A restore handed over to `serve`, as the tests set it."""

    def __init__(self, tmp_path: Path, *, elsewhere: int = 0) -> None:
        self.pending = False
        self.elsewhere = elsewhere
        self.before: list[bool] = []
        self.forgotten: list[bool] = []
        self.marker = tmp_path / "switched"

    def step(self) -> RestoreStep:
        def forget() -> None:
            self.pending = False
            self.forgotten.append(True)

        return RestoreStep(
            pending=lambda: self.pending,
            open_elsewhere=lambda: self.elsewhere,
            command=lambda: [sys.executable, "-c", f"open({str(self.marker)!r}, 'w').close()"],
            before=lambda: self.before.append(True),
            forget=forget,
        )


def _restore_children() -> list[Child]:
    return [
        Child("watcher", lambda: SLEEPER),
        Child("web-1", lambda: SLEEPER, web=1, database=True),
        Child("worker", lambda: SLEEPER, database=True),
        Child("steward", lambda: SLEEPER),
    ]


def test_a_restore_ends_every_child_with_a_database_switches_and_starts_them_again(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    """BAK-04, DAT-11: no process has a database open while the switch runs."""
    clock = Clock()
    switch = Switch(tmp_path)
    children = _restore_children()
    supervisor = _supervisor(tmp_path, children, rounds=40, clock=clock, restore=switch.step())
    seen: list[dict[str, Any]] = []
    original = supervisor._write_state

    def write_state() -> None:
        original()
        state = json.loads((tmp_path / "serve.json").read_text())
        seen.append(state)
        if len(seen) == 3:
            switch.pending = True  # the job wrote its handover
        if state["restoring"] == "switching":
            assert set(state["pids"]) == {"watcher", "steward"}  # the stewards send nothing
            assert state["children"] == ["watcher", "steward"]  # `health` wants no other

    supervisor._write_state = write_state  # type: ignore[method-assign]
    supervisor.run()
    steps = [state["restoring"] for state in seen]
    assert "stopping" in steps and "switching" in steps and steps[-1] == ""
    assert switch.marker.exists() and switch.before == [True] and switch.forgotten == [True]
    first = seen[0]["pids"]["web-1"]
    started_again = [s for s in seen if s["restoring"] == "" and "web-1" in s["pids"]]
    assert started_again[-1]["pids"]["web-1"] != first
    assert all(not c.restarts for c in children)  # ended for the switch: no crash
    steps_logged = [r.step for r in events.records if r.msg is Event.RESTORE_SWITCH]  # type: ignore[attr-defined]
    assert steps_logged == ["begun", "switching", "ended"]


def test_a_switch_that_cannot_begin_is_given_up_and_the_children_start_again(
    tmp_path: Path, events: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A command line that does not end keeps the databases open: the data stays as it was."""
    monkeypatch.setattr(supervision, "RESTORE_STOP_SECONDS", 6.0)
    clock = Clock()
    switch = Switch(tmp_path, elsewhere=1)
    switch.pending = True
    children = _restore_children()
    supervisor = _supervisor(tmp_path, children, rounds=20, clock=clock, restore=switch.step())
    seen: list[dict[str, Any]] = []
    original = supervisor._write_state

    def write_state() -> None:
        original()
        seen.append(json.loads((tmp_path / "serve.json").read_text()))

    supervisor._write_state = write_state  # type: ignore[method-assign]
    supervisor.run()
    assert not switch.marker.exists() and switch.before == []
    assert switch.forgotten == [True]
    assert {"web-1", "worker"} <= set(seen[-2]["pids"])  # all run again until the stop
    failed = [r for r in events.records if r.msg == Event.RESTORE_SWITCH and r.levelname == "ERROR"]
    assert [r.step for r in failed] == ["given_up"]  # type: ignore[attr-defined]
