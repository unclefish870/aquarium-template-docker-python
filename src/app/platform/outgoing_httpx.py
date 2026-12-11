"""Transports routing classic `httpx` clients through `app.platform.outgoing` (STK-06, UI-20).

This is the only module in `src/` that imports classic `httpx`, and it
may be imported only by business-module adapters whose protocol or SDK library ships classic
`httpx`, and by the WebDAV adapter of the file gateway (enforced by structural tests). Classic
`httpx` is not in the runtime image unless such a library brings it in; tests keep it in the dev
group.

With `httpx`, client options such as `verify`, `cert`, and `proxy` do not take effect when a custom
`transport=` is passed: `Outgoing` always verifies certificates and ignores environment proxies.
"""

from collections.abc import AsyncIterator, Iterable, Iterator, Mapping

import anyio.from_thread
import anyio.to_thread
import httpx

from app.platform import waiting_board
from app.platform.outgoing import (
    STREAM_MIN_RATE,
    BodyContent,
    Outgoing,
    OutgoingError,
    StreamedAnswer,
    TimeoutLimit,
    is_timeout_error,
)


def _httpx_error(error: OutgoingError, request: httpx.Request) -> httpx.TransportError:
    reason = str(error.params.get("reason", ""))
    if reason == "ConnectTimeout":
        return httpx.ConnectTimeout(str(error), request=request)
    if is_timeout_error(error):
        return httpx.ReadTimeout(str(error), request=request)
    return httpx.ConnectError(str(error), request=request)


def _extension_timeout(extensions: Mapping[str, object]) -> TimeoutLimit:
    raw = extensions.get("timeout")
    if not isinstance(raw, Mapping):
        return None
    connect = raw.get("connect")
    read = raw.get("read")
    c_val = float(connect) if isinstance(connect, int | float) else None
    r_val = float(read) if isinstance(read, int | float) else None
    if c_val is None and r_val is None:
        return None
    return (c_val, r_val)


def _sync_request_body(request: httpx.Request) -> BodyContent | None:
    if hasattr(request, "_content"):
        raw = request.content
        return raw if raw else None
    stream = request.stream
    if isinstance(stream, Iterable):
        return stream
    return None


def _next_sync(iterator: Iterator[bytes]) -> bytes | None:
    return next(iterator, None)


async def _next_async(iterator: AsyncIterator[bytes]) -> bytes | None:
    try:
        return await iterator.__anext__()
    except StopAsyncIteration:
        return None


def _async_to_sync_chunks(stream: AsyncIterator[bytes]) -> Iterator[bytes]:
    while True:
        chunk = anyio.from_thread.run(_next_async, stream)
        if chunk is None:
            return
        if chunk:
            yield chunk


class _HttpxSyncStream(httpx.SyncByteStream):
    def __init__(self, answer: StreamedAnswer, request: httpx.Request) -> None:
        self._answer = answer
        self._request = request

    def __iter__(self) -> Iterator[bytes]:
        try:
            yield from self._answer.chunks()
        except OutgoingError as error:
            raise _httpx_error(error, self._request) from error

    def close(self) -> None:
        self._answer.close()


class HttpxTransport(httpx.BaseTransport):
    """Routes a synchronous `httpx.Client` through `Outgoing.relay` (STK-06, UI-20).

    Args:
        caller: The `Outgoing` instance for the connection.
        max_bytes: Optional maximum response size in bytes (`None` means unbounded above
            `BUFFER_BYTES`).
        min_rate: Minimum average streaming rate in bytes/s over `STREAM_RATE_WINDOW`.
    """

    def __init__(
        self,
        caller: Outgoing,
        *,
        max_bytes: int | None = None,
        min_rate: float = STREAM_MIN_RATE,
    ) -> None:
        self._caller = caller
        self._max_bytes = max_bytes
        self._min_rate = min_rate

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        """Handles one synchronous `httpx` request through `Outgoing.relay`."""
        try:
            answer = self._caller.relay(
                request.method,
                str(request.url),
                headers=request.headers.multi_items(),
                content=_sync_request_body(request),
                timeout=_extension_timeout(request.extensions),
                max_bytes=self._max_bytes,
                min_rate=self._min_rate,
            )
        except OutgoingError as error:
            raise _httpx_error(error, request) from error
        return httpx.Response(
            status_code=answer.status,
            headers=list(answer.raw_headers),
            stream=_HttpxSyncStream(answer, request),
            request=request,
        )


def routed_client(caller: Outgoing, *, base_url: str) -> httpx.Client:
    """A synchronous `httpx.Client` whose every request goes through `Outgoing.relay`.

    For a library that takes a client of its own, so that its caller never imports `httpx`.

    Args:
        caller: The `Outgoing` instance for the connection.
        base_url: The address relative requests start from.
    """
    return httpx.Client(base_url=base_url, transport=HttpxTransport(caller))


class _HttpxAsyncStream(httpx.AsyncByteStream):
    def __init__(self, answer: StreamedAnswer, request: httpx.Request) -> None:
        self._answer = answer
        self._request = request

    async def __aiter__(self) -> AsyncIterator[bytes]:
        iterator = iter(self._answer.chunks())
        try:
            while True:
                with waiting_board.outside():
                    chunk = await anyio.to_thread.run_sync(_next_sync, iterator)
                if chunk is None:
                    return
                yield chunk
        except OutgoingError as error:
            raise _httpx_error(error, self._request) from error

    async def aclose(self) -> None:
        await anyio.to_thread.run_sync(self._answer.close)


class AsyncHttpxTransport(httpx.AsyncBaseTransport):
    """Routes an asynchronous `httpx.AsyncClient` through `Outgoing.relay` (STK-06, UI-20).

    Runs `Outgoing.relay` and each streamed chunk in a worker thread via anyio while keeping the
    waiting board updated in the calling thread.

    Args:
        caller: The `Outgoing` instance for the connection.
        max_bytes: Optional maximum response size in bytes (`None` means unbounded above
            `BUFFER_BYTES`).
        min_rate: Minimum average streaming rate in bytes/s over `STREAM_RATE_WINDOW`.
    """

    def __init__(
        self,
        caller: Outgoing,
        *,
        max_bytes: int | None = None,
        min_rate: float = STREAM_MIN_RATE,
    ) -> None:
        self._caller = caller
        self._max_bytes = max_bytes
        self._min_rate = min_rate

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Handles one asynchronous `httpx` request through `Outgoing.relay`."""
        body: BodyContent | None
        if hasattr(request, "_content"):
            raw = request.content
            body = raw if raw else None
        else:
            stream = request.stream
            body = (
                _async_to_sync_chunks(stream.__aiter__())
                if isinstance(stream, httpx.AsyncByteStream)
                else None
            )

        def call_relay() -> StreamedAnswer:
            return self._caller.relay(
                request.method,
                str(request.url),
                headers=request.headers.multi_items(),
                content=body,
                timeout=_extension_timeout(request.extensions),
                max_bytes=self._max_bytes,
                min_rate=self._min_rate,
                _board=False,
            )

        try:
            with waiting_board.outside():
                answer = await anyio.to_thread.run_sync(call_relay)
        except OutgoingError as error:
            raise _httpx_error(error, request) from error
        return httpx.Response(
            status_code=answer.status,
            headers=list(answer.raw_headers),
            stream=_HttpxAsyncStream(answer, request),
            request=request,
        )
