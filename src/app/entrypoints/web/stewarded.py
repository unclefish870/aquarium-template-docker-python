"""A worker behind a steward: what the steward needs of each request (DAT-11, CTR-15).

The outermost layer of every web worker's application, and of MCP over the network
(`StewardedAsgi`, app/processes.py):

- It marks every answer the program gives on purpose (`X-Aquarium-Answer: program`); the steward
  passes on only those and sends any other end again (entrypoints/web/steward.py).
- It marks every request it runs with a file `<pid>-<thread>-<request ID>` in the folder of the
  running requests, from its start until its answer is sent: the steward sends a request the
  program has not begun after two seconds again, and tells a worker that ended with a request in it
  from one that never got it. The mark is empty while the request runs and gets one byte once its
  answer begins: the watcher's request watch ends a worker whose request runs too long, but not
  one that streams a long answer (entrypoints/watcher.py).
- The steward's connection comes over a Unix socket, which has no address: the caller's address
  comes in a header of the steward, which the worker trusts only from there. Nobody else can reach
  the socket (its folder belongs to the program); a caller's own header of that name never gets
  through the steward.
- MCP over the network runs its tool calls in a thread of its own; when one lost its commit
  against another writer, it calls `send_again()`, and its answer becomes a 503 with
  `Retry-After: 0`, which the steward sends again with the same request ID.
"""

import contextlib
import os
import threading
from collections.abc import Awaitable, Callable, Iterable, Iterator, MutableMapping
from contextvars import ContextVar
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from types import TracebackType
from typing import Any
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from app.platform import request_ids

# The header of the steward that carries the caller's address, as WSGI names it.
CLIENT = "HTTP_X_AQUARIUM_CLIENT"
# The mark of the program's own answers.
MARK = ("X-Aquarium-Answer", "program")
# The same header as ASGI names it.
_CLIENT_ASGI = b"x-aquarium-client"
_MARK_ASGI = (MARK[0].lower().encode(), MARK[1].encode())

type Scope = MutableMapping[str, Any]  # Any (QUA-02): an ASGI scope
type Message = MutableMapping[str, Any]
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]
type Asgi = Callable[[Scope, Receive, Send], Awaitable[None]]


@dataclass(slots=True)
class _Call:
    """The request an ASGI worker runs now, as its tasks and threads see it."""

    key: int | None
    again: bool = False


_CALL: ContextVar[_Call | None] = ContextVar("stewarded_call", default=None)


def request_key() -> int | None:
    """The request ID of the ASGI request running now; `None` without one or outside one."""
    call = _CALL.get()
    return None if call is None else call.key


def send_again() -> None:
    """Turns the answer of the ASGI request running now into a 503 the steward sends again.

    For a call whose commit lost against another writer: nothing of it stays, and the steward sends
    it again with the same request ID. Outside a request it does nothing.
    """
    call = _CALL.get()
    if call is not None:
        call.again = True


class Stewarded:
    """Wraps a web worker's WSGI application for the steward.

    Args:
        application: The application behind it.
        in_flight: The folder of the marks of running requests.
    """

    def __init__(self, application: WSGIApplication, in_flight: Path) -> None:
        self.application = application
        self.in_flight = in_flight

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        """Runs the request with its mark and marks its answer."""
        client = environ.pop(CLIENT, None)
        if client is not None:
            environ["REMOTE_ADDR"] = client
        key = request_ids.key_of(environ.get("HTTP_X_REQUEST_ID"))
        mark = _mark(self.in_flight, key, threading.get_native_id())

        def marked(
            status: str,
            headers: list[tuple[str, str]],
            exc_info: tuple[type[BaseException], BaseException, TracebackType]
            | tuple[None, None, None]
            | None = None,
        ) -> object:
            headers = [(name, value) for name, value in headers if name.lower() != MARK[0].lower()]
            _answering(mark)
            return start_response(status, [*headers, MARK], exc_info)

        try:
            answer = self.application(environ, marked)  # type: ignore[arg-type]  # `marked` has the signature of WSGI's `start_response`
        except BaseException:
            _unmark(mark)
            raise
        return _Unmarking(answer, mark)


class StewardedAsgi:
    """Wraps an ASGI application for the steward, as `Stewarded` a WSGI one.

    Args:
        application: The application behind it.
        in_flight: The folder of the marks of running requests.
    """

    def __init__(self, application: Asgi, in_flight: Path) -> None:
        self.application = application
        self.in_flight = in_flight

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Runs the request with its mark and marks its answer; the lifespan as it comes."""
        if scope["type"] != "http":
            await self.application(scope, receive, send)
            return
        headers = []
        client = None
        for name, value in scope.get("headers", ()):
            if name.lower() == _CLIENT_ASGI:
                client = value.decode("latin-1")
            else:
                headers.append((name, value))
        scope["headers"] = headers
        if client is not None:
            scope["client"] = (client, 0)
        sent = next((v.decode("latin-1") for n, v in headers if n.lower() == b"x-request-id"), None)
        call = _Call(request_ids.key_of(sent))
        mark = _mark(self.in_flight, call.key, threading.get_native_id())
        token = _CALL.set(call)
        try:
            await self.application(scope, receive, _marking(send, call, mark))
        finally:
            _CALL.reset(token)
            _unmark(mark)


def _marking(send: Send, call: _Call, mark: Path | None) -> Send:
    """The `send` that marks the answer, or turns it into the 503 of `send_again()`."""
    replaced = False

    async def marked(message: Message) -> None:
        nonlocal replaced
        if message["type"] == "http.response.start":
            _answering(mark)
            if call.again:
                replaced = True
                await _send_again(send)
                return
            headers = [(n, v) for n, v in message.get("headers", ()) if n.lower() != _MARK_ASGI[0]]
            message = {**message, "headers": [*headers, _MARK_ASGI]}
        elif replaced:
            return  # the body of the answer the 503 replaced
        await send(message)

    return marked


async def _send_again(send: Send) -> None:
    status = HTTPStatus.SERVICE_UNAVAILABLE
    body = f"{status.value} {status.phrase}\n".encode()
    headers = [
        (b"content-type", b"text/plain; charset=utf-8"),
        (b"content-length", str(len(body)).encode()),
        (b"retry-after", b"0"),
        _MARK_ASGI,
    ]
    await send({"type": "http.response.start", "status": int(status), "headers": headers})
    await send({"type": "http.response.body", "body": body, "more_body": False})


class _Unmarking:
    """The answer's body; `close()`, after its last byte, removes the mark."""

    def __init__(self, answer: Iterable[bytes], mark: Path | None) -> None:
        self._answer = answer
        self._mark = mark

    def __iter__(self) -> Iterator[bytes]:
        return iter(self._answer)

    def close(self) -> None:
        """Closes the answer, then removes the mark."""
        try:
            close = getattr(self._answer, "close", None)
            if close is not None:
                close()
        finally:
            _unmark(self._mark)


def _mark(folder: Path, key: int | None, thread: int) -> Path | None:
    """Marks a running request: `<pid>-<thread>-<request ID>`; `None` without an ID."""
    if key is None:
        return None
    path = folder / f"{os.getpid()}-{thread}-{request_ids.text(key)}"
    with contextlib.suppress(OSError):  # without its folder the steward waits two seconds
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
        return path
    return None


def _answering(mark: Path | None) -> None:
    """Marks the running request as answering: its answer began, its time limit is over."""
    if mark is not None:
        with contextlib.suppress(OSError):
            os.truncate(mark, 1)


def _unmark(mark: Path | None) -> None:
    if mark is not None:
        mark.unlink(missing_ok=True)
