"""Job processes for real: own process group, the lock handed over, grandchildren ended, the
output passed on and kept (DAT-10)."""

import io
import os
import sys
import time
from collections.abc import Buffer, Sequence
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.modules.jobs.adapters import child_processes
from app.modules.jobs.adapters.child_processes import (
    OUTPUT_BATCH,
    ChildJobProcess,
    ChildJobProcesses,
)
from app.modules.jobs.application.ports.output_store import Stream
from app.modules.jobs.domain.job import OUTPUT_LINE_CHARS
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


def test_what_a_running_job_and_its_children_use_is_measured(tmp_path: Path) -> None:
    """UI-13: the first call starts counting; then the share of a core and the bytes of the tree."""
    lock = locks.take(tmp_path / "job-1.lock")
    assert lock is not None
    # A child that keeps a core busy and holds 64 MiB, under a job process that only waits.
    child = "b = bytearray(64 * 1024 * 1024)\nwhile True: pass"
    family = (
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, '-c', {child!r}])\n"
        "time.sleep(60)"
    )
    process = ChildJobProcesses(
        lambda _job: [sys.executable, "-c", family], dict(os.environ)
    ).start(1, lock)
    try:
        assert process.load() is None
        deadline = time.monotonic() + 10
        load = None
        while load is None or load[1] < 64 * 1024 * 1024:
            assert time.monotonic() < deadline
            time.sleep(0.5)
            load = process.load()
        assert load[0] > 20.0
    finally:
        process.kill()
        _ended(process)
    assert process.load() is None


class _Kept:
    """Records what the reader hands over, per call; `fail` makes every call raise."""

    def __init__(self, *, fail: bool = False) -> None:
        self.calls: list[list[tuple[str, str]]] = []
        self.fail = fail

    def __call__(self, job: int, lines: Sequence[tuple[Stream, str]]) -> None:
        assert job == 1
        if self.fail:
            raise OSError("database is locked")
        self.calls.append(list(lines))

    @property
    def lines(self) -> list[tuple[str, str]]:
        return [line for call in self.calls for line in call]


class _Passed(io.BytesIO):
    """The container's output that records every write: where the output is cut on its way."""

    def __init__(self) -> None:
        super().__init__()
        self.writes: list[bytes] = []

    def write(self, data: Buffer) -> int:
        self.writes.append(bytes(data))
        return super().write(data)


def _run_writing(
    tmp_path: Path, code: str, kept: _Kept, out: io.BytesIO | None = None
) -> tuple[int, bytes, bytes]:
    """Runs `code` as a job process whose output is kept; returns its code and what passed on."""
    lock = locks.take(tmp_path / "job-1.lock")
    assert lock is not None
    out, err = out or io.BytesIO(), io.BytesIO()
    processes = ChildJobProcesses(
        lambda _job: [sys.executable, "-c", code],
        dict(os.environ),
        kept,
        {"stdout": out, "stderr": err},
    )
    code_ = _ended(processes.start(1, lock))
    return code_, out.getvalue(), err.getvalue()


def test_the_output_passes_on_unchanged_and_is_kept_line_by_line(tmp_path: Path) -> None:
    code = (
        "import sys\n"
        "print('first', flush=True)\n"
        "print('\\x1b[31mred\\x1b[0m', file=sys.stderr, flush=True)\n"
        "sys.stdout.write('50%\\r100%\\r\\n')\n"
        "sys.stdout.write('ü without a break')\n"
    )
    kept = _Kept()
    exit_code, out, err = _run_writing(tmp_path, code, kept)
    assert exit_code == 0
    assert out == "first\n50%\r100%\r\nü without a break".encode()
    assert err == b"\x1b[31mred\x1b[0m\n"
    # A carriage return shows what a terminal would: the progress bar's last state.
    assert sorted(kept.lines) == sorted(
        [
            ("stdout", "first"),
            ("stderr", "\x1b[31mred\x1b[0m"),
            ("stdout", "100%"),
            ("stdout", "ü without a break"),
        ]
    )
    assert [text for stream, text in kept.lines if stream == "stdout"] == [
        "first",
        "100%",
        "ü without a break",
    ]


def test_a_long_line_is_kept_in_pieces_and_many_lines_in_batches(tmp_path: Path) -> None:
    long = OUTPUT_LINE_CHARS * 2 + 5
    code = f"print('x' * {long})\nfor n in range(1000): print(n)"
    kept = _Kept()
    assert _run_writing(tmp_path, code, kept)[0] == 0
    texts = [text for _stream, text in kept.lines]
    assert [len(text) for text in texts[:3]] == [OUTPUT_LINE_CHARS, OUTPUT_LINE_CHARS, 5]
    assert texts[3:] == [str(n) for n in range(1000)]
    assert max(len(call) for call in kept.calls) <= OUTPUT_BATCH
    assert len(kept.calls) >= 1000 // OUTPUT_BATCH


def test_a_long_line_is_cut_between_characters_never_inside_one(tmp_path: Path) -> None:
    # One byte first, then characters of two bytes: a cut after a fixed number of bytes splits one.
    text = "x" + "ä" * (6 * OUTPUT_LINE_CHARS)
    kept = _Kept()
    exit_code, out, _err = _run_writing(tmp_path, f"import sys\nsys.stdout.write({text!r})", kept)
    assert exit_code == 0
    assert out == text.encode()
    texts = [line for _stream, line in kept.lines]
    assert "".join(texts) == text  # no character lost or replaced
    assert max(len(line) for line in texts) <= OUTPUT_LINE_CHARS


def test_the_output_passes_on_in_whole_lines_so_that_two_jobs_never_mix_in_one(
    tmp_path: Path,
) -> None:
    # A line that the job writes in pieces, with pauses in which another job could write.
    code = (
        "import sys, time\n"
        "for piece in ('one ', 'line ', 'of a job\\n', 'two\\nthree\\n', 'and no end'):\n"
        "    sys.stdout.write(piece)\n"
        "    sys.stdout.flush()\n"
        "    time.sleep(0.3)\n"
    )
    out = _Passed()
    assert _run_writing(tmp_path, code, _Kept(), out)[0] == 0
    assert out.getvalue() == b"one line of a job\ntwo\nthree\nand no end"
    assert all(write.endswith(b"\n") for write in out.writes[:-1])
    assert out.writes[0] == b"one line of a job\n"
    assert out.writes[-1] == b"and no end"  # what has no end passes on when the job ends


def test_a_store_that_fails_never_blocks_the_job(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    # Far more than a pipe holds: the job ends only if the reader drains it all the same.
    code = "import sys\nfor _ in range(2000): sys.stdout.write('y' * 199 + '\\n')"
    exit_code, out, _err = _run_writing(tmp_path, code, _Kept(fail=True))
    assert exit_code == 0
    assert len(out) == 2000 * 200
    failed = [record for record in events.records if record.msg == Event.JOB_OUTPUT_FAILED]
    assert len(failed) == 1  # once per job, not per batch


def test_without_a_store_the_output_goes_straight_to_the_container(tmp_path: Path) -> None:
    lock = locks.take(tmp_path / "job-1.lock")
    assert lock is not None
    command = [sys.executable, "-c", "print('direct')"]
    process = ChildJobProcesses(lambda _job: command, dict(os.environ)).start(1, lock)
    assert _ended(process) == 0
