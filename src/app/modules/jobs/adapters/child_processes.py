"""Adapter: every job runs as a child process in its own process group (DAT-10).

The executor collects each job process with `os.wait4`, which reports the CPU time and the peak
memory of the process and of the children it waited for; from them the slots learn what a
command needs.

What a job process writes to stdout and stderr goes through a pipe: a thread per job passes every
byte on to this process's own stream unchanged, so the container's log stays as it was (LOG-08),
and hands the lines in batches to the output store, so the interface can show them. The thread
never writes the database itself: a thread of the batches does, so that a database that refuses or
waits never keeps it from draining the pipes. Lines the database refuses wait, `OUTPUT_WAITING_MOST`
at most, and are stored with the next batch; those that found no room are counted, and a line in
the output says how many are missing, where they are missing. Lines still waiting when the job
ends while the database refuses are not stored. The container's log has them all.

A process that left the job's group, for example a daemon with `setsid`, can hold the pipe open
after the job ended. Collecting the job waits `OUTPUT_WAIT_SECONDS` for the rest of the output, then
the thread closes its read ends, names the cut in a line of the output and ends with the thread of
the batches; what that process writes later goes nowhere.
"""

import contextlib
import logging
import os
import selectors
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import IO

from app.kernel.background import Batches
from app.kernel.events import Event
from app.kernel.threads import ProgramThread
from app.modules.jobs.application.ports.output_store import Stream
from app.modules.jobs.domain.job import OUTPUT_LINE_CHARS
from app.platform.database import DatabaseError, of_the_record

logger = logging.getLogger(__name__)

# How long a group may take to end after SIGKILL before end_left stops waiting.
KILL_WAIT_SECONDS = 5.0
POLL_SECONDS = 0.1
# The exit code of a job process another process collected first, so that none is known (255).
CODE_UNKNOWN = 255
# Lines one transaction stores at most, and seconds at most before kept-back lines are stored.
OUTPUT_BATCH = 200
OUTPUT_FLUSH_SECONDS = 0.5
# Lines that wait at most while the database refuses them; newer ones are counted as missing.
OUTPUT_WAITING_MOST = 2_000
# How long collecting a job waits for the rest of its output; then the output of a process outside
# the job's group that still holds the pipe, for example a daemon, is cut.
OUTPUT_WAIT_SECONDS = 5.0
# The line in the output where it was cut.
CUT_LINE = "[output cut here: a process outside the job still held it open after the job ended]"
_CHUNK = 65_536
# Bytes of a line without a line break after which a piece of it is kept already.
_PARTIAL_BYTES = 4 * OUTPUT_LINE_CHARS

type Record = Callable[[int, Sequence[tuple[Stream, str]]], None]


class ChildJobProcesses:
    """Starts `python -m app.processes job <id>` with the job's lock.

    Args:
        command: The command line of a job process.
        environ: Its environment, with the program's paths.
    """

    def __init__(
        self,
        command: Callable[[int], Sequence[str]],
        environ: Mapping[str, str],
        record: Record | None = None,
        passes: Mapping[Stream, IO[bytes]] | None = None,
    ) -> None:
        self._command = command
        self._environ = dict(environ)
        self._record = record
        self._passes = passes

    def start(self, job: int, lock: int) -> ChildJobProcess:
        """Starts the process in a new session, so that it leads a process group of its own."""
        piped = subprocess.PIPE if self._record is not None else None
        try:
            # A fixed command line from the program itself; no shell.
            process = subprocess.Popen(  # noqa: S603 - the program's own command line, no shell
                list(self._command(job)),
                env=self._environ,
                stdin=subprocess.DEVNULL,
                stdout=piped,
                stderr=piped,
                start_new_session=True,
                pass_fds=(lock,),
            )
        finally:
            os.close(lock)  # the child keeps the lock as long as it lives
        reader = None
        if self._record is not None and process.stdout is not None and process.stderr is not None:
            pipes: dict[Stream, IO[bytes]] = {"stdout": process.stdout, "stderr": process.stderr}
            reader = OutputReader(job, pipes, self._record, self._passes or _own_streams())
            reader.start()
        return ChildJobProcess(process, reader)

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


def _character_start(data: bytes, limit: int) -> int:
    """Where to cut `data` at `limit` bytes or just before, so that no UTF-8 character is split.

    A character has at most four bytes, all but its first of the form `10xxxxxx`: the cut moves
    back over those, by three at most, so that bytes that are no UTF-8 are still cut.
    """
    cut = limit
    while cut > limit - 3 and data[cut] & 0xC0 == 0x80:  # noqa: PLR2004 - the bits of UTF-8
        cut -= 1
    return cut


def _own_streams() -> dict[Stream, IO[bytes]]:
    """This process's stdout and stderr as bytes, where a job's output goes on to."""
    return {"stdout": sys.stdout.buffer, "stderr": sys.stderr.buffer}


class OutputReader(ProgramThread):
    """Reads a job process's stdout and stderr until both close.

    The output goes on to `passes` unchanged, in whole lines: each write ends at a line break, so
    that the lines of two jobs that write at the same time never mix inside one. Only a line
    without a break goes on in pieces, once it is longer than `_PARTIAL_BYTES`, and its rest when
    the stream closes. The lines go to `record` in batches (kernel/background.py); a line ends at
    a line break, its last carriage return shows only what a terminal would (a progress bar's
    last state), and a longer line is cut into pieces of `OUTPUT_LINE_CHARS`, never inside a
    character. The pipes are always drained, whatever the store does, so that a job never blocks
    on a full pipe.

    Args:
        job: The job.
        pipes: The read ends of the job process's stdout and stderr.
        record: Stores lines of the job.
        passes: Where each stream goes on to.
    """

    def __init__(
        self,
        job: int,
        pipes: Mapping[Stream, IO[bytes]],
        record: Record,
        passes: Mapping[Stream, IO[bytes]],
    ) -> None:
        super().__init__(name=f"job-{job}-output", daemon=True)
        self._job = job
        self._pipes = dict(pipes)
        self._record = record
        self._passes = dict(passes)
        self._partial: dict[Stream, bytes] = dict.fromkeys(self._pipes, b"")
        self._lines = Batches(
            f"job-{job}-lines",
            self._store,
            seconds=OUTPUT_FLUSH_SECONDS,
            size=OUTPUT_BATCH,
            most=OUTPUT_WAITING_MOST,
            wakes_when_full=True,  # never blocks the pipes on the database
            gap=lambda count: ("stderr", missing_line(count)),
        )
        self._failed = False
        self._missing = 0  # lines lost since the last batch that was stored
        self._cut = threading.Event()

    def cut(self) -> None:
        """Stops reading at the next wake: the job ended, another process still holds a pipe."""
        self._cut.set()

    def work(self) -> None:
        """Reads until both pipes are closed or the output is cut, then stores the rest."""
        self._lines.start()
        try:
            with selectors.DefaultSelector() as selector:
                for name, pipe in self._pipes.items():
                    os.set_blocking(pipe.fileno(), False)
                    selector.register(pipe, selectors.EVENT_READ, name)
                while selector.get_map() and not self._cut.is_set():
                    self._read_ready(selector)
                if selector.get_map():
                    self._close_held(selector)
        finally:
            self._lines.stop()

    def _close_held(self, selector: selectors.BaseSelector) -> None:
        """Closes the pipes still held open, with what they had begun and a line on the cut."""
        for key in list(selector.get_map().values()):
            stream: Stream = key.data
            selector.unregister(key.fileobj)
            self._pipes[stream].close()
            partial, self._partial[stream] = self._partial[stream], b""
            if partial:
                self._pass(stream, partial + b"\n")
                self._line(stream, partial)
        self._pass("stderr", (CUT_LINE + "\n").encode())
        self._lines.add(("stderr", CUT_LINE))

    def _read_ready(self, selector: selectors.BaseSelector) -> None:
        """Reads the pipes that have data, waiting at most until the next batch is due."""
        for key, _events in selector.select(OUTPUT_FLUSH_SECONDS):
            if not self._take(key.data):
                selector.unregister(key.fileobj)
                self._pipes[key.data].close()

    def _take(self, stream: Stream) -> bool:
        """Reads what the stream has now; `False` once it is closed."""
        try:
            chunk = os.read(self._pipes[stream].fileno(), _CHUNK)
        except BlockingIOError:  # woken without data
            return True
        partial = self._partial[stream]
        if not chunk:
            if partial:
                self._pass(stream, partial)
                self._line(stream, partial)
            self._partial[stream] = b""
            return False
        whole, ended, partial = (partial + chunk).rpartition(b"\n")
        if ended:
            self._pass(stream, whole + ended)
            for line in whole.split(b"\n"):
                self._line(stream, line)
        while len(partial) > _PARTIAL_BYTES:
            cut = _character_start(partial, _PARTIAL_BYTES)
            self._pass(stream, partial[:cut])
            self._line(stream, partial[:cut])
            partial = partial[cut:]
        self._partial[stream] = partial
        return True

    def _pass(self, stream: Stream, chunk: bytes) -> None:
        target = self._passes.get(stream)
        if target is None:
            return
        with contextlib.suppress(OSError, ValueError):  # a closed stream must not stop the job
            target.write(chunk)
            target.flush()

    def _line(self, stream: Stream, raw: bytes) -> None:
        text = raw.decode("utf-8", errors="replace").removesuffix("\r").rsplit("\r", 1)[-1]
        if not text:
            self._lines.add((stream, ""))
            return
        for start in range(0, len(text), OUTPUT_LINE_CHARS):
            self._lines.add((stream, text[start : start + OUTPUT_LINE_CHARS]))

    def _store(self, batch: list[tuple[Stream, str]]) -> None:
        """Stores a batch; one the database refuses stays for the next try (`Batches`).

        The first refusal is logged once; a batch that fails for any other reason, the database's
        refusal of these lines themselves too (`of_the_record`), is dropped, so that it never
        stops the output, and counted as missing before the next batch.

        Raises:
            DatabaseError: The database refused every write.
        """
        missing = self._missing
        stored = [("stderr", missing_line(missing)), *batch] if missing else batch
        try:
            self._record(self._job, stored)
        except Exception as error:
            if not self._failed:
                self._failed = True
                logger.warning(
                    Event.JOB_OUTPUT_FAILED, extra={"job": self._job, "detail": str(error)}
                )
            if isinstance(error, DatabaseError) and not of_the_record(error):
                raise
            self._missing += len(batch)
            return
        self._missing = 0


def missing_line(count: int) -> str:
    """The line in a job's output where lines are missing that the database refused."""
    return f"[{count} lines of output are missing here; the container's log has them]"


class ChildJobProcess:
    """One job process and its group, whose number is the process's own."""

    def __init__(
        self, process: subprocess.Popen[bytes], reader: OutputReader | None = None
    ) -> None:
        self._process = process
        self._reader = reader
        self._usage: tuple[float, int] | None = None
        self._meter: _Meter | None = None

    @property
    def pid(self) -> int:
        """The process, which leads its group."""
        return self._process.pid

    @property
    def parent(self) -> int:
        """This process, which started it."""
        return os.getpid()

    def poll(self) -> int | None:
        """The exit code once it ended; its group's leftovers are killed before it is collected.

        Once it ended, the rest of its output is stored before the code comes back; output still
        held open by a process outside the group after `OUTPUT_WAIT_SECONDS` is cut.
        """
        code = self._collect()
        if code is not None and self._reader is not None:
            self._reader.join(OUTPUT_WAIT_SECONDS)
            if self._reader.is_alive():
                self._reader.cut()
                self._reader.join(OUTPUT_WAIT_SECONDS)
            self._reader = None
        return code

    def _collect(self) -> int | None:
        if self._process.returncode is not None:
            return self._process.returncode
        try:
            ended = os.waitid(os.P_PID, self.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:  # collected elsewhere, for example by PID 1: its code is lost
            return self._lost()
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

    def _lost(self) -> int | None:
        """The code of a process another one collected: `None` while it runs, else unknown.

        Popen would take such a process for one that ended well (0); `CODE_UNKNOWN` says what is
        known instead, and the job's state comes from what it handed over (DAT-10).
        """
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            self._process.returncode = CODE_UNKNOWN
            return CODE_UNKNOWN
        except PermissionError:
            return None
        return None

    def usage(self) -> tuple[float, int] | None:
        """CPU seconds and peak bytes, once the process was collected here."""
        return self._usage

    def load(self) -> tuple[float, int] | None:
        """Percentage of one core since the call before and bytes in memory, of the whole tree."""
        if self._process.returncode is not None:
            return None
        if self._meter is None:
            self._meter = _Meter(self.pid)
        return self._meter.measure()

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


class _Meter:
    """Measures a process and its children with psutil (UI-13).

    CPU: the user and system seconds of the tree, children it waited for included, against the
    wall time since the measurement before; a child that ended unwaited takes its seconds with it,
    so a share never goes below zero. Memory: the resident bytes of every process in the tree,
    shared pages counted with each.
    """

    def __init__(self, pid: int) -> None:
        # Only the worker measures, so the CLI starts without it; psutil ships no types.
        import psutil  # type: ignore[import-untyped]  # noqa: PLC0415 - only the worker measures; psutil ships no types

        self._psutil = psutil
        self._process = psutil.Process(pid)
        self._before: tuple[float, float] | None = None

    def measure(self) -> tuple[float, int] | None:
        """Percentage of one core and bytes in memory; `None` the first time and once it ended."""
        try:
            tree = [self._process, *self._process.children(recursive=True)]
        except self._psutil.Error:
            return None
        seconds, rss = 0.0, 0
        for process in tree:
            try:
                times = process.cpu_times()
                seconds += times.user + times.system + times.children_user + times.children_system
                rss += process.memory_info().rss
            except self._psutil.Error:  # ended between the list and the question
                continue
        now = time.monotonic()
        before, self._before = self._before, (now, seconds)
        if before is None or now <= before[0]:
            return None
        share = max(0.0, (seconds - before[1]) / (now - before[0]) * 100)
        return round(share, 1), rss
