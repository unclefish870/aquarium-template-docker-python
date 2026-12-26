"""The registration of the processes with a database for the watcher (CTR-15), in real processes."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app.platform import watched
from app.platform.watcher_state import (
    FROZEN,
    STUCK,
    UNHEALTHY,
    CapacityState,
    MemoryState,
    WatcherCounts,
    WatcherState,
    read_watcher_state,
)

CHILD = """
import sys, time
from pathlib import Path
from app.platform import watched
path = watched.register(Path(sys.argv[1]))
if sys.argv[2] == "wait":
    watched.follow_parent()
print(path, flush=True)
if sys.argv[2] == "wait":
    time.sleep(60)
"""


def _child(folder: Path, then: str, *, watched_too: bool = True) -> subprocess.Popen[str]:
    environ = {k: v for k, v in os.environ.items() if k != watched.WATCHED_VARIABLE}
    if watched_too:
        environ[watched.WATCHED_VARIABLE] = "1"
    return subprocess.Popen(  # noqa: S603 - the test's own child
        [sys.executable, "-c", CHILD, str(folder), then],
        env=environ,
        stdout=subprocess.PIPE,
        text=True,
    )


@pytest.mark.texts
def test_a_watched_process_registers_itself_and_a_clean_end_removes_it(tmp_path: Path) -> None:
    folder = tmp_path / "processes"
    child = _child(folder, "end")
    out, _ = child.communicate(timeout=30)
    assert out.strip() == str(watched.registration_path(folder, child.pid))
    assert child.returncode == 0
    assert list(folder.iterdir()) == []  # the registration and its stacks file are gone
    assert folder.stat().st_mode & 0o777 == watched.FOLDER_MODE


@pytest.mark.texts
def test_a_killed_process_leaves_its_registration_for_the_watcher(tmp_path: Path) -> None:
    folder = tmp_path / "processes"
    child = _child(folder, "wait")
    assert child.stdout is not None
    assert child.stdout.readline().strip()
    (registration,) = watched.registrations(folder).values()
    assert registration.pid == child.pid
    assert registration.started == watched.start_time(child.pid)
    # A web worker names its parent, Granian, which it is not to outlive.
    assert registration.parent == (os.getpid(), watched.start_time(os.getpid()))
    assert "app.platform" in registration.command or "-c" in registration.command
    # The stacks of every thread, on the watcher's signal, before it ends the process.
    os.kill(child.pid, watched.STACKS_SIGNAL)
    stacks = watched.stacks_path(folder, child.pid)
    deadline = time.monotonic() + 10
    while "most recent call first" not in stacks.read_text() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert "most recent call first" in stacks.read_text()
    child.send_signal(signal.SIGKILL)
    child.wait(10)
    child.stdout.close()
    assert watched.registration_path(folder, child.pid).exists()  # a hard end


@pytest.mark.texts
def test_without_the_variable_nothing_is_registered(tmp_path: Path) -> None:
    folder = tmp_path / "processes"
    child = _child(folder, "end", watched_too=False)
    out, _ = child.communicate(timeout=30)
    assert out.strip() == "None"
    assert not folder.exists()


def test_a_damaged_or_foreign_registration_is_left_out(tmp_path: Path) -> None:
    folder = tmp_path / "processes"
    folder.mkdir()
    (folder / "12.json").write_text('{"pid": 12, "started": 5, "command": "x"}')
    (folder / "13.json").write_text("{half")
    (folder / "14.json").write_text('{"pid": 99, "started": 5, "command": "x"}')  # wrong name
    (folder / "15.stacks").write_text("")
    assert list(watched.registrations(folder)) == [12]
    assert watched.registrations(tmp_path / "none") == {}


def test_a_process_that_does_not_run_has_no_start_time() -> None:
    assert watched.start_time(os.getpid()) is not None
    assert watched.start_time(2**22 + 3) is None


def test_the_watchers_state_survives_its_file_and_tells_why_it_ended_a_process(
    tmp_path: Path,
) -> None:
    path = tmp_path / "state.json"
    state = WatcherState(
        pid=7,
        generation=3,
        killed={"10": FROZEN, "11": UNHEALTHY, "12": STUCK},
        counts=WatcherCounts(freezes=2, probe_failures={"http": 1}),
        capacity=CapacityState(
            decided=True, target=3, drain=["web-2"], status="draining", job_cores=5, steps={"up": 2}
        ),
    )
    state.write(path)
    read = read_watcher_state(path)
    assert read == state
    assert read is not None
    assert [read.excused(pid) for pid in (10, 11, 12, 13)] == [True, True, False, False]
    assert read.why_ended(12) == STUCK


def test_a_damaged_state_of_the_watcher_counts_as_none(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    assert read_watcher_state(path) is None
    damaged = (
        "{half",
        "[]",
        json.dumps({"generation": "two"}),
        json.dumps({"pid": "x"}),
        # What `serve` and the job slots act on must have its type.
        json.dumps({"capacity": {"target": "3"}}),
        json.dumps({"capacity": {"drain": "web-2"}}),
        json.dumps({"capacity": {"drain": [2]}}),
        json.dumps({"capacity": {"decided": 1}}),
        json.dumps({"capacity": {"job_cores": True}}),
    )
    for text in damaged:
        path.write_text(text)
        assert read_watcher_state(path) is None, text
    path.write_text(json.dumps({"pid": 1, "unknown": True, "counts": {"freezes": 1, "new": 2}}))
    assert read_watcher_state(path) == WatcherState(pid=1, counts=WatcherCounts(freezes=1))


def test_the_budget_of_the_memory_regulator_comes_back_from_the_state_file(
    tmp_path: Path,
) -> None:
    """CTR-16: what every process applies; a budget of the wrong types is no state."""
    path = tmp_path / "state.json"
    WatcherState(pid=3, memory=MemoryState(generation=2, budget={"blade": 5})).write(path)
    state = read_watcher_state(path)
    assert state is not None
    assert (state.memory.generation, state.memory.budget) == (2, {"blade": 5})
    for budget in ({"blade": "5"}, {"blade": 0}, {"blade": True}, ["blade"]):
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["memory"]["budget"] = budget
        path.write_text(json.dumps(raw), encoding="utf-8")
        assert read_watcher_state(path) is None
