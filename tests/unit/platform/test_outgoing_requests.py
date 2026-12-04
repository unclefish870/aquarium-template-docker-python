"""Tests for `app.platform.outgoing_requests`: `requests.Session` routed through `Outgoing`."""

import io
import tracemalloc
from collections.abc import Callable, Iterator

import httpx2
import pytest
import requests
import stamina

from app.platform import waiting_board
from app.platform.outgoing import (
    BUFFER_BYTES,
    Outgoing,
    OutgoingError,
    OutgoingRefusedError,
    Target,
)
from app.platform.outgoing_requests import RequestsAdapter

HOME = "192.168.1.20"
type Handler = Callable[[httpx2.Request], httpx2.Response]


def _resolve(host: str, _port: int) -> tuple[str, ...]:
    return {"station.lan": (HOME,), "evil.lan": ("169.254.169.254",)}.get(host, ("10.0.0.9",))


def _caller(
    handler: Handler, target: Target | None = None, attempts: int = 3
) -> tuple[Outgoing, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    target = target or Target("station", "https://station.lan/feed/", "bearer", "secret-tok")
    caller = Outgoing(
        target, transport=httpx2.MockTransport(record), resolve=_resolve, attempts=attempts
    )
    return caller, seen


class _ExampleStationSdk:
    """A small protocol client on `requests.Session`, as many protocol libraries are."""

    def __init__(self, endpoint: str, adapter: RequestsAdapter) -> None:
        self.endpoint = endpoint
        self.session = requests.Session()
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def fetch_balance(self, account_id: str) -> dict[str, object]:
        response = self.session.get(
            f"{self.endpoint}balance?sort=desc&id={account_id}",
            timeout=(2.0, 5.0),
        )
        response.raise_for_status()
        data: dict[str, object] = response.json()
        return data

    def close(self) -> None:
        self.session.close()


@pytest.fixture(autouse=True)
def _no_waits(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(waiting_board, "_board", None)
    monkeypatch.setattr(waiting_board, "_request_worker", False)
    with stamina.set_testing(True, attempts=3, cap=True):
        yield


def test_example_library_on_requests_session_runs_through_outgoing() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={"url": str(request.url), "auth": request.headers.get("authorization")},
        )

    caller, seen = _caller(handler)
    sdk = _ExampleStationSdk("https://station.lan/feed/", RequestsAdapter(caller))
    try:
        data = sdk.fetch_balance("DE01")
    finally:
        sdk.close()
    assert data == {
        "url": "https://station.lan/feed/balance?sort=desc&id=DE01",
        "auth": "Bearer secret-tok",
    }
    assert seen[0].headers["accept-encoding"] == "identity"
    timeout = seen[0].extensions["timeout"]
    assert timeout["connect"] == 2.0
    assert timeout["read"] == 5.0


def test_larger_library_timeout_is_capped_by_connection_limits() -> None:
    target = Target("station", "https://station.lan/feed/", connect_seconds=3.0, read_seconds=7.0)
    caller, seen = _caller(lambda _r: httpx2.Response(200, text="ok"), target)
    with requests.Session() as session:
        session.mount("https://", RequestsAdapter(caller))
        assert session.get("https://station.lan/feed/ping", timeout=(99.0, 99.0)).text == "ok"
    timeout = seen[0].extensions["timeout"]
    assert timeout["connect"] == 3.0
    assert timeout["read"] == 7.0


def test_forbidden_options_are_refused_and_ca_path_is_ignored() -> None:
    caller, seen = _caller(lambda _r: httpx2.Response(200, text="ok"))
    with requests.Session() as session:
        session.mount("https://", RequestsAdapter(caller))
        with pytest.raises(OutgoingRefusedError) as refused:
            session.get("https://station.lan/feed/a", verify=False)
        assert refused.value.message_key == "outgoing_option_refused"
        assert refused.value.params["option"] == "verify=False"

        with pytest.raises(OutgoingRefusedError) as refused_cert:
            session.get("https://station.lan/feed/a", cert="/etc/ssl/client.pem")
        assert refused_cert.value.message_key == "outgoing_option_refused"
        assert refused_cert.value.params["option"] == "cert"

        with pytest.raises(OutgoingRefusedError) as refused_proxy:
            session.get("https://station.lan/feed/a", proxies={"https": "http://proxy.lan:3128"})
        assert refused_proxy.value.message_key == "outgoing_option_refused"
        assert refused_proxy.value.params["option"] == "proxies"

        assert seen == []
        # A custom CA bundle path from a library is ignored: the connection's own check applies.
        response = session.get("https://station.lan/feed/a", verify="/etc/ssl/custom.pem")
        assert response.status_code == 200
        assert len(seen) == 1


def test_cookies_are_extracted_into_session_and_sent_on_next_request() -> None:
    target = Target("station", "https://station.lan/feed/", auth="none")

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/login"):
            return httpx2.Response(
                200,
                headers=[
                    ("Set-Cookie", "sid=abc123; Path=/feed/"),
                    ("Set-Cookie", "csrf=xyz789; Path=/feed/"),
                ],
                text="logged-in",
            )
        return httpx2.Response(200, text=request.headers.get("cookie", ""))

    caller, _seen = _caller(handler, target)
    with requests.Session() as session:
        session.mount("https://", RequestsAdapter(caller))
        first = session.post("https://station.lan/feed/login")
        assert first.cookies.get("sid") == "abc123"
        assert first.cookies.get("csrf") == "xyz789"
        second = session.get("https://station.lan/feed/statements")
        assert "sid=abc123" in second.text
        assert "csrf=xyz789" in second.text


def test_redirects_follow_same_origin_and_refuse_foreign_host() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/old"):
            return httpx2.Response(302, headers={"location": "/feed/new"})
        if request.url.path.endswith("/escape"):
            return httpx2.Response(302, headers={"location": "https://other.lan/steal"})
        return httpx2.Response(200, text="arrived")

    caller, seen = _caller(handler)
    with requests.Session() as session:
        session.mount("https://", RequestsAdapter(caller))
        assert session.get("https://station.lan/feed/old").text == "arrived"
        assert [r.url.path for r in seen] == ["/feed/old", "/feed/new"]
        with pytest.raises(OutgoingRefusedError) as refused:
            session.get("https://station.lan/feed/escape")
        assert refused.value.message_key == "outgoing_host_refused"


def test_network_errors_map_to_requests_exceptions_with_outgoing_cause() -> None:
    def fail_connect(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("down", request=request)

    caller, _ = _caller(fail_connect, attempts=1)
    with requests.Session() as session:
        session.mount("https://", RequestsAdapter(caller))
        with pytest.raises(requests.ConnectionError) as err:
            session.get("https://station.lan/feed/x")
        assert isinstance(err.value.__cause__, OutgoingError)

    def fail_timeout(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    caller_t, _ = _caller(fail_timeout, attempts=1)
    with requests.Session() as session:
        session.mount("https://", RequestsAdapter(caller_t))
        with pytest.raises(requests.ReadTimeout) as err_t:
            session.get("https://station.lan/feed/x")
        assert isinstance(err_t.value.__cause__, OutgoingError)


def test_streaming_50_mib_download_keeps_memory_flat() -> None:
    total_size = 50 * 1024 * 1024
    chunk = b"a" * (256 * 1024)
    count = total_size // len(chunk)

    def body() -> Iterator[bytes]:
        for _ in range(count):
            yield chunk

    caller, _ = _caller(
        lambda _r: httpx2.Response(
            200,
            headers={"content-length": str(total_size)},
            stream=_BytesIterStream(body()),
        ),
        attempts=1,
    )
    tracemalloc.start()
    try:
        with requests.Session() as session:
            session.mount("https://", RequestsAdapter(caller))
            with session.get("https://station.lan/feed/archive.bin", stream=True) as response:
                assert response.status_code == 200
                received = sum(len(piece) for piece in response.iter_content(chunk_size=256 * 1024))
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert received == total_size
    assert peak < BUFFER_BYTES


def test_streaming_upload_and_refusal_in_request_worker() -> None:
    received = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal received
        received = len(request.read())
        return httpx2.Response(201, text=str(received))

    caller, _ = _caller(handler, attempts=1)
    big_size = BUFFER_BYTES + 2 * 1024 * 1024
    payload = io.BytesIO(b"u" * big_size)
    with requests.Session() as session:
        session.mount("https://", RequestsAdapter(caller))
        response = session.post("https://station.lan/feed/upload", data=payload)
        assert response.status_code == 201
        assert received == big_size

        waiting_board.mark_request_worker()
        payload.seek(0)
        with pytest.raises(OutgoingRefusedError) as refused:
            session.post("https://station.lan/feed/upload", data=payload)
        assert refused.value.message_key == "outgoing_stream_in_request"


class _BytesIterStream(httpx2.SyncByteStream):
    def __init__(self, source: Iterator[bytes]) -> None:
        self._source = source

    def __iter__(self) -> Iterator[bytes]:
        yield from self._source
