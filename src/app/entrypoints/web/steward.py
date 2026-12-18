"""A steward: the one listener on a port, in front of its workers (CTR-15, DAT-11).

`serve` starts one Granian per web worker, each on a Unix socket of its own, and one steward per
way in, each an ASGI application in a Granian of its own with this code: the web's on the
published port, sending to the web workers, and with access from outside MCP's on its port,
sending to MCP's Granian on its socket (entrypoints/web/steward_state.py). It never opens a
database. For every request it:

- takes the whole body first, at most `BODY_LIMIT` in memory; a larger one gets 413 at once and
  never half (an upload comes in pieces, module `transfer`);
- gives it a new request ID (`X-Request-Id`, platform/request_ids.py) and the caller's address;
- sends it to the worker with the fewest short requests open, and holds it while no worker has a
  place, for example while one restarts: a worker gets at most `short` requests whose answers do
  not flow yet (`SHORT_REQUESTS` for the web), and at most one fewer than its threads in all, so
  that the watcher's `/health` always gets through; a place that frees goes to the request that
  waited longest, never to one that came later, and the first ones in line are woken at once;
  answers that flow, long downloads and streams of events, take the other places, and short
  requests never wait behind them. A request
  whose thread waits outside the program, for another service through a gateway, is no short one
  either: the worker's waiting board says how many do (platform/waiting_board.py). A worker
  `serve` drains gets nothing new, but finishes what it has (platform/regulator.py);
- passes on only an answer the program marked as its own (entrypoints/web/stewarded.py) that is not
  503; any other end, a worker that ended, a 503 of a worker (a commit that lost against another
  writer, a restore), is sent again with the same ID, so that the program changes nothing twice
  (entrypoints/web/once.py): a worker never runs a request twice itself;
- sends again at once when the program has not begun the request after `DELIVERY_SECONDS` (the
  worker marks each request it runs, `in_flight`): it never arrived. Only once per request: it may
  only be late (a worker short of CPU), and a second copy that ran besides changes nothing twice
  (its commit loses) and counts once (platform/once.py), but more copies would add to the load
  that made it late. The next try waits for its answer without that limit;
- gives up after `DEADLINE_SECONDS` with 503, `Retry-After` and the request ID, and on a request
  that ended a worker `WORKER_ENDS` times (a poison request) with 500 and the request ID, sending
  it no more; a worker the watcher ended after a freeze, or because it answered no more, does not
  count (entrypoints/watcher.py), one it ended because the request ran too long does, unless its
  process froze meanwhile (`halted`).

The caller only waits longer. Whatever waits longer than `COMPLAIN_SECONDS` for the beginning of
its answer is written to the complaint file, which `serve` reads; an answer that flows, a long
download, waits no more. The counts go to a file of their own for `/metrics`, the
watcher's capacity regulator (how long requests wait for a free worker, how many are open) and
`serve`, which ends a drained worker once nothing but answers that flow are open at it; the
warnings and errors go to a spool that `serve` adds to the event table (LOG-09): the steward writes
no database.

A short, bounded answer to an idempotent request (`GET` or `HEAD`, with a `Content-Length` up to
`BODY_LIMIT` and no resumable stream) is read whole before its headers go out, so a worker killed
between headers and body is retried like any other lost try. Any other answer streams to the caller
as it comes. If the worker ends in the middle of it, the steward continues a download with `Range`
and a stream of events with `Last-Event-ID` on another worker (entrypoints/web/steward_streams.py);
any other answer ends the caller's connection.
"""

import asyncio
import contextlib
import html
import json
import logging
import os
import random
import time
from bisect import bisect_left, insort
from collections.abc import Awaitable, Callable, Iterator, MutableMapping
from dataclasses import asdict, dataclass, replace
from functools import partial
from http import HTTPStatus
from pathlib import Path
from typing import Any

import httpx2

from app.entrypoints.web.steward_state import Counts, Places, socket_path, targets
from app.entrypoints.web.steward_streams import Stream, stream_of
from app.kernel.events import Event
from app.kernel.settings import STEWARD_BODY_MB
from app.platform import request_ids
from app.platform.event_loop import quiet_canceled_wakeups
from app.platform.i18n import Translator
from app.platform.serve_state import read_state
from app.platform.waiting_board import BoardView, board_path
from app.platform.watcher_state import judged

logger = logging.getLogger(__name__)

# The largest body the steward takes into memory; larger ones come in pieces, which the settings
# keep at most this large (`transfer.chunk_mb`, `web.max_request_bytes`).
BODY_LIMIT = STEWARD_BODY_MB * 1024 * 1024
# Idempotent methods whose short, bounded answers may be read whole and retried on worker death.
_SAFE_RETRY = frozenset({"GET", "HEAD"})
# A request the program has not begun after this long never arrived: it is sent again at once.
DELIVERY_SECONDS = 2.0
# The longest a caller waits for an answer before the steward gives up.
DEADLINE_SECONDS = 60.0
# A request that waits this long is written to the complaint file for `serve`.
COMPLAIN_SECONDS = 5.0
# A worker a try just failed on gets new requests only when no other one is free, this long.
SHUN_SECONDS = 5.0
# The random wait before a request comes again grows by up to this much with each try.
CONFLICT_STEP_SECONDS = 0.001
# A request that ended a worker this many times is not sent again.
WORKER_ENDS = 2
# A request whose worker the kernel's OOM killer ended this many times is answered 503: memory runs
# short, which is no fault of the request, but it is not sent again and again into it either.
MEMORY_ENDS = 3
# A process that ends closes its connections a moment before it has ended, and it is not gone
# either until its parent collected it: when the connection of a request breaks while the worker
# that runs it still seems to run, the steward looks again for this long whether it ends.
ENDING_SECONDS = 1.0
# What the steward's own 503 tells the caller.
RETRY_AFTER_SECONDS = 5
# How often a waiting request looks again, and how often the steward reads the state of `serve`.
LOOK_SECONDS = 0.05
STATE_SECONDS = 0.1
# How often the counts and the complaint are written.
WRITE_SECONDS = 1.0
# The connections to one worker at most (httpx2's own default; the steward sends a worker at most
# its threads anyway), and how long an idle one is kept for the next request.
CONNECTIONS_MOST = 100
IDLE_SECONDS = 5.0
# The header a web worker marks its answers with, and the caller's address it reads.
MARK = "x-aquarium-answer"
MARK_VALUE = "program"
CLIENT = "x-aquarium-client"
# Where the kernel tells the state of each process.
PROC = Path("/proc")
# The type of the steward's own errors (RFC 9457), which the Vue app recognizes.
PROBLEM = "application/problem+json"
PROBLEM_TYPES = {
    HTTPStatus.SERVICE_UNAVAILABLE: "urn:aquarium:recovering",
    HTTPStatus.INTERNAL_SERVER_ERROR: "urn:aquarium:poison-request",
    HTTPStatus.REQUEST_ENTITY_TOO_LARGE: "urn:aquarium:too-large",
}
# Headers of one connection only (RFC 9110), and those a caller may never send to a worker.
_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-connection",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
    }
)
_INTERNAL = frozenset({MARK, CLIENT, request_ids.HEADER.lower()})

type Message = MutableMapping[str, Any]  # Any (QUA-02): an ASGI message
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]


@dataclass(slots=True)
class Worker:
    """One worker: a Granian instance on its socket.

    Attributes:
        name: `web-<n>`, or `mcp`.
        pid: The process ID of the Granian instance; another one means it was started anew.
        transport: The connections to its socket: httpx2's transport, never a client, which
            would keep the callers' cookies and send them with the requests of others.
        open: The requests sent to it that have not ended yet.
        streams: Of those, the answers that flow and continue on another worker when it ends.
        answers: The answers it began since it runs: the watcher takes a worker that answers for
            alive, also when its own `/health` waits behind a full worker.
        delivered: The bytes of answers it delivered since it runs: a worker full of answers that
            flow, long downloads, begins no new one, and the watcher takes it for alive while
            these bytes grow.
        shunned_until: Until when new requests go elsewhere first: a try on it just failed.
        draining: `serve` drains it: it gets nothing new.
        board: Its waiting board, where it has a limit of short requests; `None` else.
    """

    name: str
    pid: int
    transport: httpx2.AsyncBaseTransport
    open: int = 0
    streams: int = 0
    answers: int = 0
    delivered: int = 0
    shunned_until: float = 0.0
    draining: bool = False
    board: BoardView | None = None

    def waiting(self) -> int:
        """Its threads that wait outside the program now."""
        return 0 if self.board is None else self.board.waiting()

    def short(self) -> int:
        """Its short requests: open, without the answers that flow and the waits outside."""
        return max(0, self.open - self.streams - self.waiting())


class Workers:
    """The workers of one steward `serve` runs now, as its state file says.

    Args:
        places: Where the sockets and the state file are.
        threads: The threads of one worker: it gets one request fewer at once, so that a place is
            left for the watcher's `/health`.
        connect: Makes the transport of a socket; tests pass their own.
        short: The most short requests, whose answers do not flow yet, one worker gets at once;
            `None` for no limit beside the threads.
    """

    def __init__(
        self,
        places: Places,
        threads: int,
        connect: Callable[[Path], httpx2.AsyncBaseTransport] | None = None,
        short: int | None = None,
    ) -> None:
        self._places = places
        self._threads = threads
        self._most = max(threads - 1, 1)
        self._short = self._most if short is None else max(1, min(short, self._most))
        self._boards = short is not None  # only a limit of short requests needs the boards
        self._connect = connect or partial(_transport, threads=threads)
        self._workers: dict[str, Worker] = {}
        self._read = -STATE_SECONDS
        # The tasks that close a dropped worker's connections; kept, or the loop could forget them.
        self._closing: set[asyncio.Task[None]] = set()

    def refresh(self, now: float) -> None:
        """Reads the state of `serve` again, at most every `STATE_SECONDS`."""
        if now - self._read < STATE_SECONDS:
            return
        self._read = now
        try:
            state = read_state(self._places.state)
        except OSError, ValueError:
            return  # half written or away for a moment: the workers as they were
        wanted = {} if state is None else targets(self._places.role, state)
        draining = set() if state is None else set(state.draining)
        for name in list(self._workers):
            if self._workers[name].pid != wanted.get(name):
                self._drop(name)
        for name, pid in wanted.items():
            if name not in self._workers and self.socket(name).exists():
                board = BoardView(board_path(self._places.sockets, pid)) if self._boards else None
                self._workers[name] = Worker(
                    name, pid, self._connect(self.socket(name)), board=board
                )
        for worker in self._workers.values():
            worker.draining = worker.name in draining
            if worker.board is not None:
                worker.board.look()

    def socket(self, name: str) -> Path:
        """The socket of a worker."""
        return socket_path(self._places.sockets, name)

    def pick(self, now: float) -> Worker | None:
        """The worker with the fewest short requests that has a place; `None` if none.

        A place: fewer than `short` short requests open at it, and fewer than its threads less
        one in all. A worker a try just failed on comes last for `SHUN_SECONDS`: a frozen one would
        cost every request sent to it the delivery wait, until the watcher starts it anew. A worker
        being drained gets nothing.
        """
        free = [
            w
            for w in self._workers.values()
            if w.open < self._most and w.short() < self._short and not w.draining
        ]
        if not free:
            return None
        return min(free, key=lambda w: (w.shunned_until > now, w.short(), w.open, w.name))

    def free(self) -> int:
        """How many requests the workers take now: the places `pick` could give out."""
        return sum(
            max(0, min(self._most - w.open, self._short - w.short()))
            for w in self._workers.values()
            if not w.draining
        )

    def current(self, worker: Worker) -> bool:
        """Whether the worker still runs as it did when the request went to it."""
        return self._workers.get(worker.name) is worker

    def __len__(self) -> int:
        """How many workers the steward sends to now."""
        return len(self._workers)

    def all(self) -> list[Worker]:
        """Every worker it has now, those being drained too."""
        return list(self._workers.values())

    def _drop(self, name: str) -> None:
        worker = self._workers.pop(name)
        if worker.board is not None:
            worker.board.close()
        task = asyncio.get_running_loop().create_task(worker.transport.aclose())
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    async def close(self) -> None:
        """Closes every connection, at the end."""
        for worker in list(self._workers.values()):
            await worker.transport.aclose()
            if worker.board is not None:
                worker.board.close()
        self._workers.clear()


def _transport(socket: Path, threads: int) -> httpx2.AsyncBaseTransport:
    """The connections to a worker's socket; no timeout, the steward watches the time itself.

    A worker's Granian takes at most `threads` connections at once (`--backpressure`), idle ones
    too, and keeps an idle one open. The steward keeps at most `threads - 1` idle: a worker with
    nothing to do always has a place for the watcher's `/health` (entrypoints/watcher.py), which
    would otherwise not get through after a peak of load and the worker would be ended as unhealthy.
    """
    limits = httpx2.Limits(
        max_connections=CONNECTIONS_MOST,
        max_keepalive_connections=max(threads - 1, 0),
        keepalive_expiry=IDLE_SECONDS,
    )
    return httpx2.AsyncHTTPTransport(uds=str(socket), retries=0, trust_env=False, limits=limits)


class InFlight:
    """The marks of the requests the workers run: `<pid>-<thread>-<request ID>`.

    Args:
        folder: The folder of the marks.
        alive: Whether a process runs; tests pass their own.
    """

    def __init__(self, folder: Path, alive: Callable[[int], bool] | None = None) -> None:
        self._folder = folder
        self._alive = alive or _alive

    def begun(self, key: int) -> bool:
        """Whether a worker runs the request now."""
        return any(True for _ in self._marks(key))

    def ended_with(self, key: int) -> tuple[int, ...]:
        """The workers that ended while they ran the request, by process ID; removes their marks."""
        ended = []
        for mark, pid in self._marks(key):
            if not self._alive(pid):
                ended.append(pid)
                mark.unlink(missing_ok=True)
        return tuple(ended)

    def _marks(self, key: int) -> Iterator[tuple[Path, int]]:
        suffix = f"-{request_ids.text(key)}"
        try:
            marks = list(self._folder.iterdir())
        except OSError:
            return
        for mark in marks:
            pid = mark.name.split("-", 1)[0]
            if mark.name.endswith(suffix) and pid.isdigit():
                yield mark, int(pid)


def _alive(pid: int, proc: Path = PROC) -> bool:
    """Whether a process runs; a zombie does not: it ended and only waits for its parent."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # pragma: no cover - another user's process: it runs
        return True
    try:
        stat = (proc / str(pid) / "stat").read_text(encoding="ascii", errors="replace")
    except OSError:  # it ended meanwhile
        return False
    # The name may hold spaces and brackets, so the fields start after the last bracket.
    return stat.rpartition(")")[2].split()[:1] not in (["Z"], ["X"])


@dataclass(frozen=True, slots=True)
class Call:
    """A request as the steward took it: everything it needs to send it again."""

    method: str
    target: str
    headers: tuple[tuple[str, str], ...]
    body: bytes
    key: int
    page: bool
    language: str


# Why a try brought no answer, as `/metrics` counts it.
ENDED = "ended"
RECOVERED = "recovered"
MEMORY = "memory"
UNDELIVERED = "undelivered"
REFUSED = "refused"
UNMARKED = "unmarked"
UNAVAILABLE = "unavailable"


class _Queue:
    """The requests that wait for a free worker now, in the order they came.

    The capacity regulator reads how long requests have waited without a pause
    (platform/regulator.py). A place that frees goes to the one that came first: a request that
    comes later takes none before it, however often it looks, and the first ones are woken when a
    place frees, so that none stays unused until one looks again.
    """

    def __init__(self) -> None:
        self.line: list[tuple[float, int]] = []  # (when it came, request ID), oldest first
        self.since: float | None = None
        self._asleep: dict[int, asyncio.Event] = {}

    @property
    def waiting(self) -> int:
        """How many requests wait."""
        return len(self.line)

    def seconds(self, now: float) -> float:
        """How long requests have waited without a pause; 0 while none waits."""
        return 0.0 if self.since is None else now - self.since

    def join(self, order: tuple[float, int], woken: asyncio.Event, now: float) -> None:
        """Puts a request in the line at its place by the time it came."""
        insort(self.line, order)
        self._asleep[order[1]] = woken
        if self.since is None:
            self.since = now

    def leave(self, order: tuple[float, int]) -> None:
        """Takes a request out of the line."""
        self.line.pop(bisect_left(self.line, order))
        del self._asleep[order[1]]
        if not self.line:
            self.since = None

    def wake(self, free: int) -> None:
        """Wakes the first `free` requests of the line: places are free for them."""
        for _, key in self.line[:free]:
            event = self._asleep.get(key)
            if event is not None:
                event.set()


class _Place:
    """One request's place in the queue: taken while it waits, left once it is sent."""

    def __init__(self, queue: _Queue, came: float, key: int) -> None:
        self._queue = queue
        self._order = (came, key)
        self._in = False
        self._woken = asyncio.Event()

    def ahead(self) -> int:
        """How many requests wait that came before this one."""
        return bisect_left(self._queue.line, self._order)

    def wait(self, now: float) -> None:
        """The request waits for a free worker."""
        if not self._in:
            self._in = True
            self._queue.join(self._order, self._woken, now)

    async def pause(self) -> None:
        """Waits until a place is free for it, or `LOOK_SECONDS`: the state may have changed."""
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._woken.wait(), LOOK_SECONDS)
        self._woken.clear()

    def leave(self) -> None:
        """The request no longer waits: sent, answered or given up."""
        if self._in:
            self._in = False
            self._queue.leave(self._order)


class _GoneError(Exception):
    """The caller went away before its body was complete; nothing was sent."""


class _LostError(Exception):
    """A try that brought no answer; the request is sent again."""

    def __init__(self, why: str, wait: float = 0.0) -> None:
        super().__init__(why)
        self.why = why
        self.wait = wait


class Steward:
    """The ASGI application of the steward.

    Args:
        places: Where it finds the workers and leaves what `serve` reads.
        threads: The threads of one worker; it runs one request fewer at once.
        translator: The texts of its own pages, in every language of the program.
        short: The most short requests one worker gets at once, `None` for no such limit.
        connect: Makes the transport of a socket; tests pass their own.
        clock: Monotonic seconds; tests pass their own.
        in_flight: The marks of the running requests; tests pass their own.
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace
        self,
        places: Places,
        threads: int,
        translator: Translator,
        *,
        short: int | None = None,
        connect: Callable[[Path], httpx2.AsyncBaseTransport] | None = None,
        clock: Callable[[], float] = time.monotonic,
        in_flight: InFlight | None = None,
    ) -> None:
        self.places = places
        self.workers = Workers(places, threads, connect, short)
        self.counts = Counts()
        self._translator = translator
        self._clock = clock
        self._in_flight = in_flight or InFlight(places.in_flight)
        self._waiting: dict[int, float] = {}  # request ID -> when it came
        self._queue = _Queue()
        self._busy = 0  # the most requests open at once since the counts were written
        self._short_busy = 0  # of those, the most whose answers did not flow yet
        self._complained = False
        self._background: list[asyncio.Task[None]] = []

    async def __call__(self, scope: Message, receive: Receive, send: Send) -> None:
        """One ASGI call: the lifespan of the process, or one HTTP request."""
        if scope["type"] == "lifespan":
            await self._lifespan(receive, send)
        elif scope["type"] == "http":
            await self.handle(scope, receive, send)

    async def _lifespan(self, receive: Receive, send: Send) -> None:
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                self.start()
                await send({"type": "lifespan.startup.complete"})
            elif message["type"] == "lifespan.shutdown":
                await self.stop()
                await send({"type": "lifespan.shutdown.complete"})
                return

    def start(self) -> None:
        """Starts writing the counts and the complaint; quiets anyio's race (event_loop.py)."""
        quiet_canceled_wakeups()
        self._background.append(asyncio.get_running_loop().create_task(self._write_loop()))

    async def stop(self) -> None:
        """Ends the background work and the connections; the counts are written a last time."""
        for task in self._background:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self.write()
        await self.workers.close()

    async def handle(self, scope: Message, receive: Receive, send: Send) -> None:
        """Takes one request, sends it to a worker until an answer comes, and passes that on."""
        self.counts.requests += 1
        try:
            call = await self._taken(scope, receive)
        except _GoneError:
            return
        if call is None:
            self.counts.too_large += 1
            await self._own(send, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, None, page=False)
            return
        came = self._clock()
        self._waiting[call.key] = came
        try:
            await self._deliver(call, came, send)
        finally:
            self._waiting.pop(call.key, None)

    async def _deliver(self, call: Call, came: float, send: Send) -> None:
        got = await self._answer(call, came)
        # Its answer begins: it waits no more, however long the answer flows (a download).
        self._waiting.pop(call.key, None)
        if isinstance(got, HTTPStatus):
            await self._own(send, got, call, page=call.page)
            return
        response, raw, worker = got
        if raw is not None:
            await self._deliver_buffered(response, raw, call, send, worker)
            return
        stream = stream_of(call.method, response.status_code, list(response.headers.multi_items()))
        await self._start(response, call, send, worker)
        while True:
            if stream is not None:
                worker.streams += 1
                self._freed()  # its short place is free: the answer flows
            try:
                await self._body(response, stream, send, worker)
            except httpx2.TransportError:
                follow = None if stream is None else stream.continuation(call.headers)
                if stream is None or follow is None:
                    logger.warning(Event.STEWARD_ANSWER_BROKEN, extra=_fields(call))
                    raise
                call = replace(call, headers=follow)
                logger.info(Event.STEWARD_ANSWER_RESUMED, extra=_fields(call))
                got = await self._answer(call, self._clock())
                if isinstance(got, HTTPStatus):
                    logger.warning(Event.STEWARD_ANSWER_BROKEN, extra=_fields(call))
                    raise
                response, _raw, worker = got
                if not stream.fits(response.status_code, list(response.headers.multi_items())):
                    worker.open -= 1
                    self._freed()
                    await response.aclose()
                    logger.warning(Event.STEWARD_ANSWER_BROKEN, extra=_fields(call))
                    raise
                self.counts.resumed += 1
                continue
            return

    async def _deliver_buffered(
        self,
        response: httpx2.Response,
        raw: bytes,
        call: Call,
        send: Send,
        worker: Worker,
    ) -> None:
        """Sends headers and an already-read raw body, releasing the worker slot once."""
        await self._start(response, call, send, worker)
        try:
            worker.delivered += len(raw)
            await send({"type": "http.response.body", "body": raw, "more_body": False})
        finally:
            worker.open -= 1
            self._freed()

    async def _answer(
        self, call: Call, came: float
    ) -> tuple[httpx2.Response, bytes | None, Worker] | HTTPStatus:
        """Sends the request until a worker answers; the status of the steward's own answer else."""
        place = _Place(self._queue, came, call.key)
        try:
            return await self._tries(call, came, place)
        finally:
            place.leave()

    async def _tries(
        self, call: Call, came: float, place: _Place
    ) -> tuple[httpx2.Response, bytes | None, Worker] | HTTPStatus:
        tries = ends = memory = 0
        held = undelivered = False
        while True:
            now = self._clock()
            if now - came >= DEADLINE_SECONDS:
                self.counts.gave_up += 1
                logger.error(
                    Event.STEWARD_GAVE_UP, extra=_fields(call, tries=tries, why="deadline")
                )
                return HTTPStatus.SERVICE_UNAVAILABLE
            self.workers.refresh(now)
            worker = self.workers.pick(now)
            if worker is not None and place.ahead() >= self.workers.free():
                worker = None  # the requests that came before take the free places first
            if worker is None:
                held = held or self._held()
                place.wait(now)
                await place.pause()
                continue
            place.leave()
            tries += 1
            began = self._clock()
            try:
                response, raw = await self._try(worker, call, came, patient=undelivered)
            except _LostError as lost:
                self.counts.lose(lost.why)
                undelivered = undelivered or lost.why == UNDELIVERED
                if lost.why != UNAVAILABLE:  # a 503 is a conflict or a restore, not the worker's
                    worker.shunned_until = self._clock() + SHUN_SECONDS
                ends += lost.why == ENDED
                memory += lost.why == MEMORY
                if ends >= WORKER_ENDS:  # a poison request: never sent again
                    self.counts.poison += 1
                    logger.error(Event.STEWARD_POISON_REQUEST, extra=_fields(call, tries=tries))
                    return HTTPStatus.INTERNAL_SERVER_ERROR
                if memory >= MEMORY_ENDS:  # memory runs short: the caller comes again later
                    self.counts.gave_up += 1
                    logger.error(
                        Event.STEWARD_GAVE_UP, extra=_fields(call, tries=tries, why=MEMORY)
                    )
                    return HTTPStatus.SERVICE_UNAVAILABLE
                # A conflict comes again at once, after a short random wait that grows with the
                # tries, so that two requests that conflicted do not meet again (DAT-11).
                wait = lost.wait + random.random() * min(tries, 8) * CONFLICT_STEP_SECONDS  # noqa: S311 - a random wait, no secret
                await asyncio.sleep(min(wait, max(0.0, DEADLINE_SECONDS - (now - came))))
                continue
            self._answered(tries, came, began)
            worker.answers += 1
            return response, raw, worker

    def _answered(self, tries: int, came: float, began: float) -> None:
        if tries > 1:
            self.counts.resent += 1
        self.counts.wait_seconds += began - came  # before the try that answered
        self.counts.waited += 1
        self.counts.answered += 1
        self.counts.answer_seconds += self._clock() - came

    def _held(self) -> bool:
        self.counts.held += 1
        return True

    def _freed(self) -> None:
        """A place may be free: the first requests that wait look at once, not at their turn."""
        if self._queue.line:
            self._queue.wake(self.workers.free())

    async def _try(
        self, worker: Worker, call: Call, came: float, *, patient: bool
    ) -> tuple[httpx2.Response, bytes | None]:
        """Sends the request once; the answer, or `_LostError` why there is none.

        `patient`: it was sent again as undelivered once; it waits without `DELIVERY_SECONDS`,
        but a request its worker has not begun still ends at `DEADLINE_SECONDS` after `came`.
        """
        worker.open += 1
        workers = self.workers.all()
        self._busy = max(self._busy, sum(w.open for w in workers))
        self._short_busy = max(self._short_busy, sum(w.short() for w in workers))
        try:
            return await self._sent(worker, call, came, patient=patient)
        except BaseException:
            worker.open -= 1
            self._freed()
            raise

    async def _sent(
        self, worker: Worker, call: Call, came: float, *, patient: bool
    ) -> tuple[httpx2.Response, bytes | None]:
        request = httpx2.Request(
            call.method,
            f"http://worker{call.target}",
            headers=list(call.headers),
            content=call.body,
        )
        sending = asyncio.ensure_future(worker.transport.handle_async_request(request))
        began = self._clock()
        try:
            while not sending.done():
                await asyncio.wait({sending}, timeout=LOOK_SECONDS)
                if sending.done():
                    break
                if not self.workers.current(worker):
                    raise _LostError(await self._why_ended(call))
                now = self._clock()
                late = (
                    now - came >= DEADLINE_SECONDS if patient else now - began >= DELIVERY_SECONDS
                )
                if late and not self._in_flight.begun(call.key):
                    raise _LostError(UNDELIVERED)
            response = sending.result()
        except _LostError:
            sending.cancel()
            with contextlib.suppress(BaseException):
                await sending
            raise
        except httpx2.ConnectError as error:
            raise _LostError(REFUSED, LOOK_SECONDS) from error
        except httpx2.TransportError as error:
            raise _LostError(await self._why_ended(call), LOOK_SECONDS) from error
        return await self._checked_answer(response, call)

    async def _checked_answer(
        self, response: httpx2.Response, call: Call
    ) -> tuple[httpx2.Response, bytes | None]:
        """Checks the worker's answer mark and status, buffering short bounded GET/HEAD bodies."""
        if response.headers.get(MARK) != MARK_VALUE:
            await response.aclose()
            raise _LostError(UNMARKED, LOOK_SECONDS)
        if response.status_code == HTTPStatus.SERVICE_UNAVAILABLE:
            wait = _seconds(response.headers.get("retry-after"))
            await response.aclose()
            raise _LostError(UNAVAILABLE, wait)
        if not _bounded_body(call, response):
            return response, None
        return response, await self._read_bounded(response, call)

    async def _read_bounded(self, response: httpx2.Response, call: Call) -> bytes:
        """Reads a bounded idempotent body raw before headers go out; retries on worker death."""
        chunks: list[bytes] = []
        size = 0
        try:
            async for chunk in response.aiter_raw():
                size += len(chunk)
                if size > BODY_LIMIT:
                    raise _LostError(await self._why_ended(call), LOOK_SECONDS)
                chunks.append(chunk)
        except httpx2.TransportError as error:
            raise _LostError(await self._why_ended(call), LOOK_SECONDS) from error
        finally:
            await response.aclose()
        return b"".join(chunks)

    async def _why_ended(self, call: Call) -> str:
        """Why a try ended without an answer: its worker ended, or it never got the request.

        A worker the watcher ended after a freeze, or because it answered no more, ended for no
        fault of the request: it does not count toward a poison request (entrypoints/watcher.py).
        Nor does one the kernel's OOM killer ended: memory ran short in the whole container. The
        steward waits a moment for the watcher to tell which it was. A worker that ran the request
        and seems to run still may be ending just now: the steward looks again for up to
        `ENDING_SECONDS`, or it would take the end for a connection that was refused.
        """
        pids = self._in_flight.ended_with(call.key)
        until = self._clock() + ENDING_SECONDS
        while not pids and self._in_flight.begun(call.key) and self._clock() < until:
            await asyncio.sleep(LOOK_SECONDS)
            pids = self._in_flight.ended_with(call.key)
        if not pids:
            return REFUSED
        state = await judged(self.places.watcher, pids)
        if state is None:
            return ENDED
        if all(state.excused(pid) for pid in pids):
            return RECOVERED
        if all(state.excused(pid) or state.out_of_memory(pid) for pid in pids):
            return MEMORY
        return ENDED

    async def _start(
        self, response: httpx2.Response, call: Call, send: Send, worker: Worker
    ) -> None:
        """Sends the status and headers of the worker's answer, without the marks."""
        try:
            headers = [
                (name.encode("latin-1"), value.encode("latin-1"))
                for name, value in response.headers.multi_items()
                if name.lower() not in _HOP and name.lower() not in _INTERNAL
            ]
            headers.append((b"x-request-id", request_ids.text(call.key).encode()))
            await send(
                {"type": "http.response.start", "status": response.status_code, "headers": headers}
            )
        except BaseException:
            worker.open -= 1
            self._freed()
            await response.aclose()
            raise

    async def _body(
        self, response: httpx2.Response, stream: Stream | None, send: Send, worker: Worker
    ) -> None:
        """Streams the body of the worker's answer to the caller; one it continues piece by piece.

        Raises:
            httpx2.TransportError: The worker ended in the middle of the answer.
        """
        try:
            async for chunk in response.aiter_raw():
                worker.delivered += len(chunk)
                out = chunk if stream is None else stream.passed(chunk)
                if out:
                    await send({"type": "http.response.body", "body": out, "more_body": True})
            await send({"type": "http.response.body", "body": b"", "more_body": False})
        finally:
            worker.open -= 1
            if stream is not None:
                worker.streams -= 1
            self._freed()
            await response.aclose()

    async def _taken(self, scope: Message, receive: Receive) -> Call | None:
        """The request with its whole body; `None` when the body is larger than `BODY_LIMIT`."""
        headers: list[tuple[str, str]] = []
        declared = 0
        accept = language = ""
        for raw_name, raw_value in scope["headers"]:
            name, value = raw_name.decode("latin-1").lower(), raw_value.decode("latin-1")
            if name == "content-length" and value.strip().isdigit():
                declared = int(value)
            if name == "accept":
                accept = value
            if name == "accept-language":
                language = value
            if name not in _HOP and name not in _INTERNAL and name != "content-length":
                headers.append((name, value))
        if declared > BODY_LIMIT:
            return None
        body = await _body(receive)
        if body is None:
            return None
        key = request_ids.new_key()
        client = scope.get("client") or ("", 0)
        headers += [
            ("content-length", str(len(body))),
            (request_ids.HEADER.lower(), request_ids.text(key)),
            (CLIENT, str(client[0] or "")),
        ]
        query = scope.get("query_string", b"").decode("latin-1")
        target = scope.get("raw_path", b"").decode("latin-1") or scope["path"]
        if query and "?" not in target:
            target += f"?{query}"
        method = scope["method"]
        page = method in {"GET", "HEAD"} and "text/html" in accept
        return Call(method, target, tuple(headers), body, key, page, self._language(language))

    def _language(self, accept_language: str) -> str:
        """The first language the caller accepts that the program has; English otherwise.

        A tag with a region or a script (`pt-BR`, `zh-Hans`) is taken whole where the program has
        it, else shortened from its end (RFC 4647 lookup): `zh-Hans-CN` as `zh-hans`, then `zh`;
        `de-DE` as `de`.
        """
        offered = self._translator.languages
        for part in accept_language.split(","):
            subtags = part.split(";", 1)[0].strip().lower().split("-")
            for end in range(len(subtags), 0, -1):
                if (code := "-".join(subtags[:end])) in offered:
                    return code
        return "en"

    async def _own(self, send: Send, status: HTTPStatus, call: Call | None, page: bool) -> None:
        """The steward's own answer: a page for a browser's page, problem JSON (RFC 9457) else."""
        language = call.language if call is not None else "en"
        request_id = request_ids.text(call.key) if call is not None else ""
        text = self._text(status, language, request_id)
        headers = [(b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff")]
        if call is not None:
            headers.append((b"x-request-id", request_id.encode()))
        if status == HTTPStatus.SERVICE_UNAVAILABLE:
            headers.append((b"retry-after", str(RETRY_AFTER_SECONDS).encode()))
        if page:
            body = _page(text, language, status)
            headers += [
                (b"content-type", b"text/html; charset=utf-8"),
                (b"content-security-policy", b"default-src 'none'"),
            ]
        else:
            problem = {
                "type": PROBLEM_TYPES[status],
                "title": status.phrase,
                "status": int(status),
                "detail": text,
                "request_id": request_id or None,
            }
            body = json.dumps(problem, ensure_ascii=False).encode()
            headers.append((b"content-type", PROBLEM.encode()))
        headers.append((b"content-length", str(len(body)).encode()))
        await send({"type": "http.response.start", "status": int(status), "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})

    def _text(self, status: HTTPStatus, language: str, request_id: str) -> str:
        key = {
            HTTPStatus.SERVICE_UNAVAILABLE: "offline.recovering",
            HTTPStatus.INTERNAL_SERVER_ERROR: "offline.poison",
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE: "offline.too_large",
        }[status]
        return self._translator.text_in(language, key, request_id=request_id)

    async def _write_loop(self) -> None:
        while True:
            await asyncio.sleep(WRITE_SECONDS)
            self.write()

    def write(self) -> None:
        """Writes the counts, and the complaint while a request waits too long.

        It reads the state of `serve` first, also without requests: a worker `serve` drains is
        reported as drained only once the steward knows it, and `serve` waits for that.
        """
        now = self._clock()
        self.workers.refresh(now)
        workers = self.workers.all()
        counts = self.counts
        counts.workers = len(workers)
        counts.open = {w.name: w.open - w.streams for w in workers}
        counts.streams = {w.name: w.streams for w in workers if w.streams}
        counts.outside = {w.name: w.waiting() for w in workers if w.waiting()}
        counts.answers = {w.name: w.answers for w in workers}
        counts.delivered = {w.name: w.delivered for w in workers}
        counts.draining = sorted(w.name for w in workers if w.draining)
        counts.busy = self._busy
        counts.short_busy = self._short_busy
        counts.queue_seconds = self._queue.seconds(now)
        self._busy = sum(w.open for w in workers)
        self._short_busy = sum(w.short() for w in workers)
        _replace(self.places.counts, json.dumps(asdict(counts), sort_keys=True))
        oldest = min(self._waiting.items(), key=lambda item: item[1], default=None)
        if oldest is not None and now - oldest[1] >= COMPLAIN_SECONDS:
            complaint = {"request_id": request_ids.text(oldest[0]), "seconds": now - oldest[1]}
            _replace(self.places.complaint, json.dumps(complaint))
            if not self._complained:
                self._complained = True
                logger.warning(Event.STEWARD_COMPLAINED, extra=complaint)
        elif self._complained:
            self._complained = False
            self.places.complaint.unlink(missing_ok=True)


async def _body(receive: Receive) -> bytes | None:
    """The whole body of a request; `None` as soon as it grows beyond `BODY_LIMIT`."""
    parts: list[bytes] = []
    size = 0
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            raise _GoneError
        chunk = message.get("body", b"")
        size += len(chunk)
        if size > BODY_LIMIT:
            return None
        parts.append(chunk)
        if not message.get("more_body", False):
            return b"".join(parts)


def _bounded_body(call: Call, response: httpx2.Response) -> bool:
    """Whether a short, bounded idempotent answer may be read whole before headers go out."""
    if call.method not in _SAFE_RETRY:
        return False
    headers = list(response.headers.multi_items())
    if stream_of(call.method, response.status_code, headers) is not None:
        return False
    length = response.headers.get("content-length", "").strip()
    return length.isdigit() and int(length) <= BODY_LIMIT


def _seconds(value: str | None) -> float:
    """The seconds of a `Retry-After` in seconds, at most `RETRY_AFTER_SECONDS`; 0 without one."""
    try:
        return min(float(RETRY_AFTER_SECONDS), max(0.0, float(value or 0)))
    except ValueError:
        return 0.0


def _fields(call: Call, **more: object) -> dict[str, object]:
    path = call.target.split("?", 1)[0]
    return {"request_id": request_ids.text(call.key), "method": call.method, "path": path, **more}


def _page(text: str, language: str, status: HTTPStatus) -> bytes:
    """A page without script, style or image (SEC-08); it asks again by itself after a 503."""
    refresh = (
        f'<meta http-equiv="refresh" content="{RETRY_AFTER_SECONDS}">\n'
        if status == HTTPStatus.SERVICE_UNAVAILABLE
        else ""
    )
    return (
        f'<!doctype html>\n<html lang="{html.escape(language)}">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"{refresh}<title>{status.value} {html.escape(status.phrase)}</title>\n</head>\n"
        f"<body>\n<main>\n<p>{html.escape(text)}</p>\n</main>\n</body>\n</html>\n"
    ).encode()


def _replace(path: Path, text: str) -> None:
    """Replaces a file atomically; a failure is only logged, the steward goes on."""
    try:
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(path)
    except OSError:
        logger.debug("steward file not written", exc_info=True)
