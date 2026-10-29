"""The Django interface through the wired program (UI-04, SEC-08).

Each test drives the application as a browser would: Django's test client, with the CSRF check
on, against temporary volumes and a Django database of its own.
"""

import json
import logging
import re
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions
from app.entrypoints.jobs import store_events
from app.entrypoints.web import startup
from app.entrypoints.web.assets import DEV_SERVER_HEADER, Assets
from app.entrypoints.web.interface import DjangoInterface
from app.kernel.errors import NotAllowedError, UnsupportedVersionError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.requester import Requester
from app.modules.accounts import AccountReport
from conftest import Run, logged
from web_client import CODE, PASSWORD, WebFactory, account_model

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response


def _messages(response: Response) -> list[str]:
    return re.findall(r'<p class="message \w+">(.*?)</p>', response.content.decode())


def _errors(response: Response) -> list[str]:
    """The errors a sign-in form shows (form_messages.html)."""
    return re.findall(
        r'<div class="alert alert-danger mb-0" role="alert">(.*?)</div>', response.text
    )


def test_health_answers_without_login_and_any_host_and_is_not_logged(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    response = browser.client.get("/health", HTTP_HOST="app")
    assert (response.status_code, response.content) == (200, b"healthy\n")
    assert not [record for record in events.records if record.msg is Event.WEB_REQUEST]


def test_health_reports_an_unwritable_data_volume(
    web: WebFactory, paths: AppPaths, capfd: pytest.CaptureFixture[str]
) -> None:
    browser = web()
    paths.data.chmod(0o500)
    try:
        response = browser.client.get("/health")
        store_events()
    finally:
        paths.data.chmod(0o700)
    assert (response.status_code, response.content) == (503, b"unhealthy\n")
    # The event of the failed check cannot be stored either; that goes to stderr, never an error.
    assert "event=event_table_failed" in capfd.readouterr().err


def test_llms_txt_needs_no_login(web: WebFactory) -> None:
    response = web().client.get("/llms.txt")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    assert "`aquarium manage [<arguments> ...]`" in response.content.decode()


def test_every_page_needs_the_login(web: WebFactory) -> None:
    browser = web()
    for path in ("/", "/status", "/settings", "/backup", "/status/jobs"):
        response = browser.client.get(path)
        assert response.status_code == 302, path
        assert response["Location"] == "/login?next=" + quote(path, safe=""), path
    htmx = browser.client.get("/status/jobs", HTTP_HX_REQUEST="true")
    assert (htmx.status_code, htmx["HX-Redirect"]) == (204, "/login")
    assert browser.client.get("/no-such-page")["Location"] == "/login?next=%2Fno-such-page"
    assert browser.client.head("/health").status_code == 200
    assert browser.client.head("/llms.txt").status_code == 200


def test_signing_in_opens_the_pages_and_signing_out_closes_them(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    response = browser.sign_in()
    assert (response.status_code, response["Location"]) == (302, "/app/")
    assert logged(events, Event.LOGIN_SUCCEEDED) == {"client": "127.0.0.1", "user": "anna"}
    assert browser.client.get("/login")["Location"] == "/app/"
    assert browser.client.get("/")["Location"] == "/app/"
    status = browser.text("/status")
    assert "<h1>Status</h1>" in status
    assert "Version 1.0.0" in status
    assert "Signed in as anna" in status
    assert browser.post("/logout")["Location"] == "/login"
    assert "You are signed out." in browser.text("/login")
    assert browser.client.get("/status").status_code == 302


def test_a_wrong_password_is_refused_and_the_next_attempt_waits(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    wrong = browser.sign_in(password="wrong password")
    assert wrong.status_code == 401
    assert _errors(wrong) == ["Wrong user name or password."]
    assert 'value="anna"' in wrong.text  # the name stays, the password not
    assert logged(events, Event.LOGIN_FAILED) == {"client": "127.0.0.1", "form": "login"}
    waiting = browser.sign_in()
    assert waiting.status_code == 429
    assert 'value="anna"' in waiting.text
    assert 'data-countdown="1"' in waiting.text
    assert "Too many failed attempts. Try again in 1 s." in waiting.text
    assert 'data-text="Too many failed attempts. Try again in {seconds} s."' in waiting.text
    browser.site.throttle.succeeded("127.0.0.1")
    assert browser.sign_in().status_code == 302


def test_the_login_leads_back_to_the_page_that_asked_for_it(web: WebFactory) -> None:
    """UI-03: `next` only to an address of this program, never back to the sign-in."""
    browser = web()
    asked = browser.client.get("/settings")
    assert 'name="next" value="/settings"' in browser.client.get(asked["Location"]).text
    form = {"username": "anna", "password": PASSWORD}
    assert browser.post("/login", {**form, "next": "/settings"})["Location"] == "/settings"
    for unsafe in ("//evil.example/x", "https://evil.example/", "/login", "/logout", "settings"):
        other = browser.browser()
        assert other.post("/login", {**form, "next": unsafe})["Location"] == "/app/", unsafe


def test_with_htmx_the_sign_in_answers_with_its_part_or_the_way_into_the_app(
    web: WebFactory,
) -> None:
    browser = web()
    htmx = {"HTTP_HX_REQUEST": "true"}
    wrong = browser.post("/login", {"username": "anna", "password": "wrong"}, **htmx)
    assert wrong.status_code == 401
    assert '<div id="sign-in">' in wrong.text
    assert "<html" not in wrong.text
    assert _errors(wrong) == ["Wrong user name or password."]
    browser.site.throttle.succeeded("127.0.0.1")
    right = browser.post("/login", {"username": "anna", "password": PASSWORD}, **htmx)
    assert (right.status_code, right["HX-Redirect"]) == (204, "/app/")


def test_an_error_page_replaces_the_whole_page_also_for_htmx(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    refused = browser.client.post(
        "/logout", {"csrfmiddlewaretoken": "forged"}, HTTP_HX_REQUEST="true"
    )
    assert refused.status_code == 400
    headers = (refused["HX-Retarget"], refused["HX-Reselect"], refused["HX-Reswap"])
    assert headers == ("#page", "#page", "outerHTML")
    assert '<div id="page">' in refused.text


def test_a_state_changing_request_without_the_token_is_refused(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    browser.sign_in()
    response = browser.client.post("/logout", {"csrfmiddlewaretoken": "forged"})
    assert response.status_code == 400
    assert logged(events, Event.REQUEST_REJECTED) == {"reason": "csrf", "path": "/logout"}
    assert browser.client.get("/status").status_code == 200  # still signed in


def test_htmx_sends_the_token_as_a_header(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    assert 'hx-headers=\'{"X-CSRFToken": "' in browser.text("/status")
    response = browser.client.post("/logout", HTTP_X_CSRFTOKEN=browser.token())
    assert response.status_code == 302


def test_unknown_host_names_are_refused(web: WebFactory, events: pytest.LogCaptureFixture) -> None:
    browser = web()
    assert browser.client.get("/login", HTTP_HOST="192.168.1.10:8080").status_code == 200
    refused = browser.client.get("/login", HTTP_HOST="evil.example")
    assert refused.status_code == 400
    assert "The request was refused." in refused.content.decode()
    assert logged(events, Event.REQUEST_REJECTED) == {
        "reason": "host",
        "path": "/login",
        "host": "evil.example",
    }
    listed = web({"WEB_ALLOWED_HOSTS": "nas.local, evil.example"}, accounts=())
    assert listed.client.get("/login", HTTP_HOST="evil.example").status_code == 200


def test_the_login_works_behind_a_reverse_proxy_with_https(web: WebFactory) -> None:
    browser = web({"WEB_ALLOWED_HOSTS": "nas.local"})
    signed_in = browser.post(
        "/login",
        {"username": "anna", "password": PASSWORD},
        HTTP_HOST="nas.local",
        HTTP_ORIGIN="https://nas.local",
    )
    assert signed_in.status_code == 302
    forged = browser.post("/logout", HTTP_HOST="nas.local", HTTP_ORIGIN="https://evil.example")
    assert forged.status_code == 400


def test_every_page_carries_the_security_headers(web: WebFactory) -> None:
    browser = web()
    login, logout = browser.client.get("/login"), browser.client.post("/logout")
    refused_host = browser.client.get("/login", HTTP_HOST="evil.example")
    browser.site.parts = replace(browser.site.parts, maintenance=lambda: True)
    maintenance = browser.client.get("/login")
    browser.site.parts = replace(browser.site.parts, maintenance=lambda: False)
    assert (refused_host.status_code, maintenance.status_code) == (400, 503)
    for response in (login, logout, refused_host, maintenance):
        assert response["X-Content-Type-Options"] == "nosniff"
        assert response["X-Frame-Options"] == "DENY"
        assert response["Referrer-Policy"] == "same-origin"
        assert response["Cross-Origin-Opener-Policy"] == "same-origin"
        policy = response["Content-Security-Policy"]
        assert "default-src 'self'" in policy
        assert "frame-ancestors 'none'" in policy
        assert "unsafe" not in policy
        assert response["Cache-Control"] == "no-store"
    static = browser.client.get("/static/vendor/htmx.min.js")
    assert static.status_code == 200
    assert static["X-Content-Type-Options"] == "nosniff"
    assert "no-store" not in static.get("Cache-Control", "")
    static.close()


def test_the_session_cookie_is_http_only_and_same_site_and_the_debug_mode_off(
    web: WebFactory,
) -> None:
    from django.conf import settings  # noqa: PLC0415 - Django's settings, set up by the fixture

    browser = web()
    browser.sign_in()
    cookie = browser.client.cookies["aquarium_session"]
    assert cookie["httponly"] is True
    assert cookie["samesite"] == "Lax"
    assert settings.DEBUG is False


def test_errors_show_only_their_id(web: WebFactory, events: pytest.LogCaptureFixture) -> None:
    browser = web()
    browser.sign_in()

    def broken(**_: object) -> None:
        raise RuntimeError("secret detail")

    actions = dict(browser.site.app.actions)
    actions["status"] = broken
    browser.site.app = replace(browser.site.app, actions=actions)
    response = browser.client.get("/status")
    page = response.content.decode()
    assert response.status_code == 500
    assert "secret detail" not in page
    assert "Traceback" not in page
    error_id = str(logged(events, Event.UNEXPECTED_ERROR)["error_id"])
    assert f'<code id="error-id">{error_id}</code>' in page
    assert 'data-copy="#error-id"' in page
    assert 'href="/app/"' in page  # back to the app


def test_unknown_pages_and_wrong_methods_have_their_answer(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    missing = browser.client.get("/no-such-page")
    assert missing.status_code == 404
    assert "This page does not exist." in missing.content.decode()
    wrong_method = browser.client.get("/logout")
    assert wrong_method.status_code == 405
    assert wrong_method["Allow"] == "POST"
    assert "This action is not possible here." in wrong_method.content.decode()


def test_a_request_above_the_size_limit_is_refused(web: WebFactory) -> None:
    browser = web(max_request_bytes=100)
    response = browser.post("/login", {"username": "anna", "password": "x" * 200})
    assert response.status_code == 400


def test_requests_are_logged_without_their_query_string(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    web().client.get("/login?token=secret-value")
    fields = logged(events, Event.WEB_REQUEST)
    assert fields["path"] == "/login"
    assert (fields["method"], fields["status"]) == ("GET", 200)
    assert isinstance(fields["ms"], int)
    assert "secret-value" not in events.text


def test_during_a_restore_every_page_is_the_maintenance_page(web: WebFactory) -> None:
    browser = web()
    browser.site.parts = replace(browser.site.parts, maintenance=lambda: True)
    response = browser.client.get("/login")
    assert response.status_code == 503
    assert response["Retry-After"] == "5"
    assert "A backup is being restored." in response.content.decode()
    static = browser.client.get("/static/vendor/htmx.min.js")
    assert static.status_code == 200
    static.close()


def test_the_maintenance_page_asks_health_until_the_restore_is_done(web: WebFactory) -> None:
    """UI-03: htmx polls `/health`; its answer reloads the page once the restore is over."""
    browser = web()
    restoring = [True]
    browser.site.parts = replace(browser.site.parts, maintenance=lambda: restoring[0])
    page = browser.client.get("/settings")
    assert 'hx-get="/health" hx-trigger="every 5s" hx-swap="none"' in page.text
    part = browser.client.get("/status/jobs", HTTP_HX_REQUEST="true")
    assert (part.status_code, part["HX-Retarget"]) == (503, "#page")
    assert "HX-Refresh" not in browser.client.get("/health", HTTP_HX_REQUEST="true")
    restoring[0] = False
    assert browser.client.get("/health", HTTP_HX_REQUEST="true")["HX-Refresh"] == "true"
    assert "HX-Refresh" not in browser.client.get("/health")  # proxies get plain text


def test_the_first_account_needs_the_code_from_the_log(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web(accounts=())
    assert browser.client.get("/status")["Location"] == "/setup"
    assert browser.client.get("/login")["Location"] == "/setup"
    page = browser.text("/setup")
    assert 'name="code"' in page
    form = {"code": "WRONG-CODE", "username": "anna", "password": PASSWORD, "repeat": PASSWORD}
    assert browser.post("/setup", form).status_code == 401
    browser.site.throttle.succeeded("127.0.0.1")
    mismatch = browser.post("/setup", {**form, "code": CODE, "repeat": "other"})
    assert (mismatch.status_code, _errors(mismatch)) == (400, ["The two new passwords differ."])
    weak = browser.post("/setup", {**form, "code": CODE, "password": "123", "repeat": "123"})
    assert weak.status_code == 400
    assert len(_errors(weak)) == 3  # too short, too common, only digits: Django's own texts
    nameless = browser.post("/setup", {**form, "code": CODE, "username": " "})
    assert nameless.status_code == 400
    done = browser.post("/setup", {**form, "code": "abcd efgh"})
    assert done["Location"] == "/app/"
    assert browser.client.get("/status").status_code == 200
    assert browser.site.setup_code is None
    assert browser.client.get("/setup")["Location"] == "/login"
    account = account_model().objects.get()
    assert (account.username, account.is_staff, account.is_superuser) == ("anna", True, True)
    assert logged(events, Event.ACCOUNT_CREATED) == {"user": "anna", "staff": True}


def test_with_htmx_the_setup_asks_for_the_code_first(web: WebFactory) -> None:
    browser = web(accounts=())
    htmx = {"HTTP_HX_REQUEST": "true"}
    wrong = browser.post("/setup", {"step": "code", "code": "WRONG-CODE"}, **htmx)
    assert wrong.status_code == 401
    assert ('<div id="setup">' in wrong.text, "<html" in wrong.text) == (True, False)
    assert _errors(wrong) == [
        "Wrong one-time code. It is in the container log and changes with every start."
    ]
    browser.site.throttle.succeeded("127.0.0.1")
    right = browser.post("/setup", {"step": "code", "code": CODE}, **htmx)
    assert right.status_code == 200
    assert f'<input type="hidden" name="code" value="{CODE}">' in right.text
    assert 'name="password"' in right.text
    form = {"code": CODE, "username": "anna", "password": PASSWORD, "repeat": PASSWORD}
    done = browser.post("/setup", {"step": "account", **form}, **htmx)
    assert (done.status_code, done["HX-Redirect"]) == (204, "/app/")


def test_the_password_rules_show_while_the_password_is_typed(web: WebFactory) -> None:
    browser = web(accounts=())

    def check(password: str, repeat: str = "") -> Response:
        form = {"username": "anna", "password": password, "repeat": repeat}
        return browser.post("/setup/check", form, HTTP_HX_REQUEST="true")

    empty = check("")
    assert (empty.status_code, "<li>" in empty.text) == (200, False)
    assert "At least 8 characters" in empty.text
    assert check("123").text.count("<li>") == 3  # Django's own texts
    good = check(PASSWORD, "other")
    assert "The password meets the rules." in good.text
    assert "The two new passwords differ." in good.text
    account_model().objects.create_user("anna", password=PASSWORD)
    assert check(PASSWORD).status_code == 404


def test_in_terminal_mode_nothing_checks_passwords_in_the_browser(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="terminal")
    form = {"username": "anna", "password": PASSWORD}
    assert browser.post("/setup/check", form).status_code == 404


def test_in_terminal_mode_only_the_command_creates_the_first_account(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="terminal")
    page = browser.text("/setup")
    assert "aquarium new user &lt;name&gt; --admin" in page
    assert "<form" not in page
    form = {"username": "anna", "password": PASSWORD, "repeat": PASSWORD}
    assert browser.post("/setup", form).status_code == 200
    assert not account_model().objects.exists()


def test_in_first_visit_mode_no_code_is_asked(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="first_visit")
    assert 'name="code"' not in browser.text("/setup")
    form = {"username": "anna", "password": PASSWORD, "repeat": PASSWORD}
    assert browser.post("/setup", form)["Location"] == "/app/"


def test_a_second_setup_finds_the_first_account_and_goes_to_the_login(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="first_visit")
    other = browser.browser()
    browser.text("/setup")
    form = {"username": "anna", "password": PASSWORD, "repeat": PASSWORD}
    assert other.post("/setup", {**form, "username": "ben"})["Location"] == "/app/"
    assert browser.post("/setup", form)["Location"] == "/login"
    assert [account.username for account in account_model().objects.all()] == ["ben"]


def test_administrators_change_settings_and_the_language_applies_at_once(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    browser.sign_in()
    page = browser.text("/settings")
    assert "<code>log.level</code>" in page
    assert '<option value="debug">debug</option>' in page
    saved = browser.post("/settings", {"key": "ui.language", "value": "de"}, follow=True)
    assert _messages(saved) == ["Gespeichert: ui.language."]
    assert '<html lang="de">' in saved.content.decode()
    assert logged(events, Event.SETTINGS_CHANGED)["key"] == "ui.language"
    level = browser.post("/settings", {"key": "log.level", "value": "debug"}, follow=True)
    assert _messages(level) == [
        "Gespeichert: log.level. Sie wirkt nach einem Neustart des Containers."
    ]
    reset = browser.post("/settings", {"key": "log.level", "reset": "1"}, follow=True)
    assert "Gespeichert: log.level." in _messages(reset)[0]
    wrong = browser.post("/settings", {"key": "log.level", "value": "loud"}, follow=True)
    assert "loud" in _messages(wrong)[0]


def test_other_accounts_see_the_status_and_change_only_their_password(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    status = browser.text("/status")
    assert 'href="/backup"' not in status
    assert 'href="/admin/"' not in status
    settings = browser.text("/settings")
    assert "Only administrators change these settings." in settings
    assert "<code>log.level</code>" not in settings
    assert browser.post("/settings", {"key": "log.level", "value": "debug"}).status_code == 403
    assert browser.client.get("/backup").status_code == 403
    assert browser.post("/backup").status_code == 403
    assert browser.post("/jobs/1/stop").status_code == 403
    assert "events-title" not in status  # client addresses and account names: administrators only
    assert browser.client.get("/admin/").status_code == 404


def test_changing_the_password_signs_out_the_other_browsers_only(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    other = browser.browser()
    browser.sign_in()
    other.sign_in()
    form = {"current": "wrong", "password": "a new long phrase", "repeat": "a new long phrase"}
    wrong = browser.post("/settings/password", form, follow=True)
    assert _messages(wrong) == ["The current password is wrong."]
    browser.site.throttle.succeeded("127.0.0.1")
    done = browser.post("/settings/password", {**form, "current": PASSWORD}, follow=True)
    assert _messages(done) == [
        "Password saved. Other browsers signed in to this account are signed out."
    ]
    assert logged(events, Event.PASSWORD_CHANGED) == {"user": "anna", "signed_out": 1}
    assert browser.client.get("/status").status_code == 200
    assert other.client.get("/status").status_code == 302
    assert other.sign_in(password="a new long phrase").status_code == 302


def test_an_administrator_without_superuser_manages_the_accounts(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    account_model().objects.create_user("cara", password=PASSWORD, is_staff=True)
    cara = Requester("cara", admin=True)
    report = browser.site.call(
        AccountReport,
        "edit_password",
        "another long phrase",
        "anna",
        requester=cara,
        confirmed=True,
    )
    assert (report.name, report.changed) == ("anna", True)
    assert logged(events, Event.PASSWORD_CHANGED) == {"user": "anna", "signed_out": 0}


def test_an_account_command_needs_a_fresh_confirmation(web: WebFactory) -> None:
    """SEC-09: in the web interface the account confirms its own password first."""
    browser = web()
    anna = Requester("anna", admin=True)
    with pytest.raises(NotAllowedError) as refused:
        browser.site.call(AccountReport, "edit_password", "another long phrase", requester=anna)
    assert refused.value.message_key == "reauthentication_needed"
    preview = browser.site.call(
        AccountReport, "edit_password", "another long phrase", requester=anna, dry_run=True
    )
    assert not preview.changed


def test_the_status_page_shows_jobs_and_asks_for_the_interrupted_ones(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    status = browser.text("/status")
    assert "No job is running." in status
    assert "<code>account_created</code>" in status  # kept in the event table (LOG-09)
    part = browser.text("/status/jobs")
    assert part.lstrip().startswith('<section id="jobs"')
    missing = browser.post("/jobs/99/stop", follow=True)
    assert "99" in _messages(missing)[0]
    resumed = browser.post("/jobs/99/resume", follow=True)
    assert "There is no job 99." in _messages(resumed)[0]


def test_a_backup_is_made_verified_and_restored_after_the_confirmation(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    assert "Back up now" in browser.text("/backup")
    browser.post("/backup")
    browser.wait()
    page = browser.text("/backup")
    (name,) = re.findall(r"<td>(aquarium-[^<]+)</td>", page)
    assert f"Created {name}" in browser.text("/backup/state")
    account_model().objects.create_user("later", password=PASSWORD)  # not in the backup
    browser.post("/backup/verify", {"name": name})
    browser.wait()
    assert "is sound" in browser.text("/backup")
    preview = browser.text(f"/backup/restore?name={name}")
    assert 'name="confirm"' in preview
    unconfirmed = browser.post("/backup/restore", {"name": name}, follow=True)
    assert _messages(unconfirmed) == ["Confirm the restore first."]
    browser.post("/backup/restore", {"name": name, "confirm": "yes"})
    browser.wait()
    assert "Sign in with an account the backup holds." in browser.text("/backup")
    # Django closes its connection after each request of the server; the next one opens the
    # restored file. Django's test client keeps it open, so the test closes it.
    from django.db import connections  # noqa: PLC0415 - after setup

    connections.close_all()
    assert not account_model().objects.filter(username="later").exists()
    unknown = browser.client.get("/backup/restore?name=none.tar.gz", follow=True)
    assert _messages(unknown)


def test_pending_migrations_of_a_database_with_data_run_after_a_backup(
    web: WebFactory, events: pytest.LogCaptureFixture, paths: AppPaths
) -> None:
    from django.core.management import call_command  # noqa: PLC0415 - after setup

    browser = web()
    asked: list[str] = []
    startup.prepare(browser.site.app, "key", lambda: asked.append("up to date"))
    assert asked == []  # nothing pending: no backup
    call_command("migrate", "sessions", "zero", verbosity=0)
    backups = set(paths.backups.iterdir())
    startup.prepare(browser.site.app, "key", browser.site.app.actions["backup"])
    assert len(set(paths.backups.iterdir()) - backups) == 1
    migrations = [record for record in events.records if record.msg is Event.WEB_MIGRATION_APPLIED]
    assert [getattr(record, "migration", None) for record in migrations][-1] == (
        "sessions.0001_initial"
    )


def test_a_fresh_database_is_migrated_without_a_backup(paths: AppPaths) -> None:
    app = Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))
    asked: list[str] = []
    startup.prepare(app, "key", lambda: asked.append("fresh"))
    assert asked == []
    assert paths.web_db.exists()


def test_a_browser_that_was_too_slow_for_the_first_account_goes_to_the_login(
    web: WebFactory,
) -> None:
    web()  # with its account
    from app.entrypoints.web import sign_in  # noqa: PLC0415 - after setup

    assert sign_in._save_first(account_model()(username="second")) is False
    assert not account_model().objects.filter(username="second").exists()


def test_manage_refuses_djangos_own_server(cli: Callable[..., Run]) -> None:
    refused = cli("manage", "runserver")
    assert refused.code == ExitCode.USAGE
    assert "would start Django's own server" in refused.stderr


def test_a_database_from_a_newer_version_is_refused(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    with closing(sqlite3.connect(paths.web_db)) as connection, connection:
        connection.execute(
            "INSERT INTO django_migrations (app, name, applied) VALUES ('web', '9999_later', '')"
        )
    with pytest.raises(UnsupportedVersionError) as refused:
        startup.prepare(browser.site.app, "key", None)
    assert refused.value.params["migrations"] == "web.9999_later"
    warned = startup.prepare(browser.site.app, "key", None, refuse_newer=False)
    assert warned is not None
    assert warned.params == refused.value.params


def test_the_tables_of_djangos_former_admin_are_removed(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    with closing(sqlite3.connect(paths.web_db)) as connection, connection:
        connection.execute("CREATE TABLE django_admin_log (id INTEGER PRIMARY KEY)")
        connection.execute(
            "INSERT INTO django_migrations (app, name, applied) VALUES ('admin', '0001', '')"
        )
    backups: list[str] = []
    assert startup.prepare(browser.site.app, "key", lambda: backups.append("made")) is None
    assert backups == ["made"]
    with closing(sqlite3.connect(paths.web_db)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
        admin = connection.execute("SELECT * FROM django_migrations WHERE app = 'admin'").fetchall()
    assert "django_admin_log" not in tables
    assert admin == []


def test_manage_runs_djangos_commands_with_the_words_after_it(
    cli: Callable[..., Run], paths: AppPaths
) -> None:
    shown = cli("manage", "showmigrations", "web")
    assert shown.code == 0, shown.stderr
    assert "[X] 0002_sign_in_protection" in shown.stdout
    assert paths.web_db.exists()
    helped = cli("manage", "migrate", "--help")
    assert (helped.code, "--noinput" in helped.stdout) == (0, True)
    for refused in ("createsuperuser", "changepassword", "no-such-command"):
        assert cli("manage", refused).code == ExitCode.USAGE


def test_the_setup_is_open_until_an_account_exists(web: WebFactory) -> None:
    web(accounts=())
    interface = DjangoInterface()
    assert interface.needs_setup()
    account_model().objects.create_user("anna", password=PASSWORD)
    assert not interface.needs_setup()


def test_the_pages_link_the_hashed_files_of_vites_manifest(web: WebFactory, tmp_path: Path) -> None:
    """UI-10: the stylesheet on every page; the app's page is the built index.html, never kept."""
    build = tmp_path / "build" / "vue"
    (build / ".vite").mkdir(parents=True)
    (build / ".vite" / "manifest.json").write_text(
        json.dumps(
            {
                "index.html": {"file": "app-AAAAAAAA.js", "imports": ["_vendor-BBBBBBBB.js"]},
                "_vendor-BBBBBBBB.js": {"file": "vendor-BBBBBBBB.js"},
                "src/styles/site.scss": {"file": "site-CCCCCCCC.css"},
                "icons.svg": {"file": "icons-DDDDDDDD.svg"},
                "src/pages/main.ts": {"file": "pages-EEEEEEEE.js"},
            }
        ),
        encoding="utf-8",
    )
    app = '<!doctype html><script type="module" src="/static/build/vue/app-AAAAAAAA.js"></script>'
    (build / "index.html").write_text(app, encoding="utf-8")
    browser = web()
    browser.site.assets = Assets(tmp_path)
    login = browser.text("/login")
    assert '<link rel="stylesheet" href="/static/build/vue/site-CCCCCCCC.css">' in login
    assert '<script type="module" src="/static/build/vue/pages-EEEEEEEE.js"></script>' in login
    assert "app-AAAAAAAA.js" not in login
    browser.sign_in()
    page = browser.client.get("/app/events")
    assert page.content.decode() == app
    assert page["Content-Type"] == "text/html; charset=utf-8"
    assert page["Cache-Control"] == "no-store"
    assert '<use href="/static/build/vue/icons-DDDDDDDD.svg#circle-check">' in browser.text(
        "/styleguide"
    )
    assert browser.client.get("/theme.css").status_code == 404


def test_only_in_development_mode_the_dev_server_gets_its_sources_and_a_looser_csp(
    web: WebFactory, tmp_path: Path
) -> None:
    """UI-10: through Vite's dev server the pages link its client and sources (hot reload)."""
    browser = web()
    through = {DEV_SERVER_HEADER: "1"}
    page = browser.client.get("/login", headers=through)
    assert '<script type="module" src="/static/build/vue/@vite/client"></script>' in page.text
    assert 'href="/static/build/vue/src/styles/site.scss"' in page.text
    policy = page["Content-Security-Policy"]
    assert "style-src 'self' 'unsafe-inline'" in policy
    assert "img-src 'self' data:" in policy
    assert "unsafe-eval" not in policy
    assert "unsafe" not in browser.client.get("/login")["Content-Security-Policy"]
    paths = browser.site.app.paths
    image = AppPaths(tmp_path / "app", paths.data, paths.backups, paths.secrets)
    browser.site.app = replace(browser.site.app, paths=image)
    refused = browser.client.get("/login", headers=through)
    assert "unsafe" not in refused["Content-Security-Policy"]
    assert "@vite/client" not in refused.text


def test_the_style_guide_exists_only_in_development_mode(web: WebFactory, tmp_path: Path) -> None:
    browser = web()
    browser.sign_in()
    assert "--color-focus" in browser.text("/styleguide")
    paths = browser.site.app.paths
    image = AppPaths(tmp_path / "app", paths.data, paths.backups, paths.secrets)
    browser.site.app = replace(browser.site.app, paths=image)
    assert browser.client.get("/styleguide").status_code == 404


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


def test_the_app_reads_the_events_as_json_behind_the_login(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    assert browser.client.get("/api/v1/events").status_code == 401
    browser.sign_in("ben")
    assert browser.client.get("/api/v1/events").status_code == 403  # administrators only
    browser.sign_in()
    root = logging.getLogger()
    root.handle(_backup_failed())
    for handler in root.handlers:
        handler.flush()  # the event table writes in a thread of its own
    response = browser.client.get("/api/v1/events")
    assert response.headers["Cache-Control"] == "no-store"
    event = response.json()["events"][-1]  # oldest first; the accounts' events come before
    assert event == {
        "id": event["id"],
        "at": event["at"],
        "level": "error",
        "event": "backup_failed",
        "error_id": "E-1A2B",
        "fields": {"reason": "scheduled"},
    }
    assert response.json()["last"] == event["id"]
    assert "<code>backup_failed</code>" in browser.text("/status")


def test_every_address_of_the_app_answers_with_its_page_behind_the_login(
    web: WebFactory, tmp_path: Path
) -> None:
    browser = web()
    browser.site.assets = Assets(tmp_path)
    assert browser.client.get("/app/").status_code == 302
    browser.sign_in()
    # before the first build, a page says how to build it
    assert "scripts/vue.py build" in browser.text("/app/")
    build = tmp_path / "build" / "vue"
    (build / ".vite").mkdir(parents=True)
    (build / ".vite" / "manifest.json").write_text("{}", encoding="utf-8")
    (build / "index.html").write_text('<div id="app"></div>', encoding="utf-8")
    for path in ("/app/", "/app/events", "/app/no/such/view"):
        assert browser.text(path) == '<div id="app"></div>'


def test_the_session_tells_the_app_who_is_signed_in(web: WebFactory) -> None:
    """UI-05: the app reads the account, the program and the mode first."""
    browser = web()
    browser.sign_in()
    session = browser.client.get("/api/v1/session")
    program = browser.site.app.program
    assert session.json() == {
        "schema_version": 1,
        "account": {"name": "anna", "admin": True, "theme": "system"},
        "program": {"name": program.name, "version": program.version},
        "development": True,  # a Git checkout
    }
    unchanged = browser.client.get("/api/v1/session", headers={"If-None-Match": session["ETag"]})
    assert unchanged.status_code == 304


def test_a_made_up_method_counts_as_other_in_the_metrics(web: WebFactory) -> None:
    """DAT-17: a client inventing methods must not add rows to the table `metric`."""
    browser = web()
    browser.site.parts.metrics.meter.take()
    for method in ("FOO1", "FOO2", "GET"):
        browser.client.generic(method, "/login")
    taken = browser.site.parts.metrics.meter.take()
    requests = [labels for name, labels in taken if name == "request"]
    methods = {re.findall(r'method="([^"]*)"', labels)[0] for labels in requests}
    assert methods == {"other", "GET"}
