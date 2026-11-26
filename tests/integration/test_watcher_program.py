"""The watcher as its own process, with real processes that register themselves (CTR-15, DAT-11).

`python -m app.watching` runs as `serve` and the command line's deputy start it, with its real probe
of the databases through multiwriter. Its events go to its spool, as the worker process later
takes them into the event table (LOG-09).
"""

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import asdict

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.web.steward_state import STEWARD_VARIABLE, watcher_spool
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.platform import request_ids, watched
from app.platform.watcher_state import STUCK, read_watcher_state, state_file

# A process with a database, as every child of `serve` is: it registers itself, then waits.
_REGISTERED = """
import sys, time
from pathlib import Path
from app.platform import watched
watched.register(Path(sys.argv[1]))
print("registered", flush=True)
def waiting_for_a_lock_that_never_comes():
    time.sleep(120)
waiting_for_a_lock_that_never_comes()
"""


def _environ(paths: AppPaths) -> dict[str, str]:
    log = asdict(Bootstrap(paths).shipped_log())  # as `serve` hands its settings over
    return {
        **os.environ,
        PATHS_VARIABLE: paths_variable(paths),
        STEWARD_VARIABLE: json.dumps({"threads": 32, "short": 4, "log": log}),
    }


@pytest.fixture
def watcher(paths: AppPaths) -> Iterator[subprocess.Popen[bytes]]:
    for folder in (paths.registered, paths.in_flight, paths.sockets, paths.steward):
        folder.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen([sys.executable, "-m", "app.watching"], env=_environ(paths))
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        state = read_watcher_state(state_file(paths.watcher))
        if state is not None and state.pid == process.pid:
            break
        assert process.poll() is None, "the watcher ended at its start"
        time.sleep(0.05)
    else:
        pytest.fail("the watcher wrote no state")
    yield process
    if process.poll() is None:
        process.terminate()
        process.wait(30)


def _registered(paths: AppPaths) -> subprocess.Popen[str]:
    environ = {**os.environ, watched.WATCHED_VARIABLE: "1"}
    child = subprocess.Popen(  # noqa: S603 - the test's own child
        [sys.executable, "-c", _REGISTERED, str(paths.registered)],
        env=environ,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert child.stdout is not None
    assert child.stdout.readline().strip() == "registered"
    return child


def _events(paths: AppPaths, event: str, seconds: float = 15.0) -> list[dict[str, object]]:
    """The spooled entries of an event, once one is there."""
    spool = watcher_spool(paths)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if spool.exists():
            found = [json.loads(line) for line in spool.read_text(encoding="utf-8").splitlines()]
            matching = [entry for entry in found if entry["event"] == event]
            if matching:
                return matching
        time.sleep(0.05)
    return []


def test_a_killed_process_is_a_hard_end_and_the_database_is_probed(
    paths: AppPaths, watcher: subprocess.Popen[bytes]
) -> None:
    child = _registered(paths)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        state = read_watcher_state(state_file(paths.watcher))
        if state is not None and state.watched == 1:
            break
        time.sleep(0.05)
    child.kill()
    child.wait(10)
    assert child.stdout is not None
    child.stdout.close()
    (entry,) = _events(paths, "watcher_process_ended")
    fields = entry["fields"]
    assert isinstance(fields, dict)
    assert (fields["pid"], fields["net"]) == (child.pid, "pidfd")
    assert not watched.registration_path(paths.registered, child.pid).exists()
    # The event is logged at once, the state written at the loop's next turn.
    deadline = time.monotonic() + 10
    state = read_watcher_state(state_file(paths.watcher))
    while (state is None or state.counts.hard_ends == 0) and time.monotonic() < deadline:
        time.sleep(0.05)
        state = read_watcher_state(state_file(paths.watcher))
    assert state is not None
    assert state.counts.hard_ends == 1
    assert state.counts.freezes == 0  # the probe answered: nothing froze
    assert watcher.poll() is None


@pytest.mark.usefixtures("watcher")
def test_a_command_beyond_its_limit_has_its_stacks_logged_and_exactly_it_is_ended(
    paths: AppPaths,
) -> None:
    stuck = _registered(paths)
    other = _registered(paths)
    key = request_ids.text(request_ids.new_key())
    mark = paths.in_flight / f"{stuck.pid}-0-{key}"
    mark.write_text(json.dumps({"kind": "command", "limit": 0.5, "since": time.time()}))
    (entry,) = _events(paths, "watcher_request_stuck")
    fields = entry["fields"]
    assert isinstance(fields, dict)
    assert (fields["request_id"], fields["pid"], fields["limit"]) == (key, stuck.pid, 0.5)
    stacks = str(fields["stacks"])
    assert "waiting_for_a_lock_that_never_comes" in stacks  # Python's stacks
    assert "thread" in stacks  # and where each thread waits in the kernel
    assert stuck.wait(10) == -signal.SIGKILL
    assert other.poll() is None  # exactly the one process
    state = read_watcher_state(state_file(paths.watcher))
    assert state is not None
    assert state.why_ended(stuck.pid) == STUCK
    for child in (stuck, other):
        child.kill()
        child.wait(10)
        assert child.stdout is not None
        child.stdout.close()


def test_the_watcher_ends_with_sigterm_and_leaves_no_state(
    paths: AppPaths, watcher: subprocess.Popen[bytes]
) -> None:
    watcher.terminate()
    assert watcher.wait(30) == 0
    assert not state_file(paths.watcher).exists()


def test_the_probe_reads_the_databases_through_multiwriter(paths: AppPaths) -> None:
    probe = subprocess.Popen(
        [sys.executable, "-m", "app.watching", "probe"],
        env=_environ(paths),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert probe.stdin is not None and probe.stdout is not None
    assert probe.stdout.readline().strip() == "ready"
    probe.stdin.write("?\n")
    probe.stdin.flush()
    assert probe.stdout.readline().strip() == "ok"  # no database yet: nothing to read
    probe.stdin.close()
    assert probe.wait(10) == 0
    probe.stdout.close()
