"""Adapter: every job runs as a child process in its own process group (DAT-10).

The executor collects each job process with `os.wait4`, which reports the CPU time and the peak
memory of the process and of the children it waited for; from them the slots learn what a
command needs.
"""

import contextlib
import os
import signal
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

# How long a group may take to end after SIGKILL before end_left stops waiting.
KILL_WAIT_SECONDS = 5.0
POLL_SECONDS = 0.1


class ChildJobProcesses:
    """Starts `python -m app.processes job <id>` with the job's lock.

    Args:
        command: The command line of a job process.
        environ: Its environment, with the program's paths.
    """

    def __init__(self, command: Callable[[int], Sequence[str]], environ: Mapping[str, str]) -> None:
        self._command = command
        self._environ = dict(environ)

    def start(self, job: int, lock: int) -> ChildJobProcess:
        """Starts the process in a new session, so that it leads a process group of its own."""
        try:
            # A fixed command line from the program itself; no shell.
            process = subprocess.Popen(  # noqa: S603
                list(self._command(job)),
                env=self._environ,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
                pass_fds=(lock,),
            )
        finally:
            os.close(lock)  # the child keeps the lock as long as it lives
        return ChildJobProcess(process)

    def end_left(self, pid: int, parent: int, grace: float) -> bool:
        """Ends a group left by its starter: SIGTERM to its leader, then SIGKILL to the group."""
        if _parent_of(pid) == parent:
            return False
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, signal.SIGTERM)
        # The group keeps its number while any member lives, so it is never another one's.
        deadline = time.monotonic() + grace
        while _group_alive(pid) and _leader_alive(pid) and time.monotonic() < deadline:
            time.sleep(POLL_SECONDS)
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, signal.SIGKILL)
        deadline = time.monotonic() + KILL_WAIT_SECONDS
        while _group_alive(pid) and time.monotonic() < deadline:
            time.sleep(POLL_SECONDS)
        return True


def _group_alive(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # it exists, but is not ours
        return True
    return True


def _stat(pid: int) -> list[str]:
    """The fields of /proc/<pid>/stat after the name, which may hold spaces; empty when gone."""
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    except OSError:
        return []
    return text.rsplit(")", 1)[1].split()


def _leader_alive(pid: int) -> bool:
    """Whether the job process still runs; a zombie waiting for PID 1 has ended."""
    fields = _stat(pid)
    return bool(fields) and fields[0] != "Z"


def _parent_of(pid: int) -> int | None:
    fields = _stat(pid)
    return int(fields[1]) if fields else None


class ChildJobProcess:
    """One job process and its group, whose number is the process's own."""

    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self._process = process
        self._usage: tuple[float, int] | None = None

    @property
    def pid(self) -> int:
        """The process, which leads its group."""
        return self._process.pid

    @property
    def parent(self) -> int:
        """This process, which started it."""
        return os.getpid()

    def poll(self) -> int | None:
        """The exit code once it ended; its group's leftovers are killed before it is collected."""
        if self._process.returncode is not None:
            return self._process.returncode
        try:
            ended = os.waitid(os.P_PID, self.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:  # collected elsewhere, for example by PID 1
            ended = None
        if ended is None:
            if self._process.poll() is None:
                return None
            return self._process.returncode
        self._signal(signal.SIGKILL)  # the leader is a zombie: the group's number is still ours
        try:
            _pid, status, resources = os.wait4(self.pid, 0)
        except ChildProcessError:  # collected meanwhile
            return self._process.wait()
        self._process.returncode = os.waitstatus_to_exitcode(status)
        # ru_maxrss is in kibibytes on Linux.
        self._usage = (resources.ru_utime + resources.ru_stime, resources.ru_maxrss * 1024)
        return self._process.returncode

    def usage(self) -> tuple[float, int] | None:
        """CPU seconds and peak bytes, once the process was collected here."""
        return self._usage

    def terminate(self) -> None:
        """SIGTERM to the job process alone; its group is killed once it ended."""
        if self._process.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(self.pid, signal.SIGTERM)

    def kill(self) -> None:
        """SIGKILL to the group."""
        self._signal(signal.SIGKILL)

    def _signal(self, number: signal.Signals) -> None:
        if self._process.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self.pid, number)
