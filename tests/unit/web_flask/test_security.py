"""The protections of Flask's security.py on their own (SEC-08, SEC-09)."""

import pytest
from flask import Flask, session

from app.entrypoints.web_flask import security


def test_the_headers_forbid_frames_inline_code_and_sniffing() -> None:
    policy = security.HEADERS["Content-Security-Policy"]
    assert "default-src 'self'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "unsafe" not in policy
    assert security.HEADERS["X-Content-Type-Options"] == "nosniff"
    assert security.HEADERS["Referrer-Policy"] == "same-origin"


def _flask() -> Flask:
    flask = Flask(__name__)
    flask.secret_key = "test"
    return flask


def test_the_csrf_token_is_made_once_and_compared_exactly() -> None:
    flask = _flask()
    with flask.test_request_context(method="POST", data={"csrf_token": "wrong"}):
        token = security.csrf_token()
        assert len(token) > 30
        assert security.csrf_token() == token
        assert not security.csrf_valid()
    with flask.test_request_context(method="POST", data={"csrf_token": "x"}):
        assert not security.csrf_valid()  # no token in this session yet


def test_the_csrf_token_comes_as_a_field_or_a_header() -> None:
    flask = _flask()
    for kwargs in ({"data": {"csrf_token": "known"}}, {"headers": {"X-CSRF-Token": "known"}}):
        with flask.test_request_context(method="POST", **kwargs):
            session["csrf"] = "known"
            assert security.csrf_valid()


def test_signing_in_binds_the_session_to_the_password() -> None:
    flask = _flask()
    with flask.test_request_context():
        session["other"] = "dropped"
        assert not security.signed_in("generation-1")
        security.sign_in("generation-1")
        assert "other" not in session
        assert "csrf" in session
        assert security.signed_in("generation-1")
        assert not security.signed_in("generation-2")
        assert not security.signed_in(None)
        security.sign_out()
        assert not security.signed_in("generation-1")


def test_a_token_with_other_characters_is_refused_without_an_error() -> None:
    flask = _flask()
    with flask.test_request_context(method="POST", headers={"X-CSRF-Token": "\xe9"}):
        session["csrf"] = "known"
        assert not security.csrf_valid()


def test_a_login_ends_a_day_after_signing_in_however_often_it_is_used(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flask = _flask()
    clock = [1_000_000.0]
    monkeypatch.setattr("app.entrypoints.web_flask.security.time.time", lambda: clock[0])
    with flask.test_request_context():
        security.sign_in("generation-1")
        clock[0] += security.SESSION_LIFETIME.total_seconds() - 1
        assert security.signed_in("generation-1")
        clock[0] += 1
        assert not security.signed_in("generation-1")
        session["since"] = "forged"
        assert not security.signed_in("generation-1")
