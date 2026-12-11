"""MCP over the network behind a steward: the ASGI side of `web/stewarded.py` (DAT-11, CTR-15).

`StewardedAsgi` wraps the MCP application as `Stewarded` wraps a web worker's (app/processes.py):
it marks the program's answers and the running requests the same way. MCP over the network runs
its tool calls in a thread of its own; when one lost its commit against another writer, it calls
`send_again()`, and its answer becomes a 503 with `Retry-After: 0`, which the steward sends again
with the same request ID.
"""

import threading
from collections.abc import Awaitable, Callable, MutableMapping
from contextvars import ContextVar
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

# Any (QUA-02): an ASGI scope and its messages hold whatever the server puts in.
from typing import Any

from app.entrypoints.web.stewarded import MARK, answering, mark_request, unmark
from app.platform import request_ids

# The same header as ASGI names it.
_CLIENT_ASGI = b"x-aquarium-client"
_MARK_ASGI = (MARK[0].lower().encode(), MARK[1].encode())

type Scope = MutableMapping[str, Any]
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
        mark = mark_request(self.in_flight, call.key, threading.get_native_id())
        token = _CALL.set(call)
        try:
            await self.application(scope, receive, _marking(send, call, mark))
        finally:
            _CALL.reset(token)
            unmark(mark)


def _marking(send: Send, call: _Call, mark: Path | None) -> Send:
    """The `send` that marks the answer, or turns it into the 503 of `send_again()`."""
    replaced = False

    async def marked(message: Message) -> None:
        nonlocal replaced
        if message["type"] == "http.response.start":
            answering(mark)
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
