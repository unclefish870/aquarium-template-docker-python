"""Notifications for chosen log events, through Apprise (UI-16)."""

import http.server
import json
import logging
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import ClassVar

import pytest
import stamina
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.events import Event
from app.platform.i18n import Translator, load_texts
from app.platform.log import SecretFilter
from app.platform.notify import (
    NotificationHandler,
    NotSentError,
    apprise_sender,
    notification_urls,
)
from app.platform.secrets import SecretRegistry
from conftest import ROOT

TEXTS = load_texts(ROOT / "config" / "frontend" / "i18n")
logger = logging.getLogger("app.test_notify")


class Sent:
    def __init__(self, *, works: bool = True) -> None:
        self.messages: list[tuple[str, str]] = []
        self._works = works

    def __call__(self, title: str, body: str) -> bool:
        self.messages.append((title, body))
        if not self._works:
            raise ConnectionError("service down")
        return True


@pytest.fixture
def handler_for() -> Iterator[object]:
    handlers: list[NotificationHandler] = []

    def make(sender: Sent, language: str = "en") -> NotificationHandler:
        handler = NotificationHandler(
            [Event.JOB_FINISHED, Event.BACKUP_FAILED, Event.NOTIFICATION_FAILED],
            sender,
            Translator(TEXTS, language),
            "myprog",
            timeout=5,
        )
        logger.addHandler(handler)
        handlers.append(handler)
        return handler

    level = logger.level
    logger.setLevel(logging.DEBUG)
    yield make
    logger.setLevel(level)
    for handler in handlers:
        logger.removeHandler(handler)
        handler.close()


def test_a_chosen_event_notifies_in_the_users_language(handler_for: object) -> None:
    sent = Sent()
    language = "en"
    language = "de"  # aquarium:language de
    handler = handler_for(sent, language)  # type: ignore[operator]  # the fixture gives a function
    fields = {"job": 3, "task": "checksum", "state": "finished", "done": 2, "skipped": 0}
    logger.info(Event.JOB_FINISHED, extra=fields | {"failed": 1, "pending": 0, "ms": 5})
    logger.info(Event.BACKUP_CREATED, extra={"backup": "b"})  # not chosen
    handler.close()
    expected = (
        "myprog: job ended",
        "Job 3 (checksum) is finished: 2 done, 0 skipped, 1 failed, 0 pending.",
    )
    # aquarium:begin language de
    expected = (
        "myprog: Job beendet",
        "Job 3 (checksum) ist fertig: 2 erledigt, 0 übersprungen, 1 fehlgeschlagen, 0 offen.",
    )
    # aquarium:end language de
    assert sent.messages == [expected]


def test_an_event_without_its_own_text_lists_its_fields(handler_for: object) -> None:
    sent = Sent()
    handler = handler_for(sent)  # type: ignore[operator]  # the fixture gives a function
    logger.error(Event.BACKUP_FAILED, extra={"reason": "scheduled"})  # no `backup`, no `error`
    handler.close()
    assert sent.messages[0] == ("myprog: backup failed", "backup_failed: reason=scheduled")


def test_an_event_another_process_spooled_notifies_when_it_is_chosen(handler_for: object) -> None:
    """The watcher and the stewards have no notifications of their own (app/processes.py)."""
    sent = Sent()
    handler = handler_for(sent)  # type: ignore[operator]  # the fixture gives a function
    handler.pass_on("backup_failed", {"reason": "scheduled"})
    handler.pass_on("backup_created", {"backup": "b"})  # not chosen
    handler.pass_on("no_such_event", {})
    handler.pass_on("notification_failed", {})  # would notify about itself
    handler.close()
    assert sent.messages == [("myprog: backup failed", "backup_failed: reason=scheduled")]


def test_an_error_key_is_shown_as_its_message(handler_for: object) -> None:
    sent = Sent()
    handler = handler_for(sent)  # type: ignore[operator]  # the fixture gives a function
    logger.error(Event.BACKUP_FAILED, extra={"backup": "b", "error": "backup_password_missing"})
    handler.close()
    assert "Docker secret backup_password is missing" in sent.messages[0][1]


def test_a_failing_service_is_logged_and_never_notifies_about_itself(
    handler_for: object, caplog: pytest.LogCaptureFixture
) -> None:
    sent = Sent(works=False)
    handler = handler_for(sent)  # type: ignore[operator]  # the fixture gives a function
    logging.getLogger("app.platform.notify").addHandler(caplog.handler)
    try:
        logger.error(Event.BACKUP_FAILED, extra={"backup": "b", "error": "full"})
        handler.close()
    finally:
        logging.getLogger("app.platform.notify").removeHandler(caplog.handler)
    assert len(sent.messages) == 1
    assert Event.NOTIFICATION_FAILED in [r.msg for r in caplog.records]


def test_secret_values_never_leave_in_a_notification(handler_for: object) -> None:
    sent = Sent()
    registry = SecretRegistry()
    registry.add("s3cret-token")
    handler = handler_for(sent)  # type: ignore[operator]  # the fixture gives a function
    handler.addFilter(SecretFilter(registry))
    logger.error(Event.BACKUP_FAILED, extra={"backup": "b", "error": "auth s3cret-token"})
    handler.close()
    assert "s3cret-token" not in sent.messages[0][1]


def test_apprise_delivers_to_a_real_service(tmp_path: Path) -> None:
    received: list[dict[str, object]] = []

    class Service(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            received.append(json.loads(self.rfile.read(length)))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args: object) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Service)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        send = apprise_sender([f"json://127.0.0.1:{server.server_port}/hook"], timeout=5)
        assert send("myprog: backup_failed", "The backup b failed: full.")
    finally:
        server.shutdown()
        server.server_close()
    assert received[0]["title"] == "myprog: backup_failed"
    assert received[0]["message"] == "The backup b failed: full."
    assert not apprise_sender(["json://127.0.0.1:9/closed"], timeout=1)("t", "b")
    assert tmp_path.exists()


@given(
    st.lists(st.text(st.characters(exclude_categories=("Cc", "Zl", "Zp")), max_size=12), max_size=6)
)
def test_the_secret_holds_one_url_per_line(lines: list[str]) -> None:
    urls = notification_urls("\n".join(lines))
    assert urls == [
        line.strip() for line in lines if line.strip() and not line.strip().startswith("#")
    ]
    assert all(url == url.strip() and not url.startswith("#") for url in urls)


def test_comments_and_blank_lines_are_no_urls() -> None:
    assert notification_urls("ntfy://a\n\n  # old: mailto://x\n  json://b  \n") == [
        "ntfy://a",
        "json://b",
    ]


class _Service:
    """Stands in for `apprise.Apprise`: each URL fails a number of times, then takes it."""

    failures: ClassVar[dict[str, int]] = {}
    taken: ClassVar[list[str]] = []

    def __init__(self) -> None:
        self.url = ""

    def add(self, url: str) -> None:
        self.url = url

    def notify(self, *, body: str, title: str, timeout: float) -> bool:  # noqa: ARG002 - Apprise's

        left = self.failures.get(self.url, 0)
        if left:
            self.failures[self.url] = left - 1
            return False
        self.taken.append(f"{self.url} {title}")
        return True


def test_each_service_is_tried_again_on_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    """A service away for a moment still gets it; the others never get it twice (stamina)."""
    import apprise  # noqa: PLC0415 - only to be replaced

    monkeypatch.setattr(apprise, "Apprise", _Service)
    _Service.taken = []
    _Service.failures = {"ntfy://a": 2, "ntfy://b": 0, "ntfy://down": 9}
    with stamina.set_testing(True, attempts=3, cap=True):
        assert apprise_sender(["ntfy://a", "ntfy://b"], timeout=1)("t", "b")
        assert not apprise_sender(["ntfy://down", "ntfy://b"], timeout=1)("u", "b")
    assert _Service.taken == ["ntfy://a t", "ntfy://b t", "ntfy://b u"]
    assert _Service.failures["ntfy://down"] == 6  # three tries, then it counts as failed
    assert str(NotSentError()) == ""  # never the URL with its token in a retry's log line
