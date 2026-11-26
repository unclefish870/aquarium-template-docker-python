"""The one way to services outside the program (UI-20): every protection, never the network."""

import logging
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx2
import pytest
import stamina

from app.kernel.events import Event
from app.platform import waiting_board
from app.platform.log import context_fields
from app.platform.outgoing import (
    Answer,
    Outgoing,
    OutgoingError,
    OutgoingRefusedError,
    Target,
    checked_base_url,
    refused_address,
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
def _no_waits() -> Iterator[None]:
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
        "ha.lan",
    ],
)
def test_an_address_after_the_rules(url: str) -> None:
    with pytest.raises(OutgoingRefusedError):
        checked_base_url(url)


def test_a_good_address_stays_as_it_is() -> None:
    assert checked_base_url(" https://ha.lan:8123/api ") == "https://ha.lan:8123/api"
    assert without_tls("http://ha.lan/")
    assert not without_tls("https://ha.lan/")


def test_an_answer_that_is_no_json() -> None:
    with pytest.raises(OutgoingRefusedError):
        Answer(200, {}, b"<html>").json()
