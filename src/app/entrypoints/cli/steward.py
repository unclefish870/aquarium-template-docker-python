"""The command line's steward: the calls that run in processes of their own (DAT-11, CTR-15).

The web's requests come to the web's steward, which sends each to a worker until an answer comes
(entrypoints/web/steward.py). A command line, a line of the shell, a job and the run of a schedule
have no worker to send them to: each runs in a process of its own, beside the person at its
terminal. So they come to this steward, an ASGI application in a Granian of its own on a Unix socket
(entrypoints/cli/calls.py), only to be announced:

- `POST /calls` gives a call a new request ID and keeps it while it runs;
- `POST /calls/<id>/running` names the process that runs it, its first or a new one: the steward
  marks the call with a file `<pid>-0-<id>` in the folder of the running requests, as a web worker
  marks a request (entrypoints/web/stewarded.py);
- `POST /calls/<id>/working` says that its work begins, with the seconds it may take; the mark
  then holds them for the request watch, which leaves a call alone while it waits for the person
  at the terminal;
- `POST /calls/<id>/ended` ends it with its exit code, or with the signal that ended its process in
  the middle: then it is started again with the same request ID if it may (`again`), unless it
  ended its process `WORKER_ENDS` times, a poison call, which is not started again; a process the
  watcher ended after a freeze does not count (entrypoints/watcher.py).

While `serve` switches the databases of a restore (platform/restore_handover.py), a new call and
a call to start again after its process ended get 503: the command line waits and asks again, so
that no process opens a database before the switch is over.

A call whose process ended without a word, for example killed with its parent, is noticed after
`LOST_SECONDS` and given up. The steward never opens a database: its counts go to a file for
`/metrics`, its warnings and errors to a spool that `serve` adds to the event table (LOG-09).
"""

import asyncio
import contextlib
import json
import logging
import os
import time
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import asdict, dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

from app.entrypoints.cli.calls import KINDS
from app.entrypoints.web.steward_state import Counts, Places
from app.kernel.events import Event
from app.platform import request_ids
from app.platform.event_loop import quiet_canceled_wakeups
from app.platform.files import parse_json
from app.platform.serve_state import read_state
from app.platform.watcher_state import judged, read_watcher_state

logger = logging.getLogger(__name__)

# A call that ended its process this many times is not started again: a poison call, as a request
# that ended a web worker as often (entrypoints/web/steward.py).
WORKER_ENDS = 2
# A call whose process the kernel's OOM killer ended this many times is not started again: memory
# runs short, which is no fault of the call, but it is not started again and again into it either.
MEMORY_ENDS = 3
# A call whose process ended without reporting it is given up after this long.
LOST_SECONDS = 2.0
# How often the steward looks for such calls and writes its counts.
WRITE_SECONDS = 1.0
# The largest body of an announcement; it is a few fields.
BODY_LIMIT = 64 * 1024
# Why a call ended in the middle, as `/metrics` counts it (as the web's steward: `ended`).
ENDED = "ended"
RECOVERED = "recovered"
MEMORY = "memory"

type Message = MutableMapping[str, Any]  # Any (QUA-02): an ASGI message
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]


@dataclass(slots=True)
class _Running:
    """One call the steward keeps while it runs."""

    kind: str
    what: str
    restartable: bool
    pid: int | None = None
    parent: int | None = None  # the process that announced it, while none runs it
    ends: int = 0
    memory_ends: int = 0
    gone_since: float | None = None


class _RefusedError(Exception):
    """An announcement that does not fit: 400, or 404 for a call the steward does not keep."""

    def __init__(self, status: HTTPStatus) -> None:
        super().__init__(status.phrase)
        self.status = status


class CallSteward:
    """The ASGI application of the command line's steward.

    Args:
        places: Where it marks the calls and leaves what `serve` reads.
        clock: Monotonic seconds; tests pass their own.
        wall: Seconds since the epoch, for the marks; tests pass their own.
        alive: Whether a process runs; tests pass their own.
    """

    def __init__(
        self,
        places: Places,
        *,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        alive: Callable[[int], bool] | None = None,
    ) -> None:
        self.places = places
        self.counts = Counts()
        self.calls: dict[int, _Running] = {}
        self._clock = clock
        self._wall = wall
        self._alive = alive or _alive
        self._background: list[asyncio.Task[None]] = []

    async def __call__(self, scope: Message, receive: Receive, send: Send) -> None:
        """One ASGI call: the lifespan of the process, or one announcement."""
        if scope["type"] == "lifespan":
            await self._lifespan(receive, send)
        elif scope["type"] == "http":
            await self.handle(scope, receive, send)

    async def _lifespan(self, receive: Receive, send: Send) -> None:
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                quiet_canceled_wakeups()  # anyio's race (platform/event_loop.py)
                self._background.append(asyncio.get_running_loop().create_task(self._loop()))
                await send({"type": "lifespan.startup.complete"})
            elif message["type"] == "lifespan.shutdown":
                await self._stop()
                await send({"type": "lifespan.shutdown.complete"})
                return

    async def _stop(self) -> None:
        """Ends the background work; the counts are written a last time."""
        for task in self._background:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self.write()

    async def handle(self, scope: Message, receive: Receive, send: Send) -> None:
        """Answers one announcement."""
        method, path = scope["method"], scope["path"]
        try:
            body = await _body(receive)
            await self._judged(path, body)
            status, answer = self.answer(method, path, body)
        except _RefusedError as refused:
            status, answer = refused.status, {"error": refused.status.phrase}
        content = b"" if status == HTTPStatus.NO_CONTENT else json.dumps(answer).encode()
        headers = [(b"content-length", str(len(content)).encode())]
        if content:
            headers.append((b"content-type", b"application/json"))
        await send({"type": "http.response.start", "status": int(status), "headers": headers})
        await send({"type": "http.response.body", "body": content, "more_body": False})

    def answer(
        self, method: str, path: str, body: dict[str, object]
    ) -> tuple[HTTPStatus, dict[str, object]]:
        """The answer to an announcement, by its method and path.

        Raises:
            _RefusedError: It does not fit, or names a call the steward does not keep.
        """
        if (method, path) == ("GET", "/ready"):
            return HTTPStatus.NO_CONTENT, {}
        parts = path.strip("/").split("/")
        if method != "POST" or parts[0] != "calls":
            raise _RefusedError(HTTPStatus.NOT_FOUND)
        if len(parts) == 1:
            self._refuse_while_restoring()
            return HTTPStatus.OK, {"id": request_ids.text(self.begin(body))}
        key = request_ids.key_of(parts[1])
        if len(parts) != 3 or key is None or key not in self.calls:  # noqa: PLR2004 - /calls/<id>/<step>
            raise _RefusedError(HTTPStatus.NOT_FOUND)
        if parts[2] == "running":
            self.running(key, _pid(body.get("pid"), required=True) or 0)
            return HTTPStatus.NO_CONTENT, {}
        if parts[2] == "working":
            self.working(key, _limit(body.get("limit")))
            return HTTPStatus.NO_CONTENT, {}
        if parts[2] == "ended":
            code, number = body.get("code"), body.get("signal")
            if not _whole(code) and not _whole(number):
                raise _RefusedError(HTTPStatus.BAD_REQUEST)
            if _whole(number):  # it would start again: not while the databases are switched
                self._refuse_while_restoring()
            again = self.ended(key, signal=number if _whole(number) else None)  # type: ignore[arg-type]  # `_whole` checked that it is an `int`
            return HTTPStatus.OK, {"again": again}
        raise _RefusedError(HTTPStatus.NOT_FOUND)

    def begin(self, body: dict[str, object]) -> int:
        """Keeps a new call and returns its request ID; marks it when its process runs already."""
        kind, what = body.get("kind"), body.get("what")
        if kind not in KINDS or not isinstance(what, str) or not what:
            raise _RefusedError(HTTPStatus.BAD_REQUEST)
        pid = _pid(body.get("pid"), required=False)
        parent = _pid(body.get("parent"), required=False)
        key = request_ids.new_key()
        restartable = body.get("restartable") is True
        self.calls[key] = _Running(str(kind), what[:200], restartable, parent=parent)
        self.counts.requests += 1
        if pid is not None:
            self.running(key, pid)
        return key

    def running(self, key: int, pid: int) -> None:
        """Marks the call with the process that runs it now; until its work begins, no limit."""
        call = self.calls[key]
        self._unmark(key, call)
        call.pid = pid
        call.gone_since = None
        self._mark(key, call, limit=None, since=None)

    def working(self, key: int, limit: float | None) -> None:
        """Writes into the call's mark that its work began, with its limit."""
        call = self.calls[key]
        if call.pid is not None:
            self._mark(key, call, limit=limit, since=self._wall())

    def ended(self, key: int, *, signal: int | None) -> bool:
        """Ends the call, or starts it again after its process ended in the middle.

        Returns:
            Whether its process is to start again with the same request ID.
        """
        call = self.calls[key]
        pid = call.pid
        self._unmark(key, call)
        call.pid = None
        if signal is None:
            del self.calls[key]
            return False
        # The watcher ended it after a freeze, or the kernel's OOM killer did: no fault of the
        # call, and no step toward poison.
        why = ENDED if pid is None else self._why_ended(pid)
        call.ends += why == ENDED
        call.memory_ends += why == MEMORY
        self.counts.lose(why)
        fields = {
            "request_id": request_ids.text(key),
            "call": call.what,
            "kind": call.kind,
            "signal": signal,
            "tries": call.ends,
            "why": why,
        }
        if call.ends >= WORKER_ENDS:
            self.counts.poison += 1
            logger.error(Event.STEWARD_CALL_POISON, extra=fields)
        elif call.memory_ends >= MEMORY_ENDS:
            logger.warning(Event.STEWARD_CALL_NOT_RESTARTED, extra=fields)
        elif call.restartable:
            self.counts.resent += 1
            logger.warning(Event.STEWARD_CALL_RESTARTED, extra=fields)
            return True
        else:
            logger.warning(Event.STEWARD_CALL_NOT_RESTARTED, extra=fields)
        del self.calls[key]
        return False

    def _refuse_while_restoring(self) -> None:
        """Answers 503 while `serve` switches the databases of a restore.

        Raises:
            _RefusedError: A restore's switch runs.
        """
        try:
            state = read_state(self.places.state)
        except OSError, ValueError:
            return
        if state is not None and state.restoring:
            raise _RefusedError(HTTPStatus.SERVICE_UNAVAILABLE)

    async def _judged(self, path: str, body: dict[str, object]) -> None:
        """Before a call's process that ended by a signal is judged: waits for the watcher.

        The kernel's OOM killer ends a process before the watcher hears of it; the steward waits a
        moment, so that it does not take memory running short for the call's fault.
        """
        parts = path.strip("/").split("/")
        if len(parts) != 3 or parts[2] != "ended" or not _whole(body.get("signal")):  # noqa: PLR2004 - /calls/<id>/ended
            return
        key = request_ids.key_of(parts[1])
        call = self.calls.get(key) if key is not None else None
        if call is not None and call.pid is not None:
            await judged(self.places.watcher, [call.pid])

    def _why_ended(self, pid: int) -> str:
        state = read_watcher_state(self.places.watcher)
        if state is not None and state.excused(pid):
            return RECOVERED
        if state is not None and state.out_of_memory(pid):
            return MEMORY
        return ENDED

    def sweep(self) -> None:
        """Gives up the calls whose process ended without a word `LOST_SECONDS` ago.

        A call no process runs now, announced and not started yet or between two starts, is
        watched by the process that announced it. So is a call whose process ended while its
        announcer lives: the announcer reports the end, and while a restore's switch runs it asks
        again until the switch is over, however long that takes (BAK-04).
        """
        now = self._clock()
        for key, call in list(self.calls.items()):
            watched = [pid for pid in (call.pid, call.parent) if pid is not None]
            if not watched or any(self._alive(pid) for pid in watched):
                call.gone_since = None
                continue
            if call.gone_since is None:
                call.gone_since = now
                continue
            if now - call.gone_since < LOST_SECONDS:
                continue
            self._unmark(key, call)
            del self.calls[key]
            self.counts.lose(ENDED)
            fields = {"request_id": request_ids.text(key), "call": call.what, "kind": call.kind}
            logger.warning(Event.STEWARD_CALL_LOST, extra=fields)

    def write(self) -> None:
        """Writes the counts for `/metrics`; the calls that run now count as its workers."""
        self.counts.workers = len(self.calls)
        _replace(self.places.counts, json.dumps(asdict(self.counts), sort_keys=True))

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(WRITE_SECONDS)
            self.sweep()
            self.write()

    def _mark_path(self, key: int, pid: int) -> Path:
        return self.places.in_flight / f"{pid}-0-{request_ids.text(key)}"

    def _mark(self, key: int, call: _Running, *, limit: float | None, since: float | None) -> None:
        """The mark of a running call, with what the request watch needs, written atomically."""
        if call.pid is None:
            return
        content = json.dumps({"kind": call.kind, "limit": limit, "since": since})
        _replace(self._mark_path(key, call.pid), content)

    def _unmark(self, key: int, call: _Running) -> None:
        if call.pid is not None:
            self._mark_path(key, call.pid).unlink(missing_ok=True)


async def _body(receive: Receive) -> dict[str, object]:
    """The announcement's JSON object; an empty one without a body.

    Raises:
        _RefusedError: It is larger than `BODY_LIMIT` or no JSON object.
    """
    parts: list[bytes] = []
    size = 0
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            raise _RefusedError(HTTPStatus.BAD_REQUEST)
        chunk = message.get("body", b"")
        size += len(chunk)
        if size > BODY_LIMIT:
            raise _RefusedError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        parts.append(chunk)
        if not message.get("more_body", False):
            break
    if not size:
        return {}
    try:
        body = parse_json(b"".join(parts).decode("utf-8"))
    except ValueError as error:
        raise _RefusedError(HTTPStatus.BAD_REQUEST) from error
    if not isinstance(body, dict):
        raise _RefusedError(HTTPStatus.BAD_REQUEST)
    return body


def _whole(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _pid(value: object, *, required: bool) -> int | None:
    if value is None and not required:
        return None
    if not _whole(value) or value <= 0:  # type: ignore[operator]  # `_whole` checked that it is an `int`
        raise _RefusedError(HTTPStatus.BAD_REQUEST)
    return value  # type: ignore[return-value]  # `_whole` checked that it is an `int`


def _limit(value: object) -> float | None:
    if value is None:
        return None
    if not isinstance(value, int | float) or isinstance(value, bool) or value <= 0:
        raise _RefusedError(HTTPStatus.BAD_REQUEST)
    return float(value)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # pragma: no cover - another user's process: it runs
        return True
    return True


def _replace(path: Path, text: str) -> None:
    """Replaces a file atomically; a failure is only logged, the steward goes on."""
    try:
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(path)
    except OSError:
        logger.debug("steward file not written", exc_info=True)
