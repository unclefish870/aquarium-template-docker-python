"""The emergency mode after a failed update: 503 with the reason in every language (DAT-04)."""

import json
from typing import cast
from wsgiref.types import StartResponse

from app.entrypoints.web.update_failed import application, update_messages
from app.kernel.errors import UpdateFailedError
from conftest import ROOT

ERROR = UpdateFailedError(
    "update_failed", version="2.0.0", previous="1.0.0", backup="a<b>.tar.gz", detail="x"
)


def _call(path: str) -> tuple[str, dict[str, str], bytes]:
    answer: list[tuple[str, dict[str, str]]] = []

    def start_response(status: str, headers: list[tuple[str, str]]) -> None:
        answer.append((status, dict(headers)))

    app = application({"en": "<en>", "de": "de"})
    body = b"".join(app({"PATH_INFO": path}, cast("StartResponse", start_response)))
    ((status, headers),) = answer
    return status, headers, body


def test_the_message_names_both_versions_and_the_backup_in_every_language() -> None:
    messages = update_messages(ROOT / "config" / "frontend" / "i18n", ERROR)
    expected = {"en"}
    expected.add("de")  # aquarium:language de
    assert set(messages) == expected
    for text in messages.values():
        assert "2.0.0" in text
        assert "1.0.0" in text
        assert "a<b>.tar.gz" in text


def test_every_page_answers_503_and_loads_nothing() -> None:
    status, headers, body = _call("/app/jobs")
    assert status.startswith("503")
    assert headers["Content-Security-Policy"] == "default-src 'none'"
    assert headers["Cache-Control"] == "no-store"
    assert b'<p lang="en">&lt;en&gt;</p>' in body
    assert b"<script" not in body


def test_health_answers_503_with_the_reason() -> None:
    status, headers, body = _call("/health")
    assert status.startswith("503")
    assert headers["Content-Type"] == "application/json"
    assert json.loads(body) == {"status": "update_failed", "messages": {"en": "<en>", "de": "de"}}
