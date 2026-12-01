"""Managing the accesses from outside through the wired program (UI-18, SEC-09, LOG-06).

The terminal and the API create, list and revoke accesses as a user would; the token that comes
back once is then used as another program would use it, with a bearer token.
"""

import base64
import contextlib
import json
from collections.abc import Callable

# Any (QUA-02): the test client's extra headers and JSON answers.
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

import pytest

from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from conftest import Run, logged
from databases import live
from web_client import PASSWORD, Web, WebFactory

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response

type Cli = Callable[..., Run]


def _post(browser: Web, path: str, body: object = None) -> Response:
    return browser.client.post(
        path,
        json.dumps({} if body is None else body),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=browser.token(),
    )


def _delete(browser: Web, path: str, **query: object) -> Response:
    return browser.client.delete(f"{path}?{urlencode(query)}", HTTP_X_CSRFTOKEN=browser.token())


def _bearer(browser: Web, token: str, path: str = "/api/v1/dir/job") -> Response:
    return browser.browser().client.get(path, HTTP_AUTHORIZATION=f"Bearer {token}")


def _signed_in(web: WebFactory, name: str = "ben") -> Web:
    browser = web(accounts=("anna", "ben"))
    assert browser.sign_in(name).status_code == 200
    return browser


def _confirmed(browser: Web) -> None:
    assert _post(browser, "/api/v1/confirmation", {"password": PASSWORD}).status_code == 204


def _created(browser: Web, name: str = "script", **more: object) -> dict[str, Any]:
    response = _post(browser, "/api/v1/new/access", {"name": name, "role": "read", **more})
    assert response.status_code == 200, response.json()
    body: dict[str, Any] = response.json()
    return body


def test_the_terminal_creates_lists_and_revokes_an_access_for_a_user(
    web: WebFactory, cli: Cli
) -> None:
    browser = web(accounts=("anna", "ben"))
    made = cli("new", "access", "script", "--role", "read", "--user", "ben")
    assert made.code == ExitCode.SUCCESS, made.stderr
    lines = made.stdout.splitlines()
    assert lines[0] == "The access script of ben was created."
    assert "never again" in lines[2]
    token = lines[3].removeprefix("  Token: ")
    assert _bearer(browser, token).status_code == 200
    listed = cli("dir", "access").stdout
    assert "ben/script" in listed and "role read" in listed and "never used" not in listed
    assert token not in listed
    refused = cli("new", "access", "other", "--role", "read")
    assert (refused.code, "The terminal is no user" in refused.stderr) == (ExitCode.USAGE, True)
    assert cli("del", "access", "script", "--user", "ben", "--yes").code == ExitCode.SUCCESS
    assert _bearer(browser, token).status_code == 401


def test_the_terminal_prints_a_client_s_id_and_secret_once(web: WebFactory, cli: Cli) -> None:
    web(accounts=("anna", "ben"))
    made = cli("new", "access", "n8n", "--kind", "client", "--role", "operate", "--user", "ben")
    out = made.stdout
    assert "Client ID: " in out and "Client secret: " in out and "/o/token/" in out
    assert "never expires" not in out and "expires " in out
    forever = cli("new", "access", "home", "--role", "read", "--never", "--user", "ben")
    assert "never expires" in forever.stdout
    twice = cli("new", "access", "x", "--role", "read", "--never", "--days", "5", "--user", "ben")
    assert twice.code == ExitCode.USAGE


def test_a_user_creates_their_own_access_after_confirming_their_password(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = _signed_in(web)
    unconfirmed = _post(browser, "/api/v1/new/access", {"name": "script", "role": "read"})
    assert unconfirmed.status_code == 403
    preview = _post(
        browser, "/api/v1/new/access", {"name": "script", "role": "read", "dry_run": True}
    )
    assert preview.status_code == 200
    assert preview.json()["token"] is None
    _confirmed(browser)
    body = _created(browser)
    assert (body["changed"], body["access"]["user"], body["access"]["kind"]) == (
        True,
        "ben",
        "token",
    )
    token = body["token"]
    assert _bearer(browser, token).status_code == 200
    assert logged(events, Event.ACCESS_CREATED)["by"] == "ben"
    assert token not in events.text
    listed = browser.client.get("/api/v1/dir/access").json()
    assert [a["name"] for a in listed["accesses"]] == ["script"]
    assert token not in json.dumps(listed)
    assert [r["name"] for r in listed["offer"]["roles"]] == ["read", "operate"]
    assert listed["offer"]["days"] == 90


def test_a_role_beyond_the_user_s_own_is_refused(web: WebFactory) -> None:
    browser = _signed_in(web)
    _confirmed(browser)
    for role in ("admin", "nobody"):
        refused = _post(browser, "/api/v1/new/access", {"name": "script", "role": role})
        assert refused.status_code == 422
        assert "possible: read, operate" in refused.json()["error"]["message"]


def test_users_see_their_own_and_administrators_every_user_s(web: WebFactory) -> None:
    ben = _signed_in(web)
    _confirmed(ben)
    _created(ben)
    anna = ben.browser()
    assert anna.sign_in("anna").status_code == 200
    _confirmed(anna)
    _created(anna, "robot")
    every = anna.client.get("/api/v1/dir/access").json()["accesses"]
    assert [(a["user"], a["name"]) for a in every] == [("anna", "robot"), ("ben", "script")]
    assert [a["name"] for a in ben.client.get("/api/v1/dir/access").json()["accesses"]] == [
        "script"
    ]
    assert ben.client.get("/api/v1/dir/access", {"user": "anna"}).status_code == 403
    for_other = _post(anna, "/api/v1/new/access", {"name": "x", "role": "read", "user": "ben"})
    assert for_other.status_code == 403
    assert "administrators neither" in for_other.json()["error"]["message"]
    revoked = _delete(anna, "/api/v1/del/access", name="script", user="ben", confirm="true")
    assert revoked.status_code == 200
    assert ben.client.get("/api/v1/dir/access").json()["accesses"] == []


def test_an_access_never_manages_accesses_whatever_its_role(web: WebFactory, cli: Cli) -> None:
    browser = web(accounts=("anna", "ben"))
    made = cli("new", "access", "robot", "--role", "operate", "--user", "anna")
    token = made.stdout.splitlines()[3].removeprefix("  Token: ")
    outside = browser.browser().client
    bearer: dict[str, Any] = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    assert outside.get("/api/v1/dir/access", **bearer).status_code == 403
    for path in ("/api/v1/new/access", "/api/v1/export/access"):
        body = json.dumps({"name": "more", "role": "read"} if "new" in path else {})
        answer = outside.post(path, body, content_type="application/json", **bearer)
        assert answer.status_code == 403, path
    gone = outside.delete("/api/v1/del/access?name=robot&confirm=true", **bearer)
    assert gone.status_code == 403
    session = outside.get("/api/v1/session", **bearer).json()["account"]
    assert not {"dir_access", "export_access", "new_access", "del_access"} & set(
        session["commands"]
    )


def test_a_revoked_client_gets_no_token_and_its_tokens_stop(web: WebFactory, cli: Cli) -> None:
    browser = web(accounts=("anna", "ben"))
    made = cli("new", "access", "n8n", "--kind", "client", "--role", "read", "--user", "ben")
    lines = made.stdout.splitlines()
    client_id = lines[3].removeprefix("  Client ID: ")
    secret = lines[4].removeprefix("  Client secret: ")
    basic = base64.b64encode(f"{client_id}:{secret}".encode()).decode()

    def token() -> Response:
        return browser.browser().client.post(
            "/o/token/",
            urlencode({"grant_type": "client_credentials"}),
            content_type="application/x-www-form-urlencoded",
            HTTP_AUTHORIZATION=f"Basic {basic}",
        )

    issued = token()
    assert issued.status_code == 200
    bearer = issued.json()["access_token"]
    assert _bearer(browser, bearer).status_code == 200
    assert cli("del", "access", "n8n", "--user", "ben", "--yes").code == ExitCode.SUCCESS
    assert _bearer(browser, bearer).status_code == 401
    assert token().status_code == 401


def test_deleting_a_user_revokes_their_accesses(
    web: WebFactory, cli: Cli, events: pytest.LogCaptureFixture
) -> None:
    browser = web(accounts=("anna", "ben"))
    made = cli("new", "access", "script", "--role", "read", "--user", "ben")
    token = made.stdout.splitlines()[3].removeprefix("  Token: ")
    assert cli("del", "user", "ben", "--yes").code == ExitCode.SUCCESS
    assert _bearer(browser, token).status_code == 401
    fields = logged(events, Event.ACCESS_REVOKED)
    assert (fields["user"], fields["access"], fields["reason"]) == ("ben", "script", "user_deleted")
    with contextlib.closing(live(browser.site.app.paths.core_db)) as core:
        assert core.execute("SELECT count(*) FROM access").fetchone() == (0,)
        assert core.execute("SELECT count(*) FROM oauth2_provider_accesstoken").fetchone() == (0,)


def test_the_export_holds_only_one_s_own_accesses_and_never_a_token(web: WebFactory) -> None:
    ben = _signed_in(web)
    _confirmed(ben)
    token = _created(ben)["token"]
    anna = ben.browser()
    anna.sign_in("anna")
    _confirmed(anna)
    _created(anna, "robot")
    queued = _post(ben, "/api/v1/export/access")
    assert queued.status_code == 202
    ben.wait()
    job = ben.client.get(queued.headers["Location"]).json()
    name = job["result"]["file"]
    download = ben.client.get(f"/api/v1/downloads/export/{name}")
    assert download.status_code == 200
    text = b"".join(download.streaming_content).decode("utf-8-sig")  # type: ignore[attr-defined]  # a streamed answer
    rows = text.splitlines()
    assert rows[0].startswith("name,user,kind,role,created,expires,last_used,expired")
    assert len(rows) == 2 and rows[1].startswith("script,ben,token,read,")
    assert token not in text
