"""The Django interface through the wired program (building block `web-django`, UI-04, SEC-08).

Each test drives the application as a browser would: Django's test client, with the CSRF check
on, against temporary volumes and a Django database of its own.
"""

import html  # aquarium:block vue
import json  # aquarium:block vue
import logging
import re
import sqlite3
import time
from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from django.test import Client

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.web.serve import WebServer
from app.entrypoints.web.site import Site
from app.entrypoints.web_django import startup
from app.entrypoints.web_django.interface import DjangoInterface
from app.entrypoints.web_django.site import SITE
from app.kernel.errors import UnsupportedVersionError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.platform.log import RingBufferHandler
from conftest import Run, logged

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response

    from app.entrypoints.web_django.models import Account

PASSWORD = "correct horse battery"
CODE = "ABCD-EFGH"


def _accounts() -> type[Account]:
    from app.entrypoints.web_django.models import Account  # noqa: PLC0415 - after setup

    return Account


@dataclass
class Web:
    """One web interface and a browser for it."""

    site: Site
    client: Client

    def token(self) -> str:
        """The browser's CSRF token, from its cookie; a page with a form sets it first."""
        name = f"{self.site.app.program.name}_csrf"
        if name not in self.client.cookies:
            self.client.get("/login", follow=True)
        return self.client.cookies[name].value

    def post(self, path: str, data: Mapping[str, str] | None = None, **kwargs: Any) -> Response:
        """A form as a browser sends it, with the CSRF token."""
        return self.client.post(
            path, {"csrfmiddlewaretoken": self.token(), **(data or {})}, **kwargs
        )

    def sign_in(self, name: str = "anna", password: str = PASSWORD) -> Response:
        return self.post("/login", {"username": name, "password": password})

    def text(self, path: str) -> str:
        response = self.client.get(path)
        assert response.status_code == 200, response.status_code
        return response.content.decode()

    def browser(self) -> Web:
        """Another browser of the same interface."""
        return Web(self.site, _client(self.site))

    def wait(self, slot: str) -> None:
        deadline = time.monotonic() + 10
        while self.site.background.running(slot) is not None:
            assert time.monotonic() < deadline, f"{slot} still runs"
            time.sleep(0.02)


type WebFactory = Callable[..., Web]


def _client(site: Site) -> Client:
    environ: dict[str, Any] = {SITE: site, "HTTP_HOST": "localhost"}
    return Client(enforce_csrf_checks=True, **environ)


def _program(paths: AppPaths, environ: Mapping[str, str], **settings: Any) -> Application:
    app = Bootstrap(paths, dict(environ)).start(StartOptions(None, logging.WARNING))
    return replace(app, settings=replace(app.settings, web=replace(app.settings.web, **settings)))


@pytest.fixture
def web(paths: AppPaths) -> WebFactory:
    """Builds the Django interface of the wired program; settings of `web` can be replaced."""

    def build(
        environ: Mapping[str, str] | None = None,
        *,
        accounts: tuple[str, ...] = ("anna",),
        **settings: Any,
    ) -> Web:
        app = _program(paths, environ or {}, **settings)
        session = app.sessions["serve"]
        assert isinstance(session, WebServer)
        interface = DjangoInterface(lambda: app.actions["backup"](reason="migration"))
        code = CODE if app.settings.web.password_setup == "code" else None
        site = WebServer(session.parts, interface).site(app, RingBufferHandler(50), code)
        interface.application(site)
        for name in accounts:
            staff = name == "anna"  # an administrator, as the first account always is
            _accounts().objects.create_user(
                name, password=PASSWORD, is_staff=staff, is_superuser=staff
            )
        return Web(site, _client(site))

    return build


def _messages(response: Response) -> list[str]:
    return re.findall(r'<p class="message \w+">(.*?)</p>', response.content.decode())


def test_health_answers_without_login_and_any_host_and_is_not_logged(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    response = browser.client.get("/health", HTTP_HOST="app")
    assert (response.status_code, response.content) == (200, b"healthy\n")
    assert not [record for record in events.records if record.msg is Event.WEB_REQUEST]


def test_health_reports_an_unwritable_data_volume(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    paths.data.chmod(0o500)
    try:
        response = browser.client.get("/health")
    finally:
        paths.data.chmod(0o700)
    assert (response.status_code, response.content) == (503, b"unhealthy\n")


def test_llms_txt_needs_no_login(web: WebFactory) -> None:
    response = web().client.get("/llms.txt")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    assert "`aquarium manage [<arguments> ...]`" in response.content.decode()


def test_every_page_needs_the_login(web: WebFactory) -> None:
    browser = web()
    for path in ("/", "/status", "/settings", "/backup", "/status/jobs", "/admin/"):
        response = browser.client.get(path)
        assert response.status_code == 302, path
        assert response["Location"] in {"/login", "/status"}, path
    htmx = browser.client.get("/status/jobs", HTTP_HX_REQUEST="true")
    assert (htmx.status_code, htmx["HX-Redirect"]) == (204, "/login")
    assert browser.client.get("/no-such-page")["Location"] == "/login"  # as with Flask
    assert browser.client.head("/health").status_code == 200
    assert browser.client.head("/llms.txt").status_code == 200


def test_signing_in_opens_the_pages_and_signing_out_closes_them(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    response = browser.sign_in()
    assert (response.status_code, response["Location"]) == (302, "/status")
    assert logged(events, Event.LOGIN_SUCCEEDED) == {"client": "127.0.0.1", "user": "anna"}
    status = browser.text("/status")
    assert "<h1>Status</h1>" in status
    assert "Version 1.0.0" in status
    assert "Signed in as anna" in status
    assert browser.post("/logout")["Location"] == "/login"
    assert browser.client.get("/status").status_code == 302


def test_a_wrong_password_is_refused_and_the_next_attempt_waits(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    wrong = browser.sign_in(password="wrong password")
    assert wrong.status_code == 401
    assert _messages(wrong) == ["Wrong user name or password."]
    assert logged(events, Event.LOGIN_FAILED) == {"client": "127.0.0.1", "form": "login"}
    waiting = browser.sign_in()
    assert waiting.status_code == 429
    assert _messages(waiting) == ["Too many failed attempts. Try again in 1 s."]
    browser.site.throttle.succeeded("127.0.0.1")
    assert browser.sign_in().status_code == 302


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
    static = browser.client.get("/static/app.css")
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
    assert f"error ID {error_id}" in page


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
    static = browser.client.get("/static/app.css")
    assert static.status_code == 200
    static.close()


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
    assert (mismatch.status_code, _messages(mismatch)) == (400, ["The two new passwords differ."])
    weak = browser.post("/setup", {**form, "code": CODE, "password": "123", "repeat": "123"})
    assert weak.status_code == 400
    assert len(_messages(weak)) == 3  # too short, too common, only digits: Django's own texts
    nameless = browser.post("/setup", {**form, "code": CODE, "username": " "})
    assert nameless.status_code == 400
    done = browser.post("/setup", {**form, "code": "abcd efgh"})
    assert done["Location"] == "/status"
    assert browser.client.get("/status").status_code == 200
    assert browser.site.setup_code is None
    assert browser.client.get("/setup")["Location"] == "/login"
    account = _accounts().objects.get()
    assert (account.username, account.is_staff, account.is_superuser) == ("anna", True, True)
    assert logged(events, Event.ACCOUNT_CREATED) == {"user": "anna", "staff": True}


def test_in_terminal_mode_only_the_command_creates_the_first_account(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="terminal")
    page = browser.text("/setup")
    assert "aquarium manage createsuperuser" in page
    assert "<form" not in page.split("</header>")[1]
    form = {"username": "anna", "password": PASSWORD, "repeat": PASSWORD}
    assert browser.post("/setup", form).status_code == 200
    assert not _accounts().objects.exists()


def test_in_first_visit_mode_no_code_is_asked(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="first_visit")
    assert 'name="code"' not in browser.text("/setup")
    form = {"username": "anna", "password": PASSWORD, "repeat": PASSWORD}
    assert browser.post("/setup", form)["Location"] == "/status"


def test_a_second_setup_finds_the_first_account_and_goes_to_the_login(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="first_visit")
    other = browser.browser()
    browser.text("/setup")
    form = {"username": "anna", "password": PASSWORD, "repeat": PASSWORD}
    assert other.post("/setup", {**form, "username": "ben"})["Location"] == "/status"
    assert browser.post("/setup", form)["Location"] == "/login"
    assert [account.username for account in _accounts().objects.all()] == ["ben"]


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
    assert browser.client.get("/admin/", follow=True).redirect_chain[-1][0] == "/status"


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
    assert logged(events, Event.PASSWORD_CHANGED) == {"user": "anna"}
    assert browser.client.get("/status").status_code == 200
    assert other.client.get("/status").status_code == 302
    assert other.sign_in(password="a new long phrase").status_code == 302


def test_the_admin_manages_accounts_and_shows_the_reference_data(web: WebFactory) -> None:
    browser = web()
    assert browser.client.get("/admin/login/")["Location"] == "/login"
    browser.sign_in()
    admin = browser.text("/admin/")
    assert "aquarium" in admin
    assert "/admin/web/account/" in admin
    assert "anna" in browser.text("/admin/web/account/")
    media = browser.text("/admin/web/mediatype/")
    assert "jpg" in media
    assert browser.client.get("/admin/password_change/")["Location"] == "/settings"


def test_an_administrator_without_superuser_manages_the_accounts(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    staff = _accounts().objects.create_user("cara", password=PASSWORD, is_staff=True)
    browser.sign_in("cara")
    assert "anna" in browser.text("/admin/web/account/")
    staff.set_password("another long phrase")
    staff.save()  # the admin, `manage changepassword` and the settings page save it this way
    assert logged(events, Event.PASSWORD_CHANGED) == {"user": "cara"}


def test_the_status_page_shows_jobs_and_asks_for_the_interrupted_ones(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    status = browser.text("/status")
    assert "No job is running." in status
    assert "No warnings or errors since the start." in status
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
    browser.wait("backup")
    page = browser.text("/backup")
    (name,) = re.findall(r"<td>(aquarium-[^<]+)</td>", page)
    assert f"Created {name}" in browser.text("/backup/state")
    _accounts().objects.create_user("later", password=PASSWORD)  # not in the backup
    browser.post("/backup/verify", {"name": name})
    browser.wait("backup")
    assert "is sound" in browser.text("/backup")
    preview = browser.text(f"/backup/restore?name={name}")
    assert 'name="confirm"' in preview
    unconfirmed = browser.post("/backup/restore", {"name": name}, follow=True)
    assert _messages(unconfirmed) == ["Confirm the restore first."]
    browser.post("/backup/restore", {"name": name, "confirm": "yes"})
    browser.wait("backup")
    assert "Sign in with an account the backup holds." in browser.text("/backup")
    # Django closes its connection after each request of the server; the next one opens the
    # restored file. Django's test client keeps it open, so the test closes it.
    from django.db import connections  # noqa: PLC0415 - after setup

    connections.close_all()
    assert not _accounts().objects.filter(username="later").exists()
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
    from app.entrypoints.web_django import views  # noqa: PLC0415 - after setup

    assert views._save_first(_accounts()(username="second")) is False
    assert not _accounts().objects.filter(username="second").exists()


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


def test_manage_runs_djangos_commands_with_the_words_after_it(
    cli: Callable[..., Run], paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", PASSWORD)
    created = cli(
        "-q", "manage", "createsuperuser", "--noinput", "--username", "anna", "--email", "a@b.org"
    )
    assert created.code == 0, created.stderr
    assert paths.web_db.exists()
    assert _accounts().objects.get().is_superuser
    helped = cli("manage", "createsuperuser", "--help")
    assert (helped.code, "--noinput" in helped.stdout) == (0, True)
    unknown = cli("manage", "no-such-command")
    assert unknown.code == 1
    assert "Unknown command" in unknown.stderr


def test_the_setup_is_open_until_an_account_exists(web: WebFactory) -> None:
    web(accounts=())
    interface = DjangoInterface()
    assert interface.needs_setup()
    _accounts().objects.create_user("anna", password=PASSWORD)
    assert not interface.needs_setup()


def test_the_reference_data_is_writable_only_in_the_dev_container(
    web: WebFactory, tmp_path: Path
) -> None:
    from django.contrib import admin  # noqa: PLC0415 - after setup
    from django.http import HttpRequest  # noqa: PLC0415 - after setup

    from app.entrypoints.web_django.models import MediaType  # noqa: PLC0415 - after setup

    browser = web()
    model_admin = admin.site.get_model_admin(MediaType)
    request = HttpRequest()
    request.META[SITE] = browser.site
    assert browser.site.app.paths.development
    assert model_admin.has_add_permission(request)
    paths = browser.site.app.paths
    image = AppPaths(tmp_path / "app", paths.data, paths.backups, paths.secrets)
    browser.site.app = replace(browser.site.app, paths=image)
    assert not model_admin.has_add_permission(request)
    assert not model_admin.has_change_permission(request)
    assert not model_admin.has_delete_permission(request)


def test_the_theme_is_served_without_login_and_cached(web: WebFactory) -> None:
    browser = web()
    response = browser.client.get("/theme.css")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/css")
    assert response["Cache-Control"] == "max-age=3600"
    assert "--color-text: #1b1f24;" in response.content.decode()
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
    browser = web(accounts=("anna", "ben"))
    assert browser.client.get("/api/events").status_code == 302
    browser.sign_in("ben")
    assert browser.client.get("/api/events").status_code == 403  # administrators only
    browser.sign_in()
    browser.site.recent.handle(_backup_failed())
    response = browser.client.get("/api/events")
    assert response.headers["Cache-Control"] == "no-store"
    (event,) = response.json()["events"]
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
