"""The command line's parent with its steward and its child, as in the container (DAT-11, CTR-15).

Each test runs the parent in a process of its own, without `serve`: it starts the deputy, the
command line's steward in a Granian on its socket, for the length of the command. The child is the
program's command line with its call; on request it ends itself with SIGKILL after its command,
as a process killed after its commit and before its answer reached anybody.
"""

import io
import json
import multiprocessing
import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from pathlib import Path

import pytest
from writing_documents import send_until  # aquarium:variant reef

from app.bootstrap import Bootstrap
from app.entrypoints.application import Terminal
from app.entrypoints.cli.calls import Call
from app.entrypoints.cli.parent import Deputy
from app.entrypoints.cli.run import main
from app.entrypoints.web.steward_state import (
    CLI,
    STEWARD_VARIABLE,
    places_of,
    read_counts,
    scribe_counts,  # aquarium:variant reef
    scribe_socket,  # aquarium:variant reef
)
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.modules.system.adapters.document_tool_directory import GROUP  # aquarium:variant reef
from app.platform import request_ids
from app.platform.config_files import ConfigFiles
from app.platform.document_record import Changeset, Put  # aquarium:variant reef
from app.platform.document_writer import DocumentFiles, read_scribe_counts  # aquarium:variant reef
from app.platform.documents import Documents, group_file  # aquarium:variant reef
from app.stewards import log_settings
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

# A group of documents of the tests' own, and how its writers start.
_LOAD = "load"
_CONTEXT = multiprocessing.get_context("forkserver")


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


def _deputy_ended(paths: AppPaths) -> bool:
    pid = int((paths.steward / "deputy.pid").read_text(encoding="ascii"))
    return not Path(f"/proc/{pid}").exists()


def test_a_command_runs_announced_and_the_core_ends_with_it(
    paths: AppPaths, parented: Parented
) -> None:
    done = parented("set", "ui.theme", "dark", "--json")
    assert done.code == ExitCode.SUCCESS, done.stderr
    assert json.loads(done.stdout)["changed"], done.stdout
    assert _deputy_ended(paths)
    counts = read_counts(places_of(paths, CLI).counts)
    assert counts is not None
    assert (counts.requests, counts.resent, counts.workers) == (1, 0, 0)
    assert list(paths.in_flight.iterdir()) == []  # its mark went with it


# aquarium:begin variant reef
def test_a_command_writes_its_documents_through_the_scribe_of_the_deputy(
    paths: AppPaths, parented: Parented
) -> None:
    """DAT-07: the deputy runs the scribe for its commands; the start records through it."""
    system = group_file(paths.documents, GROUP)
    system.unlink()  # the prepared program recorded the tool directory itself, without a scribe
    done = parented("status", "--json")
    assert done.code == ExitCode.SUCCESS, done.stderr
    assert system.exists()
    counts = read_scribe_counts(scribe_counts(paths))
    assert counts is not None
    assert (counts.changes, counts.writes, counts.failed) == (1, 1, 0)
    pid = int((paths.steward / "deputy-scribe.pid").read_text(encoding="ascii"))
    assert not Path(f"/proc/{pid}").exists()  # it ended with the deputy
    assert not scribe_socket(paths).exists()


# aquarium:end variant reef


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
    # The steward's warning reached the event table after the deputy ended (LOG-09).
    listed = cli("dir", "event", "--json")
    assert listed.code == ExitCode.SUCCESS, listed.stderr
    assert "steward_call_restarted" in listed.stdout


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


def test_help_and_version_run_at_once_without_a_deputy(paths: AppPaths, parented: Parented) -> None:
    done = parented("--version")
    assert "runs at once: --version" in done.stderr
    assert not (paths.steward / "deputy.pid").exists()


def test_a_command_started_again_before_its_change_runs_and_asks_again(
    paths: AppPaths, cli: Callable[..., Run]
) -> None:
    assert cli("status").code == ExitCode.SUCCESS
    stdout, stderr = io.StringIO(), io.StringIO()
    terminal = Terminal(io.StringIO(""), stdout, stderr)
    call = Call(request_ids.new_key(), 2, paths.sockets / "steward-cli.sock")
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


# aquarium:begin variant reef
def test_a_restore_beside_the_core_brings_back_the_backups_documents_while_others_write_them(
    paths: AppPaths, cli: Callable[..., Run], tmp_path: Path
) -> None:
    """BAK-04, DAT-07: the switch moves `documents/` aside while the deputy's scribe writes.

    With `serve` stopped a restore runs at once, without the deputy; another command holds the
    deputy meanwhile, and nothing ends its scribe for the switch. A write it read before the switch
    and wrote after it would put the documents of before into the restored folder; one between the
    two moves would find no folder. Writers send to the deputy's scribe the whole time; afterward
    the group holds the backup's document, not the later one, and no writer heard an error.
    """
    files = DocumentFiles(paths.documents, ConfigFiles(paths.config), paths.locks)
    files.write_one(_LOAD, Changeset([Put("items", 1, {"v": "backup"})]))
    made = cli("backup", "--json")
    assert made.code == ExitCode.SUCCESS, made.stderr
    name = json.loads(made.stdout)["name"]
    later = Changeset([Put("items", 1, {"v": "later"}), Put("items", 2, {"v": "later"})])
    files.write_one(_LOAD, later)
    stop = tmp_path / "stop"
    deputy = Deputy(paths, os.environ, _popen)
    with deputy.shared():  # as another command holds it
        socket = str(scribe_socket(paths))
        writers = [
            _CONTEXT.Process(target=send_until, args=(socket, _LOAD, n * 1000, str(stop)))
            for n in range(1, 7)
        ]
        for writer in writers:
            writer.start()
        try:
            # As the parent runs it at once with `serve` stopped: no announcement, no deputy.
            done = cli("restore", name, "--yes", "--json")
        finally:
            stop.touch()
            for writer in writers:
                writer.join(60)
    assert done.code == ExitCode.SUCCESS, done.stderr
    assert [writer.exitcode for writer in writers] == [0] * 6  # no writer heard an error
    Documents.forget_all()
    group = Documents.of(group_file(paths.documents, _LOAD))
    items = {d.doc_id: dict(d) for d in group.all("items")}
    assert items[1] == {"v": "backup"}  # never the document of before the restore
    assert 2 not in items


# aquarium:end variant reef


def _popen(command: Sequence[str], environ: Mapping[str, str]) -> subprocess.Popen[bytes]:
    return subprocess.Popen(list(command), env=dict(environ))  # noqa: S603 - the program's own


def test_the_deputy_logs_with_the_shipped_settings_when_the_program_refuses_its_own(
    paths: AppPaths, cli: Callable[..., Run], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert cli("set", "log.level", "error").code == ExitCode.SUCCESS
    monkeypatch.delenv(STEWARD_VARIABLE, raising=False)  # `serve` does not run
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    assert (
        log_settings(paths).settings.level == "error"
    )  # the stored ones, read without changing them
    monkeypatch.setenv("LOG_LEVEL", "loud")  # refused; the command reports it itself
    assert log_settings(paths).settings == Bootstrap(paths).shipped_log()
