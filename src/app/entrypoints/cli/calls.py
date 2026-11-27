"""The calls of the command line, the jobs and the schedules at their steward (DAT-11, CTR-15).

Every command line, every line of the shell, every job and every run of a schedule is announced
to the command line's steward, a Granian on a Unix socket (entrypoints/cli/steward.py), as every
request of the web is to the web's: it gets a request ID there, the steward marks which process
runs it, and it reports how it ended. A command line whose process ended in the middle starts
again with the same ID when the steward says so (entrypoints/cli/parent.py); the command finds the
answer of a change it made already and shows that (entrypoints/cli/run.py).

This module is the client, with nothing but the standard library: the command line's parent
loads no Django. It speaks HTTP over the socket with `http.client`; while the steward is not there,
for example while it starts or restarts, each call waits for it up to `HOLD_SECONDS`.
"""

import contextlib
import http.client
import json
import os
import socket
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

from app.entrypoints.web import granian_log
from app.platform import request_ids
from app.platform.files import parse_json

# Where a command line's child finds its call: the steward's socket, the request ID and the try.
CALL_VARIABLE = "AQUARIUM_CALL"
# Where the processes that announce their own calls (the shell, the jobs, the worker process with
# the schedules) find the steward's socket.
CALLS_VARIABLE = "AQUARIUM_CALLS"
# The kinds of calls.
COMMAND = "command"
SESSION = "session"
LINE = "line"
JOB = "job"
SCHEDULE = "schedule"
KINDS = frozenset({COMMAND, SESSION, LINE, JOB, SCHEDULE})
# How long a call may work before the request watch ends its process: a command, a line of the
# shell or the queuing of a schedule's run; a command the catalog marks as long gets
# `LONG_SECONDS`. A job has none here, its executor keeps the time limit of its command (DAT-10);
# a session none either.
CALL_SECONDS = 10.0
LONG_SECONDS = 600.0
# The longest a call waits for the steward, as a request of the web waits for a worker.
HOLD_SECONDS = 60.0
# How long one exchange with the steward may take; it answers at once.
EXCHANGE_SECONDS = 10.0
_LOOK_SECONDS = 0.05
# How often a call asks again while a restore switches the databases.
_RESTORE_LOOK_SECONDS = 0.5


class CallsError(Exception):
    """The steward did not answer within `HOLD_SECONDS`, or refused the call."""


@dataclass(frozen=True, slots=True)
class Call:
    """The call a command line's child runs: its request ID and how often it was started.

    Attributes:
        key: The request ID.
        attempt: 1 for the first start, more for one after its process ended in the middle.
        socket: The steward's socket.
        ended: Set when the child only reports that the call ended for good: `poison` (it ended
            its process twice) or `not_restarted` (it reads the standard input or is a session).
        signal: The signal that ended its process last, with `ended`.
    """

    key: int
    attempt: int
    socket: Path
    ended: str | None = None
    signal: int | None = None

    def variable(self) -> str:
        """The call as the child finds it in `CALL_VARIABLE`."""
        return json.dumps(
            {
                "id": request_ids.text(self.key),
                "attempt": self.attempt,
                "socket": str(self.socket),
                "ended": self.ended,
                "signal": self.signal,
            }
        )


def call_of(environ: Mapping[str, str]) -> Call | None:
    """The call of a command line's child; `None` outside one or for a broken variable."""
    given = environ.get(CALL_VARIABLE)
    if not given:
        return None
    try:
        raw = parse_json(given)
    except ValueError:
        return None
    if not isinstance(raw, dict):
        return None
    key = request_ids.key_of(raw.get("id"))
    attempt, where = raw.get("attempt"), raw.get("socket")
    ended, number = raw.get("ended"), raw.get("signal")
    if key is None or not isinstance(attempt, int) or attempt < 1 or not isinstance(where, str):
        return None
    return Call(
        key,
        attempt,
        Path(where),
        ended if isinstance(ended, str) else None,
        number if isinstance(number, int) else None,
    )


def calls_of(environ: Mapping[str, str]) -> Calls | None:
    """The client of the steward a parent named in `CALLS_VARIABLE`; `None` without one.

    `serve` names it for its children, the command line's parent for its child; the tests, which
    run the program in their own process, name none, and their calls run without request ID.
    """
    given = environ.get(CALLS_VARIABLE)
    return Calls(Path(given)) if given else None


class _UnixConnection(http.client.HTTPConnection):
    """HTTP over a Unix socket."""

    def __init__(self, path: Path, timeout: float) -> None:
        super().__init__("steward", timeout=timeout)
        self._path = path

    def connect(self) -> None:
        """Connects to the socket instead of a host."""
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connection.settimeout(self.timeout)
            connection.connect(str(self._path))
        except BaseException:
            connection.close()
            raise
        self.sock = connection


class Calls:
    """The client of the command line's steward.

    Args:
        socket: The steward's socket.
        hold: How long a call waits for the steward.
        clock: Monotonic seconds; tests pass their own.
        sleep: Waits between two tries; tests pass their own.
    """

    def __init__(
        self,
        socket: Path,
        *,
        hold: float = HOLD_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.socket = socket
        self._hold = hold
        self._clock = clock
        self._sleep = sleep

    def begin(
        self,
        kind: str,
        what: str,
        *,
        pid: int | None = None,
        restartable: bool = False,
    ) -> int:
        """Announces a call and returns its new request ID.

        Args:
            kind: `command`, `session`, `line`, `job` or `schedule`.
            what: The call for the log, such as `new user` or `job 12`; never its arguments.
            pid: The process that runs it, when it runs already (a job, a line of the shell).
            restartable: Its process may start again with the same ID after it ended in the
                middle: a command that reads neither the standard input nor a secret from a pipe.

        Raises:
            CallsError: The steward did not answer in time or refused the call.
        """
        announced: dict[str, object] = {
            "kind": kind,
            "what": what,
            "pid": pid,
            "restartable": restartable,
        }
        # The announcing process: until the call's own process runs, the steward watches this one,
        # so that a call whose announcer ended before is given up as well.
        announced["parent"] = os.getpid()
        answer = self._exchange("/calls", announced)
        key = request_ids.key_of(str(answer.get("id")))
        if key is None:
            raise CallsError(f"the steward at {self.socket} answered without a request ID")
        return key

    def running(self, key: int, pid: int) -> None:
        """Says which process runs the call now: its first or a new one."""
        self._exchange(f"/calls/{request_ids.text(key)}/running", {"pid": pid})

    def working(self, key: int, limit: float | None) -> None:
        """Says that the call's work begins, with the seconds it may take; `None` for no limit.

        Until then the call waits for the person at the terminal (a question, a password), and the
        request watch leaves it alone.
        """
        self._exchange(f"/calls/{request_ids.text(key)}/working", {"limit": limit})

    def ended(self, key: int, *, code: int | None = None, signal: int | None = None) -> bool:
        """Reports how the call ended: with an exit code, or by a signal in the middle.

        Returns:
            Whether its process is to start again with the same request ID.
        """
        path = f"/calls/{request_ids.text(key)}/ended"
        answer = self._exchange(path, {"code": code, "signal": signal})
        return answer.get("again") is True

    def ready(self) -> bool:
        """Whether the steward answers now; one try, no waiting."""
        try:
            status, _ = self._once("GET", "/ready", None)
        except OSError, http.client.HTTPException:
            return False
        return status == HTTPStatus.NO_CONTENT

    def _exchange(self, path: str, body: dict[str, object]) -> dict[str, object]:
        """Posts to the steward, waiting for it up to `hold`; its answer as an object.

        A 503 means a restore switches the databases: the call waits until it is over, however
        long; the steward answers meanwhile, so `hold` begins again.
        """
        began = self._clock()
        while True:
            try:
                status, answer = self._once("POST", path, json.dumps(body).encode())
            except (OSError, http.client.HTTPException) as error:
                if self._clock() - began >= self._hold:
                    raise CallsError(f"no steward at {self.socket}: {error}") from error
                self._sleep(_LOOK_SECONDS)
                continue
            if status == HTTPStatus.SERVICE_UNAVAILABLE:
                began = self._clock()
                self._sleep(_RESTORE_LOOK_SECONDS)
                continue
            if status not in {HTTPStatus.OK, HTTPStatus.NO_CONTENT}:
                raise CallsError(f"the steward refused {path} with {status}")
            return answer

    def _once(self, method: str, path: str, body: bytes | None) -> tuple[int, dict[str, object]]:
        connection = _UnixConnection(self.socket, EXCHANGE_SECONDS)
        try:
            headers = {"Content-Type": "application/json"} if body is not None else {}
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read()
        finally:
            connection.close()
        answer: object = {}
        if data:
            with contextlib.suppress(ValueError):
                answer = parse_json(data.decode("utf-8"))
        return response.status, answer if isinstance(answer, dict) else {}


@contextlib.contextmanager
def announced(calls: Calls | None, kind: str, what: str) -> Iterator[int | None]:
    """Announces a call of this process for the length of the block: its request ID, or `None`.

    It works for `CALL_SECONDS` at most; an error in the block ends it with exit code 1.
    """
    if calls is None:
        yield None
        return
    key = calls.begin(kind, what, pid=os.getpid())
    calls.working(key, CALL_SECONDS)
    try:
        yield key
    except BaseException:
        calls.ended(key, code=1)
        raise
    calls.ended(key, code=0)


def steward_command(socket: Path, *, respawn: bool = True) -> list[str]:
    """The command line's steward: ASGI in one Granian worker on its socket (DAT-11).

    `serve` runs it as its child; while `serve` does not run, the command line's parent runs it
    for the length of its command (entrypoints/cli/parent.py), without `respawn`: a steward that
    cannot start ends, and the command reports why, instead of waiting for it.
    """
    return [
        sys.executable,
        "-m",
        "granian",
        "--interface", "asgi",
        "--factory",
        "--uds", str(socket),
        "--uds-permissions", "0660",  # octal only with its leading 0
        "--workers", "1",
        "--backpressure", "64",
        *(["--respawn-failed-workers"] if respawn else []),
        "--workers-kill-timeout", "10",
        "--no-ws",
        "--no-access-log",
        "--log-level", "warning",
        "--log-config", str(granian_log.CONFIG),
        "app.stewards:steward_cli",
    ]  # fmt: skip
