"""The command line's parent (DAT-11): which command lines it announces, and how."""

from pathlib import Path

import pytest

from app.entrypoints.cli.calls import COMMAND, SESSION, Call
from app.entrypoints.cli.parent import Plan, _unmarked, plan, serve_runs
from app.entrypoints.web.steward_state import CLI, places_of
from app.kernel.events import Event
from app.kernel.paths import AppPaths
from app.platform import request_ids
from app.platform.event_table import take_spool


@pytest.mark.parametrize(
    "argv",
    [
        ["--help"],
        ["new", "user", "--help"],
        ["--version"],
        ["health"],
        ["serve"],
        [],
        ["nonsense"],
    ],
)
def test_help_version_health_serve_and_no_command_run_at_once(argv: list[str]) -> None:
    assert plan(argv, serve_runs=lambda: True, stdin_is_terminal=True) is None


def test_restore_without_serve_runs_at_once_as_the_way_back_after_an_update() -> None:
    assert plan(["restore", "b.tar"], serve_runs=lambda: False, stdin_is_terminal=True) is None
    announced = plan(["restore", "b.tar"], serve_runs=lambda: True, stdin_is_terminal=True)
    assert announced == Plan(COMMAND, "restore", restartable=True)


def test_a_command_is_announced_and_may_start_again() -> None:
    planned = plan(["set", "ui.language", "de"], serve_runs=lambda: False, stdin_is_terminal=False)
    assert planned == Plan(COMMAND, "set", restartable=True)


def test_a_command_that_reads_the_standard_input_does_not_start_again() -> None:
    planned = plan(["restore", "-", "--yes"], serve_runs=lambda: True, stdin_is_terminal=False)
    assert planned == Plan(COMMAND, "restore", restartable=False)


def test_an_export_to_the_standard_output_is_not_started_again() -> None:
    """DAT-11: its file reached the output already; with `--json` it waits for a download."""
    handed = plan(["export", "job"], serve_runs=lambda: True, stdin_is_terminal=True)
    assert handed == Plan(COMMAND, "export job", restartable=False)
    waiting = plan(["export", "job", "--json"], serve_runs=lambda: True, stdin_is_terminal=True)
    assert waiting == Plan(COMMAND, "export job", restartable=True)


def test_a_secret_from_a_pipe_is_gone_after_a_start_but_a_terminal_asks_again() -> None:
    piped = plan(["new", "user", "anna"], serve_runs=lambda: True, stdin_is_terminal=False)
    assert piped == Plan(COMMAND, "new user", restartable=False)
    asked = plan(["new", "user", "anna"], serve_runs=lambda: True, stdin_is_terminal=True)
    assert asked == Plan(COMMAND, "new user", restartable=True)


@pytest.mark.parametrize("argv", [["shell"], ["manage", "check"]])
def test_a_session_is_announced_and_never_starts_again(argv: list[str]) -> None:
    planned = plan(argv, serve_runs=lambda: True, stdin_is_terminal=True)
    assert planned is not None
    assert (planned.kind, planned.restartable) == (SESSION, False)


def test_serve_runs_from_its_first_moment_as_the_containers_first_process(
    tmp_path: Path, paths: AppPaths
) -> None:
    """Before `serve` holds its lock, a command waits for its steward instead of a core (CTR-15)."""
    first = tmp_path / "cmdline"
    first.write_bytes(b"python3\0-m\0app\0serve\0")
    assert serve_runs(paths, first)
    first.write_bytes(b"python3\0-m\0app\0restore\0b.tar\0")  # the way back after an update
    assert not serve_runs(paths, first)
    assert not serve_runs(paths, tmp_path / "none")  # outside a container


def test_a_command_its_steward_could_not_mark_runs_and_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = AppPaths(tmp_path / "app", tmp_path / "config", tmp_path / "data", tmp_path / "secrets")
    spool = places_of(paths, CLI).spool
    spool.parent.mkdir(parents=True)
    key = request_ids.new_key()
    _unmarked(paths, Call(key, 1, tmp_path / "cli.sock"), 4242, "no steward")
    assert "event=steward_call_unmarked" in capsys.readouterr().err
    (entry,) = take_spool(spool)
    assert (entry.level, entry.event) == ("warning", Event.STEWARD_CALL_UNMARKED.value)
    assert entry.fields == {
        "request_id": request_ids.text(key),
        "pid": 4242,
        "detail": "no steward",
    }
