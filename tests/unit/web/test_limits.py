"""The limit of the request body in front of Django (SEC-08)."""

import io
from collections.abc import Iterable
from typing import cast
from wsgiref.types import StartResponse, WSGIEnvironment

import pytest

from app.entrypoints.web.limits import BodyLimit
from app.kernel.events import Event
from conftest import logged


def _application(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
    start_response("200 OK", [])
    return [environ["wsgi.input"].read()]


def _call(**environ: str) -> tuple[str, bytes]:
    status: list[str] = []

    def start_response(line: str, _headers: object, _info: object = None) -> None:
        status.append(line)

    limit = BodyLimit(_application, 10)
    body = b"".join(
        limit(
            {"wsgi.input": io.BytesIO(b"x" * 20), **environ}, cast("StartResponse", start_response)
        )
    )
    return status[0], body


def test_a_body_within_the_limit_reaches_django() -> None:
    assert _call(CONTENT_LENGTH="10")[0] == "200 OK"
    assert _call()[0] == "200 OK"


def test_a_larger_body_is_refused_before_it_is_read(events: pytest.LogCaptureFixture) -> None:
    status, body = _call(CONTENT_LENGTH="11")
    assert status.startswith("413 ")
    assert b"x" not in body
    assert logged(events, Event.REQUEST_REJECTED)["reason"] == "body_413"


def test_a_body_of_unknown_size_is_refused() -> None:
    assert _call(HTTP_TRANSFER_ENCODING="chunked")[0] == "411 Length Required"
    assert _call(CONTENT_LENGTH="ten")[0] == "400 Bad Request"
