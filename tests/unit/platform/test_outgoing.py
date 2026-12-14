"""The one way to services outside the program (UI-20): every protection, never the network."""

import io
import logging
import os
import time
from collections.abc import AsyncIterator, Buffer, Callable, Iterator
from pathlib import Path

import anyio
import httpx2
import pytest
import stamina

from app.kernel.events import Event
from app.platform import waiting_board
from app.platform.log import context_fields
from app.platform.outgoing import (
    BUFFER_BYTES,
    Answer,
    FilePart,
    Multipart,
    Outgoing,
    OutgoingError,
    OutgoingRefusedError,
    Target,
    checked_base_url,
    httpx2_async_transport,
    httpx2_transport,
    refused_address,
    shown_address,
    without_tls,
)
from app.platform.waiting_board import BoardView, board_path

HOME = "192.168.1.20"
type Handler = Callable[[httpx2.Request], httpx2.Response]


def _resolve(host: str, _port: int) -> tuple[str, ...]:
    return {"ha.lan": (HOME,), "evil.lan": ("169.254.169.254",), "self.lan": ("127.0.0.1",)}.get(
        host, ("10.0.0.9",)
    )


def _caller(
    handler: Handler, target: Target | None = None, attempts: int = 3
) -> tuple[Outgoing, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    target = target or Target("ha", "http://ha.lan:8123/api/", "bearer", "s3cret-token")
    caller = Outgoing(
        target, transport=httpx2.MockTransport(record), resolve=_resolve, attempts=attempts
    )
    return caller, seen


@pytest.fixture(autouse=True)
def _no_waits(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(waiting_board, "_board", None)
    monkeypatch.setattr(waiting_board, "_request_worker", False)
    with stamina.set_testing(True, attempts=3, cap=True):
        yield


def test_a_call_goes_below_the_base_address_and_signs_in() -> None:
    caller, seen = _caller(lambda _r: httpx2.Response(200, json={"state": "on"}))
    answer = caller.call("GET", "states/light.kitchen", params={"x": "1"})
    assert answer.json() == {"state": "on"}
    (request,) = seen
    assert str(request.url) == "http://ha.lan:8123/api/states/light.kitchen?x=1"
    assert request.headers["authorization"] == "Bearer s3cret-token"


@pytest.mark.parametrize(
    "path",
    ["http://evil.lan/x", "//evil.lan/x", "../admin", "a/../../b", "x?y=1", "a%2e%2e/b", "x#y"],
)
def test_a_path_never_leaves_the_base_address(path: str) -> None:
    caller, seen = _caller(lambda _r: httpx2.Response(200))
    with pytest.raises(OutgoingRefusedError) as refused:
        caller.call("GET", path)
    assert refused.value.message_key == "outgoing_path_invalid"
    assert seen == []


def test_an_empty_path_is_the_address_itself() -> None:
    target = Target("hook", "https://n8n.lan/webhook/abc")
    caller, seen = _caller(lambda _r: httpx2.Response(204), target)
    caller.call("POST", "", content=b"{}")
    assert str(seen[0].url) == "https://n8n.lan/webhook/abc"


@pytest.mark.parametrize("host", ["evil.lan", "self.lan"])
def test_loopback_and_link_local_are_refused_after_resolving(host: str) -> None:
    caller, seen = _caller(lambda _r: httpx2.Response(200), Target("x", f"http://{host}/"))
    with pytest.raises(OutgoingRefusedError) as refused:
        caller.call("GET", "")
    assert refused.value.message_key == "outgoing_host_refused"
    assert seen == []


@pytest.mark.parametrize(
    ("address", "refused"),
    [
        ("127.0.0.1", True),
        ("::1", True),
        ("169.254.169.254", True),
        ("fe80::1", True),
        ("::ffff:127.0.0.1", True),
        ("224.0.0.1", True),
        ("0.0.0.0", True),  # noqa: S104 - an address to refuse
        ("192.168.1.20", False),
        ("10.1.2.3", False),
        ("fd00::1", False),
        ("8.8.8.8", False),
    ],
)
def test_which_addresses_are_refused(address: str, *, refused: bool) -> None:
    assert refused_address(address) is refused


def test_a_redirect_to_another_host_is_not_followed() -> None:
    def handler(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"location": "http://other.lan/steal"})

    caller, seen = _caller(handler)
    with pytest.raises(OutgoingRefusedError) as refused:
        caller.call("GET", "x")
    assert refused.value.message_key == "outgoing_redirect_refused"
    assert len(seen) == 1


def test_a_redirect_on_the_same_origin_is_followed_for_get_only() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/old"):
            return httpx2.Response(301, headers={"location": "/api/new"})
        return httpx2.Response(200, text="here")

    caller, seen = _caller(handler)
    assert caller.call("GET", "old").text() == "here"
    assert [r.url.path for r in seen] == ["/api/old", "/api/new"]
    assert seen[1].headers["authorization"] == "Bearer s3cret-token"
    with pytest.raises(OutgoingRefusedError):
        caller.call("POST", "old", json_body={})


def test_a_redirect_from_https_to_http_is_not_followed() -> None:
    def handler(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"location": "http://ha.lan/api/x"})

    caller, _seen = _caller(handler, Target("ha", "https://ha.lan/api/"))
    with pytest.raises(OutgoingRefusedError):
        caller.call("GET", "x")


def test_endless_redirects_end() -> None:
    caller, seen = _caller(lambda _r: httpx2.Response(302, headers={"location": "/api/x"}))
    with pytest.raises(OutgoingRefusedError):
        caller.call("GET", "x")
    assert len(seen) == 4


def test_a_large_answer_is_broken_off() -> None:
    caller, _seen = _caller(lambda _r: httpx2.Response(200, content=b"x" * 2000))
    with pytest.raises(OutgoingRefusedError) as refused:
        caller.call("GET", "x", max_bytes=1000)
    assert refused.value.message_key == "outgoing_too_large"


def test_a_safe_call_is_tried_again_and_a_command_is_not() -> None:
    answers = iter([httpx2.Response(503), httpx2.Response(200)])
    caller, seen = _caller(lambda _r: next(answers))
    assert caller.call("GET", "x").status == 200
    assert len(seen) == 2
    caller, seen = _caller(lambda _r: httpx2.Response(503))
    with pytest.raises(OutgoingError) as busy:
        caller.call("POST", "x", json_body={"turn": "on"})
    assert busy.value.message_key == "outgoing_busy"
    assert len(seen) == 1


def test_a_call_waits_outside_on_the_web_workers_board_with_its_tries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The steward does not count a request whose thread waits for the service as a short one."""
    monkeypatch.setattr(waiting_board, "_board", None)  # the test's board alone, gone after it
    waiting_board.open_board(tmp_path)
    view = BoardView(board_path(tmp_path, os.getppid()))
    view.look()
    seen: list[int] = []

    def answer(_request: httpx2.Request) -> httpx2.Response:
        seen.append(view.waiting())
        return httpx2.Response(503 if len(seen) == 1 else 200)

    try:
        caller, _ = _caller(answer)
        assert caller.call("GET", "x").status == 200
        assert view.waiting() == 0
        with pytest.raises(OutgoingError):
            _caller(lambda _r: httpx2.Response(503))[0].call("POST", "x")
        assert view.waiting() == 0  # an error leaves the board too
    finally:
        view.close()
    assert seen == [1, 1]


def test_a_command_with_an_idempotency_key_is_tried_again() -> None:
    answers = iter([httpx2.Response(502), httpx2.Response(201)])
    caller, seen = _caller(lambda _r: next(answers))
    assert caller.call("POST", "x", idempotency_key="k-1").status == 201
    assert [r.headers["idempotency-key"] for r in seen] == ["k-1", "k-1"]


def test_a_long_retry_after_ends_the_call_for_now() -> None:
    caller, seen = _caller(lambda _r: httpx2.Response(429, headers={"retry-after": "3600"}))
    with pytest.raises(OutgoingError) as busy:
        caller.call("GET", "x")
    assert busy.value.params["status"] == 429
    assert len(seen) == 1


def test_a_short_retry_after_is_waited_for() -> None:
    answers = iter([httpx2.Response(429, headers={"retry-after": "2"}), httpx2.Response(200)])
    caller, seen = _caller(lambda _r: next(answers))
    assert caller.call("GET", "x").status == 200
    assert len(seen) == 2


def test_an_unreachable_service_is_an_adapter_error() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    caller, seen = _caller(handler)
    with pytest.raises(OutgoingError) as away:
        caller.call("GET", "x")
    assert away.value.message_key == "outgoing_unreachable"
    assert len(seen) == 3


def test_a_client_error_is_refused_and_a_server_error_is_temporary() -> None:
    caller, _seen = _caller(lambda _r: httpx2.Response(404))
    with pytest.raises(OutgoingRefusedError):
        caller.call("GET", "x")
    assert caller.call("GET", "x", accept={404}).status == 404
    caller, _seen = _caller(lambda _r: httpx2.Response(500))
    with pytest.raises(OutgoingError) as failed:
        caller.call("GET", "x")
    assert not isinstance(failed.value, OutgoingRefusedError)


@pytest.mark.parametrize("header", ["Authorization", "cookie", "X-Api-Key"])
def test_a_caller_never_sets_a_header_that_signs_in(header: str) -> None:
    target = Target("p", "https://docs.lan/api/", "header", "k", header="X-Api-Key")
    caller, seen = _caller(lambda _r: httpx2.Response(200), target)
    with pytest.raises(OutgoingRefusedError):
        caller.call("GET", "x", headers={header: "mine"})
    assert seen == []
    caller.call("GET", "x")
    assert seen[0].headers["x-api-key"] == "k"


def test_basic_signs_in_with_user_and_password() -> None:
    target = Target("p", "https://docs.lan/", "basic", "anna:geheim")
    caller, seen = _caller(lambda _r: httpx2.Response(200), target)
    caller.call("GET", "x")
    assert seen[0].headers["authorization"].startswith("Basic ")


def test_a_connection_that_signs_in_needs_its_secret() -> None:
    with pytest.raises(OutgoingRefusedError):
        Outgoing(Target("p", "https://docs.lan/", "bearer"))
    with pytest.raises(OutgoingRefusedError):
        Outgoing(Target("p", "https://docs.lan/", "header", "k"))


def test_an_answer_is_asked_for_as_it_is_and_a_packed_one_is_refused() -> None:
    """The size limit counts what arrives, never what a gzip or Brotli bomb grows to."""
    caller, seen = _caller(
        lambda _r: httpx2.Response(200, headers={"content-encoding": "gzip"}, content=b"x")
    )
    with pytest.raises(OutgoingRefusedError) as packed:
        caller.call("GET", "states")
    assert (packed.value.message_key, packed.value.params) == (
        "outgoing_packed",
        {"encoding": "gzip"},
    )
    assert seen[0].headers["accept-encoding"] == "identity"


def test_the_whole_answer_ends_after_the_time_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """A service that sends its answer a byte at a time does not keep the call forever."""
    clock = [0.0]
    monkeypatch.setattr("app.platform.outgoing.time.monotonic", lambda: clock[0])

    def slow() -> Iterator[bytes]:
        for _ in range(100):
            clock[0] += 1.0  # each byte within the limit of one read, all of them not
            yield b"x"

    target = Target("ha", "http://ha.lan:8123/api/", connect_seconds=5, read_seconds=30)
    caller, _seen = _caller(lambda _r: httpx2.Response(200, content=slow()), target, attempts=1)
    with pytest.raises(OutgoingError) as late:
        caller.call("GET", "states")
    assert late.value.params["reason"] == "ReadTimeout"
    assert clock[0] <= 40


def test_a_call_in_a_request_ends_in_time_for_its_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """DAT-10: in a web or MCP request a call connects within 3 s and ends within 8 s in all."""
    monkeypatch.setattr(waiting_board, "_request_worker", True)
    clock = [0.0]
    monkeypatch.setattr("app.platform.outgoing.time.monotonic", lambda: clock[0])
    limits: list[dict[str, float]] = []

    def late_and_busy(request: httpx2.Request) -> httpx2.Response:
        limits.append(dict(request.extensions["timeout"]))
        clock[0] += 5.0
        return httpx2.Response(503)

    caller, seen = _caller(late_and_busy)
    with pytest.raises(OutgoingError) as late:
        caller.call("GET", "states")
    assert late.value.message_key == "outgoing_request_too_long"
    assert (limits[0]["connect"], limits[0]["read"]) == (3.0, 8.0)
    assert limits[1]["read"] == 3.0  # what is left of the 8 seconds
    assert len(seen) == 2


@pytest.mark.parametrize(
    ("retry_after", "statuses", "waits"), [("30", [503], []), ("2", [503, 200], [2.0])]
)
def test_in_a_request_no_wait_for_retry_after_outlasts_the_time_left(
    monkeypatch: pytest.MonkeyPatch, retry_after: str, statuses: list[int], waits: list[float]
) -> None:
    """DAT-10: in a request a wait that would end after the call's 8 seconds ends it at once."""
    monkeypatch.setattr(waiting_board, "_request_worker", True)
    slept: list[float] = []
    monkeypatch.setattr(time, "sleep", slept.append)  # stamina's own waits, recorded, not waited
    stamina.set_testing(False)
    busy = httpx2.Response(503, headers={"retry-after": retry_after})
    answers = iter([busy, httpx2.Response(200)])
    caller, seen = _caller(lambda _r: next(answers))

    status: object
    try:
        status = caller.call("GET", "states").status
    except OutgoingError as error:
        status = error.params["status"]

    assert [status, len(seen), slept] == [statuses[-1], len(statuses), waits]


def test_outside_a_request_a_call_keeps_the_limits_of_its_connection() -> None:
    limits: list[dict[str, float]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        limits.append(dict(request.extensions["timeout"]))
        return httpx2.Response(200)

    caller, _seen = _caller(answer)
    caller.call("GET", "states")
    assert (limits[0]["connect"], limits[0]["read"]) == (5.0, 30.0)


def test_the_log_never_names_the_path_of_the_base_address(
    events: pytest.LogCaptureFixture,
) -> None:
    """A webhook's address often holds its secret in the path (Slack, Discord)."""
    hook = Target("chat", "https://hooks.example/services/T1/B2/s3cr3t")
    caller, _seen = _caller(lambda _r: httpx2.Response(500), hook, attempts=1)
    with pytest.raises(OutgoingError):
        caller.call("POST", content=b"{}")
    (record,) = [r for r in events.records if r.msg == Event.OUTGOING_FAILED]
    assert "s3cr3t" not in repr(context_fields(record))


def test_the_log_names_the_call_but_never_the_query_or_the_secret(
    events: pytest.LogCaptureFixture,
) -> None:
    caller, _seen = _caller(lambda _r: httpx2.Response(200))
    caller.call("GET", "states", params={"token": "in-the-query"})
    (record,) = [r for r in events.records if r.msg == Event.OUTGOING_CALL]
    fields = context_fields(record)
    assert fields["path"] == "states"  # below the base address
    assert fields["status"] == 200
    assert record.levelno == logging.INFO
    text = repr(fields)
    assert "in-the-query" not in text
    assert "s3cret-token" not in text
    caller, _seen = _caller(lambda _r: httpx2.Response(403))
    with pytest.raises(OutgoingRefusedError):
        caller.call("GET", "x")
    (failed,) = [r for r in events.records if r.msg == Event.OUTGOING_FAILED]
    assert context_fields(failed)["failure"] == "status"


def test_the_target_never_shows_its_secret() -> None:
    assert "s3cret" not in repr(Target("ha", "http://ha.lan/", "bearer", "s3cret"))


@pytest.mark.parametrize(
    "url",
    [
        "ftp://ha.lan/",
        "http:///x",
        "http://user:pw@ha.lan/",
        "http://ha.lan/?a=1",
        "http://ha.lan/#x",
        "http://ha.lan:99999/",
        "http://ha lan/",
        "http://user:pw@ha.lan:99999/",
        "http://user:x/pw@ha.lan/",
        "http://[::1",
        "http://user:pw@[::1",
        "ha.lan",
    ],
)
def test_an_address_after_the_rules(url: str) -> None:
    with pytest.raises(OutgoingRefusedError) as raised:
        checked_base_url(url)
    assert raised.value.message_key == "outgoing_address_invalid"
    assert "pw" not in repr(raised.value.params)


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        ("https://ha.lan:8123/api", "https://ha.lan:8123/api"),
        ("https://anna:pw@ha.lan/api?token=x#y", "https://ha.lan/api"),
        ("sftp://anna:a/b?c#d@nas.lan/scans", "sftp://nas.lan/scans"),
        ("sftp://[::1", "sftp://[::1"),
        ("anna:pw@ha.lan", "?"),
        ("anna:pw://ha.lan", "?"),
    ],
)
def test_an_address_is_shown_without_what_may_be_a_secret(url: str, shown: str) -> None:
    assert shown_address(url) == shown


def test_a_good_address_stays_as_it_is() -> None:
    assert checked_base_url(" https://ha.lan:8123/api ") == "https://ha.lan:8123/api"
    assert without_tls("http://ha.lan/")
    assert not without_tls("https://ha.lan/")


def test_an_answer_that_is_no_json() -> None:
    with pytest.raises(OutgoingRefusedError):
        Answer(200, {}, b"<html>").json()


class _IterStream(httpx2.SyncByteStream):
    def __init__(self, source: Iterator[bytes]) -> None:
        self._source = source

    def __iter__(self) -> Iterator[bytes]:
        yield from self._source


def test_relay_checks_origin_and_base_path_and_keeps_query_unchanged() -> None:
    caller, seen = _caller(lambda r: httpx2.Response(200, text=str(r.url)))
    ans = caller.relay("GET", "http://ha.lan:8123/api/items?b=2&a=1&sig=x%2By")
    assert ans.buffered is True
    assert b"".join(ans.chunks()) == b"http://ha.lan:8123/api/items?b=2&a=1&sig=x%2By"
    assert str(seen[0].url) == "http://ha.lan:8123/api/items?b=2&a=1&sig=x%2By"

    for bad_origin in (
        "https://ha.lan:8123/api/items",
        "http://other.lan:8123/api/items",
        "http://ha.lan:9000/api/items",
        "http://user:pw@ha.lan:8123/api/items",
    ):
        with pytest.raises(OutgoingRefusedError) as refused:
            caller.relay("GET", bad_origin)
        assert refused.value.message_key == "outgoing_host_refused"

    for bad_path in (
        "http://ha.lan:8123/other",
        "http://ha.lan:8123/api2/items",
        "http://ha.lan:8123/api/../secret",
        "http://ha.lan:8123/api/%2e%2e/secret",
    ):
        with pytest.raises(OutgoingRefusedError) as refused_path:
            caller.relay("GET", bad_path)
        assert refused_path.value.message_key == "outgoing_path_invalid"


def test_relay_passes_status_and_redirects_and_returns_last_busy_after_retries() -> None:
    caller, _seen = _caller(lambda _r: httpx2.Response(404, text="missing"))
    ans = caller.relay("GET", "http://ha.lan:8123/api/x")
    assert ans.status == 404
    assert b"".join(ans.chunks()) == b"missing"

    caller_redir, seen_redir = _caller(
        lambda _r: httpx2.Response(302, headers={"location": "http://other.lan/steal"})
    )
    redir = caller_redir.relay("GET", "http://ha.lan:8123/api/old")
    assert redir.status == 302
    assert redir.headers["location"] == "http://other.lan/steal"
    assert len(seen_redir) == 1
    with pytest.raises(OutgoingRefusedError) as refused:
        caller_redir.relay("GET", redir.headers["location"])
    assert refused.value.message_key == "outgoing_host_refused"

    caller_busy, seen_busy = _caller(lambda _r: httpx2.Response(503, text="later"))
    last = caller_busy.relay("GET", "http://ha.lan:8123/api/x")
    assert last.status == 503
    assert b"".join(last.chunks()) == b"later"
    assert len(seen_busy) == 3

    caller_post, seen_post = _caller(lambda _r: httpx2.Response(503, text="once"))
    once = caller_post.relay("POST", "http://ha.lan:8123/api/x", content=b"{}")
    assert once.status == 503
    assert len(seen_post) == 1


def test_relay_header_rules_for_auth_and_accept_encoding() -> None:
    caller_auth, seen_auth = _caller(lambda _r: httpx2.Response(200))
    for bad in ("Authorization", "Cookie", "Proxy-Authorization"):
        with pytest.raises(OutgoingRefusedError) as refused:
            caller_auth.relay("GET", "http://ha.lan:8123/api/x", headers={bad: "mine"})
        assert refused.value.message_key == "outgoing_header_not_allowed"
    caller_auth.relay(
        "GET", "http://ha.lan:8123/api/x", headers={"Accept-Encoding": "gzip, deflate"}
    )
    assert seen_auth[0].headers["accept-encoding"] == "identity"

    target_none = Target("open", "http://ha.lan:8123/api/", auth="none")
    caller_none, seen_none = _caller(lambda _r: httpx2.Response(200), target_none)
    caller_none.relay(
        "GET",
        "http://ha.lan:8123/api/x",
        headers={"Authorization": "Custom abc", "Cookie": "sid=1"},
    )
    assert seen_none[0].headers["authorization"] == "Custom abc"
    assert seen_none[0].headers["cookie"] == "sid=1"
    with pytest.raises(OutgoingRefusedError):
        caller_none.relay(
            "GET", "http://ha.lan:8123/api/x", headers={"Proxy-Authorization": "Basic x"}
        )


def test_relay_switches_from_buffered_to_streaming_above_threshold_and_logs_bytes(
    events: pytest.LogCaptureFixture,
) -> None:
    chunk = b"z" * (2 * 1024 * 1024)
    # 6 chunks = 12 MiB without Content-Length: buffers up to 10 MiB, then switches to streaming.
    caller, _ = _caller(
        lambda _r: httpx2.Response(200, stream=_IterStream(chunk for _ in range(6))),
        attempts=1,
    )
    answer = caller.relay("GET", "http://ha.lan:8123/api/big?token=secret")
    assert answer.buffered is False
    # Log is written only once the stream completes, with total bytes and without query.
    assert not [r for r in events.records if r.msg == Event.OUTGOING_CALL]
    total = sum(len(piece) for piece in answer.chunks())
    assert total == 6 * len(chunk)
    (record,) = [r for r in events.records if r.msg == Event.OUTGOING_CALL]
    fields = context_fields(record)
    assert fields["path"] == "big"
    assert fields["bytes"] == 6 * len(chunk)
    assert "token=secret" not in repr(fields)


def test_stream_protections_rate_size_idle_and_no_retry_after_first_byte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [0.0]
    monkeypatch.setattr("app.platform.outgoing.time.monotonic", lambda: clock[0])
    total = BUFFER_BYTES + 1024

    def trickling() -> Iterator[bytes]:
        for _ in range(70):
            clock[0] += 1.0
            yield b"a" * 100

    caller, seen = _caller(
        lambda _r: httpx2.Response(
            200, headers={"content-length": str(total)}, stream=_IterStream(trickling())
        ),
        attempts=3,
    )
    with pytest.raises(OutgoingError) as slow, caller.stream("GET", "slow") as ans:
        for _ in ans.chunks():
            pass
    assert slow.value.message_key == "outgoing_too_slow"
    assert len(seen) == 1  # never retried after first byte was delivered

    # Lowering min_rate allows the slower transfer.
    clock[0] = 0.0
    caller_ok, _ = _caller(
        lambda _r: httpx2.Response(
            200, headers={"content-length": str(total)}, stream=_IterStream(trickling())
        ),
        attempts=1,
    )
    with caller_ok.stream("GET", "slow", min_rate=50.0) as ans:
        assert sum(len(piece) for piece in ans.chunks()) == 7000

    # Explicit max_bytes still stops oversized streaming answers.
    caller_cap, _ = _caller(
        lambda _r: httpx2.Response(
            200, headers={"content-length": str(total)}, stream=_IterStream(iter([b"x" * 1024]))
        ),
        attempts=1,
    )
    with (
        pytest.raises(OutgoingRefusedError) as big,
        caller_cap.stream("GET", "big", max_bytes=BUFFER_BYTES),
    ):
        pass
    assert big.value.message_key == "outgoing_too_large"

    # Idle read timeout mid-stream maps to outgoing_unreachable without retrying.
    def stalled() -> Iterator[bytes]:
        yield b"first"
        raise httpx2.ReadTimeout("idle")

    caller_idle, seen_idle = _caller(
        lambda _r: httpx2.Response(
            200, headers={"content-length": str(total)}, stream=_IterStream(stalled())
        ),
        attempts=3,
    )
    with pytest.raises(OutgoingError) as idle, caller_idle.stream("GET", "idle") as ans:
        for _ in ans.chunks():
            pass
    assert idle.value.message_key == "outgoing_unreachable"
    assert idle.value.params["reason"] == "ReadTimeout"
    assert len(seen_idle) == 1


def test_upload_streaming_rewinds_files_but_not_iterators() -> None:
    seen_sizes: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen_sizes.append(len(request.read()))
        return httpx2.Response(503 if len(seen_sizes) == 1 else 200)

    size = BUFFER_BYTES + 4096
    file_body = io.BytesIO(b"f" * size)
    caller, _ = _caller(handler, attempts=3)
    with caller.stream("PUT", "blob", content=file_body) as ans:
        assert ans.status == 200
    assert seen_sizes == [size, size]

    # A non-rewindable iterator is tried only once.
    seen_iter: list[int] = []

    def iter_handler(request: httpx2.Request) -> httpx2.Response:
        seen_iter.append(len(request.read()))
        return httpx2.Response(503)

    caller_it, _ = _caller(iter_handler, attempts=3)
    gen = (b"g" * 1024 for _ in range(4))
    answer = caller_it.relay("PUT", "http://ha.lan:8123/api/blob", content=gen)
    assert answer.status == 503
    assert seen_iter == [4096]


def test_a_form_with_fields_and_files_goes_as_multipart_form_data() -> None:
    """UI-20: a companion service such as Gotenberg takes its documents as a form (RFC 7578)."""
    form = Multipart(
        {"paperWidth": "8.27"},
        [FilePart("files", "index.html", b"<p>Hi</p>", "text/html")],
        boundary="b0undary",
    )
    expected = (
        b"--b0undary\r\n"
        b'Content-Disposition: form-data; name="paperWidth"\r\n\r\n8.27\r\n'
        b"--b0undary\r\n"
        b'Content-Disposition: form-data; name="files"; filename="index.html"\r\n'
        b"Content-Type: text/html\r\n\r\n<p>Hi</p>\r\n"
        b"--b0undary--\r\n"
    )
    caller, seen = _caller(lambda _r: httpx2.Response(200, content=b"%PDF"))
    answer = caller.call(
        "POST", "forms/chromium/convert/html", content=form.to_bytes(), headers=form.headers
    )
    assert answer.body == b"%PDF"
    (request,) = seen
    assert request.headers["content-type"] == "multipart/form-data; boundary=b0undary"
    assert request.read() == expected
    assert form.to_bytes() == expected  # it reads again from its start


def test_a_name_in_a_form_cannot_break_its_header() -> None:
    form = Multipart(files=[FilePart('a"b', 'x\r\ny".txt', b"")], boundary="b")
    assert b'name="a%22b"; filename="x%0D%0Ay%22.txt"' in form.to_bytes()
    with pytest.raises(ValueError, match="line break"):
        Multipart(files=[FilePart("f", "x", b"", "text/plain\r\nX-Evil: 1")])
    assert Multipart().headers["Content-Type"].startswith("multipart/form-data; boundary=aquarium-")
    for boundary in ("", "b\r\nX-Injected: 1", 'a"b', "a b", "x" * 71):
        with pytest.raises(ValueError, match="boundary"):
            Multipart(boundary=boundary)
    assert Multipart(boundary="x" * 70).boundary == "x" * 70


def test_a_form_is_buffered_up_to_ten_mib_only() -> None:
    """DAT-10: a larger form goes with `stream`; `to_bytes` never reads it whole into memory."""
    small = Multipart(files=[FilePart("files", "a.bin", io.BytesIO(b"x" * 1000))], boundary="b")
    assert small.to_bytes().count(b"x" * 1000) == 1
    big = Multipart(files=[FilePart("files", "big.bin", io.BytesIO(b"\0" * (BUFFER_BYTES + 1)))])
    with pytest.raises(ValueError, match="10 MiB"):
        big.to_bytes()


def test_a_large_form_streams_its_file_and_is_sent_again_after_a_failure() -> None:
    """DAT-10: the file is read as it is sent, never whole in memory, and rewound for a retry."""
    data = os.urandom(BUFFER_BYTES + 4096)
    form = Multipart({"name": "big"}, [FilePart("files", "big.bin", io.BytesIO(data))])
    whole = form.readall()
    assert data in whole
    form.seek(0)
    sent: list[bytes] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request.read())
        return httpx2.Response(503 if len(sent) == 1 else 200)

    caller, _ = _caller(handler, attempts=3)
    with caller.stream("PUT", "upload", content=form, headers=form.headers) as answer:
        assert answer.status == 200
    assert sent == [whole, whole]
    assert form.seek(10) == 10
    assert form.read(20) == whole[10:30]
    assert form.seek(-5, io.SEEK_END) == len(whole) - 5
    assert form.read() == whole[-5:]


class _Pipe(io.RawIOBase):
    """A file that cannot seek, like a pipe."""

    def __init__(self, data: bytes) -> None:
        super().__init__()
        self._data = data

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Buffer) -> int:
        view = memoryview(buffer).cast("B")
        piece, self._data = self._data[: len(view)], self._data[len(view) :]
        view[: len(piece)] = piece
        return len(piece)


def test_a_form_with_a_file_that_cannot_seek_is_sent_once() -> None:
    form = Multipart(files=[FilePart("files", "p.bin", io.BufferedReader(_Pipe(b"pipe")))])
    assert not form.seekable()
    with pytest.raises(io.UnsupportedOperation):
        form.seek(0)
    sent: list[bytes] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request.read())
        return httpx2.Response(503)

    caller, _ = _caller(handler, attempts=3)
    with (
        pytest.raises(OutgoingError),
        caller.stream("PUT", "upload", content=form, headers=form.headers),
    ):
        pass
    (body,) = sent  # tried once: the file cannot start again
    assert b"\r\n\r\npipe\r\n" in body


def test_streams_above_threshold_are_refused_in_web_and_mcp_workers() -> None:
    waiting_board.mark_request_worker()
    big = BUFFER_BYTES + 1024

    # Download with known Content-Length > BUFFER_BYTES
    caller, _ = _caller(
        lambda _r: httpx2.Response(
            200, headers={"content-length": str(big)}, stream=_IterStream(iter([b"x"]))
        )
    )
    with pytest.raises(OutgoingRefusedError) as err:
        caller.relay("GET", "http://ha.lan:8123/api/big")
    assert err.value.message_key == "outgoing_stream_in_request"

    # Chunked download crossing BUFFER_BYTES
    chunk = b"c" * (4 * 1024 * 1024)
    caller_chunked, _ = _caller(
        lambda _r: httpx2.Response(200, stream=_IterStream(chunk for _ in range(3)))
    )
    with pytest.raises(OutgoingRefusedError) as err_c:
        caller_chunked.relay("GET", "http://ha.lan:8123/api/chunked")
    assert err_c.value.message_key == "outgoing_stream_in_request"

    # Oversized uploads as bytes, file, or iterator are all refused.
    caller_up, _ = _caller(lambda _r: httpx2.Response(200))
    for body in (
        b"u" * big,
        io.BytesIO(b"u" * big),
        (b"u" * (4 * 1024 * 1024) for _ in range(3)),
    ):
        with pytest.raises(OutgoingRefusedError) as err_u:
            caller_up.relay("POST", "http://ha.lan:8123/api/up", content=body)
        assert err_u.value.message_key == "outgoing_stream_in_request"

    # Small transfers (<= BUFFER_BYTES) still succeed in request workers.
    assert caller_up.relay("POST", "http://ha.lan:8123/api/small", content=b"ok").status == 200


def test_httpx2_sync_and_async_transports_route_through_outgoing(tmp_path: Path) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/escape"):
            return httpx2.Response(302, headers={"location": "http://other.lan/x"})
        if request.method == "POST":
            size = len(request.read())
            return httpx2.Response(201, text=str(size))
        return httpx2.Response(200, json={"url": str(request.url)})

    caller, _ = _caller(handler, attempts=1)
    with httpx2.Client(transport=httpx2_transport(caller), follow_redirects=True) as client:
        assert client.get("http://ha.lan:8123/api/ok?k=1").json() == {
            "url": "http://ha.lan:8123/api/ok?k=1"
        }
        with pytest.raises(OutgoingRefusedError) as refused:
            client.get("http://ha.lan:8123/api/escape")
        assert refused.value.message_key == "outgoing_host_refused"

    waiting_board.open_board(tmp_path)
    view = BoardView(board_path(tmp_path, os.getppid()))
    view.look()

    async def run_async() -> None:
        async with httpx2.AsyncClient(transport=httpx2_async_transport(caller)) as aclient:
            res = await aclient.get("http://ha.lan:8123/api/async?p=2")
            assert res.json() == {"url": "http://ha.lan:8123/api/async?p=2"}

            async def pieces() -> AsyncIterator[bytes]:
                yield b"abc"
                yield b"defg"

            posted = await aclient.post("http://ha.lan:8123/api/up", content=pieces())
            assert posted.text == "7"

    try:
        anyio.run(run_async)
        assert view.waiting() == 0
    finally:
        view.close()
