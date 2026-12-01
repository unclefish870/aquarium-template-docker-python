"""A web worker behind the steward (DAT-11): its answers marked, its running requests marked."""

import asyncio
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from wsgiref.types import StartResponse, WSGIEnvironment

import pytest

from app.entrypoints.web.stewarded import MARK, Stewarded, StewardedAsgi, request_key, send_again
from app.platform import request_ids

KEY = request_ids.text(0x1234)


class _Answer:
    """A body that notes when it was read and closed."""

    def __init__(self, folder: Path, seen: list[list[str]]) -> None:
        self._folder = folder
        self._seen = seen
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        self._seen.append(sorted(p.name for p in self._folder.iterdir()))
        yield b"ok"

    def close(self) -> None:
        self.closed = True


def _start(started: list[tuple[str, list[tuple[str, str]]]] | None = None) -> StartResponse:
    def start(
        status: str, headers: list[tuple[str, str]], _exc_info: object = None
    ) -> Callable[[bytes], object]:
        if started is not None:
            started.append((status, headers))
        return lambda _data: None

    return start


def _environ(**more: str) -> WSGIEnvironment:
    return {"REQUEST_METHOD": "POST", "PATH_INFO": "/", "REMOTE_ADDR": "", **more}


def test_every_answer_is_marked_and_a_mark_of_the_view_is_not_doubled(tmp_path: Path) -> None:
    started: list[tuple[str, list[tuple[str, str]]]] = []

    def application(_environ: WSGIEnvironment, start: StartResponse) -> Iterable[bytes]:
        start("200 OK", [("Content-Type", "text/plain"), ("X-Aquarium-Answer", "fake")])
        return [b"ok"]

    answer = Stewarded(application, tmp_path)(_environ(), _start(started))
    assert list(answer) == [b"ok"]
    assert started == [("200 OK", [("Content-Type", "text/plain"), MARK])]


def test_a_request_with_an_id_is_marked_while_it_runs_until_its_answer_is_closed(
    tmp_path: Path,
) -> None:
    seen: list[list[str]] = []
    body = _Answer(tmp_path, seen)

    def application(_environ: WSGIEnvironment, start: StartResponse) -> Iterable[bytes]:
        start("200 OK", [])
        return body

    answer = Stewarded(application, tmp_path)(_environ(HTTP_X_REQUEST_ID=KEY), _start())
    assert list(answer) == [b"ok"]
    ((mark,),) = seen
    pid, _thread, key = mark.split("-")
    assert (int(pid) > 0, key) == (True, KEY)
    answer.close()  # type: ignore[attr-defined]
    assert body.closed
    assert list(tmp_path.iterdir()) == []


def test_the_mark_is_empty_while_the_request_runs_and_has_a_byte_once_its_answer_began(
    tmp_path: Path,
) -> None:
    """The watcher's request watch ends a worker whose request runs too long, never one that
    streams a long answer (entrypoints/watcher.py)."""
    sizes: list[int] = []

    def application(_environ: WSGIEnvironment, start: StartResponse) -> Iterable[bytes]:
        sizes.extend(p.stat().st_size for p in tmp_path.iterdir())
        start("200 OK", [])
        sizes.extend(p.stat().st_size for p in tmp_path.iterdir())
        return [b"a long download"]

    answer = Stewarded(application, tmp_path)(_environ(HTTP_X_REQUEST_ID=KEY), _start())
    assert sizes == [0, 1]
    answer.close()  # type: ignore[attr-defined]


def test_a_request_without_an_id_gets_no_mark(tmp_path: Path) -> None:
    seen: list[list[str]] = []

    def application(_environ: WSGIEnvironment, start: StartResponse) -> Iterable[bytes]:
        start("200 OK", [])
        return _Answer(tmp_path, seen)

    list(Stewarded(application, tmp_path)(_environ(), _start()))
    assert seen == [[]]


def test_a_failing_request_leaves_no_mark(tmp_path: Path) -> None:
    def application(_environ: WSGIEnvironment, _start: StartResponse) -> Iterable[bytes]:
        raise RuntimeError("view failed")

    with pytest.raises(RuntimeError, match="view failed"):
        Stewarded(application, tmp_path)(_environ(HTTP_X_REQUEST_ID=KEY), _start())
    assert list(tmp_path.iterdir()) == []


def test_the_callers_address_comes_from_the_steward(tmp_path: Path) -> None:
    seen: list[WSGIEnvironment] = []

    def application(environ: WSGIEnvironment, start: StartResponse) -> Iterable[bytes]:
        seen.append(dict(environ))
        start("204 No Content", [])
        return []

    Stewarded(application, tmp_path)(_environ(HTTP_X_AQUARIUM_CLIENT="192.0.2.7"), _start())
    assert seen[0]["REMOTE_ADDR"] == "192.0.2.7"
    assert "HTTP_X_AQUARIUM_CLIENT" not in seen[0]


# An ASGI worker behind the steward: MCP over the network.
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
