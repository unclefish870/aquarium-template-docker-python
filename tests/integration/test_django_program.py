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
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, cast
from urllib.parse import quote

import pytest
from django.template.loader import render_to_string
from django.utils import timezone

from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions
from app.entrypoints.jobs import store_events
from app.entrypoints.web.assets import DEV_SERVER_HEADER, Assets
from app.entrypoints.web.interface import DjangoInterface
from app.entrypoints.web.protection import INLINE_STYLES
from app.kernel.errors import NotAllowedError, UnsupportedVersionError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.requester import Requester
from app.modules.accounts import AccountReport

# aquarium:begin part rack-cache
from app.modules.accounts.adapters.django_accounts import DjangoAccountStore

# aquarium:end part rack-cache
from app.modules.accounts.domain.account import SignOut  # aquarium:part rack-cache
from app.modules.backup import BackupReport
from app.modules.jobs import JobList
from app.modules.system import StatusReport
from app.platform import (
    cache_store,  # aquarium:part rack-cache
    django_setup,
    versions,
)
from app.platform.cache_backend import RackCache  # aquarium:part rack-cache
from app.platform.cache_blade import copy, model_from_row, model_row
from app.platform.results import FILE as RESULTS
from conftest import PROGRAM_NAME, Run, logged, program_with
from databases import live
from web_client import CODE, PASSWORD, Web, WebFactory, account_model, client, web_factory

if TYPE_CHECKING:
    from django.contrib.auth.base_user import AbstractBaseUser
    from django.http import HttpRequest
    from django.test.client import _MonkeyPatchedWSGIResponse as Response


def _refused(response: Response) -> tuple[int, str, str | None]:
    """What the API answered to a refused attempt: status, message, the field it is about."""
    error = response.json()["error"]
    return response.status_code, error["message"], error["argument"]


def _start(page: Response | str) -> dict[str, object]:
    """The start values Django gives an island (islands.py), from the page's JSON."""
    text = page if isinstance(page, str) else page.text
    found = re.search(r'<script id="island-start" type="application/json">(.*?)</script>', text)
    assert found, text[:300]
    return cast("dict[str, object]", json.loads(found[1]))


def test_health_answers_without_login_and_any_host_and_is_not_logged(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    response = browser.client.get("/health", HTTP_HOST="app")
    assert (response.status_code, response.content) == (200, b"healthy\n")
    assert not [record for record in events.records if record.msg is Event.WEB_REQUEST]


def test_health_reports_an_unwritable_config_volume(
    web: WebFactory, paths: AppPaths, capfd: pytest.CaptureFixture[str]
) -> None:
    browser = web()
    paths.config.chmod(0o500)
    try:
        response = browser.client.get("/health")
        store_events()
    finally:
        paths.config.chmod(0o700)
    assert (response.status_code, response.content) == (503, b"unhealthy\n")
    # The event of the failed check is stored through the open database files, or, when they are
    # closed, reported on stderr (test_event_table.py); never an error.
    assert "Traceback" not in capfd.readouterr().err


def test_llms_txt_needs_no_login(web: WebFactory) -> None:
    response = web().client.get("/llms.txt")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    assert f"`{PROGRAM_NAME} manage [<arguments> ...]`" in response.content.decode()


def test_every_page_needs_the_login(web: WebFactory) -> None:
    browser = web()
    for path in ("/", "/app/", "/app/jobs", "/app/styleguide"):
        response = browser.client.get(path)
        assert response.status_code == 302, path
        assert response["Location"] == "/login?next=" + quote(path, safe=""), path
    htmx = browser.client.get("/app/styleguide", HTTP_HX_REQUEST="true")
    assert (htmx.status_code, htmx["HX-Redirect"]) == (204, "/login")
    assert browser.client.get("/no-such-page")["Location"] == "/login?next=%2Fno-such-page"
    assert browser.client.head("/health").status_code == 200
    assert browser.client.head("/llms.txt").status_code == 200


def test_signing_in_opens_the_pages_and_signing_out_closes_them(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    response = browser.sign_in()
    assert response.json() == {
        "schema_version": 1,
        "step": "done",
        "next": "/app/",
        "secret": None,
        "qr": None,
        "recovery_codes": [],
    }
    assert logged(events, Event.LOGIN_SUCCEEDED) == {"client": "127.0.0.1", "user": "anna"}
    assert browser.client.get("/login")["Location"] == "/app/"
    assert browser.client.get("/")["Location"] == "/app/"
    assert browser.client.get("/api/v1/session").json()["account"]["name"] == "anna"
    assert browser.client.get("/app/").status_code == 200
    signed_out = browser.post("/logout")
    assert (signed_out.status_code, signed_out["Location"]) == (302, "/logged-out")
    assert signed_out["Clear-Site-Data"] == '"cache"'
    assert browser.client.get("/app/").status_code == 302
    gone = browser.client.get("/api/v1/session")
    assert (gone.status_code, gone["X-Aquarium-Signed-Out"]) == (401, "signed-out")


def test_a_wrong_password_is_refused_and_the_next_attempt_waits(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    wrong = browser.sign_in(password="wrong password")
    assert _refused(wrong) == (401, "Wrong user name or password.", "password")
    assert logged(events, Event.LOGIN_FAILED) == {"client": "127.0.0.1", "form": "login"}
    waiting = browser.sign_in()
    assert (waiting.status_code, waiting["Retry-After"]) == (429, "1")
    assert browser.client.get("/app/").status_code == 302  # not signed in
    browser.site.throttle.succeeded("127.0.0.1")
    assert browser.sign_in().json()["step"] == "done"


def test_the_login_leads_back_to_the_page_that_asked_for_it(web: WebFactory) -> None:
    """UI-03: `next` only to an address of this program, never back to the sign-in."""
    browser = web()
    asked = browser.client.get("/app/settings")
    assert _start(browser.client.get(asked["Location"]))["next"] == "/app/settings"
    assert browser.sign_in(next="/app/settings").json()["next"] == "/app/settings"
    unsafe_ones = (
        "//evil.example/x",
        "/\\evil.example/x",
        "https://evil.example/",
        "/login",
        "/logged-out",
        "settings",
        "/../other/",
        "/app/%2e%2e/%2E%2E/other/",
        "/./app/",
    )
    for unsafe in unsafe_ones:
        other = browser.browser()
        assert _start(other.client.get(f"/login?next={quote(unsafe)}"))["next"] == "/app/", unsafe
        assert other.sign_in(next=unsafe).json()["next"] == "/app/", unsafe


def test_the_sign_in_pages_are_vue_islands_without_htmx(web: WebFactory) -> None:
    """UI-03: Django renders the frame and the start values; the island's bundle the rest."""
    browser = web()
    page = browser.text("/login")
    assert '<div id="island" data-island="sign-in">' in page
    assert ("htmx" in page, "hx-" in page) == (False, False)
    assert "<noscript>" in page
    assert "This page needs JavaScript." in page
    start = _start(page)
    assert (start["csrf_cookie"], start["program"], start["language"]) == (
        f"{PROGRAM_NAME}_csrf",
        PROGRAM_NAME,
        "en",
    )
    texts = cast("dict[str, str]", start["texts"])
    assert texts["web.login.title"] == "Sign in"
    assert not any(key.startswith(("vue.app.", "command.", "settings.")) for key in texts)
    # The API refuses an island's call without the CSRF token, in JSON like every refusal.
    forged = browser.client.post("/api/v1/sign-in", "{}", content_type="application/json")
    assert (forged.status_code, "error" in forged.json()) == (403, True)


def test_the_page_signed_out_names_a_known_reason_and_leads_to_the_sign_in(web: WebFactory) -> None:
    """UI-03: the reason from a fixed list; the sign-in goes back where the app was."""
    browser = web()
    start = _start(browser.text("/logged-out?reason=password&next=%2Fapp%2Fjobs"))
    assert (start["reason"], start["login"], start["seconds"]) == (
        "password",
        "/login?next=%2Fapp%2Fjobs",
        5,
    )
    made_up = _start(browser.text("/logged-out?reason=%3Cb%3E&next=https%3A%2F%2Fevil.example%2F"))
    assert (made_up["reason"], made_up["login"]) == ("signed-out", "/login")
    assert '<div id="island" data-island="signed-out">' in browser.text("/logged-out")


def test_the_api_tells_why_a_browser_is_signed_out(web: WebFactory) -> None:
    """UI-03: no session, an expired one, a password changed elsewhere, a removed account."""
    browser = web(accounts=("anna", "ben"))

    def reason(other: Web) -> str:
        answer = other.client.get("/api/v1/session")
        assert answer.status_code == 401
        return str(answer["X-Aquarium-Signed-Out"])

    assert reason(browser.browser()) == "signed-out"
    expired, changed, removed = browser.browser(), browser.browser(), browser.browser()
    for one in (expired, changed, removed):
        one.sign_in("ben")
    expired.client.session.delete()  # as when it ran out: gone from the database and the cache
    assert reason(expired) == "expired"
    anna = Requester("anna", "admin")
    browser.site.call(
        AccountReport, "edit_password", "another long phrase", "ben", requester=anna, confirmed=True
    )
    assert (reason(changed), reason(removed)) == ("password", "password")
    account_model().objects.create_user("cara", password=PASSWORD)
    removed.sign_in("cara")
    browser.site.call(AccountReport, "del_user", "cara", requester=anna, confirmed=True)
    assert reason(removed) == "removed"
    # The next sign-in forgets the reason of the ended session.
    changed.sign_in("ben", "another long phrase")
    assert "aquarium_signed_out" not in changed.client.session


# aquarium:begin part rack-cache
def test_sessions_ended_in_another_container_sign_the_browser_out(web: WebFactory) -> None:
    """DAT-18: a command in a container of its own changes the database, not this cache."""
    browser = web(accounts=("anna", "ben"))
    ben = browser.browser()
    ben.sign_in("ben")
    assert ben.client.get("/api/v1/session").status_code == 200  # now in the rack cache
    from django.core.cache import caches  # noqa: PLC0415 - after setup

    shared = caches["default"]
    folder = browser.site.app.paths.config / "elsewhere"
    elsewhere = RackCache(str(folder), {})  # the other container's cache
    caches["default"] = elsewhere
    try:
        assert DjangoAccountStore(lambda: None).end_sessions("ben", reason=SignOut.PASSWORD) == 1
    finally:
        caches["default"] = shared
    answer = ben.client.get("/api/v1/session")
    assert (answer.status_code, answer["X-Aquarium-Signed-Out"]) == (401, "password")


# aquarium:end part rack-cache


def test_caches_that_are_emptied_are_never_an_error(web: WebFactory) -> None:
    """DAT-18: every layer holds copies only; a request reads what is missing anew."""
    browser = web(accounts=("ben",))
    ben = browser.browser()
    ben.sign_in("ben")
    assert ben.client.get("/api/v1/session").status_code == 200
    from django.core.cache import caches  # noqa: PLC0415 - after setup

    paths = browser.site.app.paths
    caches["blade"].clear()  # the process's own
    shared = caches["default"]
    shared.clear()  # the one of the sessions
    # aquarium:begin part rack-cache
    cache_store.empty(cast("RackCache", shared).folder)  # as the start of `serve` does
    # aquarium:end part rack-cache
    (paths.config / RESULTS).unlink(missing_ok=True)  # the kept results
    assert ben.client.get("/api/v1/session").status_code == 200  # the session from the database
    assert ben.client.get("/api/v1/dir/job").status_code == 200
    assert shared.has_key(
        f"session:{versions.current(versions.SESSIONS)}:{ben.client.session.session_key}"
    )


def test_the_process_s_cache_keeps_an_account_as_a_row_and_gives_the_same_one_back(
    web: WebFactory,
) -> None:
    """DAT-18, SEC-04: the process's own cache keeps JSON; an account comes back as if read."""
    browser = web(accounts=("ben",))
    ben = browser.browser()
    ben.sign_in("ben")  # sets `last_login`, a datetime
    model = account_model()
    stored = model.objects.get(username="ben")
    assert stored.last_login is not None
    again = model_from_row(model, copy(model_row(stored)))
    assert again is not None
    for column in model._meta.concrete_fields:
        assert getattr(again, column.attname) == getattr(stored, column.attname), column.name
    assert (again._state.adding, again._state.db) == (False, stored._state.db)
    assert again.check_password(PASSWORD)
    assert model_from_row(model, copy(model_row(None))) is None
    assert ben.client.get("/api/v1/session").status_code == 200  # the account from the cache


# aquarium:begin part rack-cache
def test_a_failing_rack_cache_fails_the_request_instead_of_working_without_it(
    web: WebFactory, monkeypatch: pytest.MonkeyPatch, events: pytest.LogCaptureFixture
) -> None:
    """DAT-18: the program works with the rack cache or not at all, never from the database
    alone."""
    browser = web(accounts=("ben",))
    ben = browser.browser()
    ben.sign_in("ben")

    def broken(*_args: object, **_kwargs: object) -> None:
        raise sqlite3.DatabaseError("disk I/O error")

    monkeypatch.setattr("app.platform.cache_shards._Shard.get", broken)
    ben.client.raise_request_exception = False  # as a browser sees it
    assert ben.client.get("/api/v1/session").status_code == 500
    assert [r.detail for r in events.records if r.msg is Event.CACHE_FAILED] == ["disk I/O error"]  # type: ignore[attr-defined]  # a field the log event adds


# aquarium:end part rack-cache


def test_an_error_page_replaces_the_whole_page_also_for_htmx(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    refused = browser.client.post(
        "/logout", {"csrfmiddlewaretoken": "forged"}, HTTP_HX_REQUEST="true"
    )
    assert refused.status_code == 403
    headers = (refused["HX-Retarget"], refused["HX-Reselect"], refused["HX-Reswap"])
    assert headers == ("#page", "#page", "outerHTML")
    assert '<div id="page" class="page page-center">' in refused.text


def test_a_state_changing_request_without_the_token_is_refused(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    browser.sign_in()
    response = browser.client.post("/logout", {"csrfmiddlewaretoken": "forged"})
    assert response.status_code == 403
    assert "reload the page" in response.content.decode()
    assert logged(events, Event.REQUEST_REJECTED) == {"reason": "csrf", "path": "/logout"}
    assert browser.client.get("/app/").status_code == 200  # still signed in


def test_htmx_sends_the_token_as_a_header(web: WebFactory) -> None:
    """UI-03: a Django page a program adds on base.html sends it with every htmx request."""
    browser = web()
    browser.sign_in()
    request = browser.client.get("/app/").wsgi_request
    page = render_to_string("pages/base.html", request=request)
    assert 'hx-headers:inherited=\'{"X-CSRFToken": "' in page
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
    signed_in = browser.call(
        "/api/v1/sign-in",
        {"username": "anna", "password": PASSWORD},
        HTTP_HOST="nas.local",
        HTTP_ORIGIN="https://nas.local",
    )
    assert signed_in.status_code == 200
    forged = browser.post("/logout", HTTP_HOST="nas.local", HTTP_ORIGIN="https://evil.example")
    assert forged.status_code == 403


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
    cookie = browser.client.cookies[f"{PROGRAM_NAME}_session"]
    assert cookie["httponly"] is True
    assert cookie["samesite"] == "Lax"
    assert settings.DEBUG is False


def test_the_cookies_are_secure_over_https_and_only_then(web: WebFactory) -> None:
    """SEC-07: HTTPS directly or from a trusted proxy marks them; plain HTTP in the home network
    still signs in."""
    plain = web()
    body = {"username": "anna", "password": PASSWORD}
    answer = plain.call("/api/v1/sign-in", body)
    assert answer.status_code == 200
    assert answer.cookies[f"{PROGRAM_NAME}_session"]["secure"] == ""
    secure = plain.browser()
    # Over HTTPS, Django's CSRF check wants the origin, which a browser always sends.
    answer = secure.call("/api/v1/sign-in", body, secure=True, HTTP_ORIGIN="https://localhost")
    assert answer.status_code == 200
    assert answer.cookies[f"{PROGRAM_NAME}_session"]["secure"] is True
    assert answer.cookies[f"{PROGRAM_NAME}_csrf"]["secure"] is True


def test_the_session_tells_whether_the_program_saw_https(web: WebFactory) -> None:
    """The status page compares it with the browser's own (SEC-07)."""
    browser = web()
    browser.sign_in()
    assert browser.client.get("/api/v1/session").json()["https"] is False
    assert browser.client.get("/api/v1/session", secure=True).json()["https"] is True


def test_errors_show_only_their_id(web: WebFactory, events: pytest.LogCaptureFixture) -> None:
    browser = web()
    browser.sign_in()

    class Broken:
        @property
        def tokens(self) -> None:
            raise RuntimeError("secret detail")

    browser.site.theme = Broken()  # type: ignore[assignment]  # the tab's alert icon reads it
    response = browser.client.get("/icon-alert.svg")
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
    response = browser.sign_in(password="x" * 200)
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
    page = browser.client.get("/app/")
    assert 'hx-get="/health" hx-trigger="every 5s" hx-swap="none"' in page.text
    part = browser.client.get("/status/jobs", HTTP_HX_REQUEST="true")
    assert (part.status_code, part["HX-Retarget"]) == (503, "#page")
    assert "HX-Refresh" not in browser.client.get("/health", HTTP_HX_REQUEST="true")
    restoring[0] = False
    assert browser.client.get("/health", HTTP_HX_REQUEST="true")["HX-Refresh"] == "true"
    assert "HX-Refresh" not in browser.client.get("/health")  # proxies get plain text


def test_the_error_and_maintenance_pages_show_in_full_without_a_database(
    web: WebFactory, paths: AppPaths, tmp_path: Path
) -> None:
    """UI-03: a broken /config/core.sqlite still gets the error page in the program's look; the
    pages read neither the database nor the session, only what the program holds in memory."""
    browser = web()
    browser.sign_in()
    build = tmp_path / "build" / "vue"
    (build / ".vite").mkdir(parents=True)
    manifest = {
        "src/styles/site.scss": {"file": "site-CCCCCCCC.css"},
        "icons.svg": {"file": "icons-DDDDDDDD.svg"},
        "src/pages/main.ts": {"file": "pages-EEEEEEEE.js"},
    }
    (build / ".vite" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    browser.site.assets = Assets(tmp_path)
    from django.db import connections  # noqa: PLC0415 - Django's, set up by the fixture

    connections.close_all()
    paths.core_db.write_bytes(b"no database here " * 256)
    for companion in ("-wal", "-shm"):  # other threads keep theirs open: the pages in the log
        paths.core_db.with_name(paths.core_db.name + companion).unlink(missing_ok=True)
    broken = client(browser.site)
    broken.raise_request_exception = False  # as a browser sees it
    broken.cookies = browser.client.cookies  # the session of the signed-in browser
    for answer, status in (
        (broken.get("/app/jobs"), 500),
        (broken.get("/login"), 500),
    ):
        page = answer.content.decode()
        assert answer.status_code == status
        assert '<div id="page" class="page page-center">' in page
        assert '<link rel="stylesheet" href="/static/build/vue/site-CCCCCCCC.css">' in page
        assert '<script type="module" src="/static/build/vue/pages-EEEEEEEE.js"></script>' in page
        assert '<use href="/static/build/vue/icons-DDDDDDDD.svg#triangle-alert">' in page
        assert "Something went wrong unexpectedly." in page
        assert "anna" not in page
    browser.site.parts = replace(browser.site.parts, maintenance=lambda: True)
    maintenance = broken.get("/app/")
    assert maintenance.status_code == 503
    assert "A backup is being restored." in maintenance.content.decode()
    assert "site-CCCCCCCC.css" in maintenance.content.decode()


def test_the_first_account_needs_the_code_from_the_log(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web(accounts=())
    assert browser.client.get("/app/")["Location"] == "/setup"
    assert browser.client.get("/login")["Location"] == "/setup"
    start = _start(browser.text("/setup"))
    assert (start["mode"], start["backups"], start["minimum"], start["job"]) == (
        "code",
        [],
        8,
        None,
    )
    form = {"code": "WRONG-CODE", "username": "anna", "password": PASSWORD}
    wrong = (
        401,
        "Wrong one-time code. It is in the container log and changes with every start.",
        "code",
    )
    assert _refused(browser.call("/api/v1/setup", form)) == wrong
    browser.site.throttle.succeeded("127.0.0.1")
    status, message, argument = _refused(
        browser.call("/api/v1/setup", {**form, "code": CODE, "password": "123"})
    )
    assert (status, argument) == (400, "password")
    # Django's own texts: too short, too common, only digits
    assert all(part in message for part in ("too short", "too common", "entirely numeric"))
    nameless = browser.call("/api/v1/setup", {**form, "code": CODE, "username": " "})
    assert _refused(nameless)[::2] == (400, "username")
    done = browser.call("/api/v1/setup", {**form, "code": "abcd efgh"})
    assert done.json()["next"] == "/app/"
    assert browser.client.get("/app/").status_code == 200
    assert browser.site.setup_code is None
    assert browser.client.get("/setup")["Location"] == "/login"
    account = account_model().objects.get()
    assert (account.username, account.is_staff, account.is_superuser) == ("anna", True, True)
    assert logged(events, Event.ACCOUNT_CREATED) == {"user": "anna", "role": "admin"}


def test_a_setup_whose_commit_lost_keeps_the_code_for_the_request_that_comes_again(
    web: WebFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PLN-05, DAT-11: the code is used up only with the commit that made the first account."""
    browser = web(accounts=())
    from django.contrib.auth import login  # noqa: PLC0415 - after Django setup

    tries: list[str] = []

    def lost_once(request: HttpRequest, account: AbstractBaseUser) -> None:
        tries.append("try")
        if len(tries) == 1:  # the account is made; the commit loses against another writer
            busy = sqlite3.OperationalError("database is locked")
            busy.sqlite_errorcode = 517  # SQLITE_BUSY_SNAPSHOT: the steward sends it again
            raise busy
        login(request, account)

    monkeypatch.setattr("app.entrypoints.web.sign_in.sign_in", lost_once)
    form = {"code": CODE, "username": "anna", "password": PASSWORD}
    lost = browser.call("/api/v1/setup", form)
    assert lost.status_code == 503  # the steward sends it again with the same request ID
    assert not account_model().objects.exists()
    assert browser.site.setup_code == CODE
    assert browser.call("/api/v1/setup", form).json()["next"] == "/app/"
    assert [account.username for account in account_model().objects.all()] == ["anna"]
    assert browser.site.setup_code is None


def test_the_setup_checks_the_code_first(web: WebFactory) -> None:
    browser = web(accounts=())
    wrong = browser.call("/api/v1/setup/code", {"code": "WRONG-CODE"})
    assert _refused(wrong)[::2] == (401, "code")
    browser.site.throttle.succeeded("127.0.0.1")
    assert browser.call("/api/v1/setup/code", {"code": CODE}).status_code == 204
    assert not account_model().objects.exists()


def test_the_password_rules_show_while_the_password_is_typed(web: WebFactory) -> None:
    browser = web(accounts=())

    def check(password: str) -> Response:
        return browser.call("/api/v1/setup/check", {"username": "anna", "password": password})

    assert len(check("123").json()["problems"]) == 3  # Django's own texts
    assert check(PASSWORD).json() == {"schema_version": 1, "problems": []}
    account_model().objects.create_user("anna", password=PASSWORD)
    assert check(PASSWORD).status_code == 409


def test_in_terminal_mode_nothing_checks_passwords_in_the_browser(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="terminal")
    form = {"username": "anna", "password": PASSWORD}
    assert browser.call("/api/v1/setup/check", form).status_code == 403


def test_in_terminal_mode_only_the_command_creates_the_first_account(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="terminal")
    assert _start(browser.text("/setup"))["mode"] == "terminal"
    form = {"username": "anna", "password": PASSWORD}
    assert browser.call("/api/v1/setup", form).status_code == 403
    assert browser.call("/api/v1/setup/code", {"code": CODE}).status_code == 403
    assert not account_model().objects.exists()


def test_in_first_visit_mode_no_code_is_asked(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="first_visit")
    assert _start(browser.text("/setup"))["mode"] == "first_visit"
    form = {"username": "anna", "password": PASSWORD}
    assert browser.call("/api/v1/setup", form).json()["next"] == "/app/"


def test_a_second_setup_finds_the_first_account_and_goes_to_the_login(web: WebFactory) -> None:
    browser = web(accounts=(), password_setup="first_visit")
    other = browser.browser()
    browser.text("/setup")
    form = {"username": "anna", "password": PASSWORD}
    assert other.call("/api/v1/setup", {**form, "username": "ben"}).json()["next"] == "/app/"
    assert _refused(browser.call("/api/v1/setup", form))[::2] == (409, None)
    assert [account.username for account in account_model().objects.all()] == ["ben"]
    assert browser.client.get("/setup")["Location"] == "/login"


def test_there_is_no_django_admin(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    assert browser.client.get("/admin/").status_code == 404


def test_an_administrator_without_superuser_manages_the_accounts(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    account_model().objects.create_user("cara", password=PASSWORD, is_staff=True)
    cara = Requester("cara", "admin")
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
    anna = Requester("anna", "admin")
    with pytest.raises(NotAllowedError) as refused:
        browser.site.call(AccountReport, "edit_password", "another long phrase", requester=anna)
    assert refused.value.message_key == "reauthentication_needed"
    preview = browser.site.call(
        AccountReport, "edit_password", "another long phrase", requester=anna, dry_run=True
    )
    assert not preview.changed


def test_pending_migrations_of_a_database_with_data_run_after_a_backup(
    web: WebFactory, events: pytest.LogCaptureFixture, paths: AppPaths
) -> None:
    from django.core.management import call_command  # noqa: PLC0415 - after setup

    browser = web()
    lock = paths.locks / "core.sqlite.migrate.lock"
    asked: list[str] = []
    assert django_setup.migrate(lock, lambda: asked.append("up to date")) == ()
    assert asked == []  # nothing pending: no backup
    call_command("migrate", "sessions", "zero", verbosity=0)
    backups = set(paths.backups.iterdir())
    applied = django_setup.migrate(lock, browser.site.app.actions["backup"])
    assert applied == ("sessions.0001_initial",)
    assert len(set(paths.backups.iterdir()) - backups) == 1
    migrations = [record for record in events.records if record.msg is Event.MIGRATION_APPLIED]
    assert getattr(migrations[-1], "migration", None) == "sessions.0001_initial"


def test_a_fresh_database_is_migrated_without_a_backup(paths: AppPaths) -> None:
    Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))
    assert django_setup.up_to_date(paths.core_db, paths.program_db)
    assert list(paths.backups.glob("*.tar*")) == []


def test_a_set_up_django_is_ready_without_fetching_the_secret_key(
    web: WebFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every request asks whether Django is ready; the key is needed only to set it up."""
    browser = web()

    def fetched(*_: object) -> bytes:
        raise AssertionError("the secret key was fetched")

    monkeypatch.setattr("app.entrypoints.web.interface.secret_key", fetched)
    DjangoInterface().ready(browser.site.app)


def test_the_setups_account_comes_from_the_catalog_into_the_audit_log(web: WebFactory) -> None:
    """LOG-14: `new user` makes the first account too, so that the audit log knows it."""
    browser = web(accounts=(), password_setup="first_visit")
    form = {"username": "anna", "password": PASSWORD}
    assert browser.call("/api/v1/setup/check", form).json()["problems"] == []  # a dry run
    assert browser.call("/api/v1/setup", form).json()["next"] == "/app/"
    with closing(live(browser.site.app.paths.core_db)) as connection:
        rows = connection.execute("SELECT actor, way, command, arguments FROM audit").fetchall()
    arguments = '{"first": true, "name": "anna", "password": "***", "role": "admin"}'
    assert rows == [("(setup)", "web", "new_user", arguments)]


def test_manage_refuses_djangos_own_server(cli: Callable[..., Run]) -> None:
    refused = cli("manage", "runserver")
    assert refused.code == ExitCode.USAGE
    assert "would start Django's own server" in refused.stderr


def test_a_database_from_a_newer_version_is_refused(
    cli: Callable[..., Run], paths: AppPaths
) -> None:
    """DAT-04: an older version never works on data a newer one migrated."""
    assert cli("status").code == ExitCode.SUCCESS
    with closing(live(paths.core_db)) as connection, connection:
        connection.execute(
            "INSERT INTO django_migrations (app, name, applied) VALUES ('jobs', '9999_later', '')"
        )
    refused = cli("status")
    assert refused.code == ExitCode.VERSION
    assert "jobs.9999_later" in refused.stderr
    with pytest.raises(UnsupportedVersionError) as error:
        django_setup.migrate(paths.locks / "core.sqlite.migrate.lock", None)
    assert error.value.params["migrations"] == "jobs.9999_later"


def test_manage_runs_djangos_commands_with_the_words_after_it(
    cli: Callable[..., Run], paths: AppPaths
) -> None:
    shown = cli("manage", "showmigrations", "accounts")
    assert shown.code == 0, shown.stderr
    assert "[X] 0001_initial" in shown.stdout
    assert paths.core_db.exists()
    helped = cli("manage", "migrate", "--help")
    assert (helped.code, "--noinput" in helped.stdout) == (0, True)
    for refused in ("createsuperuser", "changepassword", "no-such-command"):
        assert cli("manage", refused).code == ExitCode.USAGE


def test_the_setup_restores_a_backup_into_empty_data(web: WebFactory) -> None:
    """BAK-04: a new computer gets its accounts back from /data/backups, with the code."""
    browser = web(accounts=("anna",))
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    account_model().objects.all().delete()  # as an empty /config next to the old data volume
    assert _start(browser.text("/setup"))["backups"] == [backup.name]
    refused = browser.call("/api/v1/setup/restore", {"code": CODE, "backup": "x.tar.gz"})
    assert _refused(refused)[::2] == (400, "backup")
    queued = browser.call("/api/v1/setup/restore", {"code": CODE, "backup": backup.name})
    assert queued.status_code == 202
    job = queued.json()["job"]
    assert _start(browser.text(f"/setup?job={job}"))["job"] == job
    state = f"/api/v1/setup/restore/{job}"
    assert browser.client.get(state).json()["state"] == "running"
    assert browser.client.get("/api/v1/setup/restore/999").status_code == 404
    queue = browser.site.app.queue
    assert queue is not None
    assert queue.executor(logging.WARNING).run_one(job, lambda: False, tick=0.02)
    from django.db import connections  # noqa: PLC0415 - Django's, set up by the fixture

    # A web worker opens the restored file at its next request; the test client keeps its own.
    connections.close_all()
    assert browser.client.get(state).json() == {"schema_version": 1, "state": "done", "error": None}
    assert account_model().objects.filter(username="anna").exists()


def test_the_setup_restores_another_keys_backup_without_a_question(
    web: WebFactory, paths: AppPaths
) -> None:
    """BAK-03 soft, the default: a new installation's new key shows no box and asks nothing."""
    browser = web(accounts=("anna",))
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    account_model().objects.all().delete()
    (paths.config / "keys" / "backup_signing.key").unlink()  # as a new /config
    assert _start(browser.text("/setup"))["other_keys"] == {}
    job = browser.call("/api/v1/setup/restore", {"code": CODE, "backup": backup.name}).json()["job"]
    queue = browser.site.app.queue
    assert queue is not None
    assert queue.executor(logging.WARNING).run_one(job, lambda: False, tick=0.02)
    from django.db import connections  # noqa: PLC0415 - Django's, set up by the fixture

    connections.close_all()
    assert browser.client.get(f"/api/v1/setup/restore/{job}").json()["state"] == "done"


def test_strict_setup_shows_another_keys_fingerprint_and_restores_once_confirmed(
    tmp_path: Path,
) -> None:
    """BAK-03 strict: a new installation has a new key; the page shows the backup's, a box
    confirms it."""
    paths = program_with(tmp_path, "signature: soft", "signature: strict")
    browser = web_factory(paths)(accounts=("anna",))
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    old = cast("StatusReport", browser.site.app.actions["status"]()).backup_key
    account_model().objects.all().delete()
    (paths.config / "keys" / "backup_signing.key").unlink()  # as a new /config
    assert _start(browser.text("/setup"))["other_keys"] == {backup.name: old}
    queue = browser.site.app.queue
    assert queue is not None
    unconfirmed = browser.call("/api/v1/setup/restore", {"code": CODE, "backup": backup.name})
    queue.executor(logging.WARNING).run_one(unconfirmed.json()["job"], lambda: False, tick=0.02)
    failed = browser.client.get(f"/api/v1/setup/restore/{unconfirmed.json()['job']}").json()
    assert (failed["state"], old in failed["error"]) == ("failed", True)
    form = {"code": CODE, "backup": backup.name, "signed_by": old}
    job = browser.call("/api/v1/setup/restore", form).json()["job"]
    assert queue.executor(logging.WARNING).run_one(job, lambda: False, tick=0.02)
    from django.db import connections  # noqa: PLC0415 - Django's, set up by the fixture

    connections.close_all()
    assert browser.client.get(f"/api/v1/setup/restore/{job}").json()["state"] == "done"
    assert account_model().objects.filter(username="anna").exists()


def test_without_the_code_nothing_is_restored(web: WebFactory) -> None:
    browser = web(accounts=("anna",))
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    account_model().objects.all().delete()
    form = {"code": "WRONG-CODE", "backup": backup.name}
    assert browser.call("/api/v1/setup/restore", form).status_code == 401
    assert browser.site.call(JobList, "dir_job", "queued", reverse=True).jobs == ()


def test_the_setup_is_open_until_an_account_exists(web: WebFactory) -> None:
    """The module `accounts` answers, not Django's tables."""
    browser = web(accounts=())
    assert not browser.site.parts.accounts_exist()
    account_model().objects.create_user("anna", password=PASSWORD)
    assert browser.site.parts.accounts_exist()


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
                "src/islands/main.ts": {"file": "islands-FFFFFFFF.js"},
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
    assert '<script type="module" src="/static/build/vue/islands-FFFFFFFF.js"></script>' in login
    assert ("app-AAAAAAAA.js" in login, "pages-EEEEEEEE.js" in login) == (False, False)
    browser.sign_in()
    missing = browser.client.get("/no-such-page").text
    assert '<script type="module" src="/static/build/vue/pages-EEEEEEEE.js"></script>' in missing
    assert "islands-FFFFFFFF.js" not in missing
    page = browser.client.get("/app/events")
    assert page.content.decode() == app
    assert page["Content-Type"] == "text/html; charset=utf-8"
    assert page["Cache-Control"] == "no-store"
    assert '<use href="/static/build/vue/icons-DDDDDDDD.svg#triangle-alert">' in missing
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
    image = AppPaths(tmp_path / "app", paths.config, paths.data, paths.secrets)
    browser.site.app = replace(browser.site.app, paths=image)
    refused = browser.client.get("/login", headers=through)
    assert "unsafe" not in refused["Content-Security-Policy"]
    assert "@vite/client" not in refused.text


def test_only_in_development_mode_the_workbench_has_its_address_and_its_data(
    web: WebFactory, tmp_path: Path
) -> None:
    """UI-12: /api/v1/workbench gives the tokens and the contrast pairs behind the login."""
    browser = web()
    browser.site.assets = Assets(tmp_path)
    assert browser.client.get("/api/v1/workbench").status_code == 401
    browser.sign_in()
    build = tmp_path / "build" / "vue"
    (build / ".vite").mkdir(parents=True)
    (build / ".vite" / "manifest.json").write_text("{}", encoding="utf-8")
    (build / "index.html").write_text("<head></head>", encoding="utf-8")
    assert browser.client.get("/app/styleguide").status_code == 200
    response = browser.client.get("/api/v1/workbench")
    assert response["Cache-Control"] == "no-store"
    data = response.json()
    assert data["schema_version"] == 1
    tokens = {token["name"]: token for token in data["tokens"]}
    assert tokens["color-focus"]["dark"].startswith("#")
    assert tokens["space"]["dark"] is None
    pairs = {(pair["scheme"], pair["foreground"], pair["background"]) for pair in data["contrasts"]}
    assert {("light", "color-text", "color-surface"), ("dark", "color-ok", "color-ok-lt")} <= pairs
    assert set(data["contrasts"][0]) == {
        "foreground",
        "background",
        "scheme",
        "ratio",
        "minimum",
        "front",
        "back",
        "sufficient",
    }
    paths = browser.site.app.paths
    image = AppPaths(tmp_path / "app", paths.config, paths.data, paths.secrets)
    browser.site.app = replace(browser.site.app, paths=image)
    missing = browser.client.get("/api/v1/workbench")
    assert missing.status_code == 404
    assert missing["Content-Type"] == "application/json"
    assert browser.client.get("/app/styleguide").status_code == 404
    assert browser.client.get("/app/").status_code == 200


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
    (build / "index.html").write_text('<head></head><div id="app"></div>', encoding="utf-8")
    for path in ("/app/", "/app/events", "/app/no/such/view"):
        assert browser.text(path).endswith('</head><div id="app"></div>')


def test_the_app_page_names_a_nonce_of_its_own_for_codemirrors_style_element(
    web: WebFactory, tmp_path: Path
) -> None:
    """SEC-08: style elements only with the nonce of this answer; every other page has none."""
    browser = web()
    browser.site.assets = Assets(tmp_path)
    browser.sign_in()
    build = tmp_path / "build" / "vue"
    (build / ".vite").mkdir(parents=True)
    (build / ".vite" / "manifest.json").write_text("{}", encoding="utf-8")
    (build / "index.html").write_text("<head><title>App</title></head>", encoding="utf-8")
    nonces = []
    for _ in range(2):
        page = browser.client.get("/app/")
        found = re.search(r'<meta name="csp-nonce" content="([A-Za-z0-9_-]{22})">', page.text)
        assert found is not None
        nonces.append(found[1])
        styles = page["Content-Security-Policy"].split("style-src ")[1].split(";")[0]
        assert styles.split() == ["'self'", *INLINE_STYLES, f"'nonce-{found[1]}'"]
    assert nonces[0] != nonces[1]
    assert "nonce" not in browser.client.get("/api/v1/session")["Content-Security-Policy"]
    assert "nonce" not in browser.client.get("/login")["Content-Security-Policy"]


def test_the_session_tells_the_app_who_is_signed_in(web: WebFactory) -> None:
    """UI-05: the app reads the account, the program and the mode first."""
    browser = web()
    browser.sign_in()
    session = browser.client.get("/api/v1/session")
    program = browser.site.app.program
    account: dict[str, object] = {
        "name": "anna",
        "admin": True,
        "role": "admin",
        "commands": None,  # every one
        "theme": "system",
        "language": "en",
        "two_factor": None,  # a program without the block two-factor has no second factor
    }
    account["two_factor"] = False  # aquarium:block two-factor
    assert session.json() == {
        "schema_version": 1,
        "account": account,
        "program": {"name": program.name, "version": program.version},
        "development": True,  # a Git checkout
        "https": False,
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


def test_unknown_addresses_count_as_one_series_in_the_metrics(web: WebFactory) -> None:
    """DAT-17: a client asking for made-up addresses must not add a row to `metric` for each."""
    browser = web()
    browser.site.parts.metrics.meter.take()
    for number in range(20):
        browser.client.get(f"/no/such/page/{number}")
        browser.client.get(f"/api/v1/no-such-{number}")
    taken = browser.site.parts.metrics.meter.take()
    requests = {labels for name, labels in taken if name == "request"}
    assert len(requests) <= 2  # one per answer: the pattern of the app's pages, or `unmatched`
    assert not any("no-such" in labels or "/page/" in labels for labels in requests)


def test_the_clean_up_removes_only_the_sessions_that_ended(web: WebFactory) -> None:
    """DAT-17: a session lives for its cookie's age; then the clean-up removes its row."""
    browser = web(accounts=("anna", "ben"))
    from django.contrib.sessions.models import Session  # noqa: PLC0415 - Django is set up

    signed_in, ended = browser.browser(), browser.browser()
    signed_in.sign_in("ben")
    ended.sign_in("ben")
    key = ended.client.session.session_key
    assert Session.objects.count() == 2
    Session.objects.filter(session_key=key).update(
        expire_date=timezone.now() - timedelta(seconds=1)
    )
    assert DjangoInterface().forget_sessions(browser.site.app) == 1
    assert set(Session.objects.values_list("session_key", flat=True)) == {
        signed_in.client.session.session_key
    }
    assert DjangoInterface().forget_sessions(browser.site.app) == 0
    assert signed_in.client.get("/api/v1/session").status_code == 200  # the live one goes on


def test_the_migrations_hold_every_change_of_the_models(paths: AppPaths) -> None:
    """DAT-04: a model changed without its migration would fail only on the user's machine."""
    app = Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))
    DjangoInterface().ready(app)
    from django.core.management import call_command  # noqa: PLC0415 - Django is set up now

    try:
        call_command("makemigrations", "--check", "--dry-run", verbosity=0)
    except SystemExit as missing:  # Django exits with 1 when a migration is missing
        pytest.fail(
            f"a migration is missing (exit {missing.code}): "
            'scripts/dev scripts/migrations.py new <app> "<what it changes>"'
        )
