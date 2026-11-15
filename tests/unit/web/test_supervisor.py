"""The supervisor of `serve` (CTR-15, CTR-16) with real child processes and a fast clock."""

import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from app.entrypoints.web import supervisor as supervision
from app.entrypoints.web.supervisor import Child, Supervisor
from app.kernel.events import Event
from app.platform.capacity import CHANGE_SECONDS, HOLD_SECONDS, EmergencyMode, Memory
from app.platform.serve_state import ServeState
from conftest import logged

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
    memory: list[Memory] | None = None,
    workers: int = 4,
) -> Supervisor:
    readings = list(memory or [])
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
        workers=workers,
        emergency=EmergencyMode(workers),
        environ={},
        state_file=tmp_path / "serve.json",
        facts=ServeState(port=8080, cores=4, workers_by_cores=workers, threads_limit=32),
        memory=lambda: readings.pop(0) if readings else None,
        threads=lambda _pid: 7,
        clock=clock,
        sleep=sleep,
        stop_seconds=5.0,
    )
    return supervisor


def test_the_children_run_until_stopped_and_end_with_it(tmp_path: Path) -> None:
    clock = Clock()
    commands: list[int] = []

    def web(workers: int) -> list[str]:
        commands.append(workers)
        return SLEEPER

    children = [Child("web", web), Child("worker", lambda _n: SLEEPER)]
    supervisor = _supervisor(tmp_path, children, rounds=3, clock=clock)
    states: list[dict[str, Any]] = []
    original = supervisor._write_state

    def write_state() -> None:
        original()
        states.append(json.loads((tmp_path / "serve.json").read_text()))

    supervisor._write_state = write_state  # type: ignore[method-assign]
    assert supervisor.run()
    assert commands == [4]
    assert set(states[-1]["pids"]) == {"web", "worker"}
    assert states[-1]["children"] == ["web", "worker"]
    # What `status`, `/metrics` and `health` read: the facts of the start and the measurements.
    assert {k: states[-1][k] for k in ("port", "cores", "workers", "threads", "stage")} == {
        "port": 8080,
        "cores": 4,
        "workers": 4,
        "threads": 7,
        "stage": 0,
    }
    assert all(child.process is None for child in supervisor.children)
    assert not (tmp_path / "serve.json").exists()


def test_a_crashed_child_starts_again_after_a_growing_pause(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    clock = Clock(step=0.5)
    starts: list[float] = []

    def crash(_workers: int) -> list[str]:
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
    supervisor = _supervisor(
        tmp_path, [Child("worker", lambda _n: CRASHER)], rounds=300, clock=clock
    )
    assert not supervisor.run()
    assert logged(events, Event.PROCESS_FAILED)["child"] == "worker"


def test_short_memory_restarts_granian_with_one_worker_less(
    tmp_path: Path, events: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(supervision, "MEMORY_SECONDS", 0.0)
    clock = Clock(step=HOLD_SECONDS)
    commands: list[int] = []

    def web(workers: int) -> list[str]:
        commands.append(workers)
        return SLEEPER

    short = Memory(used=95, limit=100)
    # The first reading notes the shortage, the next after HOLD_SECONDS steps to stage 1, and
    # after CHANGE_SECONDS to stage 2 with one worker less.
    readings = [short] * int(3 + CHANGE_SECONDS / HOLD_SECONDS)
    supervisor = _supervisor(
        tmp_path, [Child("web", web)], rounds=len(readings), clock=clock, memory=readings
    )
    assert supervisor.run()
    assert commands == [4, 3]
    stages = [record for record in events.records if record.msg is Event.MEMORY_STAGE]
    assert [(r.__dict__["stage"], r.__dict__["workers"]) for r in stages] == [(1, 4), (2, 3)]


def test_a_child_that_ends_after_the_stop_does_not_start_again(tmp_path: Path) -> None:
    starts: list[int] = []

    def crash(workers: int) -> list[str]:
        starts.append(workers)
        return CRASHER

    supervisor = _supervisor(tmp_path, [Child("worker", crash)], rounds=1, clock=Clock())
    supervisor._start(supervisor.children[0])  # SIGTERM in the middle of a round
    process = supervisor.children[0].process
    assert process is not None
    os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)  # ended, not yet collected
    supervisor.stop()
    supervisor._round()
    assert starts == [4]
    assert supervisor.children[0].process is None
