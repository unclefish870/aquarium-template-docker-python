"""Job processes for real: own process group, the lock handed over, grandchildren ended (DAT-10)."""

import os
import sys
import time
from pathlib import Path

import pytest

from app.modules.jobs.adapters import child_processes
from app.modules.jobs.adapters.child_processes import ChildJobProcess, ChildJobProcesses
from app.platform import locks

# A job that starts a grandchild, writes its number down and then waits.
_FAMILY = """
import subprocess, sys, time
grandchild = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
open(sys.argv[1], "w").write(str(grandchild.pid))
time.sleep(float(sys.argv[2]))
"""


def _start(tmp_path: Path, seconds: float) -> tuple[ChildJobProcess, Path, Path]:
    lock_file, pid_file = tmp_path / "job-1.lock", tmp_path / "grandchild"
    lock = locks.take(lock_file)
    assert lock is not None
    command = [sys.executable, "-c", _FAMILY, str(pid_file), str(seconds)]
    process = ChildJobProcesses(lambda _job: command, os.environ).start(1, lock)
    deadline = time.monotonic() + 10
    while not pid_file.exists() or not pid_file.read_text():
        assert time.monotonic() < deadline
        time.sleep(0.02)
    return process, lock_file, pid_file


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # A zombie is gone for every purpose but its entry in the process table.
    try:
        status = Path(f"/proc/{pid}/stat").read_text(encoding="ascii").split()[2]
    except ProcessLookupError, FileNotFoundError:  # collected in between
        return False
    return status != "Z"


def _ended(process: ChildJobProcess) -> int:
    deadline = time.monotonic() + 10
    while (code := process.poll()) is None:
        assert time.monotonic() < deadline
        time.sleep(0.02)
    return code


def _gone(pid: int) -> bool:
    deadline = time.monotonic() + 5
    while _alive(pid):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True


def test_a_job_process_leads_its_own_group_and_keeps_the_lock(tmp_path: Path) -> None:
    process, lock_file, _ = _start(tmp_path, 60)
    assert os.getpgid(process.pid) == process.pid != os.getpgid(0)
    assert locks.is_held(lock_file)  # the parent closed its copy; the child holds it
    process.terminate()
    assert _ended(process) != 0
    assert not locks.is_held(lock_file)


def test_sigterm_ends_the_job_and_then_what_it_left(tmp_path: Path) -> None:
    process, _, pid_file = _start(tmp_path, 60)
    grandchild = int(pid_file.read_text())
    process.terminate()
    _ended(process)
    assert _gone(grandchild)


def test_what_a_job_leaves_behind_is_ended_with_it(tmp_path: Path) -> None:
    process, _, pid_file = _start(tmp_path, 0)  # ends at once, the grandchild still sleeps
    grandchild = int(pid_file.read_text())
    assert _ended(process) == 0
    assert _gone(grandchild)
    process.kill()  # harmless once it is gone
    assert process.poll() == 0


def test_sigkill_ends_a_job_that_ignores_sigterm(tmp_path: Path) -> None:
    lock = locks.take(tmp_path / "job-1.lock")
    assert lock is not None
    ready = tmp_path / "ignoring"
    ignoring = (
        "import signal, sys, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
        "open(sys.argv[1], 'w').close(); time.sleep(60)"
    )
    command = [sys.executable, "-c", ignoring, str(ready)]
    process = ChildJobProcesses(lambda _job: command, os.environ).start(1, lock)
    deadline = time.monotonic() + 10
    while not ready.exists():  # SIGTERM only once the job ignores it, however slow the start
        assert time.monotonic() < deadline
        time.sleep(0.02)
    process.terminate()
    time.sleep(0.2)
    assert process.poll() is None
    process.kill()
    assert _ended(process) == -9


# A job that ignores SIGTERM, as an item job finishing its items does, with a grandchild at work.
_BUSY = """
import signal, subprocess, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
grandchild = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
open(sys.argv[1], "w").write(str(grandchild.pid))
time.sleep(60)
"""


def test_sigterm_reaches_only_the_job_so_its_workers_finish_their_items(tmp_path: Path) -> None:
    lock, pid_file = locks.take(tmp_path / "job-1.lock"), tmp_path / "grandchild"
    assert lock is not None
    command = [sys.executable, "-c", _BUSY, str(pid_file)]
    process = ChildJobProcesses(lambda _job: command, os.environ).start(1, lock)
    deadline = time.monotonic() + 10
    while not pid_file.exists() or not pid_file.read_text():
        assert time.monotonic() < deadline
        time.sleep(0.02)
    grandchild = int(pid_file.read_text())
    process.terminate()
    time.sleep(0.3)
    assert _alive(grandchild)
    assert process.poll() is None
    process.kill()
    assert _ended(process) == -9
    assert _gone(grandchild)


def test_a_job_process_its_starter_left_is_ended_with_its_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Here the test is still the parent: the ended job process stays a zombie until collected.
    monkeypatch.setattr(child_processes, "KILL_WAIT_SECONDS", 0.2)
    processes = ChildJobProcesses(lambda _job: [], os.environ)
    process, lock_file, pid_file = _start(tmp_path, 60)
    grandchild = int(pid_file.read_text())
    assert not processes.end_left(process.pid, process.parent, grace=5)  # its starter has it
    assert _alive(grandchild)
    # Another starter recorded: the job process counts as left behind.
    assert processes.end_left(process.pid, process.parent + 1, grace=5)
    assert _gone(grandchild)
    assert _ended(process) != 0
    assert not locks.is_held(lock_file)


def test_a_lock_another_process_holds_is_not_taken(tmp_path: Path) -> None:
    lock_file = tmp_path / "job-1.lock"
    with locks.held(lock_file, wait=False) as mine:
        assert mine
        assert locks.take(lock_file) is None
    fd = locks.take(lock_file)
    assert fd is not None
    os.close(fd)


def test_the_kernel_reports_what_a_job_process_used(tmp_path: Path) -> None:
    lock = locks.take(tmp_path / "job-1.lock")
    assert lock is not None
    busy = "sum(range(3_000_000)); b = bytearray(64 * 1024 * 1024)"
    process = ChildJobProcesses(lambda _job: [sys.executable, "-c", busy], dict(os.environ)).start(
        1, lock
    )
    assert process.usage() is None
    assert _ended(process) == 0
    used = process.usage()
    assert used is not None
    cpu_seconds, max_rss = used
    assert cpu_seconds > 0
    assert max_rss >= 64 * 1024 * 1024
