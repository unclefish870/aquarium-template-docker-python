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


def _call(pieces: int = 0, **environ: str) -> tuple[str, bytes]:
    status: list[str] = []

    def start_response(line: str, _headers: object, _info: object = None) -> None:
        status.append(line)

    limit = BodyLimit(_application, 10, pieces=pieces)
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


def test_only_a_piece_of_an_upload_may_be_larger() -> None:
    """transfer.chunk_mb: a `PATCH` of an upload, of the app or of the setup, nothing else."""
    upload = "/api/v1/uploads/" + "0123456789abcdef" * 2
    piece = {"CONTENT_LENGTH": "20", "REQUEST_METHOD": "PATCH"}
    assert _call(20, PATH_INFO=upload, **piece)[0] == "200 OK"
    assert _call(20, PATH_INFO="/api/v1/setup/uploads/" + "f" * 32, **piece)[0] == "200 OK"
    assert _call(19, PATH_INFO=upload, **piece)[0].startswith("413 ")
    assert _call(20, PATH_INFO="/api/v1/set", **piece)[0].startswith("413 ")
    assert _call(20, PATH_INFO=upload + "/x", **piece)[0].startswith("413 ")
    post = {**piece, "REQUEST_METHOD": "POST"}
    assert _call(20, PATH_INFO=upload, **post)[0].startswith("413 ")
    assert _call(5, PATH_INFO=upload, CONTENT_LENGTH="10", REQUEST_METHOD="PATCH")[0] == "200 OK"
