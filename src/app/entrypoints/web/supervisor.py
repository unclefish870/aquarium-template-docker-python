"""`serve` as the container's supervisor over its child processes (CTR-15).

PID 1 starts Granian (the web), the worker process and, with the block `external-access`, Granian
with MCP over the network (MCP-05), passes SIGTERM and SIGINT on, collects every
child that ended (also orphans, as PID 1 must), restarts a crashed child with a growing pause and
gives up after too many restarts, so that Docker's restart policy takes over. It writes the state
file (platform/serve_state.py) for `health`, `status`, `/metrics` and the job slots and runs the
memory emergency mode (CTR-16): when the mode wants fewer web workers, it restarts Granian with that
number.
"""

import logging
import os
import signal
import subprocess
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import FrameType

from app.kernel.events import Event
from app.platform import capacity
from app.platform.capacity import Decision, EmergencyMode, Memory
from app.platform.serve_state import ServeState

logger = logging.getLogger(__name__)

# A crashed child waits 1, 2, 4 … seconds, at most this long, before it starts again.
MAX_PAUSE_SECONDS = 60.0
# More restarts of one child than this within the window end `serve`.
MAX_RESTARTS = 5
RESTART_WINDOW_SECONDS = 600.0
# How often the memory and the threads of the web workers are measured.
MEMORY_SECONDS = 10.0
TICK_SECONDS = 0.5


@dataclass(slots=True)
class Child:
    """A child process of `serve`.

    Attributes:
        name: `web` or `worker`, for the log and the state file.
        command: Builds the command line; the web's depends on the number of workers.
        process: The running process, `None` while it waits for its restart.
        restarts: When it was restarted, within the window.
        due: When it may start again after a crash.
    """

    name: str
    command: Callable[[int], Sequence[str]]
    process: subprocess.Popen[bytes] | None = None
    restarts: deque[float] = field(default_factory=deque)
    due: float = 0.0


class Supervisor:
    """Runs the children until SIGTERM or SIGINT, or until one crashes too often.

    Args:
        children: The child processes, started in this order.
        workers: The number of web workers to start with.
        emergency: The memory emergency mode, with the normal number of workers.
        environ: The environment of the children.
        state_file: Where `health`, `status` and the job slots read the state.
        facts: What `serve` measured at its start (port, cores, quota, workers by cores, threads);
            every round adds what changes.
        memory: Measures the memory; `None` when it cannot.
        threads: Counts the threads of Granian's web workers, by Granian's process ID.
        clock: Monotonic seconds.
        sleep: Waits between two rounds.
        stop_seconds: How long the children may take to end after SIGTERM.
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace
        self,
        children: Sequence[Child],
        *,
        workers: int,
        emergency: EmergencyMode,
        environ: Mapping[str, str],
        state_file: Path,
        facts: ServeState,
        memory: Callable[[], Memory | None],
        threads: Callable[[int], int | None] = capacity.web_threads,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        stop_seconds: float = 50.0,
    ) -> None:
        self.children = list(children)
        self.workers = workers
        self.emergency = emergency
        self.environ = dict(environ)
        self.state_file = state_file
        self.facts = facts
        self._memory = memory
        self._threads = threads
        self._measured_threads: int | None = None
        self._reading: Memory | None = None
        self._clock = clock
        self._sleep = sleep
        self._stop_seconds = stop_seconds
        self._stopping = False
        self._failed = False
        self._measured = -MEMORY_SECONDS

    def run(self) -> bool:
        """Supervises until stopped; returns `False` when a child crashed too often."""
        previous = self._on_signals()
        try:
            for child in self.children:
                self._start(child)
            while not self._stopping:
                self._round()
                self._sleep(TICK_SECONDS)
        finally:
            self._end()
            self._restore(previous)
        return not self._failed

    def stop(self) -> None:
        """Ends the supervision at the next round."""
        self._stopping = True

    def _round(self) -> None:
        self._reap()
        now = self._clock()
        for child in self.children:
            if child.process is None and now >= child.due and not self._stopping:
                self._start(child)
        if now - self._measured >= MEMORY_SECONDS:
            self._measured = now
            self._watch_memory(now)
        self._write_state()

    def _start(self, child: Child) -> None:
        command = list(child.command(self.workers))
        # A fixed command line from the program itself; no shell.
        child.process = subprocess.Popen(command, env=self.environ)  # noqa: S603

    def _reap(self) -> None:
        """Collects every child that ended, also orphans that were handed to PID 1."""
        while True:
            try:
                pid, status = os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                return
            if pid == 0:
                return
            for child in self.children:
                if child.process is not None and child.process.pid == pid:
                    child.process.returncode = os.waitstatus_to_exitcode(status)
                    self._ended(child)

    def _ended(self, child: Child) -> None:
        code = child.process.returncode if child.process else None
        child.process = None
        if self._stopping:
            return
        now = self._clock()
        while child.restarts and now - child.restarts[0] > RESTART_WINDOW_SECONDS:
            child.restarts.popleft()
        if len(child.restarts) >= MAX_RESTARTS:
            logger.error(Event.PROCESS_FAILED, extra={"child": child.name, "exit_code": code})
            self._failed = True
            self._stopping = True
            return
        pause = min(MAX_PAUSE_SECONDS, 2.0 ** len(child.restarts))
        child.restarts.append(now)
        child.due = now + pause
        logger.warning(
            Event.PROCESS_RESTARTED,
            extra={"child": child.name, "exit_code": code, "pause": pause},
        )

    def _watch_memory(self, now: float) -> None:
        web = next((c for c in self.children if c.name == "web"), None)
        if web is not None and web.process is not None:
            self._measured_threads = self._threads(web.process.pid)
        memory = self._memory()
        self._reading = memory
        if memory is None:
            return
        self.emergency, decision = self.emergency.observe(memory, now)
        if decision.reason:
            self._apply(decision, memory)

    def _apply(self, decision: Decision, memory: Memory) -> None:
        logger.warning(
            Event.MEMORY_STAGE,
            extra={
                "stage": decision.stage,
                "workers": decision.workers,
                "reason": decision.reason,
                "used": memory.used,
                "limit": memory.limit,
                "pressure": memory.pressure,
            },
        )
        if decision.workers != self.workers:
            self.workers = decision.workers
            web = next((c for c in self.children if c.name == "web"), None)
            if web is not None and web.process is not None:
                self._terminate([web])
                if not self._stopping:  # SIGTERM came while Granian was ending
                    self._start(web)

    def _write_state(self) -> None:
        memory = self._reading
        state = replace(
            self.facts,
            children=[c.name for c in self.children],
            pids={c.name: c.process.pid for c in self.children if c.process is not None},
            failed=self._failed,
            workers=self.workers,
            threads=self._measured_threads,
            stage=self.emergency.stage,
            memory_used=None if memory is None else memory.used,
            memory_limit=None if memory is None else memory.limit,
            memory_pressure=None if memory is None else memory.pressure,
        )
        try:
            state.write(self.state_file)
        except OSError:
            logger.debug("state file not written", exc_info=True)

    def _end(self) -> None:
        self._stopping = True
        self._terminate([c for c in self.children if c.process is not None])
        self.state_file.unlink(missing_ok=True)  # not /config: the state file in /tmp

    def _terminate(self, children: list[Child]) -> None:
        """SIGTERM, then SIGKILL for whoever is still there after the stop time."""
        for child in children:
            if child.process is not None:
                child.process.send_signal(signal.SIGTERM)
        deadline = self._clock() + self._stop_seconds
        for child in children:
            process = child.process
            if process is None:
                continue
            try:
                process.wait(max(0.0, deadline - self._clock()))
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            child.process = None

    def _on_signals(self) -> dict[int, object]:
        if threading.current_thread() is not threading.main_thread():
            return {}
        return {
            number: signal.signal(number, self._signalled)
            for number in (signal.SIGTERM, signal.SIGINT)
        }

    def _signalled(self, _number: int, _frame: FrameType | None) -> None:
        self._stopping = True

    @staticmethod
    def _restore(previous: dict[int, object]) -> None:
        for number, handler in previous.items():
            signal.signal(number, handler)  # type: ignore[arg-type]
