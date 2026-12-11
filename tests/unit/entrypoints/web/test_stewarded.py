"""A web worker behind the steward (DAT-11): its answers marked, its running requests marked."""

from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from wsgiref.types import StartResponse, WSGIEnvironment

import pytest

from app.entrypoints.web.stewarded import MARK, Stewarded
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
