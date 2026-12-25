"""The command line's parent: announces each command and runs it as its child (DAT-11, CTR-15).

`myprog <command>` starts this process without Django. It announces the command to the command
line's steward (entrypoints/cli/steward.py) and gets a request ID, then runs the command as its
child in the same terminal: the child has the terminal, the questions, the passwords, the standard
input, MCP over stdio and Ctrl+C as before (entrypoints/cli/run.py). When the child ends in the
middle, killed by a signal, the parent asks the steward and starts it again with the same request
ID: a change the command made already is not made twice, the child shows its stored answer
instead (DAT-11). It is not started again when it reads the standard input or a secret from a
pipe, which are gone, or when it ended its process twice, a poison call; then a last child only
reports it, in the program's language.

While `serve` runs, its command line's steward takes the calls and its watcher watches the child.
While it does not run, as in `docker compose run --rm app <command>`, the parent starts the deputy
for the length of the command: the command line's steward on its socket, the watcher
(entrypoints/watcher.py) and, where the variant has one, the process that writes the program's
documents (platform/document_writer.py). Several commands at once share one deputy; the last that
ends stops it. A command whose steward does not answer within `HOLD_SECONDS` is not run.

Without announcement, as before, run `--help`, `--version`, `health`, which Docker calls every half
minute, and `serve`, which is PID 1 itself; and with `serve` stopped the commands that replace the
program's data (`restore`), so that the way back after a failed update stays as it was.
"""

import contextlib
import fcntl
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import FrameType

from app.catalog.commands import COMMANDS, HEALTH
from app.catalog.model import Command, Kind
from app.entrypoints.cli.calls import (
    CALL_VARIABLE,
    CALLS_VARIABLE,
    COMMAND,
    SESSION,
    Call,
    Calls,
    CallsError,
    steward_command,
)
from app.entrypoints.cli.parser import command_words, program_words, scan_global_options
from app.entrypoints.web.steward_state import (
    CLI,
    cli_socket,
    places_of,
    scribe_socket,  # aquarium:variant reef
    scribe_spool,  # aquarium:variant reef
    watcher_spool,
)
from app.kernel.errors import AppError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.platform import database_owner, locks, request_ids, watched
from app.platform.document_writer import SCRIBE_VARIABLE  # aquarium:variant reef

# What the last child reports when the command is not started again, or never started.
POISON = "poison"
NOT_RESTARTED = "not_restarted"
UNREACHABLE = "unreachable"
# The word that names the standard input as a command's file (`restore -`).
STDIN = "-"
# How long the deputy may take to answer after its start.
DEPUTY_START_SECONDS = 30.0
# How long the deputy may take to end after SIGTERM.
DEPUTY_STOP_SECONDS = 10.0
# The folders of the deputy, which belong to the program alone, as `serve` makes them.
RUN_FOLDER_MODE = 0o770
# The command line of the container's first process, which is `serve` while the program runs.
PID_1_COMMAND = Path("/proc/1/cmdline")
# The process IDs of the deputy's processes, for the command that stops them: the steward, the
# watcher and what the variant adds.
DEPUTY_PIDS = (
    "deputy.pid",
    "deputy-watcher.pid",
    "deputy-scribe.pid",  # aquarium:variant reef
)
_LOOK_SECONDS = 0.05

type Start = Callable[[Sequence[str], Mapping[str, str]], subprocess.Popen[bytes]]
"""Starts a process with a command line and an environment."""


@dataclass(frozen=True, slots=True)
class Plan:
    """How a command line runs: announced as which kind, and whether it may start again.

    Attributes:
        kind: `command` or `session`.
        what: The command for the log, such as `new user`; never its arguments.
        restartable: It may start again with the same request ID after its process ended.
    """

    kind: str
    what: str
    restartable: bool


def plan(
    argv: Sequence[str], *, serve_runs: Callable[[], bool], stdin_is_terminal: bool
) -> Plan | None:
    """How the command line runs; `None` for one that runs at once, without announcement.

    `serve_runs` is asked only when the answer matters, so that `health` never asks it.
    """
    options = scan_global_options(program_words(argv, COMMANDS))
    if options.help or options.version:
        return None
    verb, obj = command_words(argv, COMMANDS)
    command = next((c for c in COMMANDS if (c.verb, c.object) == (verb, obj)), None)
    if command is None or command is HEALTH or command.service:
        return None  # nothing to run, Docker's health check, or `serve` (PID 1)
    if command.replaces_data and not serve_runs():
        return None  # the way back after a failed update, as before
    if command.session:
        return Plan(SESSION, command.name, restartable=False)
    again = _restartable(command, argv, stdin_is_terminal, as_json=options.json)
    return Plan(COMMAND, command.name, restartable=again)


def _restartable(
    command: Command, words: Sequence[str], stdin_is_terminal: bool, *, as_json: bool
) -> bool:
    """Whether a command may start again with the same request ID (DAT-11).

    Not when what it read from the standard input is gone, nor when it may have written its file
    to the standard output already: an export without `--json` hands the file over there and
    removes it, and what reached the output cannot be taken back.
    """
    if STDIN in words or (command.verb == "export" and not as_json):
        return False
    secret = any(argument.kind is Kind.SECRET for argument in command.arguments)
    return stdin_is_terminal or not secret


def serve_runs(paths: AppPaths, first: Path = PID_1_COMMAND) -> bool:
    """Whether `serve` runs: it holds the instance lock, or it is the container's first process.

    Also while it starts and its command line's steward is not there yet: the command then waits
    for that steward, and never starts a deputy of its own on the same socket (CTR-15). Before
    `serve` holds the lock, it reads the settings and checks the volumes; a command in that moment
    would start a deputy, and the end of that deputy would take its socket from `serve`'s steward.
    """
    return locks.is_held(paths.instance_lock) or _serve_is_first(first)


def _serve_is_first(first: Path) -> bool:
    """Whether the container's first process is `serve` (`python -m app serve`, CTR-15)."""
    try:
        words = first.read_bytes().split(b"\0")
    except OSError:
        return False
    return b"app" in words and b"serve" in words


class Parent:
    """Runs one command line as the command line's parent.

    Args:
        paths: The program's paths.
        environ: The environment the children get, with the call added.
        child: The command line of the child without the command's words: `python -m app`.
        here: Runs the command line in this process, without announcement.
        start: Starts a process; tests pass their own.
        terminal: Whether the standard input is a terminal.
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace
        self,
        paths: AppPaths,
        environ: Mapping[str, str],
        child: Sequence[str],
        here: Callable[[Sequence[str]], int],
        *,
        start: Start | None = None,
        terminal: bool | None = None,
    ) -> None:
        self._paths = paths
        self._environ = dict(environ)
        self._child = list(child)
        self._here = here
        self._start = start or _start
        self._terminal = sys.stdin.isatty() if terminal is None else terminal
        self._running: subprocess.Popen[bytes] | None = None
        self._stopping = False

    def run(self, argv: Sequence[str]) -> int:
        """Runs the command line and returns its exit code.

        In a second container on the same volume the command runs here, unannounced: as it
        starts it is refused with the reason (`database_other_container`), instead of waiting for
        a steward of the other container that it cannot reach.
        """
        try:
            if database_owner.foreign(self._paths.locks):
                return self._here(argv)
            running = serve_runs(self._paths)
        except AppError:  # the lock cannot be read: the command reports why, as it starts
            return self._here(argv)
        planned = plan(argv, serve_runs=lambda: running, stdin_is_terminal=self._terminal)
        if planned is None:
            return self._here(argv)
        previous = self._on_signals()
        try:
            with self._deputy(running) as calls:
                return self._announced(argv, planned, calls)
        except CallsError:
            unreachable = Call(request_ids.new_key(), 1, cli_socket(self._paths), UNREACHABLE)
            return self._report(argv, unreachable)
        finally:
            _restore(previous)

    def _announced(self, argv: Sequence[str], planned: Plan, calls: Calls) -> int:
        """Announces the command, runs its child, and starts it again while the steward says so."""
        key = calls.begin(planned.kind, planned.what, restartable=planned.restartable)
        attempt = 1
        while True:
            call = Call(key, attempt, calls.socket)
            code, number = self._run_child(argv, call, calls)
            if number is None or self._stopping or number == signal.SIGINT:
                ended = ExitCode.ABORTED if code is None else code
                # The command's own end counts, also when its steward has gone meanwhile; the
                # steward gives up a call it never hears of again (`LOST_SECONDS`).
                with contextlib.suppress(CallsError):
                    calls.ended(key, code=int(ended))
                return int(ended)
            try:
                again = calls.ended(key, signal=number)
            except CallsError:
                return self._report(argv, Call(key, attempt, calls.socket, UNREACHABLE, number))
            if not again:
                why = POISON if planned.restartable else NOT_RESTARTED
                return self._report(argv, Call(key, attempt, calls.socket, why, number))
            attempt += 1

    def _run_child(
        self, argv: Sequence[str], call: Call, calls: Calls
    ) -> tuple[int | None, int | None]:
        """Runs the child to its end: its exit code, or the signal that ended it."""
        environ = {
            **self._environ,
            CALL_VARIABLE: call.variable(),
            CALLS_VARIABLE: str(calls.socket),
            PATHS_VARIABLE: paths_variable(self._paths),
            watched.WATCHED_VARIABLE: "1",  # it registers itself for the watcher
            # aquarium:begin variant reef
            SCRIBE_VARIABLE: str(scribe_socket(self._paths)),  # `serve`'s or the deputy's
            # aquarium:end variant reef
        }
        process = self._start([*self._child, *argv], environ)
        self._running = process
        try:
            try:
                calls.running(call.key, process.pid)
            except CallsError as error:  # it runs all the same, unseen by the request watch
                _unmarked(self._paths, call, process.pid, str(error))
            returned = _wait(process)
        finally:
            self._running = None
        if returned < 0:
            return None, -returned
        return returned, None

    def _report(self, argv: Sequence[str], call: Call) -> int:
        """A last child reports why the command ended without its result, in its language."""
        environ = {
            **self._environ,
            CALL_VARIABLE: call.variable(),
            PATHS_VARIABLE: paths_variable(self._paths),
        }
        environ.pop(CALLS_VARIABLE, None)
        returned = _wait(self._start([*self._child, *argv], environ))
        return returned if returned >= 0 else int(ExitCode.UNEXPECTED)

    @contextlib.contextmanager
    def _deputy(self, serve_running: bool) -> Iterator[Calls]:
        """The steward: `serve`'s, or one this parent shares with the other commands meanwhile."""
        socket = cli_socket(self._paths)
        if serve_running:
            yield Calls(socket)
            return
        deputy = Deputy(self._paths, self._environ, self._start)
        with deputy.shared():
            yield Calls(socket)

    def _on_signals(self) -> dict[int, object]:
        """Passes SIGTERM on to the child, and Ctrl+C when the terminal does not.

        The terminal sends Ctrl+C to the child itself when both are in its foreground; sent twice,
        the child would take it for the second Ctrl+C, which stops waiting for a job. `serve`'s
        PID 1 needs the handler as well: the kernel ignores SIGTERM for PID 1 without one.
        """
        if not _main_thread():
            return {}
        previous: dict[int, object] = {}
        for number in (signal.SIGINT, signal.SIGTERM):
            previous[number] = signal.signal(number, self._signaled)
        return previous

    def _signaled(self, number: int, _frame: FrameType | None) -> None:
        self._stopping = True
        process = self._running
        if process is None:
            return
        if number == signal.SIGINT and _terminal_sends_it():
            return
        with contextlib.suppress(ProcessLookupError):
            process.send_signal(number)


class Deputy:
    """The deputy while `serve` does not run: the command line's steward, the watcher and more.

    Every command that uses it holds a shared lock on `deputy.lock` in the steward's folder. The
    first starts the steward and the watcher under an exclusive lock; the last one, whose exclusive
    lock succeeds at its end, stops them.

    Args:
        paths: The program's paths.
        environ: The environment of the steward, with the program's paths added.
        start: Starts the steward's process.
    """

    def __init__(self, paths: AppPaths, environ: Mapping[str, str], start: Start) -> None:
        self._paths = paths
        self._environ = {**environ, PATHS_VARIABLE: paths_variable(paths)}
        self._environ.pop(CALL_VARIABLE, None)
        self._start = start
        self._socket = cli_socket(paths)

    @contextlib.contextmanager
    def shared(self) -> Iterator[None]:
        """Holds the deputy for the length of the block; starts it first if none runs.

        Raises:
            CallsError: The steward did not answer within `DEPUTY_START_SECONDS`.
        """
        paths = self._paths
        for folder in (
            paths.sockets,
            paths.in_flight,
            paths.steward,
            paths.watcher,
            paths.registered,
        ):
            folder.mkdir(parents=True, exist_ok=True)
            with contextlib.suppress(PermissionError):  # made by another user of the group
                folder.chmod(RUN_FOLDER_MODE)
        lock = os.open(self._paths.steward / "deputy.lock", os.O_RDWR | os.O_CREAT, 0o660)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            started = None if Calls(self._socket).ready() else self._started()
            fcntl.flock(lock, fcntl.LOCK_SH)
            try:
                yield
            finally:
                self._end(lock, started)
        finally:
            os.close(lock)

    def _started(self) -> list[subprocess.Popen[bytes]]:
        self._socket.unlink(missing_ok=True)  # left by a deputy that was killed
        process = self._start(steward_command(self._socket, respawn=False), self._environ)
        (self._paths.steward / DEPUTY_PIDS[0]).write_text(str(process.pid), encoding="ascii")
        watcher = self._start([sys.executable, "-m", "app.watching"], self._environ)
        (self._paths.steward / DEPUTY_PIDS[1]).write_text(str(watcher.pid), encoding="ascii")
        started = [watcher, process]
        # aquarium:begin variant reef
        # The scribe writes the documents of every command meanwhile (platform/document_writer.py);
        # it registers itself for the watcher, as `serve`'s does.
        planning = {**self._environ, watched.WATCHED_VARIABLE: "1"}
        scribe = self._start([sys.executable, "-m", "app.scribing"], planning)
        (self._paths.steward / DEPUTY_PIDS[2]).write_text(str(scribe.pid), encoding="ascii")
        started.insert(0, scribe)
        # aquarium:end variant reef
        deadline = time.monotonic() + DEPUTY_START_SECONDS
        calls = Calls(self._socket)
        while not calls.ready():
            if process.poll() is not None or time.monotonic() >= deadline:
                for one in started:
                    _stop(one)
                raise CallsError(f"the command line's steward did not start at {self._socket}")
            time.sleep(_LOOK_SECONDS)
        return started

    def _end(self, lock: int, started: list[subprocess.Popen[bytes]] | None) -> None:
        """Stops the deputy when no other command holds it; the last one does."""
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # another command still uses it
        if started is not None:
            for process in started:
                _stop(process)
        else:
            self._stop_other()
        self._store_events()

    def _stop_other(self) -> None:
        """Stops the deputy another command started and left to the last one."""
        for name in reversed(DEPUTY_PIDS):
            try:
                pid = int((self._paths.steward / name).read_text(encoding="ascii"))
            except OSError, ValueError:
                continue
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGTERM)
            deadline = time.monotonic() + DEPUTY_STOP_SECONDS
            while _alive(pid) and time.monotonic() < deadline:
                time.sleep(_LOOK_SECONDS)

    def _store_events(self) -> None:
        """What the deputy's processes warned of goes to the event table."""
        spools = (
            places_of(self._paths, CLI).spool,
            watcher_spool(self._paths),
            scribe_spool(self._paths),  # aquarium:variant reef
        )
        waiting = False
        for spool in spools:
            with contextlib.suppress(OSError):
                waiting = waiting or spool.stat().st_size > 0
        if waiting:
            _wait(self._start([sys.executable, "-m", "app.processes", "spool"], self._environ))


def _start(command: Sequence[str], environ: Mapping[str, str]) -> subprocess.Popen[bytes]:
    # A fixed command line of the program itself and the user's words as arguments; no shell.
    return subprocess.Popen(list(command), env=dict(environ))  # noqa: S603 - the program's own command line, no shell


def _wait(process: subprocess.Popen[bytes]) -> int:
    """Waits for a process; a signal for the parent meanwhile does not end the wait."""
    while True:
        try:
            return process.wait()
        except InterruptedError:  # pragma: no cover - Python retries wait() itself
            continue


def _stop(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(DEPUTY_STOP_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # pragma: no cover - another user's process: it runs
        return True
    return True


def _main_thread() -> bool:
    return threading.current_thread() is threading.main_thread()


def _terminal_sends_it() -> bool:
    """Whether the terminal sends Ctrl+C to this process group, the child's as well."""
    try:
        return os.tcgetpgrp(sys.stdin.fileno()) == os.getpgrp()
    except OSError, ValueError:
        return False


def _unmarked(paths: AppPaths, call: Call, pid: int, detail: str) -> None:
    """Reports a command that runs without its mark, which the request watch then does not see.

    The parent has no log of its own: the line goes to stderr, and the entry to the spool of the
    command line's steward, which `serve` adds to the event table (LOG-09).
    """
    from app.platform.event_table import EventSpool, StoredEvent  # noqa: PLC0415 - rare

    event = Event.STEWARD_CALL_UNMARKED.value
    request_id = request_ids.text(call.key)
    sys.stderr.write(
        f"level=warning event={event} request_id={request_id} pid={pid} detail={detail!r}\n"
    )
    fields: dict[str, object] = {"request_id": request_id, "pid": pid, "detail": detail}
    with contextlib.suppress(OSError):  # the stderr line stays
        EventSpool(places_of(paths, CLI).spool).add(
            [StoredEvent(0, datetime.now(UTC), "warning", event, None, fields)]
        )


def _restore(previous: dict[int, object]) -> None:
    for number, handler in previous.items():
        signal.signal(number, handler)  # type: ignore[arg-type]  # handlers kept as `object`, as `signal.getsignal` gives them
