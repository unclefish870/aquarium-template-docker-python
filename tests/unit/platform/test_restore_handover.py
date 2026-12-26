"""The handover of a prepared restore to whoever switches the databases (BAK-04, DAT-11)."""

import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from app.platform import locks, restore_handover
from app.platform.restore_handover import CALLER, SERVE, Handover


def _handover(by: str = CALLER, pid: int | None = None) -> Handover:
    return Handover(
        by=by,
        pid=os.getpid() if pid is None else pid,
        job=7,
        name="myprog-1.0.0-backup.tar.gz",
        folder=".restore-1a2b3c4d",
        loaded=None,
        part=None,
        files=5,
        safety="myprog-1.0.0-backup-safety.tar.gz",
        exit_code=0,
        result='{"schema_version":1}',
    )


def test_a_handover_reads_back_as_it_was_written(tmp_path: Path) -> None:
    written = _handover()
    restore_handover.write(tmp_path, written)
    assert restore_handover.read(tmp_path) == written
    assert [p.name for p in tmp_path.iterdir()] == ["restore.json"]  # no half-written file left
    restore_handover.remove(tmp_path)
    assert restore_handover.read(tmp_path) is None


def test_a_damaged_handover_is_none(tmp_path: Path) -> None:
    restore_handover.path_of(tmp_path).write_text("{", encoding="utf-8")
    assert restore_handover.read(tmp_path) is None
    restore_handover.path_of(tmp_path).write_text('{"by": "caller"}', encoding="utf-8")
    assert restore_handover.read(tmp_path) is None


@pytest.mark.texts
def test_a_handover_whose_caller_ended_is_left_over(tmp_path: Path) -> None:
    """A recovery then removes its staging folders; the maintenance mode ends."""
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    lock = tmp_path / "instance.lock"
    restore_handover.write(tmp_path, _handover(pid=ended.pid))
    assert restore_handover.pending(tmp_path, lock) is None
    restore_handover.write(tmp_path, _handover())
    assert restore_handover.pending(tmp_path, lock) == _handover()


def test_a_handover_to_serve_waits_while_serve_runs(tmp_path: Path) -> None:
    lock = tmp_path / "instance.lock"
    restore_handover.write(tmp_path, _handover(SERVE, pid=0))
    assert restore_handover.pending(tmp_path, lock) is None  # no `serve`: left over
    with locks.held(lock, wait=False):
        assert restore_handover.pending(tmp_path, lock) is not None


def test_a_command_line_started_again_finds_the_job_it_queued(tmp_path: Path) -> None:
    assert restore_handover.job_of_call(tmp_path, "A1B2C3") is None
    restore_handover.remember_call(tmp_path, "A1B2C3", 12)
    assert restore_handover.job_of_call(tmp_path, "A1B2C3") == 12


def test_another_process_with_the_callers_number_is_never_taken_for_it(tmp_path: Path) -> None:
    """A number given again later names another process: its start time differs."""
    lock = tmp_path / "instance.lock"
    own = restore_handover.start_time(os.getpid())
    assert own
    restore_handover.write(tmp_path, replace(_handover(), started=own))
    assert restore_handover.pending(tmp_path, lock) is not None
    restore_handover.write(tmp_path, replace(_handover(), started=str(int(own) + 1)))
    assert restore_handover.pending(tmp_path, lock) is None


def test_a_job_entered_again_under_a_new_number_is_the_one_its_call_waits_for(
    tmp_path: Path,
) -> None:
    restore_handover.renumber_calls(tmp_path, 1, 4)  # no note yet: nothing to do
    restore_handover.remember_call(tmp_path, "mine", 1)
    restore_handover.remember_call(tmp_path, "other", 2)
    restore_handover.renumber_calls(tmp_path, 1, 4)
    assert restore_handover.job_of_call(tmp_path, "mine") == 4
    assert restore_handover.job_of_call(tmp_path, "other") == 2


def test_old_notes_of_calls_go_when_a_new_one_is_written(tmp_path: Path) -> None:
    restore_handover.remember_call(tmp_path, "old", 1)
    old = tmp_path / "restore-calls" / "old"
    long_ago = old.stat().st_mtime - restore_handover.CALL_KEPT_SECONDS - 1
    os.utime(old, (long_ago, long_ago))
    restore_handover.remember_call(tmp_path, "new", 2)
    assert restore_handover.job_of_call(tmp_path, "old") is None
    assert restore_handover.job_of_call(tmp_path, "new") == 2
