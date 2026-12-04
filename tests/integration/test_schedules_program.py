"""Schedules through the wired program: the CLI, the clock, the queue (DAT-16)."""

import io
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.modules.schedules import ScheduleClock
from conftest import Run

type Cli = Callable[..., Run]


class _Tty(io.StringIO):
    """Standard input of a terminal, which answers the question."""

    def isatty(self) -> bool:
        return True


def _program(paths: AppPaths) -> Application:
    return Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))


def _schedules(cli: Cli) -> dict[str, dict[str, object]]:
    run = cli("dir", "schedule", "--json")
    assert run.code == ExitCode.SUCCESS, run.stderr
    return {s["name"]: s for s in json.loads(run.stdout)["schedules"]}


def test_the_backup_schedule_is_there_and_held_until_it_is_unheld(cli: Cli) -> None:
    preset = _schedules(cli)["backup"]
    assert (
        preset["when"],
        preset["line"],
        preset["held"],
        preset["next_run"],
        preset["preset"],
    ) == (
        "0 3 * * *",
        "backup",
        True,
        None,
        True,
    )
    listed = cli("dir", "schedule", "--lang", "en")
    assert "backup" in listed.stdout and "held" in listed.stdout
    run = cli("unhold", "schedule", "backup", "--json")
    assert run.code == ExitCode.SUCCESS, run.stderr
    changed = json.loads(run.stdout)["schedule"]
    assert changed["held"] is False
    assert changed["version"] == 2
    assert datetime.fromisoformat(changed["next_run"]) > datetime.now(UTC)


def test_a_schedule_takes_a_command_line_and_short_forms(cli: Cli) -> None:
    run = cli("new", "schedule", "often", "every 15m", "--command", "verify b.tar.gz")
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert "often" in run.stdout
    often = _schedules(cli)["often"]
    assert (often["when"], often["line"], often["owner"]) == (
        "*/15 * * * *",
        "verify b.tar.gz",
        None,
    )
    for when, line, detail in (
        ("every 7m", "verify b.tar.gz", "*/7 * * * *"),
        ("@daily", "serve", "cannot be scheduled"),
        ("@daily", "verify b.tar.gz --json", "takes no options"),
        ("@daily", "unknown thing", "no command line"),
    ):
        refused = cli("new", "schedule", "x", when, "--command", line)
        assert refused.code == ExitCode.USAGE, (line, refused.stdout)
        assert detail in refused.stderr


# aquarium:begin block example
def test_a_schedule_of_a_deleting_command_asks_first_with_its_dry_run(
    cli: Cli, paths: AppPaths
) -> None:
    assert cli("status").code == ExitCode.SUCCESS  # the first start sets up the empty data volume
    folder = paths.data / "files" / "photos"
    folder.mkdir(parents=True)
    (folder / "a.jpg").write_bytes(b"a")
    line = f"run checksum {folder}"
    refused = cli("new", "schedule", "sums", "@daily", "--command", line)
    assert refused.code == ExitCode.USAGE  # no terminal to answer, and no --yes
    assert "sums" not in _schedules(cli)
    asked = cli("new", "schedule", "sums", "@daily", "--command", line, stdin=_Tty("yes\n"))
    assert asked.code == ExitCode.SUCCESS, asked.stderr
    assert "a.jpg" in asked.stderr  # the preview of what the command would change
    assert "sums" in _schedules(cli)
    quiet = cli("edit", "schedule", "sums", "--when", "@hourly")
    assert quiet.code == ExitCode.SUCCESS, quiet.stderr  # no new command line, no question


# aquarium:end block example


def test_run_schedule_queues_a_run_and_dir_job_shows_the_history(cli: Cli) -> None:
    cli("status")  # migrates the core database
    assert cli("new", "schedule", "nightly", "@daily", "--command", "verify b.tar.gz").code == 0
    run = cli("run", "schedule", "nightly", "--json")
    assert run.code == ExitCode.SUCCESS, run.stderr
    job = json.loads(run.stdout)["job"]
    history = cli("dir", "job", "--schedule", "nightly", "--json")
    assert [j["id"] for j in json.loads(history.stdout)["jobs"]] == [job]
    assert json.loads(history.stdout)["jobs"][0]["schedule"] == "nightly"
    assert json.loads(cli("dir", "job", "--schedule", "other", "--json").stdout)["jobs"] == []
    deleted = cli("del", "schedule", "nightly", "--yes")
    assert deleted.code == ExitCode.SUCCESS, deleted.stderr
    assert "nightly" not in _schedules(cli)
    assert cli("dir", "job", "--schedule", "nightly", "--json").code == 0  # the runs stay


def test_the_clock_of_the_worker_process_queues_a_due_schedule(cli: Cli, paths: AppPaths) -> None:
    cli("status")
    assert cli("new", "schedule", "nightly", "@hourly", "--command", "verify b.tar.gz").code == 0
    app = _program(paths)
    clock = app.sessions["serve"].parts.clock  # type: ignore[attr-defined]  # only the session of `serve` has it
    assert isinstance(clock, ScheduleClock)
    assert clock.tick() == ()
    later = datetime.now(UTC) + timedelta(hours=2)
    clock._now = lambda: later
    (job,) = clock.tick()
    assert app.queue is not None
    queued = app.queue.store.get(job)
    assert queued is not None
    assert (queued.command, queued.way, queued.actor) == ("verify", "schedule", None)
    assert clock.tick() == ()  # the run still waits: no overlap


@pytest.mark.parametrize("missing", ["--command"])
def test_new_schedule_needs_its_command_line(cli: Cli, missing: str) -> None:
    run = cli("new", "schedule", "x", "@daily")
    assert run.code == ExitCode.USAGE
    assert missing in run.stderr
