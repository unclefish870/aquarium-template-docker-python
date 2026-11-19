"""The command line's parent with its broker and its child, as in the container (DAT-11, CTR-15).

Each test runs the parent in a process of its own, without `serve`: it starts the core, the
command line's broker in a Granian on its socket, for the length of the command. The child is the
program's command line with its call; on request it ends itself with SIGKILL after its command,
as a process killed after its commit and before its answer reached anybody.
"""

import io
import json
import os
import subprocess
import sys
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Terminal
from app.entrypoints.cli.calls import Call
from app.entrypoints.cli.run import main
from app.entrypoints.web.broker_state import (
    CLI,
    places_of,
    planner_counts,
    planner_socket,
    read_counts,
)
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.modules.system.adapters.tinydb_tool_directory import GROUP
from app.platform import request_ids
from app.platform.documents import group_file
from app.platform.planner import read_planner_counts
from conftest import Run
from databases import live

# The program's command line with its call, as `python -m app` runs the child; `TEST_DIE_TIMES`
# makes it kill itself after the command in its first tries.
_CHILD = """
import os, signal, sys
from app.bootstrap import Bootstrap
from app.entrypoints.cli.calls import CALL_VARIABLE, call_of
from app.entrypoints.cli.run import main
from app.bootstrap import paths_from
call = call_of(os.environ)
os.environ.pop(CALL_VARIABLE, None)
code = main(sys.argv[1:], Bootstrap(paths_from(os.environ)), call=call)
if call is not None and call.ended is None and call.attempt <= int(os.environ["TEST_DIE_TIMES"]):
    sys.stdout.flush()
    os.kill(os.getpid(), signal.SIGKILL)
sys.exit(code)
"""
# The parent, as `python -m app` runs it, with the child above.
_PARENT = """
import os, sys
from app.entrypoints.cli.parent import Parent
from app.bootstrap import paths_from
child = [sys.executable, "-c", os.environ["TEST_CHILD"]]
def here(words):
    raise SystemExit("runs at once: " + " ".join(words))
parent = Parent(paths_from(os.environ), os.environ, child, here, terminal=False)
sys.exit(parent.run(sys.argv[1:]))
"""

type Parented = Callable[..., Run]


@pytest.fixture
def parented(paths: AppPaths, cli: Callable[..., Run]) -> Parented:
    """Runs a command line through the parent; the program is prepared first."""
    assert cli("status").code == ExitCode.SUCCESS

    def run(*argv: str, die: int = 0) -> Run:
        environ = {
            **os.environ,
            PATHS_VARIABLE: paths_variable(paths),
            "TEST_CHILD": _CHILD,
            "TEST_DIE_TIMES": str(die),
        }
        done = subprocess.run(  # noqa: S603 - the test's own interpreter and code
            [sys.executable, "-c", _PARENT, *argv],
            env=environ,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        return Run(done.returncode, done.stdout, done.stderr)

    return run


def _roles(paths: AppPaths, name: str) -> int:
    with closing(live(paths.core_db)) as connection:
        found = connection.execute("SELECT COUNT(*) FROM auth_group WHERE name = ?", (name,))
        return int(found.fetchone()[0])


def _core_ended(paths: AppPaths) -> bool:
    pid = int((paths.broker / "core.pid").read_text(encoding="ascii"))
    return not Path(f"/proc/{pid}").exists()


def test_a_command_runs_announced_and_the_core_ends_with_it(
    paths: AppPaths, parented: Parented
) -> None:
    done = parented("set", "ui.language", "de", "--json")
    assert done.code == ExitCode.SUCCESS, done.stderr
    assert json.loads(done.stdout)["changed"], done.stdout
    assert _core_ended(paths)
    counts = read_counts(places_of(paths, CLI).counts)
    assert counts is not None
    assert (counts.requests, counts.resent, counts.workers) == (1, 0, 0)
    assert list(paths.in_flight.iterdir()) == []  # its mark went with it


def test_a_command_writes_its_documents_through_the_cores_planner(
    paths: AppPaths, parented: Parented
) -> None:
    """DAT-07: the core runs the planner for its commands; the start records through it."""
    system = group_file(paths.documents, GROUP)
    system.unlink()  # the prepared program recorded the tool directory itself, without a planner
    done = parented("status", "--json")
    assert done.code == ExitCode.SUCCESS, done.stderr
    assert system.exists()
    counts = read_planner_counts(planner_counts(paths))
    assert counts is not None
    assert (counts.changes, counts.writes, counts.failed) == (1, 1, 0)
    pid = int((paths.broker / "core-planner.pid").read_text(encoding="ascii"))
    assert not Path(f"/proc/{pid}").exists()  # it ended with the core
    assert not planner_socket(paths).exists()


def test_a_command_killed_after_its_change_starts_again_and_changes_nothing_twice(
    paths: AppPaths, parented: Parented, cli: Callable[..., Run]
) -> None:
    done = parented("new", "role", "editor", "--like", "read", "--json", die=1)
    assert done.code == ExitCode.SUCCESS, done.stderr
    assert "starts again" in done.stderr
    assert _roles(paths, "editor") == 1  # a second run would have refused: it exists
    counts = read_counts(places_of(paths, CLI).counts)
    assert counts is not None
    assert (counts.requests, counts.resent) == (1, 1)
    # The broker's warning reached the event table after the core ended (LOG-09).
    listed = cli("dir", "event", "--json")
    assert listed.code == ExitCode.SUCCESS, listed.stderr
    assert "broker_call_restarted" in listed.stdout


def test_a_command_that_ends_its_process_twice_is_reported_and_not_started_again(
    paths: AppPaths, parented: Parented
) -> None:
    done = parented("new", "role", "auditor", "--like", "read", die=5)
    assert done.code == ExitCode.UNEXPECTED
    assert "ended the program twice" in done.stderr
    assert _roles(paths, "auditor") == 1
    counts = read_counts(places_of(paths, CLI).counts)
    assert counts is not None
    assert (counts.resent, counts.poison) == (1, 1)


def test_help_and_version_run_at_once_without_a_core(paths: AppPaths, parented: Parented) -> None:
    done = parented("--version")
    assert "runs at once: --version" in done.stderr
    assert not (paths.broker / "core.pid").exists()


def test_a_command_started_again_before_its_change_runs_and_asks_again(
    paths: AppPaths, cli: Callable[..., Run]
) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    stdout, stderr = io.StringIO(), io.StringIO()
    terminal = Terminal(io.StringIO(""), stdout, stderr)
    call = Call(request_ids.new_key(), 2, paths.sockets / "broker-cli.sock")
    argv = ["new", "role", "viewer", "--like", "read"]
    code = main(argv, Bootstrap(paths, {}), terminal, call=call)
    assert code == ExitCode.SUCCESS, stderr.getvalue()
    assert "starts again" in stderr.getvalue()
    assert _roles(paths, "viewer") == 1
    # The same call once more finds its stored answer and changes nothing.
    again = io.StringIO()
    code = main(argv, Bootstrap(paths, {}), Terminal(io.StringIO(""), io.StringIO(), again), call)
    assert code == ExitCode.SUCCESS, again.getvalue()
    assert _roles(paths, "viewer") == 1
