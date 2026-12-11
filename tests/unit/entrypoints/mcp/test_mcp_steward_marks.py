"""MCP over the network behind the steward (DAT-11): its answers and running requests marked."""

import asyncio
from pathlib import Path

from app.entrypoints.mcp.stewarded import StewardedAsgi, request_key, send_again
from app.platform import request_ids

KEY = request_ids.text(0x1234)

type _Message = dict[str, object]


def _asgi_call(app: StewardedAsgi, headers: list[tuple[bytes, bytes]]) -> list[_Message]:
    sent: list[_Message] = []

    async def receive() -> _Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: _Message) -> None:
        sent.append(dict(message))

    scope = {"type": "http", "method": "POST", "path": "/mcp", "headers": headers}
    asyncio.run(app(scope, receive, send))  # type: ignore[arg-type]
    return sent


def test_an_asgi_answer_is_marked_and_its_request_marked_while_it_runs(tmp_path: Path) -> None:
    seen: dict[str, object] = {}

    async def inner(scope: dict[str, object], _receive: object, send: object) -> None:
        seen["client"] = scope["client"]
        seen["headers"] = scope["headers"]
        seen["marks"] = [p.name.rsplit("-", 1)[-1] for p in tmp_path.iterdir()]
        seen["key"] = request_key()
        await send({"type": "http.response.start", "status": 200, "headers": []})  # type: ignore[operator]
        await send({"type": "http.response.body", "body": b"ok"})  # type: ignore[operator]

    app = StewardedAsgi(inner, tmp_path)  # type: ignore[arg-type]
    sent = _asgi_call(app, [(b"x-request-id", KEY.encode()), (b"x-aquarium-client", b"192.0.2.9")])
    assert sent[0]["headers"] == [(b"x-aquarium-answer", b"program")]
    assert sent[1]["body"] == b"ok"
    assert seen["client"] == ("192.0.2.9", 0)
    assert seen["headers"] == [(b"x-request-id", KEY.encode())]  # the steward's header is used up
    assert seen["marks"] == [KEY]
    assert seen["key"] == 0x1234
    assert list(tmp_path.iterdir()) == []  # unmarked after the answer
    assert request_key() is None


def test_an_asgi_mark_has_a_byte_once_its_answer_began(tmp_path: Path) -> None:
    sizes: list[int] = []

    async def inner(_scope: object, _receive: object, send: object) -> None:
        sizes.extend(p.stat().st_size for p in tmp_path.iterdir())
        await send({"type": "http.response.start", "status": 200, "headers": []})  # type: ignore[operator]
        sizes.extend(p.stat().st_size for p in tmp_path.iterdir())
        await send({"type": "http.response.body", "body": b"ok"})  # type: ignore[operator]

    _asgi_call(StewardedAsgi(inner, tmp_path), [(b"x-request-id", KEY.encode())])
    assert sizes == [0, 1]


def test_an_asgi_call_that_lost_its_commit_answers_503_for_the_steward(tmp_path: Path) -> None:
    async def inner(_scope: object, _receive: object, send: object) -> None:
        send_again()  # as a tool call in its thread does
        await send({"type": "http.response.start", "status": 200, "headers": []})  # type: ignore[operator]
        await send({"type": "http.response.body", "body": b'{"result": "lost"}'})  # type: ignore[operator]

    sent = _asgi_call(StewardedAsgi(inner, tmp_path), [(b"x-request-id", KEY.encode())])
    assert sent[0]["status"] == 503
    headers = dict(sent[0]["headers"])  # type: ignore[call-overload]
    assert (headers[b"retry-after"], headers[b"x-aquarium-answer"]) == (b"0", b"program")
    assert b"lost" not in b"".join(m.get("body", b"") for m in sent)  # type: ignore[misc]
    send_again()  # outside a request: nothing
