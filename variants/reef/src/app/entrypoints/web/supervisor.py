"""`serve` as the container's supervisor over its child processes (CTR-15).

PID 1 starts the watcher first (`serve` started it already, before the migrations), then the
command line's steward, the scribe of the documents (platform/document_writer.py), one Granian per
web worker (`web-1`, `web-2` …, each on its own Unix socket), the worker process, with the block
`external-access` Granian with MCP over the network (MCP-05) and its steward, and last the steward
on the published port (entrypoints/web/steward.py). It passes SIGTERM and SIGINT on, the stewards on
the ports first, so that they take no more requests while the workers finish theirs, the watcher,
the scribe and the command line's steward last; it collects every child that ended
(also orphans, as PID 1 must), restarts a crashed child with a growing pause and gives up after too
many restarts, so that Docker's restart policy takes over. A child the watcher ended
(entrypoints/watcher.py) starts again at once and counts as no crash; a watcher that gave up after
too many freezes ends `serve`. It writes the state file (platform/serve_state.py) for `health`,
`status`, `/metrics`, the job slots, the stewards and the watcher.

A restore switches the databases only while no process has them open (platform/
restore_handover.py): once its job hands the switch over, `serve` ends every child with a database
(the stewards hold the requests meanwhile, the watcher ends the other registered processes), runs
the switch in a child of its own once none is left, and starts them again.

The web workers follow the capacity regulator in the watcher (platform/regulator.py): `serve` starts
new ones, each under the lowest free number, until as many take requests as the regulator wants,
and drains those it names. A drained worker gets nothing new from the steward (the state file says
so); once the steward reports nothing open at it but answers that flow, or after `DRAIN_SECONDS`,
`serve` ends it with SIGTERM, and the steward continues those answers on another worker
(entrypoints/web/steward_streams.py). A drained worker is never started again. It opens no
database: the worker process stores the events of the others (LOG-09).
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

from app.entrypoints.web.steward_state import read_counts
from app.kernel.events import Event
from app.platform import capacity
from app.platform.serve_state import (
    CLI_STEWARD,
    RESTORE_STOPPING,
    RESTORE_SWITCHING,
    SCRIBE,
    STEWARDS,
    WATCHER,
    ServeState,
)
from app.platform.waiting_board import board_path
from app.platform.watcher_state import WatcherState, read_watcher_state

logger = logging.getLogger(__name__)

# A crashed child waits 1, 2, 4 … seconds, at most this long, before it starts again.
MAX_PAUSE_SECONDS = 60.0
# More restarts of one child than this within the window end `serve`.
MAX_RESTARTS = 5
RESTART_WINDOW_SECONDS = 600.0
# How often the threads of the web workers are counted; every round until Granian has workers.
THREADS_SECONDS = 10.0
TICK_SECONDS = 0.5
# The longest a drained worker may take to finish its requests before it is ended; beyond the
# watcher's limit of a request, so that only an answer that flows can be open still.
DRAIN_SECONDS = 15.0
# How long the processes with a database may take to end for the switch of a restore; after
# that the switch is given up, they start again and the data stays as it was.
RESTORE_STOP_SECONDS = 120.0


@dataclass(slots=True)
class Child:
    """A child process of `serve`.

    Attributes:
        name: `watcher`, `steward-cli`, `scribe`, `web-<n>`, `worker`, `mcp`, `steward-mcp` or
            `steward`, for
            the log and the state file.
        command: Builds the command line.
        web: The number of a web worker, 1 for `web-1`; 0 for every other child.
        process: The running process, `None` while it waits for its restart; one started before
            the supervisor runs, as the watcher, is taken as it is.
        restarts: When it was restarted, within the window.
        due: When it may start again after a crash.
        socket: The Unix socket it listens on; one that a killed child left behind is removed
            before each start, or Granian would refuse it.
        draining: Since when it is drained (a web worker the regulator named); `None` while not.
            A drained child is never started again and leaves the supervisor once it ended.
        ending: Since when it was asked to end with SIGTERM after its drain; `None` before.
        database: It opens a database, or writes the documents: it ends for the switch of a
            restore and starts again afterward (the web workers, the worker process, MCP's
            Granian, the scribe).
    """

    name: str
    command: Callable[[], Sequence[str]]
    web: int = 0
    process: subprocess.Popen[bytes] | None = None
    restarts: deque[float] = field(default_factory=deque)
    due: float = 0.0
    socket: Path | None = None
    draining: float | None = None
    ending: float | None = None
    database: bool = False


@dataclass(frozen=True, slots=True)
class RestoreStep:
    """How `serve` switches the databases of a restore its job handed over (BAK-04).

    Attributes:
        pending: Whether a restore waits for its switch by `serve`.
        open_elsewhere: How many registered processes still run, besides `serve`'s children:
            command lines and their jobs, which the watcher ends meanwhile.
        command: The switch's child: the preparing child, which switches first.
        before: Runs once no process has a database open, right before the switch, such as to empty
            a cache whose entries belong to the data before.
        forget: Forgets the handover once the switch ended, or when it is given up.
    """

    pending: Callable[[], bool]
    open_elsewhere: Callable[[], int]
    command: Callable[[], Sequence[str]]
    before: Callable[[], None]
    forget: Callable[[], None]


class Supervisor:
    """Runs the children until SIGTERM or SIGINT, or until one crashes too often.

    Args:
        children: The child processes, started in this order, the first web workers among them.
        environ: The environment of the children.
        state_file: Where `health`, `status` and the job slots read the state.
        facts: What `serve` measured at its start (port, cores, quota, the most workers, threads);
            every round adds what changes.
        web: Makes the web worker `web-<n>` the regulator wants beside those that run; `None`
            for none, as in tests that need no new ones.
        steward_counts: The counts of the web's steward: what is open at a drained worker.
        threads: Counts the threads of Granian's web workers, by Granian's process ID.
        watcher_state: The watcher's state file; `None` without a watcher, as in tests.
        restore: How a restore's databases are switched; `None` without the block `backup`, or
            in tests that need none.
        clock: Monotonic seconds.
        sleep: Waits between two rounds.
        stop_seconds: How long the children may take to end after SIGTERM.
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace
        self,
        children: Sequence[Child],
        *,
        environ: Mapping[str, str],
        state_file: Path,
        facts: ServeState,
        web: Callable[[int], Child] | None = None,
        steward_counts: Path | None = None,
        threads: Callable[[int], int | None] = capacity.web_threads,
        watcher_state: Path | None = None,
        restore: RestoreStep | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        stop_seconds: float = 50.0,
    ) -> None:
        self.children = list(children)
        self.environ = dict(environ)
        self.state_file = state_file
        self.facts = facts
        self._web = web
        self._steward_counts = steward_counts
        self._threads = threads
        self._watcher_file = watcher_state
        self._watcher: WatcherState | None = None
        self._measured_threads: int | None = None
        self._clock = clock
        self._sleep = sleep
        self._stop_seconds = stop_seconds
        self._stopping = False
        self._failed = False
        self._measured = -THREADS_SECONDS
        self._restore_step = restore
        self._restoring = ""
        self._restore_began = 0.0
        self._switch: subprocess.Popen[bytes] | None = None

    def run(self) -> bool:
        """Supervises until stopped; returns `False` when a child crashed too often."""
        previous = self._on_signals()
        try:
            for child in self.children:
                if self._wanted(child) and child.process is None:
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

    @property
    def workers(self) -> int:
        """The web workers that take requests: none being drained."""
        return len(self._taking())

    def _round(self) -> None:
        self._read_watcher()
        self._reap()
        now = self._clock()
        if not self._stopping:
            self._switch_restore(now)
        if not self._stopping and not self._restoring:
            self._regulate(now)
        for child in list(self.children):
            wanted = self._wanted(child) and now >= child.due and not self._stopping
            if child.process is None and wanted:
                self._start(child)
        self._drain(now)
        if now - self._measured >= THREADS_SECONDS or self._measured_threads is None:
            self._measured = now
            counted = [
                self._threads(c.process.pid)
                for c in self.children
                if c.web and c.process is not None
            ]
            found = [n for n in counted if n is not None]
            self._measured_threads = sum(found) if found else None
        self._write_state()

    def _taking(self) -> list[Child]:
        return [c for c in self.children if c.web and c.draining is None]

    def _regulate(self, now: float) -> None:
        """Drains the web workers the regulator names; starts new ones up to its number."""
        decided = None if self._watcher is None else self._watcher.capacity
        if decided is None or not decided.decided:
            return
        for child in self._taking():
            if child.name in decided.drain:
                child.draining = now
                logger.info(Event.WORKER_DRAINED, extra={"child": child.name, "step": "begun"})
        if self._web is None:
            return
        while len(self._taking()) < decided.target:
            used = {c.web for c in self.children if c.web}
            number = next(n for n in range(1, len(used) + 2) if n not in used)
            self.children.append(self._web(number))

    def _drain(self, now: float) -> None:
        """Ends a drained worker once nothing but answers that flow is open at it."""
        draining = [c for c in self.children if c.draining is not None]
        if not draining:
            return
        counts = None if self._steward_counts is None else read_counts(self._steward_counts)
        for child in draining:
            since = now if child.draining is None else child.draining
            if child.process is None:  # it ended meanwhile: nothing to finish
                self.children.remove(child)
                continue
            if child.ending is not None:
                if now - child.ending >= self._stop_seconds:
                    child.process.kill()  # collected by the next round
                continue
            open_now = None if counts is None else counts.open.get(child.name, 0)
            done = counts is not None and child.name in counts.draining and open_now == 0
            if done or now - since >= DRAIN_SECONDS:
                child.ending = now
                child.process.send_signal(signal.SIGTERM)
                logger.info(
                    Event.WORKER_DRAINED,
                    extra={
                        "child": child.name,
                        "step": "ended",
                        "seconds": round(now - since, 3),
                        "open": open_now,
                        "streams": None if counts is None else counts.streams.get(child.name, 0),
                    },
                )

    def _switch_restore(self, now: float) -> None:
        """Ends the processes with a database, switches a handed over restore, starts them again.

        Each round takes one step: a new handover begins the switch, the children with a
        database get SIGTERM (SIGKILL after the stop time) and are not started again; once none
        of them and no other registered process runs, the switch's child starts; once it ended,
        the handover is forgotten and they start again.
        """
        step = self._restore_step
        if step is None:
            return
        if not self._restoring:
            if step.pending():
                self._begin_restore(now)
        elif self._restoring == RESTORE_STOPPING:
            self._stop_for_restore(step, now)
        elif self._switch is None or self._switch.returncode is not None:
            code = None if self._switch is None else self._switch.returncode
            self._switch = None
            step.forget()
            self._restored(now)
            seconds = round(now - self._restore_began, 3)
            logger.info(
                Event.RESTORE_SWITCH, extra={"step": "ended", "exit_code": code, "seconds": seconds}
            )

    def _begin_restore(self, now: float) -> None:
        self._restoring = RESTORE_STOPPING
        self._restore_began = now
        logger.info(Event.RESTORE_SWITCH, extra={"step": "begun"})
        for child in self._database_children():
            if child.process is not None:
                child.process.send_signal(signal.SIGTERM)

    def _stop_for_restore(self, step: RestoreStep, now: float) -> None:
        """Waits until no process has a database open, then starts the switch's child."""
        waited = now - self._restore_began
        if waited >= self._stop_seconds:
            for child in self._database_children():  # collected by the next round
                if child.process is not None:
                    child.process.kill()
        elsewhere = step.open_elsewhere()
        if self._database_children() or elsewhere:
            if waited >= RESTORE_STOP_SECONDS:
                step.forget()
                self._restored(now)
                logger.error(
                    Event.RESTORE_SWITCH,
                    extra={"step": "given_up", "processes": elsewhere, "seconds": round(waited, 3)},
                )
            return
        step.before()
        self._switch = subprocess.Popen(list(step.command()), env=self.environ)  # noqa: S603 - the program's own command line, no shell
        self._restoring = RESTORE_SWITCHING
        logger.info(Event.RESTORE_SWITCH, extra={"step": "switching", "seconds": round(waited, 3)})

    def _restored(self, now: float) -> None:
        """The switch is over: the children with a database start again at once."""
        self._restoring = ""
        for child in self.children:
            if child.database:
                child.due = now

    def _database_children(self) -> list[Child]:
        """The children with a database that still run."""
        return [c for c in self.children if c.database and c.process is not None]

    def _read_watcher(self) -> None:
        """What the watcher ended, and whether it gave up after too many freezes."""
        if self._watcher_file is None:
            return
        self._watcher = read_watcher_state(self._watcher_file) or self._watcher
        if self._watcher is not None and self._watcher.failed and not self._stopping:
            logger.error(Event.PROCESS_FAILED, extra={"child": WATCHER, "exit_code": None})
            self._failed = True
            self._stopping = True

    def _wanted(self, child: Child) -> bool:
        """Every child but a drained web worker, and those with a database during a switch."""
        return child.draining is None and not (self._restoring and child.database)

    def _start(self, child: Child) -> None:
        if child.socket is not None:
            child.socket.unlink(missing_ok=True)  # not /config: a killed child's socket
        command = list(child.command())
        # A fixed command line from the program itself; no shell.
        child.process = subprocess.Popen(command, env=self.environ)  # noqa: S603 - the program's own command line, no shell

    def _reap(self) -> None:
        """Collects every child that ended, also orphans that were handed to PID 1."""
        while True:
            try:
                pid, status = os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                return
            if pid == 0:
                return
            switch = self._switch
            if switch is not None and switch.pid == pid:
                switch.returncode = os.waitstatus_to_exitcode(status)
                continue
            for child in list(self.children):  # a drained child leaves the list
                if child.process is not None and child.process.pid == pid:
                    child.process.returncode = os.waitstatus_to_exitcode(status)
                    self._ended(child)

    def _ended(self, child: Child) -> None:
        pid = child.process.pid if child.process else 0
        code = child.process.returncode if child.process else None
        child.process = None
        _forget_board(child, pid)
        if child.draining is not None:  # drained: it ended as it should, for good
            self.children.remove(child)
            return
        if self._stopping:
            return
        if self._restoring and child.database:  # ended for the switch: starts again after it
            return
        now = self._clock()
        self._read_watcher()  # the watcher writes why before it ends a process
        why = None if self._watcher is None else self._watcher.why_ended(pid)
        if why is not None:  # ended by the watcher: again at once, no crash of its own
            child.due = now
            logger.warning(
                Event.PROCESS_RESTARTED,
                extra={"child": child.name, "exit_code": code, "pause": 0.0, "why": why},
            )
            return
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

    def _write_state(self) -> None:
        watcher = self._watcher
        decided = None if watcher is None or not watcher.capacity.decided else watcher.capacity
        # While a restore switches, the stewards send nothing to a child with a database.
        running = {
            c.name: c.process.pid
            for c in self.children
            if c.process is not None and not (self._restoring and c.database)
        }
        state = replace(
            self.facts,
            children=[c.name for c in self.children if self._wanted(c)],
            pids=running,
            restoring=self._restoring,
            draining=[c.name for c in self.children if c.draining is not None],
            failed=self._failed,
            stopping=self._stopping,
            generation=0 if watcher is None else watcher.generation,
            recovering=False if watcher is None else watcher.recovering,
            workers=self.workers,
            threads=self._measured_threads,
        )
        if decided is not None:
            state = replace(
                state,
                regulator=decided.status,
                regulator_change=str(decided.last.get("change") or ""),
                regulator_why=str(decided.last.get("reason") or ""),
                stage=decided.stage,
                job_cores=decided.job_cores,
                web_first=decided.web_first,
                memory_used=decided.memory_used,
                memory_limit=decided.memory_limit,
                memory_pressure=decided.memory_pressure,
                memory_reclaimable=decided.caches_reclaimable,
            )
        memory = None if watcher is None else watcher.memory
        if memory is not None and memory.generation:
            state = replace(
                state,
                caches_used=sum(c.get("used", 0) for c in memory.caches.values()),
                caches_budget=sum(c.get("budget", 0) for c in memory.caches.values()),
                # aquarium:begin part rack-cache
                rack_most=memory.rack_most or state.rack_most,
                cache_tmpfs=memory.tmpfs or state.cache_tmpfs,
                # aquarium:end part rack-cache
            )
        try:
            state.write(self.state_file)
        except OSError:
            logger.debug("state file not written", exc_info=True)

    def _end(self) -> None:
        self._stopping = True
        self._write_state()  # the watcher ends nothing from now on
        # The stewards first: they take no more requests, the workers finish theirs. The command
        # line's steward, the scribe and the watcher last: the jobs that end meanwhile still
        # report it and write their documents, and the watcher watches the processes until they
        # ended.
        self._terminate([c for c in self.children if c.name in STEWARDS])
        last = {CLI_STEWARD, SCRIBE, WATCHER}
        self._terminate([c for c in self.children if c.name not in last and c.process])
        remaining = [c for c in self.children if c.process is not None]
        if remaining:
            self._terminate(remaining)
        if self._switch is not None:  # a migration rolls back; the journal of a half switch
            self._terminate([Child("switch", lambda: (), process=self._switch)])  # stays
            self._switch = None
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
            _forget_board(child, process.pid)

    def _on_signals(self) -> dict[int, object]:
        if threading.current_thread() is not threading.main_thread():
            return {}
        return {
            number: signal.signal(number, self._signaled)
            for number in (signal.SIGTERM, signal.SIGINT)
        }

    def _signaled(self, _number: int, _frame: FrameType | None) -> None:
        self._stopping = True

    @staticmethod
    def _restore(previous: dict[int, object]) -> None:
        for number, handler in previous.items():
            signal.signal(number, handler)  # type: ignore[arg-type]  # handlers kept as `object`, as `signal.getsignal` gives them


def _forget_board(child: Child, pid: int) -> None:
    """Removes the waiting board of a web worker whose Granian ended (platform/waiting_board.py)."""
    if child.web and child.socket is not None:
        board_path(child.socket.parent, pid).unlink(missing_ok=True)  # not /config: in /run
