"""Access from outside through the wired program (UI-18, SEC-09, block `external-access`).

Each test calls the API as a script or another service would: with a bearer token, without a
session or a CSRF token, against temporary volumes. The accesses are made through the program's
store, as the commands of the accesses will.
"""

import base64
import contextlib
import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

# Any (QUA-02): the test client's extra headers and JSON answers.
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

import pytest
from django.urls import set_script_prefix

from app.entrypoints.web.base_path import wsgi_under_base_path
from app.entrypoints.web.protection import LoginThrottle
from app.entrypoints.web.proxies import VIA_PROXY, wsgi_behind_proxies
from app.entrypoints.web.throttle_store import DatabaseThrottleStore
from app.entrypoints.web.wsgi import wsgi_application
from app.kernel.errors import DomainError
from app.kernel.events import Event
from app.kernel.requester import TERMINAL
from app.modules.accounts import AccountReport, RoleReport
from app.modules.accounts.accesses import Access, AccessKind, AccessStore, CreatedAccess
from app.modules.backup import BackupReport
from app.platform.audit import AuditLog
from conftest import logged
from databases import live
from web_client import Web, WebFactory, account_model

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response

OUTSIDE = "192.0.2.7"  # an address of the documentation range: not loopback


def _store(web: Web) -> AccessStore:
    store = web.site.parts.accesses
    assert store is not None
    return store


def _create(  # noqa: PLR0913 - what an access is made of
    web: Web,
    user: str = "ben",
    role: str = "read",
    *,
    name: str = "script",
    kind: AccessKind = AccessKind.TOKEN,
    expires: datetime | None = None,
) -> CreatedAccess:
    now = datetime.now(UTC)
    return _store(web).create(user=user, name=name, kind=kind, role=role, expires=expires, now=now)


def _token(web: Web, user: str = "ben", role: str = "read", **more: Any) -> str:
    token = _create(web, user, role, **more).token
    assert token is not None
    return token


def _get(web: Web, path: str, token: str, **extra: Any) -> Response:
    return web.client.get(path, HTTP_AUTHORIZATION=f"Bearer {token}", **extra)


def _post(web: Web, path: str, token: str, body: object = None, **extra: Any) -> Response:
    return web.client.post(
        path,
        json.dumps({} if body is None else body),
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token}",
        **extra,
    )


def _error(response: Response) -> dict[str, Any]:
    body: dict[str, Any] = response.json()
    assert set(body) == {"schema_version", "error"}, body
    error: dict[str, Any] = body["error"]
    return error


def _client_token(web: Web, client_id: str, secret: str, **form: str) -> Response:
    basic = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
    return web.browser().client.post(
        "/o/token/",
        urlencode({"grant_type": "client_credentials", **form}),
        content_type="application/x-www-form-urlencoded",
        HTTP_AUTHORIZATION=f"Basic {basic}",
    )


def _core(web: Web) -> contextlib.closing[sqlite3.Connection]:
    return contextlib.closing(live(web.site.app.paths.core_db))


def test_a_personal_token_calls_as_its_user_without_session_or_csrf(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser)
    session = _get(browser, "/api/v1/session", token)
    assert session.status_code == 200
    account = session.json()["account"]
    assert (account["name"], account["role"], account["admin"]) == ("ben", "read", False)
    assert "edit_password" not in account["commands"]  # `reauthenticate`: never from outside
    assert "stop_job" not in account["commands"]  # level operate, beyond the access's role
    assert "dir_job" in account["commands"]
    assert not session.cookies  # no session, no CSRF cookie
    listed = _get(browser, "/api/v1/dir/job", token)
    assert listed.status_code == 200
    reported = _post(browser, "/api/v1/set", token, {"key": "ui.theme"})
    # Past the CSRF check without a token: the command itself asks for the version (If-Match).
    assert reported.status_code == 428


def test_the_bearer_token_wins_over_a_session_cookie(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    assert browser.sign_in().status_code == 200
    token = _token(browser)
    assert _get(browser, "/api/v1/session", token).json()["account"]["name"] == "ben"
    assert browser.client.get("/api/v1/session").json()["account"]["name"] == "anna"


def test_an_access_never_has_the_role_admin_and_refuses_what_its_role_does_not_grant(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    token = _token(browser, "anna", "operate", name="robot")  # anna is an administrator
    session = _get(browser, "/api/v1/session", token).json()["account"]
    assert (session["role"], session["admin"], session["commands"] is None) == (
        "operate",
        False,
        False,
    )
    audit = _get(browser, "/api/v1/dir/audit", token)
    assert (audit.status_code, _error(audit)["message"]) == (
        403,
        "Your role does not allow this command.",
    )
    assert logged(events, Event.ACCESS_REFUSED) == {
        "reason": "role",
        "user": "anna",
        "access": "robot",
        "command": "dir_audit",
    }
    password = _post(browser, "/api/v1/edit/password", token, {"password": "x" * 12})
    assert password.status_code == 403
    assert _get(browser, "/api/v1/status", token).status_code == 200


def test_an_access_with_the_role_operate_reads_the_events_and_one_with_read_does_not(
    web: WebFactory,
) -> None:
    """LOG-09: diagnosis from outside, as far as the access's role reaches."""
    browser = web(accounts=("anna", "ben"))
    operate = _token(browser, "ben", "operate", name="monitor")
    read = _token(browser, "ben", "read", name="script")
    assert _get(browser, "/api/v1/dir/event?level=error&since=7d", operate).status_code == 200
    unknown = _get(browser, "/api/v1/type/error?error_id=E-FFFF", operate)
    assert (unknown.status_code, _error(unknown)["exit_code"]) == (404, 5)
    assert _get(browser, "/api/v1/dir/event", read).status_code == 403
    assert _get(browser, "/api/v1/type/error?error_id=E-FFFF", read).status_code == 403


def test_an_access_with_the_role_admin_grants_nothing(web: WebFactory) -> None:
    browser = web()
    token = _token(browser, "anna", "admin")  # never made by the commands; refused all the same
    assert _get(browser, "/api/v1/session", token).json()["account"]["commands"] == []
    assert _get(browser, "/api/v1/status", token).status_code == 403


def test_an_access_shrinks_with_the_role_of_its_user(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser, "ben", "operate")
    assert "stop_job" in _get(browser, "/api/v1/session", token).json()["account"]["commands"]
    browser.site.call(
        AccountReport, "edit_user", "ben", role="read", requester=TERMINAL, confirmed=True
    )
    commands = _get(browser, "/api/v1/session", token).json()["account"]["commands"]
    assert "stop_job" not in commands
    assert "dir_job" in commands


@pytest.mark.parametrize("case", ["wrong", "empty", "expired", "revoked", "inactive"])
def test_a_token_that_does_not_work_answers_401_with_where_to_get_one(
    web: WebFactory, events: pytest.LogCaptureFixture, case: str
) -> None:
    browser = web(accounts=("anna", "ben"))
    makers: dict[str, Callable[[], str]] = {
        "wrong": lambda: "not-a-token",
        "empty": lambda: "",
        "expired": lambda: _token(browser, expires=datetime.now(UTC) - timedelta(seconds=1)),
        "revoked": lambda: _revoked(browser),
        "inactive": lambda: _inactive(browser),
    }
    token = makers[case]()
    refused = _get(browser, "/api/v1/session", token)
    assert refused.status_code == 401
    assert _error(refused)["exit_code"] == 2
    assert refused["WWW-Authenticate"] == (
        'Bearer error="invalid_token", '
        'resource_metadata="http://localhost/.well-known/oauth-protected-resource"'
    )
    reason = {"wrong": "unknown", "empty": "unknown", "revoked": "unknown"}.get(case, case)
    assert logged(events, Event.ACCESS_REFUSED)["reason"] == reason
    assert not token or token not in events.text  # never a token in the log


def _revoked(browser: Web) -> str:
    from oauth2_provider.models import get_access_token_model  # noqa: PLC0415 - set up now

    token = _token(browser)
    get_access_token_model().objects.all().delete()  # as a revocation does
    return token


def _inactive(browser: Web) -> str:
    token = _token(browser)
    account_model().objects.filter(username="ben").update(is_active=False)
    browser.site.call(
        AccountReport, "edit_user", "ben", role="read", requester=TERMINAL, confirmed=True
    )  # any change of an account raises the version the cache follows
    return token


def test_wrong_tokens_count_in_the_sign_in_throttle(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser)
    assert _get(browser, "/api/v1/session", "wrong").status_code == 401
    waiting = _get(browser, "/api/v1/session", token)
    assert waiting.status_code == 429
    assert int(waiting["Retry-After"]) >= 1
    assert "wrong access tokens" in waiting.json()["error"]["message"]  # not passwords
    other = browser.browser()
    other.client.defaults["REMOTE_ADDR"] = OUTSIDE
    assert _get(other, "/api/v1/session", token).status_code == 200  # per address
    assert browser.sign_in().status_code == 429  # the same throttle as the sign-in


def test_working_tokens_call_one_after_the_other_without_waiting(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser)
    assert [_get(browser, "/api/v1/dir/job", token).status_code for _ in range(5)] == [200] * 5


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/v1/confirmation"),
        ("post", "/api/v1/sign-in"),
        ("post", "/api/v1/setup"),
        ("get", "/api/v1/events"),
        ("post", "/api/v1/errors"),
        ("post", "/api/v1/vitals"),
        ("post", "/api/v1/uploads"),
    ],
)
def test_an_access_never_reaches_the_addresses_of_the_browser(
    web: WebFactory, method: str, path: str
) -> None:
    browser = web()
    token = _token(browser, "anna", "operate")
    answer = _post(browser, path, token) if method == "post" else _get(browser, path, token)
    assert answer.status_code == 403
    assert _error(answer)["message"].startswith("An access from outside never reaches")


def test_a_page_ignores_the_bearer_token(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser)
    page = _get(browser, "/app/", token)
    assert (page.status_code, page["Location"]) == (302, "/login?next=%2Fapp%2F")


def test_an_oauth_client_gets_a_token_of_its_user_with_the_access_role(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    created = _create(browser, "ben", "read", name="n8n", kind=AccessKind.CLIENT)
    assert created.client_id is not None and created.secret is not None
    answer = _client_token(browser, created.client_id, created.secret)
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert (body["token_type"], body["scope"], body["expires_in"]) == ("Bearer", "read", 3600)
    assert "refresh_token" not in body
    session = _get(browser, "/api/v1/session", body["access_token"]).json()["account"]
    assert (session["name"], session["role"]) == ("ben", "read")
    wider = _client_token(browser, created.client_id, created.secret, scope="operate")
    assert (wider.status_code, wider.json()["error"]) == (400, "invalid_scope")


def test_the_clean_up_removes_a_client_s_expired_tokens_and_keeps_personal_ones(
    web: WebFactory,
) -> None:
    """DAT-17: each fetch of client credentials adds a row; the expired ones go, nothing else."""
    browser = web(accounts=("anna", "ben"))
    from oauth2_provider.models import get_access_token_model  # noqa: PLC0415 - after setup

    created = _create(browser, "ben", "read", name="n8n", kind=AccessKind.CLIENT)
    assert created.client_id is not None and created.secret is not None
    for _ in range(3):
        assert _client_token(browser, created.client_id, created.secret).status_code == 200
    _create(browser, "ben", "read", name="script")
    tokens = get_access_token_model().objects
    now = datetime.now(UTC)
    tokens.update(expires=now - timedelta(minutes=1))
    store = _store(browser)
    assert store.forget_tokens(now) == 3
    # an expired personal token stays with its access, which shows it until its user deletes it
    assert list(tokens.values_list("aquarium_access__name", flat=True)) == ["script"]
    assert store.by_client(created.client_id) is not None
    assert _client_token(browser, created.client_id, created.secret).status_code == 200
    assert store.forget_tokens(now) == 0


def test_a_wrong_client_secret_counts_in_the_sign_in_throttle(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web(accounts=("anna", "ben"))
    created = _create(browser, "ben", "read", name="n8n", kind=AccessKind.CLIENT)
    assert created.client_id is not None and created.secret is not None
    wrong = _client_token(browser, created.client_id, "wrong")
    assert (wrong.status_code, wrong.json()["error"]) == (401, "invalid_client")
    assert logged(events, Event.ACCESS_REFUSED) == {"reason": "unknown", "client": "127.0.0.1"}
    assert _client_token(browser, created.client_id, created.secret).status_code == 401  # waits


def test_a_working_client_secret_forgets_no_failures_of_its_address(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    clock = [1000.0]
    browser.site.throttle = LoginThrottle(DatabaseThrottleStore(), clock=lambda: clock[0])
    created = _create(browser, "ben", "read", name="n8n", kind=AccessKind.CLIENT)
    assert created.client_id is not None and created.secret is not None
    assert browser.sign_in(password="wrong").status_code == 401
    clock[0] += 2
    assert _client_token(browser, created.client_id, created.secret).status_code == 200
    assert browser.sign_in(password="wrong").status_code == 401
    clock[0] += 1
    assert browser.site.throttle.wait("127.0.0.1") == 1  # the second failure waits 2 s


def test_an_expired_token_counts_no_failure_of_its_address(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser, expires=datetime.now(UTC) - timedelta(seconds=1))
    assert _get(browser, "/api/v1/session", token).status_code == 401
    assert browser.site.throttle.blocked("127.0.0.1") == 0
    working = _token(browser, name="another")
    assert _get(browser, "/api/v1/session", working).status_code == 200


def test_an_expired_client_gets_no_token(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    past = datetime.now(UTC) - timedelta(seconds=1)
    created = _create(browser, name="n8n", kind=AccessKind.CLIENT, expires=past)
    assert created.client_id is not None and created.secret is not None
    assert _client_token(browser, created.client_id, created.secret).status_code == 401


def test_tokens_and_secrets_are_stored_only_as_their_hash_in_the_core_database(
    web: WebFactory,
) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser)
    client = _create(browser, name="n8n", kind=AccessKind.CLIENT)
    assert client.client_id is not None and client.secret is not None
    issued = _client_token(browser, client.client_id, client.secret).json()["access_token"]
    with _core(browser) as core:
        dump = "\n".join(core.iterdump())
        tables = {row[0] for row in core.execute("SELECT name FROM sqlite_master")}
    for secret in (token, client.secret, issued):
        assert secret not in dump
    assert {"access", "oauth2_provider_accesstoken", "oauth2_provider_application"} <= tables
    program = browser.site.app.paths.program_db
    with contextlib.closing(live(program)) as other:
        names = {row[0] for row in other.execute("SELECT name FROM sqlite_master")}
    assert not {name for name in names if name.startswith("oauth2_provider") or name == "access"}


def test_the_audit_log_names_the_user_and_the_access(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser, "ben", "read", name="home")
    read = _get(browser, "/api/v1/set?" + urlencode({"key": "ui.theme", "user": "ben"}), token)
    assert read.status_code == 200, read.content
    change = {"key": "ui.theme", "value": "dark", "user": "ben"}
    done = _post(browser, "/api/v1/set", token, change, HTTP_IF_MATCH=read["ETag"])
    assert done.status_code == 200, done.content
    (entry,) = AuditLog(lambda: datetime.now(UTC)).latest(1)
    assert (entry.actor, entry.way, entry.command, entry.access) == ("ben", "api", "set", "home")
    listed = AuditLog(lambda: datetime.now(UTC)).latest(10, access="home")
    assert [e.id for e in listed] == [entry.id]


def test_a_job_queued_through_an_access_runs_with_it_and_names_it(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser, "ben", "read", name="home")
    queued = _post(browser, "/api/v1/export/job", token)
    assert queued.status_code == 202, queued.content
    browser.wait()
    status = _get(browser, queued["Location"], token).json()
    assert (status["job"]["state"], status["error"]) == ("finished", None)
    (entry,) = AuditLog(lambda: datetime.now(UTC)).latest(1)
    assert (entry.actor, entry.command, entry.access) == ("ben", "export_job", "home")


def test_the_first_use_is_logged_once(web: WebFactory, events: pytest.LogCaptureFixture) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser, name="home")
    for _ in range(3):
        assert _get(browser, "/api/v1/dir/job", token).status_code == 200
    assert logged(events, Event.ACCESS_FIRST_USED) == {"user": "ben", "access": "home"}
    found = _store(browser).find("ben", "home")
    assert found is not None and found.last_used is not None


def test_a_token_without_https_from_another_machine_is_warned_about_once(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web(accounts=("anna", "ben"))
    token = _token(browser, name="home")
    assert _get(browser, "/api/v1/dir/job", token).status_code == 200  # loopback: no warning
    assert not [r for r in events.records if r.msg is Event.ACCESS_WITHOUT_HTTPS]
    for _ in range(2):
        assert _get(browser, "/api/v1/dir/job", token, REMOTE_ADDR=OUTSIDE).status_code == 200
    secure = _get(browser, "/api/v1/dir/job", token, REMOTE_ADDR=OUTSIDE, secure=True)
    assert secure.status_code == 200
    assert logged(events, Event.ACCESS_WITHOUT_HTTPS) == {
        "user": "ben",
        "access": "home",
        "client": OUTSIDE,
        "via": "direct",
    }


def test_a_token_through_a_trusted_proxy_without_https_names_the_proxy(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    """SEC-07: the proxy spoke plain HTTP to the client, or did not say it spoke HTTPS."""
    browser = web(accounts=("anna", "ben"))
    token = _token(browser, name="home")
    through = {"REMOTE_ADDR": OUTSIDE, VIA_PROXY: True}
    assert _get(browser, "/api/v1/dir/job", token, **through).status_code == 200
    assert logged(events, Event.ACCESS_WITHOUT_HTTPS)["via"] == "proxy"


def _through_the_wsgi_server(web: Web, path: str, address: str, **headers: str) -> Any:
    """A GET as Granian hands it to the web: the trusted proxies, the base path, then Django."""
    return _answer_of_the_wsgi_server(web, path, address, **headers)[2]


def _answer_of_the_wsgi_server(
    web: Web, path: str, address: str, **headers: str
) -> tuple[int, dict[str, str], Any]:
    """Status, headers and JSON body of a GET through the WSGI server, as processes.web wraps it."""
    django = wsgi_under_base_path(wsgi_application(web.site), web.site.base_path)
    application = wsgi_behind_proxies(django, web.site.proxies)
    environ: dict[str, Any] = {}
    setup_testing_defaults(environ)
    environ.update(PATH_INFO=path, REMOTE_ADDR=address, HTTP_HOST="nas.example.org")
    environ.update(
        {f"HTTP_{name.upper().replace('-', '_')}": value for name, value in headers.items()}
    )
    started: list[Any] = []

    def start_response(status: str, given: list[tuple[str, str]], *_: object) -> None:
        started.extend((int(status.split(maxsplit=1)[0]), dict(given)))

    answer = application(environ, start_response)  # type: ignore[arg-type]  # the test's `start_response`
    try:
        body = json.loads(b"".join(answer))
    finally:
        answer.close()  # type: ignore[attr-defined]  # Django's response ends the request
        set_script_prefix(
            "/"
        )  # the handler kept this request's; Django's test client never sets it
    return started[0], started[1], body


def test_behind_a_trusted_proxy_with_https_the_oauth_addresses_say_https(web: WebFactory) -> None:
    """SEC-07, MCP-05: issuer, endpoints and the resource, as a client reaches them."""
    browser = web({"WEB_TRUSTED_PROXIES": "172.18.0.0/16", "WEB_ALLOWED_HOSTS": "nas.example.org"})
    forwarded = {"X-Forwarded-For": "192.168.1.20", "X-Forwarded-Proto": "https"}
    server = _through_the_wsgi_server(
        browser, "/.well-known/oauth-authorization-server", "172.18.0.5", **forwarded
    )
    assert server["issuer"] == "https://nas.example.org"
    assert server["token_endpoint"] == "https://nas.example.org/o/token/"
    assert server["authorization_endpoint"] == "https://nas.example.org/o/authorize/"
    resource = _through_the_wsgi_server(
        browser, "/.well-known/oauth-protected-resource/mcp", "172.18.0.5", **forwarded
    )
    assert resource["resource"] == "https://nas.example.org/mcp"
    direct = _through_the_wsgi_server(
        browser, "/.well-known/oauth-authorization-server", "192.168.1.20", **forwarded
    )
    assert direct["issuer"] == "http://nas.example.org"  # another machine says nothing


def test_below_a_base_path_the_oauth_addresses_name_it_in_both_forms_of_the_metadata(
    web: WebFactory,
) -> None:
    """SEC-07, RFC 8414, RFC 9728: a client asks at the root with the path behind, or below it."""
    browser = web(
        {
            "WEB_TRUSTED_PROXIES": "172.18.0.0/16",
            "WEB_ALLOWED_HOSTS": "nas.example.org",
            "WEB_BASE_PATH": "/aquarium",
        }
    )
    forwarded = {"X-Forwarded-For": "192.168.1.20", "X-Forwarded-Proto": "https"}
    program = "https://nas.example.org/aquarium"
    for path in (
        "/.well-known/oauth-authorization-server/aquarium",
        "/aquarium/.well-known/oauth-authorization-server",
    ):
        server = _through_the_wsgi_server(browser, path, "172.18.0.5", **forwarded)
        assert server["issuer"] == program
        assert server["token_endpoint"] == f"{program}/o/token/"
        assert server["authorization_endpoint"] == f"{program}/o/authorize/"
    for path in (
        "/.well-known/oauth-protected-resource/aquarium/mcp",
        "/aquarium/.well-known/oauth-protected-resource/mcp",
    ):
        resource = _through_the_wsgi_server(browser, path, "172.18.0.5", **forwarded)
        assert resource["resource"] == f"{program}/mcp"
        assert resource["authorization_servers"] == [program]
    api = _through_the_wsgi_server(
        browser, "/.well-known/oauth-protected-resource/aquarium", "172.18.0.5", **forwarded
    )
    assert api["resource"] == program
    direct = _through_the_wsgi_server(
        browser, "/.well-known/oauth-authorization-server", "192.168.1.20"
    )
    assert direct["issuer"] == "http://nas.example.org"  # at the container, without the path


def test_below_a_base_path_a_401_names_the_metadata_at_the_root_with_the_path(
    web: WebFactory,
) -> None:
    """RFC 9728: the address of the metadata puts the path behind `/.well-known/…`."""
    browser = web({"WEB_ALLOWED_HOSTS": "nas.example.org", "WEB_BASE_PATH": "/aquarium"})
    status, headers, _body = _answer_of_the_wsgi_server(
        browser, "/aquarium/api/v1/dir/job", OUTSIDE, Authorization="Bearer wrong"
    )
    assert status == 401
    metadata = "http://nas.example.org/.well-known/oauth-protected-resource/aquarium"
    assert headers["WWW-Authenticate"] == (
        f'Bearer error="invalid_token", resource_metadata="{metadata}"'
    )


def test_the_metadata_names_the_endpoints_and_nothing_the_program_does_not_offer(
    web: WebFactory,
) -> None:
    """UI-18, MCP-05: client credentials, and the authorization code with PKCE S256 only."""
    browser = web()
    server = browser.client.get("/.well-known/oauth-authorization-server")
    assert server.status_code == 200
    body = server.json()
    assert body["token_endpoint"] == "http://localhost/o/token/"
    assert body["revocation_endpoint"] == "http://localhost/o/revoke_token/"
    assert body["authorization_endpoint"] == "http://localhost/o/authorize/"
    assert body["grant_types_supported"] == [
        "client_credentials",
        "authorization_code",
        "refresh_token",
    ]
    assert body["response_types_supported"] == ["code"]
    assert body["code_challenge_methods_supported"] == ["S256"]
    assert body["authorization_response_iss_parameter_supported"] is True
    # neither registration nor metadata documents until an administrator allows them
    assert body["client_id_metadata_document_supported"] is False
    assert not {"registration_endpoint", "introspection_endpoint"} & set(body)
    resource = browser.client.get("/.well-known/oauth-protected-resource")
    assert resource.status_code == 200
    assert resource.json()["bearer_methods_supported"] == ["header"]
    assert browser.client.get("/o/authorize/").status_code == 302  # signed out: the login


def _access(access_id: int) -> Access:
    moment = datetime(2026, 11, 13, tzinfo=UTC)
    return Access(access_id, "script", "ben", AccessKind.TOKEN, "read", moment, None, None)


class _Limit:
    """Counts like the call limit: the second call of a key in a minute waits."""

    def __init__(self) -> None:
        self.taken: list[str] = []

    def take(self, account: str, _command: str, per_minute: int) -> int:
        self.taken.append(account)
        return 30 if self.taken.count(account) > per_minute else 0


def _call(limit: _Limit, access: Access | None, user: str = "ben") -> None:
    web: Any = SimpleNamespace(parts=SimpleNamespace(call_limit=limit))
    request: Any = SimpleNamespace(user=SimpleNamespace(username=user), access=access)
    entry: Any = SimpleNamespace(key="dir_thing", calls_per_minute=1)
    from app.entrypoints.web import api  # noqa: PLC0415 - Django is set up by `web`

    api._throttle(request, web, entry)


def test_calls_per_minute_count_per_user_and_per_access(web: WebFactory) -> None:
    web()
    limit = _Limit()
    _call(limit, _access(access_id=1))
    assert limit.taken == ["ben", "access:1"]
    from app.entrypoints.web.api_calls import RequestError  # noqa: PLC0415 - Django set up by `web`

    with pytest.raises(RequestError) as waiting:
        _call(limit, _access(access_id=2))  # the user's minute is used up
    assert waiting.value.params["seconds"] == 30
    other = _Limit()
    other.taken = ["someone"]
    _call(other, _access(access_id=3), user="cleo")
    with pytest.raises(RequestError):
        _call(other, _access(access_id=3), user="dan")  # the access's own minute is used up


def test_a_backup_downloads_from_outside_when_the_role_lists_backups(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    address = f"/api/v1/downloads/backup/{backup.name}"
    browser.site.call(
        RoleReport, "new_role", "keeper", allow="dir backup", requester=TERMINAL, confirmed=True
    )
    browser.site.call(
        AccountReport, "edit_user", "ben", role="keeper", requester=TERMINAL, confirmed=True
    )
    keeper = _token(browser, "ben", "keeper", name="nas")
    whole = _get(browser, address, keeper)
    assert whole.status_code == 200
    content = b"".join(whole.streaming_content)  # type: ignore[attr-defined]  # a streamed answer
    assert content == (browser.site.app.paths.data / "backups" / backup.name).read_bytes()
    part = _get(browser, address, keeper, HTTP_RANGE="bytes=0-9")
    assert (part.status_code, part["Content-Range"]) == (206, f"bytes 0-9/{backup.size}")
    # anna is an administrator, but her access never is; ben's role without the right refuses too.
    for token in (_token(browser, "anna", "operate", name="robot"), _token(browser, "ben")):
        refused = _get(browser, address, token)
        assert refused.status_code == 403
    assert _get(browser, address, "wrong").status_code == 401


def test_the_accesses_of_a_custom_role_follow_its_name_and_keep_it_from_going(
    web: WebFactory,
) -> None:
    browser = web(accounts=("anna", "ben"))
    call = browser.site.call
    call(RoleReport, "new_role", "keeper", allow="dir backup", requester=TERMINAL, confirmed=True)
    call(AccountReport, "edit_user", "ben", role="keeper", requester=TERMINAL, confirmed=True)
    keeper = _token(browser, "ben", "keeper", name="nas")
    call(RoleReport, "ren_role", "keeper", "vault", requester=TERMINAL, confirmed=True)
    access = _store(browser).find("ben", "nas")
    assert access is not None
    assert access.role == "vault"
    assert _get(browser, "/api/v1/dir/backup", keeper).status_code == 200
    call(AccountReport, "edit_user", "ben", role="read", requester=TERMINAL, confirmed=True)
    with pytest.raises(DomainError) as held:
        call(RoleReport, "del_role", "vault", requester=TERMINAL, confirmed=True)
    assert (held.value.message_key, held.value.params["accesses"]) == ("role_held", 1)


def test_an_access_reads_the_openapi_document(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    document = _get(browser, "/api/openapi.json", _token(browser))
    assert document.status_code == 200
    assert "bearer" in document.json()["components"]["securitySchemes"]
    assert not document.cookies
    refused = _get(browser, "/api/openapi.json", "wrong")
    assert (refused.status_code, "WWW-Authenticate" in refused) == (401, True)


def test_the_door_opens_what_the_document_says_is_open_from_outside(web: WebFactory) -> None:
    from app.entrypoints.web.outside.door import open_from_outside  # noqa: PLC0415 - set up now

    browser = web()
    assert browser.sign_in().status_code == 200
    document = browser.client.get("/api/openapi.json").json()
    examples = {"{job}": "1", "{upload}": "0" * 32, "{purpose}": "backup", "{key}": "x.tar.gz"}
    for address, item in document["paths"].items():
        concrete = address
        for placeholder, value in examples.items():
            concrete = concrete.replace(placeholder, value)
        for operation in item.values():
            info = operation["x-aquarium"]
            # A command's address is always open: its role decides, after the door (403).
            expected = True if "command" in info else info["outside"]
            assert open_from_outside(concrete) is expected, address
