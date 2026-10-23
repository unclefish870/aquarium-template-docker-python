"""The Flask interface through the wired program (building block `web-flask`, UI-03, SEC-08).

Each test drives the application as a browser would: a test client against temporary volumes.
"""

import html  # aquarium:block vue
import json
import logging
import re
import sqlite3  # aquarium:block jobs
import time
from collections.abc import Callable, Mapping
from contextlib import closing  # aquarium:block jobs
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions
from app.entrypoints.web.serve import WebServer
from app.entrypoints.web.site import Site
from app.entrypoints.web_flask.app import FlaskInterface
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.platform import locks
from app.platform.log import RingBufferHandler
from conftest import Answer, Run, logged

PASSWORD = "correct horse battery"
CODE = "ABCD-EFGH"


@dataclass
class Web:
    """One web interface and a browser for it."""

    site: Site
    flask: Flask
    client: FlaskClient

    def token(self) -> str:
        """The browser's CSRF token, as the forms carry it."""
        with self.client.session_transaction() as session:
            if "csrf" not in session:
                session["csrf"] = "token-of-this-browser"
            return str(session["csrf"])

    def post(self, path: str, data: Mapping[str, str] | None = None, **kwargs: Any) -> TestResponse:
        """A form as a browser sends it, with the CSRF token."""
        return self.client.post(path, data={"csrf_token": self.token(), **(data or {})}, **kwargs)

    def sign_in(self, password: str = PASSWORD) -> TestResponse:
        return self.post("/login", {"password": password})

    def text(self, path: str) -> str:
        response = self.client.get(path)
        assert response.status_code == 200, response.status_code
        return response.get_data(as_text=True)

    def wait(self, slot: str) -> None:
        deadline = time.monotonic() + 10
        while self.site.background.running(slot) is not None:
            assert time.monotonic() < deadline, f"{slot} still runs"
            time.sleep(0.02)


type WebFactory = Callable[..., Web]


@pytest.fixture
def web(paths: AppPaths) -> WebFactory:
    """Builds the interface of the wired program; settings of `web` can be replaced."""

    def build(
        environ: Mapping[str, str] | None = None, *, password: bool = True, **settings: Any
    ) -> Web:
        app = Bootstrap(paths, environ or {}).start(StartOptions(None, logging.WARNING))
        app = replace(
            app, settings=replace(app.settings, web=replace(app.settings.web, **settings))
        )
        if password:
            app.actions["edit_password"](password=PASSWORD)
        server = app.sessions["serve"]
        assert isinstance(server, WebServer)
        assert isinstance(server.interface, FlaskInterface)
        recent = RingBufferHandler(50)
        site = server.site(app, recent, CODE if app.settings.web.password_setup == "code" else None)
        flask = server.interface.application(site)
        assert isinstance(flask, Flask)
        return Web(site, flask, flask.test_client())

    return build


def _flashed(response: TestResponse) -> list[str]:
    return re.findall(r'<p class="message \w+">(.*?)</p>', response.get_data(as_text=True))


def test_health_answers_without_login_and_is_not_logged(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    response = browser.client.get("/health", headers={"Host": "app"})
    assert (response.status_code, response.get_data(as_text=True)) == (200, "healthy\n")
    assert not [record for record in events.records if record.msg is Event.WEB_REQUEST]


def test_health_reports_an_unwritable_data_volume(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    paths.data.chmod(0o500)
    try:
        response = browser.client.get("/health")
    finally:
        paths.data.chmod(0o700)
    assert (response.status_code, response.get_data(as_text=True)) == (503, "unhealthy\n")


def test_llms_txt_needs_no_login(web: WebFactory) -> None:
    response = web().client.get("/llms.txt")
    assert response.status_code == 200
    assert response.mimetype == "text/plain"
    assert "`aquarium --help --json`" in response.get_data(as_text=True)


def test_every_page_needs_the_login(web: WebFactory) -> None:
    browser = web()
    for path in ("/", "/status", "/settings", "/backup", "/status/jobs", "/no-such-page"):
        response = browser.client.get(path)
        assert response.status_code == 302, path
        assert response.location.endswith("/login") or response.location == "/status", path
    htmx = browser.client.get("/status/jobs", headers={"HX-Request": "true"})
    assert (htmx.status_code, htmx.headers["HX-Redirect"]) == (204, "/login")


def test_signing_in_opens_the_pages_and_signing_out_closes_them(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    response = browser.sign_in()
    assert (response.status_code, response.location) == (302, "/status")
    assert logged(events, Event.LOGIN_SUCCEEDED) == {"client": "127.0.0.1"}
    status = browser.text("/status")
    assert "<h1>Status</h1>" in status
    assert "Version 1.0.0" in status
    assert browser.post("/logout").location == "/login"
    assert browser.client.get("/status").status_code == 302


def test_a_wrong_password_is_refused_and_the_next_attempt_waits(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    wrong = browser.sign_in("wrong password")
    assert wrong.status_code == 401
    assert _flashed(wrong) == ["Wrong password."]
    assert logged(events, Event.LOGIN_FAILED) == {"client": "127.0.0.1", "form": "login"}
    waiting = browser.sign_in()
    assert waiting.status_code == 429
    assert _flashed(waiting) == ["Too many failed attempts. Try again in 1 s."]
    browser.site.throttle.succeeded("127.0.0.1")
    assert browser.sign_in().status_code == 302


@pytest.mark.parametrize("path", ["/login", "/setup"])
def test_a_head_request_never_signs_in_or_counts_as_a_failure(
    web: WebFactory, events: pytest.LogCaptureFixture, path: str
) -> None:
    browser = web(password=path == "/login", password_setup="first_visit")
    response = browser.client.open(path, method="HEAD", data={"password": PASSWORD})
    assert response.status_code == 200
    assert not [record for record in events.records if record.msg is Event.LOGIN_FAILED]
    assert browser.site.throttle.wait("127.0.0.1") == 0
    assert browser.client.get("/status").status_code == 302


@pytest.mark.parametrize("method", ["post", "put", "delete", "patch"])
def test_a_state_changing_request_without_the_token_is_refused(
    web: WebFactory, events: pytest.LogCaptureFixture, method: str
) -> None:
    browser = web()
    browser.sign_in()
    response = getattr(browser.client, method)("/logout", data={"csrf_token": "forged"})
    assert response.status_code == 400
    fields = logged(events, Event.REQUEST_REJECTED)
    assert fields == {"reason": "csrf", "path": "/logout"}
    assert browser.client.get("/status").status_code == 200  # still signed in


def test_htmx_sends_the_token_as_a_header(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    headers = {"X-CSRF-Token": browser.token(), "HX-Request": "true"}
    assert browser.client.post("/logout", headers=headers).status_code == 302


def test_unknown_host_names_are_refused(web: WebFactory, events: pytest.LogCaptureFixture) -> None:
    browser = web()
    assert browser.client.get("/login", headers={"Host": "192.168.1.10:8080"}).status_code == 200
    refused = browser.client.get("/login", headers={"Host": "evil.example"})
    assert refused.status_code == 400
    assert logged(events, Event.REQUEST_REJECTED) == {
        "reason": "host",
        "path": "/login",
        "host": "evil.example",
    }
    listed = web({"WEB_ALLOWED_HOSTS": "nas.local, evil.example"})
    assert listed.client.get("/login", headers={"Host": "evil.example"}).status_code == 200


def test_every_response_carries_the_security_headers(web: WebFactory) -> None:
    browser = web()
    for response in (
        browser.client.get("/login"),
        browser.client.get("/static/app.css"),
        browser.client.get("/health"),
        browser.client.post("/logout"),
    ):
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "same-origin"
        assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"
        assert "Server" not in response.headers
        response.close()
    assert browser.client.get("/login").headers["Cache-Control"] == "no-store"


def test_the_session_cookie_is_http_only_and_same_site(web: WebFactory) -> None:
    browser = web()
    cookie = browser.sign_in().headers["Set-Cookie"]
    assert cookie.startswith("aquarium_session=")
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


def test_the_debugger_stays_off_and_errors_show_only_their_id(
    web: WebFactory, events: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLASK_DEBUG", "1")
    browser = web()
    assert browser.flask.debug is False
    browser.sign_in()

    def broken(**_: object) -> None:
        raise RuntimeError("secret detail")

    actions = dict(browser.site.app.actions)
    actions["status"] = broken
    browser.site.app = replace(browser.site.app, actions=actions)
    response = browser.client.get("/status")
    page = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "secret detail" not in page
    assert "Traceback" not in page
    error_id = str(logged(events, Event.UNEXPECTED_ERROR)["error_id"])
    assert f"error ID {error_id}" in page


def test_unknown_pages_and_wrong_methods_have_their_page(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    missing = browser.client.get("/no-such-page")
    assert missing.status_code == 404
    assert "This page does not exist." in missing.get_data(as_text=True)
    wrong_method = browser.client.get("/logout")
    assert wrong_method.status_code == 405
    assert set(wrong_method.headers["Allow"].split(", ")) == {"POST", "OPTIONS"}


def test_a_request_above_the_size_limit_is_refused(web: WebFactory) -> None:
    browser = web(max_request_bytes=100)
    response = browser.post("/login", {"password": "x" * 200})
    assert response.status_code == 413


def test_requests_are_logged_without_their_query_string(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    web().client.get("/login?token=secret-value")
    fields = logged(events, Event.WEB_REQUEST)
    assert fields["path"] == "/login"
    assert (fields["method"], fields["status"]) == ("GET", 200)
    assert isinstance(fields["ms"], int)
    assert "secret-value" not in events.text


def test_the_first_password_needs_the_code_from_the_log(web: WebFactory) -> None:
    browser = web(password=False)
    assert browser.client.get("/status").location == "/setup"
    assert browser.client.get("/login").location == "/setup"
    page = browser.text("/setup")
    assert 'name="code"' in page
    form = {"code": "WRONG-CODE", "password": PASSWORD, "repeat": PASSWORD}
    assert browser.post("/setup", form).status_code == 401
    browser.site.throttle.succeeded("127.0.0.1")
    mismatch = browser.post("/setup", {**form, "code": "abcd efgh", "repeat": "other"})
    assert (mismatch.status_code, _flashed(mismatch)) == (400, ["The two new passwords differ."])
    short = browser.post("/setup", {"code": CODE, "password": "short", "repeat": "short"})
    assert _flashed(short) == ["The password needs at least 8 characters."]
    done = browser.post("/setup", {**form, "code": "abcd-efgh"})
    assert done.location == "/status"
    assert browser.client.get("/status").status_code == 200
    assert browser.site.setup_code is None
    assert browser.client.get("/setup").location == "/login"


def test_in_terminal_mode_only_the_command_sets_the_first_password(web: WebFactory) -> None:
    browser = web(password=False, password_setup="terminal")
    page = browser.text("/setup")
    assert "edit password" in page
    assert "<form" not in page.split("</header>")[1]
    form = {"password": PASSWORD, "repeat": PASSWORD}
    assert browser.post("/setup", form).status_code == 200
    assert not (browser.site.app.paths.web / "password").exists()


def test_in_first_visit_mode_no_code_is_asked(web: WebFactory) -> None:
    browser = web(password=False, password_setup="first_visit")
    assert 'name="code"' not in browser.text("/setup")
    assert browser.post("/setup", {"password": PASSWORD, "repeat": PASSWORD}).location == "/status"


def test_settings_change_and_the_language_applies_at_once(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    browser.sign_in()
    page = browser.text("/settings")
    assert "<code>log.level</code>" in page
    assert '<option value="debug">debug</option>' in page
    saved = browser.post("/settings", {"key": "ui.language", "value": "de"}, follow_redirects=True)
    assert _flashed(saved) == ["Gespeichert: ui.language."]
    assert '<html lang="de">' in saved.get_data(as_text=True)
    assert logged(events, Event.SETTINGS_CHANGED)["key"] == "ui.language"
    level = browser.post("/settings", {"key": "log.level", "value": "debug"}, follow_redirects=True)
    assert _flashed(level) == [
        "Gespeichert: log.level. Sie wirkt nach einem Neustart des Containers."
    ]
    reset = browser.post("/settings", {"key": "log.level", "reset": "1"}, follow_redirects=True)
    assert "Gespeichert: log.level." in _flashed(reset)[0]
    wrong = browser.post("/settings", {"key": "log.level", "value": "loud"}, follow_redirects=True)
    assert "loud" in _flashed(wrong)[0]
    hidden = browser.post(
        "/settings", {"key": "log.file_count", "value": "3"}, follow_redirects=True
    )
    assert "log.file_count" in _flashed(hidden)[0]


def test_a_setting_from_the_environment_cannot_be_changed_on_the_page(web: WebFactory) -> None:
    browser = web({"LOG_LEVEL": "error"})
    browser.sign_in()
    page = browser.text("/settings")
    field = page.split("<code>log.level</code>")[1].split("</form>")[0]
    assert "disabled" in field
    assert "An environment variable sets it" in field


def test_changing_the_password_signs_out_other_browsers(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    other = Web(browser.site, browser.flask, browser.flask.test_client())
    other.sign_in()
    wrong = browser.post(
        "/settings/password",
        {"current": "wrong", "password": "a new password", "repeat": "a new password"},
        follow_redirects=True,
    )
    assert _flashed(wrong) == ["The current password is wrong."]
    form = {"current": PASSWORD, "password": "a new password", "repeat": "a new password"}
    waiting = browser.post("/settings/password", form, follow_redirects=True)
    assert _flashed(waiting) == ["Too many failed attempts. Try again in 1 s."]
    assert browser.client.get("/status").status_code == 200  # nothing changed
    browser.site.throttle.succeeded("127.0.0.1")
    changed = browser.post("/settings/password", form, follow_redirects=True)
    assert _flashed(changed)[0].startswith("Password saved.")
    assert browser.client.get("/status").status_code == 200
    assert other.client.get("/status").status_code == 302
    assert other.sign_in("a new password").status_code == 302


def test_edit_password_asks_twice_and_stores_only_a_hash(
    cli: Callable[..., Run], paths: AppPaths
) -> None:
    run = cli("edit", "password", stdin=Answer("long enough\nlong enough\n"))
    assert run.code == ExitCode.SUCCESS, run.stderr
    assert "New password: New password (again): " in run.stderr
    assert run.stdout.startswith("Password saved.")
    stored = (paths.data / "web" / "password").read_text(encoding="utf-8")
    assert "long enough" not in stored


@pytest.mark.parametrize(
    ("stdin", "code", "message"),
    [
        (lambda: Answer("long enough\nother words\n"), ExitCode.USAGE, "the two entries differ"),
        (lambda: Answer(""), ExitCode.USAGE, "nothing was entered"),
        (lambda: "", ExitCode.USAGE, "nothing was entered"),
        (lambda: "short\n", ExitCode.INPUT, "at least 8 characters"),
    ],
)
def test_edit_password_refuses_what_it_cannot_store(
    cli: Callable[..., Run], paths: AppPaths, stdin: Callable[[], Any], code: ExitCode, message: str
) -> None:
    """Each run gets fresh input: a stream read once stays empty (mutmut repeats the tests)."""
    run = cli("edit", "password", stdin=stdin())
    assert run.code == code
    assert message in run.stderr
    assert not (paths.data / "web" / "password").exists()


def test_edit_password_reads_one_line_without_a_terminal(
    cli: Callable[..., Run], paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    assert cli("edit", "password", "--dry-run", stdin="long enough\n").code == ExitCode.SUCCESS
    assert not (paths.data / "web" / "password").exists()
    run = cli("edit", "password", "--json", stdin="long enough\n")
    assert json.loads(run.stdout) == {"schema_version": 1, "changed": True}
    started = [record for record in events.records if record.msg is Event.RUN_STARTED]
    assert len(started) == 2
    assert not [record for record in started if hasattr(record, "arg_password")]
    assert "long enough" not in events.text


def test_edit_password_takes_no_password_on_the_command_line(cli: Callable[..., Run]) -> None:
    assert cli("edit", "password", "secret words").code == ExitCode.USAGE
    assert cli("edit", "password", "--password", "secret words").code == ExitCode.USAGE
    help_text = cli("edit", "password", "--help").stdout
    assert "Usage: aquarium edit password\n" in help_text
    assert "(password)" in help_text


def test_the_status_page_shows_recent_warnings_with_their_error_id(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    browser.site.recent.handle(
        logging.makeLogRecord(
            {
                "msg": Event.BACKUP_FAILED,
                "levelno": logging.ERROR,
                "levelname": "ERROR",
                "error_id": "E-1A2B",
                "reason": "scheduled",
            }
        )
    )
    page = browser.text("/status")
    assert "<code>backup_failed</code>" in page
    assert "E-1A2B" in page
    assert "<code>reason=scheduled</code>" in page


def test_while_a_restore_runs_every_page_is_a_maintenance_page(
    web: WebFactory, paths: AppPaths
) -> None:
    browser = web()
    browser.sign_in()
    (paths.data / "locks").mkdir(exist_ok=True)
    (paths.data / "locks" / "maintenance").write_text("1\n", encoding="utf-8")
    assert browser.client.get("/status").status_code == 200  # a flag without its restore
    with locks.held(paths.data / "locks" / locks.DATA):
        response = browser.client.get("/status")
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"
    assert '<meta http-equiv="refresh" content="5">' in response.get_data(as_text=True)
    assert browser.client.get("/health").status_code == 200
    static = browser.client.get("/static/app.css")
    assert static.status_code == 200
    static.close()


# aquarium:begin block backup
def test_the_backup_page_makes_verifies_and_restores_backups(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    assert "There are no backups in" in browser.text("/backup")
    assert browser.post("/backup").location == "/backup"
    browser.wait("backup")
    page = browser.text("/backup")
    name = re.findall(r"Created (\S+\.tar\.gz): ", page)[0]
    assert f"<td>{name}</td>" in page
    assert name in browser.text("/status")
    browser.post("/backup/verify", {"name": name})
    browser.wait("backup")
    assert f"{name} is sound" in browser.text("/backup/state")
    preview = browser.text(f"/backup/restore?name={name}")
    assert "It brings back" in preview
    unconfirmed = browser.post("/backup/restore", {"name": name})
    assert unconfirmed.location.startswith("/backup/restore?name=")
    browser.post("/backup/restore", {"name": name, "confirm": "yes"})
    browser.wait("backup")
    state = browser.text("/backup/state")
    assert f"Restored {name}" in state
    assert "Restart the container" in state


def test_a_restore_of_an_unknown_backup_names_the_error(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    response = browser.client.get("/backup/restore?name=../etc", follow_redirects=True)
    assert "There is no backup" in _flashed(response)[0]


def test_only_one_backup_operation_runs_at_a_time(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    browser.site.background.start("backup", "backup", lambda: time.sleep(0.3))
    busy = browser.post("/backup", follow_redirects=True)
    assert _flashed(busy) == ["Another backup operation is running; wait until it ends."]
    assert 'hx-trigger="every 2s"' in busy.get_data(as_text=True)
    browser.wait("backup")


# aquarium:end block backup
# aquarium:begin block example
def test_an_interrupted_job_is_offered_and_continues_in_the_background(
    web: WebFactory, paths: AppPaths, cli: Callable[..., Run]
) -> None:
    folder = paths.data / "photos"
    folder.mkdir()
    (folder / "a.jpg").write_bytes(b"a")
    assert cli("run", "checksum", str(folder), "--yes").code == ExitCode.SUCCESS
    browser = web()
    with closing(sqlite3.connect(paths.data / "user.sqlite")) as connection, connection:
        connection.execute("UPDATE job SET status = 'running'")
        connection.execute("UPDATE job_item SET state = 'pending'")
    browser.sign_in()
    page = browser.text("/status")
    assert "Interrupted jobs" in page
    assert "Job 1: checksum" in page
    assert browser.post("/jobs/1/resume").location == "/status"
    browser.wait("job-1")
    assert "Interrupted jobs" not in browser.text("/status")
    assert "No job is running." in browser.text("/status/jobs")
    stopped = browser.post("/jobs/1/stop", follow_redirects=True)
    assert "is not running" in _flashed(stopped)[0]
    again = browser.post("/jobs/1/resume", follow_redirects=True)
    assert _flashed(again) == ["Job 1 is not interrupted; only interrupted jobs can be continued."]


# aquarium:end block example
# aquarium:begin block jobs
def test_the_job_routes_bring_every_error_to_the_page(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    browser.sign_in()
    with closing(sqlite3.connect(paths.data / "user.sqlite")) as connection, connection:
        connection.execute(
            "INSERT INTO job (task, arguments, status, created, updated)"
            " VALUES ('gone', '{}', 'running', '2026-10-23T10:00:00', '2026-10-23T10:00:00')"
        )
    assert "Interrupted jobs" in browser.text("/status")
    resumed = browser.post("/jobs/1/resume", follow_redirects=True)
    assert "belongs to the task gone" in _flashed(resumed)[0]
    assert browser.site.background.running("job-1") is None
    missing = browser.post("/jobs/9/resume", follow_redirects=True)
    assert "There is no job 9." in _flashed(missing)[0]
    assert "There is no job 9." in _flashed(browser.post("/jobs/9/stop", follow_redirects=True))[0]
    assert "No job is running." in browser.text("/status/jobs")


# aquarium:end block jobs


def test_the_setup_is_open_until_the_password_is_set(web: WebFactory) -> None:
    browser = web(password=False)
    interface = FlaskInterface(browser.flask.extensions["aquarium.password"])
    assert interface.needs_setup()
    browser.site.app.actions["edit_password"](password=PASSWORD)
    assert not interface.needs_setup()


def test_the_theme_is_served_without_login_and_cached(web: WebFactory) -> None:
    browser = web()
    response = browser.client.get("/theme.css")
    assert response.status_code == 200
    assert response.mimetype == "text/css"
    assert response.headers["Cache-Control"] == "max-age=3600"
    assert "--color-text: #1b1f24;" in response.get_data(as_text=True)
    browser.site.parts = replace(browser.site.parts, maintenance=lambda: True)
    assert browser.client.get("/theme.css").status_code == 200


def test_the_style_guide_exists_only_in_development_mode(web: WebFactory, tmp_path: Path) -> None:
    browser = web()
    browser.sign_in()
    assert "--color-focus" in browser.text("/styleguide")
    paths = browser.site.app.paths
    image = AppPaths(tmp_path / "app", paths.data, paths.backups, paths.secrets)
    browser.site.app = replace(browser.site.app, paths=image)
    assert browser.client.get("/styleguide").status_code == 404


# aquarium:begin block vue
def _props(page: str, attribute: str) -> dict[str, Any]:
    """The props a page hands to a Vue component, from `data-props` after the attribute."""
    found = re.search(attribute + r' data-props="([^"]*)"', page)
    assert found, attribute
    props: dict[str, Any] = json.loads(html.unescape(found[1]))
    return props


def _backup_failed() -> logging.LogRecord:
    return logging.makeLogRecord(
        {
            "msg": Event.BACKUP_FAILED,
            "levelno": logging.ERROR,
            "levelname": "ERROR",
            "error_id": "E-1A2B",
            "reason": "scheduled",
        }
    )


def test_the_events_island_reads_the_events_as_json_behind_the_login(web: WebFactory) -> None:
    browser = web()
    assert browser.client.get("/api/events").status_code == 302
    browser.sign_in()
    browser.site.recent.handle(_backup_failed())
    response = browser.client.get("/api/events")
    assert response.headers["Cache-Control"] == "no-store"
    (event,) = response.get_json()["events"]
    assert event == {
        "time": event["time"],
        "level": "error",
        "event": "backup_failed",
        "error_id": "E-1A2B",
        "details": ["reason=scheduled"],
    }
    status = browser.text("/status")
    props = _props(status, 'data-island="events"')
    assert props["source"] == "/api/events"
    assert props["texts"]["vue.events.shown"] == "{shown} of {total} events shown"
    assert props["texts"]["web.status.time"] == "Time"
    # The server's table stays until the island replaces it.
    assert "<code>backup_failed</code>" in status


# aquarium:end block vue
# aquarium:begin block vue-app
def test_every_address_of_the_app_answers_with_its_page_behind_the_login(web: WebFactory) -> None:
    browser = web()
    assert browser.client.get("/app/").status_code == 302
    browser.sign_in()
    for path in ("/app/", "/app/events", "/app/no/such/view"):
        page = browser.text(path)
        props = _props(page, "data-vue-app")
        assert (props["base"], props["source"]) == ("/app/", "/api/events")
        assert props["texts"]["vue.app.overview"] == "Overview"
        assert 'aria-current="page">App</a>' in page


# aquarium:end block vue-app
