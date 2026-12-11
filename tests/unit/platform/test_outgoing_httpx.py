"""Tests for `app.platform.outgoing_httpx`: classic `httpx` sync and async transports."""

import os
import tracemalloc
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path

import anyio
import httpx
import httpx2
import pytest
import stamina

from app.platform import waiting_board
from app.platform.outgoing import (
    BUFFER_BYTES,
    Outgoing,
    OutgoingError,
    OutgoingRefusedError,
    Target,
)
from app.platform.outgoing_httpx import AsyncHttpxTransport, HttpxTransport, routed_client
from app.platform.waiting_board import BoardView, board_path

HOME = "192.168.1.20"
type Handler = Callable[[httpx2.Request], httpx2.Response]


def _resolve(host: str, _port: int) -> tuple[str, ...]:
    return {"api.lan": (HOME,), "evil.lan": ("169.254.169.254",)}.get(host, ("10.0.0.9",))


def _caller(
    handler: Handler, target: Target | None = None, attempts: int = 3
) -> tuple[Outgoing, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    target = target or Target("api", "https://api.lan/v1/", "bearer", "tok-123")
    caller = Outgoing(
        target, transport=httpx2.MockTransport(record), resolve=_resolve, attempts=attempts
    )
    return caller, seen


class _ExampleSyncSdk:
    def __init__(self, caller: Outgoing) -> None:
        self.client = httpx.Client(
            base_url="https://api.lan/v1/",
            transport=HttpxTransport(caller),
            timeout=httpx.Timeout(read=4.0, connect=2.0, write=4.0, pool=4.0),
        )

    def get_item(self, item_id: str) -> dict[str, object]:
        response = self.client.get(f"items/{item_id}?z=2&a=1")
        response.raise_for_status()
        data: dict[str, object] = response.json()
        return data

    def close(self) -> None:
        self.client.close()


class _BytesIterStream(httpx2.SyncByteStream):
    def __init__(self, source: Iterator[bytes]) -> None:
        self._source = source

    def __iter__(self) -> Iterator[bytes]:
        yield from self._source


@pytest.fixture(autouse=True)
def _no_waits(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(waiting_board, "_board", None)
    monkeypatch.setattr(waiting_board, "_request_worker", False)
    with stamina.set_testing(True, attempts=3, cap=True):
        yield


def test_a_routed_client_sends_every_method_through_outgoing() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(207, text=f"{request.method} {request.url}")

    caller, seen = _caller(handler)
    with routed_client(caller, base_url="https://api.lan/v1/") as client:
        answer = client.request("PROPFIND", "scans/", headers={"Depth": "0"})
    assert (answer.status_code, answer.text) == (207, "PROPFIND https://api.lan/v1/scans/")
    assert seen[0].headers["depth"] == "0"
    assert seen[0].headers["authorization"] == "Bearer tok-123"


def test_sync_httpx_library_runs_through_outgoing_with_query_and_timeout() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={"url": str(request.url), "auth": request.headers.get("authorization")},
        )

    caller, seen = _caller(handler)
    sdk = _ExampleSyncSdk(caller)
    try:
        data = sdk.get_item("42")
    finally:
        sdk.close()
    assert data == {"url": "https://api.lan/v1/items/42?z=2&a=1", "auth": "Bearer tok-123"}
    assert seen[0].headers["accept-encoding"] == "identity"
    assert seen[0].extensions["timeout"]["connect"] == 2.0
    assert seen[0].extensions["timeout"]["read"] == 4.0


def test_sync_httpx_redirects_cookies_and_errors() -> None:
    target = Target("api", "https://api.lan/v1/", auth="none")

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/start"):
            return httpx2.Response(
                302,
                headers=[
                    ("location", "/v1/end"),
                    ("set-cookie", "s=ok; Path=/v1/"),
                ],
            )
        if request.url.path.endswith("/escape"):
            return httpx2.Response(302, headers={"location": "https://other.lan/x"})
        return httpx2.Response(200, text=request.headers.get("cookie", ""))

    caller, _ = _caller(handler, target)
    with httpx.Client(transport=HttpxTransport(caller), follow_redirects=True) as client:
        response = client.get("https://api.lan/v1/start")
        assert response.status_code == 200
        assert "s=ok" in response.text
        with pytest.raises(OutgoingRefusedError) as refused:
            client.get("https://api.lan/v1/escape")
        assert refused.value.message_key == "outgoing_host_refused"

    def fail(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("down", request=request)

    caller_err, _ = _caller(fail, attempts=1)
    with httpx.Client(transport=HttpxTransport(caller_err)) as client:
        with pytest.raises(httpx.ConnectError) as err:
            client.get("https://api.lan/v1/x")
        assert isinstance(err.value.__cause__, OutgoingError)


def test_sync_httpx_streams_50_mib_with_flat_memory() -> None:
    total_size = 50 * 1024 * 1024
    chunk = b"h" * (256 * 1024)
    count = total_size // len(chunk)

    def body() -> Iterator[bytes]:
        for _ in range(count):
            yield chunk

    caller, _ = _caller(
        lambda _r: httpx2.Response(
            200, headers={"content-length": str(total_size)}, stream=_BytesIterStream(body())
        ),
        attempts=1,
    )
    tracemalloc.start()
    try:
        received = 0
        with (
            httpx.Client(transport=HttpxTransport(caller)) as client,
            client.stream("GET", "https://api.lan/v1/blob") as response,
        ):
            assert response.status_code == 200
            for piece in response.iter_bytes():
                received += len(piece)
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert received == total_size
    assert peak < BUFFER_BYTES


def test_async_httpx_runs_streaming_download_upload_and_waiting_board(tmp_path: Path) -> None:
    waiting_board.open_board(tmp_path)
    view = BoardView(board_path(tmp_path, os.getppid()))
    view.look()
    seen_waiting: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen_waiting.append(view.waiting())
        if request.method == "POST":
            uploaded = len(request.read())
            return httpx2.Response(201, text=str(uploaded))
        return httpx2.Response(200, json={"ok": True, "url": str(request.url)})

    caller, _ = _caller(handler, attempts=1)

    async def scenario() -> None:
        async with httpx.AsyncClient(transport=AsyncHttpxTransport(caller)) as client:
            response = await client.get("https://api.lan/v1/ping?a=1")
            assert response.json() == {"ok": True, "url": "https://api.lan/v1/ping?a=1"}

            async def small_stream() -> AsyncIterator[bytes]:
                yield b"hello "
                yield b"world"

            posted = await client.post("https://api.lan/v1/echo", content=small_stream())
            assert posted.status_code == 201
            assert posted.text == "11"

    try:
        anyio.run(scenario)
        assert view.waiting() == 0
    finally:
        view.close()
    assert seen_waiting == [1, 1]


def test_async_httpx_streams_50_mib_and_refuses_in_request_worker() -> None:
    total_size = 50 * 1024 * 1024
    chunk = b"a" * (256 * 1024)
    count = total_size // len(chunk)

    def make_response(_r: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            headers={"content-length": str(total_size)},
            stream=_BytesIterStream(chunk for _ in range(count)),
        )

    caller, _ = _caller(make_response, attempts=1)

    async def download() -> int:
        got = 0
        async with (
            httpx.AsyncClient(transport=AsyncHttpxTransport(caller)) as client,
            client.stream("GET", "https://api.lan/v1/large") as response,
        ):
            async for piece in response.aiter_bytes():
                got += len(piece)
        return got

    tracemalloc.start()
    try:
        received = anyio.run(download)
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert received == total_size
    assert peak < BUFFER_BYTES

    waiting_board.mark_request_worker()

    async def blocked() -> None:
        async with httpx.AsyncClient(transport=AsyncHttpxTransport(caller)) as client:
            await client.get("https://api.lan/v1/large")

    with pytest.raises(OutgoingRefusedError) as refused:
        anyio.run(blocked)
    assert refused.value.message_key == "outgoing_stream_in_request"


def test_async_httpx_error_mapping() -> None:
    def fail(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("late", request=request)

    caller, _ = _caller(fail, attempts=1)

    async def run() -> None:
        async with httpx.AsyncClient(transport=AsyncHttpxTransport(caller)) as client:
            await client.get("https://api.lan/v1/slow")

    with pytest.raises(httpx.ReadTimeout) as err:
        anyio.run(run)
    assert isinstance(err.value.__cause__, OutgoingError)
