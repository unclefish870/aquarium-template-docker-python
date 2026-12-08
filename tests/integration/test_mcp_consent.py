"""An MCP client signs its user in over the network (MCP-05, UI-03, UI-18, SEC-09, LOG-06).

The whole way an MCP client such as Claude Code takes, against the wired program and temporary
volumes: it registers itself (RFC 7591) or names its metadata document (CIMD), opens the consent
page with PKCE and the resource `/mcp` (RFC 8707), the user signs in, confirms the password and
allows it with a role; the client trades the code for tokens and calls MCP. Only the settings
`mcp.open_registration` and `mcp.client_ids` let a client come, and the user's connection decides
every token after that.
"""

import base64
import hashlib
import json
import re
import secrets
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta

# Any (QUA-02): JSON of the consent page and the answers.
from typing import TYPE_CHECKING, Any, ClassVar
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from django.test.client import Client

from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.requester import TERMINAL
from app.modules.accounts.accesses import Access, AccessKind
from app.modules.system import SettingsView
from conftest import Run, logged
from mcp_client import BASE, OUTSIDE, access_store, call_tool, raw, tool_names
from web_client import PASSWORD, Web, WebFactory

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response

type Cli = Callable[..., Run]

# What one address may register per hour (outside/clients.py).
REGISTRATIONS_PER_HOUR = 10
REDIRECT = "http://127.0.0.1:33418/callback"
RESOURCE = f"{BASE}/mcp"
METADATA = "https://client.example/oauth/metadata.json"


def _pkce() -> tuple[str, str]:
    """A code verifier and its S256 challenge."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _register(
    client: Client, name: str = "Claude Code", more: Mapping[str, object] | None = None
) -> Response:
    """A client registers itself, as Claude Code does (RFC 7591)."""
    metadata = {
        "client_name": name,
        "redirect_uris": [REDIRECT],
        "grant_types": ["authorization_code", "refresh_token"],
        "token_endpoint_auth_method": "none",
        **(more or {}),
    }
    body = json.dumps(metadata)
    answer: Response = client.post(
        "/o/register/", body, content_type="application/json", REMOTE_ADDR=OUTSIDE
    )
    return answer


def _authorize(
    browser: Web,
    client_id: str,
    challenge: str,
    script_name: str = "",
    **more: str,
) -> Response:
    query = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": "s-1",
        "resource": RESOURCE,
        **more,
    }
    sent = {key: value for key, value in query.items() if value}  # "" leaves a field out
    answer: Response = browser.client.get(
        f"/o/authorize/?{urlencode(sent)}", SCRIPT_NAME=script_name
    )
    return answer


def _start(page: Response) -> dict[str, Any]:
    """The island's start values, as the consent page holds them."""
    assert page.status_code == 200, page.content
    found = re.search(r'<script id="island-start" type="application/json">(.*?)</script>',
                      page.content.decode(), re.DOTALL)  # fmt: skip
    assert found is not None
    start: dict[str, Any] = json.loads(found.group(1))
    return start


def _answer(browser: Web, start: Mapping[str, Any], role: str = "read", **more: str) -> Response:
    """The island's real form: the forwarded fields, the role and the expiry."""
    fields = {**start["form"], "scope": role, "allow": "true", "days": "90", **more}
    return browser.post(start["action"], {k: v for k, v in fields.items() if v is not None})


def _back(answer: Response) -> dict[str, str]:
    """Where the browser goes back to the client, with what it carries."""
    assert answer.status_code == 302, answer.content
    location = urlsplit(answer["Location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == REDIRECT
    return {key: values[0] for key, values in parse_qs(location.query).items()}


def _tokens(client: Client, client_id: str, code: str, verifier: str | None) -> Response:
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "client_id": client_id,
        **({} if verifier is None else {"code_verifier": verifier}),
    }
    answer: Response = client.post("/o/token/", data, REMOTE_ADDR=OUTSIDE)
    return answer


def _refresh(client: Client, client_id: str, token: str) -> Response:
    data = {"grant_type": "refresh_token", "refresh_token": token, "client_id": client_id}
    answer: Response = client.post("/o/token/", data, REMOTE_ADDR=OUTSIDE)
    return answer


def _signed_in(browser: Web, user: str = "ben", *, confirmed: bool = True) -> Web:
    assert browser.sign_in(user).status_code == 200
    if confirmed:
        answer = browser.call("/api/v1/confirmation", {"password": PASSWORD})
        assert answer.status_code == 204
    return browser


def _connect(browser: Web, client_id: str, role: str = "read", user: str = "ben") -> dict[str, Any]:
    """The whole sign-in of a client for a user; the client's tokens."""
    verifier, challenge = _pkce()
    start = _start(_authorize(_signed_in(browser.browser(), user), client_id, challenge))
    back = _back(_answer(_signed_in(browser.browser(), user), start, role))
    tokens = _tokens(browser.client, client_id, back["code"], verifier)
    assert tokens.status_code == 200, tokens.content
    found: dict[str, Any] = tokens.json()
    return found


def _set(browser: Web, key: str, value: str) -> None:
    """An administrator's change of a setting, which counts at once."""
    browser.site.call(SettingsView, "set", key, value, requester=TERMINAL)


def _registered(browser: Web, name: str = "Claude Code") -> str:
    _set(browser, "mcp.open_registration", "true")
    answer = _register(browser.client, name)
    assert answer.status_code == 201, answer.content
    client_id: str = answer.json()["client_id"]
    return client_id


def _connection(browser: Web, user: str, client_id: str) -> Access | None:
    return access_store(browser).connection(user, client_id)


def test_a_registered_client_reads_and_deletes_its_registration_but_never_changes_it(
    web: WebFactory,
) -> None:
    """RFC 7592 without update: a change would pass by the checks of the registration."""
    browser = web(accounts=("anna", "ben"))
    _set(browser, "mcp.open_registration", "true")
    registered = _register(browser.client, "Claude Code").json()
    where = urlsplit(registered["registration_client_uri"]).path
    bearer = {"Authorization": f"Bearer {registered['registration_access_token']}"}
    client = browser.client
    assert client.get(where, headers=bearer).json()["client_id"] == registered["client_id"]
    changed = json.dumps({**registered, "grant_types": ["client_credentials"]})
    assert client.put(where, changed, "application/json", headers=bearer).status_code == 405
    assert client.delete(where, headers=bearer).status_code == 204


def test_a_registered_client_signs_its_user_in_on_the_consent_page(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    verifier, challenge = _pkce()
    # signed out, the consent page leads to the sign-in and back
    away = _authorize(browser, client_id, challenge)
    assert away.status_code == 302
    login = urlsplit(away["Location"])
    assert login.path == "/login"
    assert parse_qs(login.query)["next"][0].startswith("/o/authorize/?")
    _signed_in(browser)
    page = _authorize(browser, client_id, challenge)
    start = _start(page)
    assert (start["client"], start["host"], start["origin"]) == (
        "Claude Code",
        "127.0.0.1:33418",
        None,
    )
    assert start["user"] == "ben"
    assert [role["name"] for role in start["roles"]] == ["read", "operate"]  # never admin
    assert (start["days"], start["replaces"], start["confirmed"]) == (90, None, True)
    assert start["form"]["resource"] == RESOURCE
    assert start["form"]["code_challenge_method"] == "S256"
    # the browser may follow the form's answer to the client's address
    assert "form-action 'self' http://127.0.0.1:33418" in page["Content-Security-Policy"]
    back = _back(_answer(browser, start, "read"))
    assert back["state"] == "s-1"
    assert back["iss"] == BASE
    tokens = _tokens(browser.client, client_id, back["code"], verifier)
    assert tokens.status_code == 200, tokens.content
    body = tokens.json()
    assert {"access_token", "refresh_token", "expires_in"} <= set(body)
    assert body["expires_in"] == 3600


def test_a_connection_works_with_the_chosen_role_and_is_listed_and_logged(
    web: WebFactory, cli: Cli, events: pytest.LogCaptureFixture
) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    body = _connect(browser, client_id, "read")
    connection = _connection(browser, "ben", client_id)
    assert connection is not None
    assert (connection.kind, connection.name, connection.role) == (
        AccessKind.CONNECTION,
        "claude-code",
        "read",
    )
    assert connection.expires is not None
    assert connection.expires - connection.created == timedelta(days=90)
    created = logged(events, Event.ACCESS_CREATED)
    assert (created["reason"], created["access"], created["user"]) == (
        "consent",
        "claude-code",
        "ben",
    )
    tools = tool_names(browser, body["access_token"])
    assert {"status", "dir_job"} <= tools
    assert not {"backup", "stop_job", "new_access"} & tools
    assert not call_tool(browser, body["access_token"], "status").is_error
    call = logged(events, Event.MCP_CALL)
    assert (call["user"], call["access"]) == ("ben", "claude-code")
    assert body["access_token"] not in events.text
    assert body["refresh_token"] not in events.text
    listed = cli("dir", "access", "--user", "ben")
    assert "ben/claude-code" in listed.stdout
    assert "MCP connection" in listed.stdout


def test_a_refresh_token_rotates_and_a_used_one_never_works_again(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    first = _connect(browser, client_id)
    rotated = _refresh(browser.client, client_id, first["refresh_token"])
    assert rotated.status_code == 200, rotated.content
    second = rotated.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert tool_names(browser, second["access_token"])
    replayed = _refresh(browser.client, client_id, first["refresh_token"])
    assert replayed.status_code == 400
    assert replayed.json()["error"] == "invalid_grant"
    # a replay revokes the whole family (RFC 9700): the stolen and the rightful one end alike
    assert _refresh(browser.client, client_id, second["refresh_token"]).status_code == 400


def test_revoking_the_connection_ends_its_tokens_and_its_refresh_tokens(
    web: WebFactory, cli: Cli
) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    tokens = _connect(browser, client_id)
    revoked = cli("del", "access", "claude-code", "--user", "ben", "--yes")
    assert revoked.code == ExitCode.SUCCESS, revoked.stderr
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert raw(browser, "POST", "/mcp", headers).status_code == 401
    assert _refresh(browser.client, client_id, tokens["refresh_token"]).status_code == 400
    assert _connection(browser, "ben", client_id) is None
    # the client stays for the other users that connected it
    assert _connect(browser, client_id, user="anna")["access_token"]


def test_an_answer_the_toolkit_refuses_leaves_the_connection_as_it_was(web: WebFactory) -> None:
    """The toolkit checks the form once more; without a code, nothing of the answer stays."""
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    before = _connect(browser, client_id, "read")
    _verifier, challenge = _pkce()
    again = _signed_in(browser.browser())
    start = _start(_authorize(again, client_id, challenge))
    forged = {**start, "form": {**start["form"], "redirect_uri": "http://127.0.0.1:9/elsewhere"}}
    answer = _answer(again, forged, "operate")
    assert "code=" not in answer.get("Location", "")
    connection = _connection(browser, "ben", client_id)
    assert connection is not None
    assert connection.role == "read"
    assert "stop_job" not in tool_names(browser, before["access_token"])  # its token still works


def test_allowing_a_client_again_replaces_its_connection(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    before = _connect(browser, client_id, "read")
    verifier, challenge = _pkce()
    again = _signed_in(browser.browser())
    start = _start(_authorize(again, client_id, challenge))
    assert start["replaces"] == "claude-code"
    back = _back(_answer(again, start, "operate", never="true", days=""))
    after = _tokens(browser.client, client_id, back["code"], verifier).json()
    assert "stop_job" in tool_names(browser, after["access_token"])
    headers = {"Authorization": f"Bearer {before['access_token']}"}
    assert raw(browser, "POST", "/mcp", headers, address="192.0.2.9").status_code == 401
    connection = _connection(browser, "ben", client_id)
    assert connection is not None
    assert (connection.name, connection.role, connection.expires) == (
        "claude-code",
        "operate",
        None,
    )
    names = [a.name for a in access_store(browser).accesses("ben")]
    assert names == ["claude-code"]


def test_without_a_fresh_confirmation_the_page_asks_and_nothing_is_allowed(web: WebFactory) -> None:
    """SEC-09: allowing creates an access, which needs the user's password a few minutes before."""
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    _verifier, challenge = _pkce()
    unconfirmed = _signed_in(browser.browser(), confirmed=False)
    start = _start(_authorize(unconfirmed, client_id, challenge))
    assert start["confirmed"] is False
    assert start["confirmation_minutes"] == 5
    refused = _answer(unconfirmed, start)
    assert refused.status_code == 403
    assert _connection(browser, "ben", client_id) is None


def test_denying_sends_the_client_access_denied_and_connects_nothing(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    _verifier, challenge = _pkce()
    signed = _signed_in(browser.browser())
    start = _start(_authorize(signed, client_id, challenge))
    fields = {k: v for k, v in start["form"].items() if v}
    back = _back(signed.post(start["action"], {**fields, "scope": "read"}))
    assert back["error"] == "access_denied"
    assert back["state"] == "s-1"
    assert _connection(browser, "ben", client_id) is None


def test_a_client_never_skips_the_consent_page(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    _connect(browser, client_id)
    _verifier, challenge = _pkce()
    page = _authorize(_signed_in(browser.browser()), client_id, challenge, approval_prompt="auto")
    assert _start(page)["replaces"] == "claude-code"


def test_pkce_is_s256_and_the_code_needs_its_verifier(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    signed = _signed_in(browser.browser())
    plain = _authorize(signed, client_id, "a" * 43, code_challenge_method="plain")
    assert _back(plain)["error"] == "invalid_request"
    _verifier, challenge = _pkce()
    without = signed.client.get(
        "/o/authorize/?"
        + urlencode(
            {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": REDIRECT,
                "state": "s-1",
            }
        )
    )
    assert _back(without)["error"] == "invalid_request"
    start = _start(_authorize(signed, client_id, challenge))
    code = _back(_answer(signed, start))["code"]
    assert _tokens(browser.client, client_id, code, None).status_code == 400
    assert _tokens(browser.client, client_id, code, "wrong-verifier-" * 4).status_code == 400


def test_the_token_of_a_client_works_at_mcp_only(web: WebFactory) -> None:
    """RFC 8707: the consent signs for this program's `/mcp`, never for its API."""
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    tokens = _connect(browser, client_id)
    api = browser.browser()
    answer = api.client.get(
        "/api/v1/session",
        HTTP_AUTHORIZATION=f"Bearer {tokens['access_token']}",
        REMOTE_ADDR=OUTSIDE,
    )
    assert answer.status_code == 401
    _verifier, challenge = _pkce()
    other = _authorize(
        _signed_in(browser.browser()), client_id, challenge, resource=f"{BASE}/api/v1"
    )
    back = _back(other)
    assert back["error"] == "invalid_target"
    assert back["iss"] == BASE  # RFC 9207: the issuer, as on the way back with a code


@pytest.mark.parametrize(
    "resource",
    [
        "https://evil.example/mcp",  # another server that names this program as its sign-in
        "http://192.0.2.9/mcp",  # an address, but not the one in use
        "ftp://localhost/mcp",
    ],
)
def test_the_consent_signs_for_this_programs_host_only(web: WebFactory, resource: str) -> None:
    """RFC 8707: a token for another server's `/mcp` would work at this one's too."""
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    _verifier, challenge = _pkce()
    page = _authorize(_signed_in(browser.browser()), client_id, challenge, resource=resource)
    assert _back(page)["error"] == "invalid_target"


def test_the_consent_signs_for_a_name_of_the_allowed_hosts_on_any_port(web: WebFactory) -> None:
    """MCP has a port of its own, and a NAS more than one name (SEC-08)."""
    browser = web(accounts=("anna", "ben"), allowed_hosts="nas.local")
    client_id = _registered(browser)
    _verifier, challenge = _pkce()
    signed = _signed_in(browser.browser())
    for resource in ("http://nas.local:8081/mcp", "http://localhost:8081/mcp"):
        start = _start(_authorize(signed, client_id, challenge, resource=resource))
        assert start["form"]["resource"] == resource
        assert start["resource"] == urlsplit(resource).netloc


def test_below_a_base_path_the_consent_signs_for_mcp_there_only(web: WebFactory) -> None:
    """SEC-07, RFC 8707: on a host name shared with other programs, `/mcp` may be another's."""
    browser = web(accounts=("anna", "ben"), base_path="/aquarium")
    client_id = _registered(browser)
    _verifier, challenge = _pkce()
    signed = _signed_in(browser.browser())
    below = "/aquarium"  # the script name the WSGI wrapper sets
    there = f"{BASE}/aquarium/mcp"
    page = _authorize(signed, client_id, challenge, below, resource=there)
    assert _start(page)["form"]["resource"] == there
    other = _authorize(signed, client_id, challenge, below, resource=RESOURCE)
    assert _back(other)["error"] == "invalid_target"
    direct = _authorize(signed, client_id, challenge, resource=RESOURCE)  # at the container
    assert _start(direct)["form"]["resource"] == RESOURCE


def test_a_client_that_names_no_resource_gets_a_token_for_mcp(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    verifier, challenge = _pkce()
    signed = _signed_in(browser.browser())
    start = _start(_authorize(signed, client_id, challenge, resource=""))
    code = _back(_answer(signed, {**start, "form": {**start["form"], "resource": ""}}))["code"]
    tokens = _tokens(browser.client, client_id, code, verifier).json()
    assert tool_names(browser, tokens["access_token"])
    api = browser.client.get(
        "/api/v1/session",
        HTTP_AUTHORIZATION=f"Bearer {tokens['access_token']}",
        REMOTE_ADDR=OUTSIDE,
    )
    assert api.status_code == 401


def test_registration_is_off_until_an_administrator_allows_it(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web(accounts=("anna", "ben"))
    refused = _register(browser.client)
    assert refused.status_code == 403
    assert refused.json()["error"] == "access_denied"
    assert "mcp.open_registration" in refused.json()["error_description"]
    assert logged(events, Event.ACCESS_REFUSED)["reason"] == "registration"
    metadata = browser.client.get("/.well-known/oauth-authorization-server").json()
    assert "registration_endpoint" not in metadata
    _set(browser, "mcp.open_registration", "true")
    metadata = browser.client.get("/.well-known/oauth-authorization-server").json()
    assert metadata["registration_endpoint"] == f"{BASE}/o/register/"
    assert _register(browser.client).status_code == 201
    assert logged(events, Event.MCP_CLIENT_REGISTERED)["client_name"] == "Claude Code"


@pytest.mark.parametrize(
    ("more", "error"),
    [
        ({"redirect_uris": ["http://192.168.1.2/callback"]}, "invalid_redirect_uri"),
        ({"redirect_uris": ["http://localhost.example/cb"]}, "invalid_redirect_uri"),
        ({"grant_types": ["client_credentials"]}, "invalid_client_metadata"),
        ({"grant_types": ["authorization_code", "password"]}, "invalid_client_metadata"),
    ],
)
def test_a_client_registers_only_for_the_code_and_a_safe_address(
    web: WebFactory, more: dict[str, object], error: str
) -> None:
    browser = web(accounts=("anna",))
    _set(browser, "mcp.open_registration", "true")
    refused = _register(browser.client, more=more)
    assert refused.status_code == 400
    assert refused.json()["error"] == error


def test_one_address_registers_only_a_few_clients_an_hour(web: WebFactory) -> None:
    browser = web(accounts=("anna",))
    _set(browser, "mcp.open_registration", "true")
    for _ in range(REGISTRATIONS_PER_HOUR):
        assert _register(browser.client).status_code == 201
    waiting = _register(browser.client)
    assert waiting.status_code == 429
    assert int(waiting["Retry-After"]) > 0


@pytest.mark.parametrize(
    ("uri", "allowed"),
    [
        ("https://claude.ai/api/mcp/auth_callback", True),
        ("http://127.0.0.1:33418/callback", True),
        ("http://localhost:6274/oauth/callback", True),
        ("http://[::1]:8000/cb", True),
        ("http://192.168.1.2/callback", False),
        ("http://localhost.example/cb", False),
        ("http://127.0.0.1.nip.io/cb", False),
        ("https://user:secret@client.example/cb", False),
        ("myapp://callback", False),
        ("https:///cb", False),
    ],
)
def test_a_redirect_address_is_https_or_the_user_s_own_computer(
    web: WebFactory, uri: str, allowed: bool
) -> None:
    """MCP-05, RFC 8252: `http` only to loopback, on any port."""
    web()  # sets Django up, which the toolkit's views need
    from app.entrypoints.web.outside import clients  # noqa: PLC0415 - Django set up by `web`

    assert clients.REGISTRATIONS_PER_HOUR == REGISTRATIONS_PER_HOUR
    assert clients.redirect_allowed(uri) is allowed


def test_a_loopback_client_may_listen_on_any_port(web: WebFactory) -> None:
    """RFC 8252: a native client takes a free port at the moment it signs in."""
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    _verifier, challenge = _pkce()
    other_port = "http://127.0.0.1:51004/callback"
    page = _authorize(_signed_in(browser.browser()), client_id, challenge, redirect_uri=other_port)
    assert _start(page)["host"] == "127.0.0.1:51004"


class _Documents:
    """Client metadata documents as the internet would serve them (CIMD)."""

    served: ClassVar[dict[str, dict[str, object]]] = {}
    fetched: ClassVar[list[str]] = []

    def fetch(self, client_id: str) -> tuple[dict[str, object], int]:
        self.fetched.append(client_id)
        return self.served[client_id], 300


def _serve(monkeypatch: pytest.MonkeyPatch) -> type[_Documents]:
    """Serves the documents instead of the internet; once Django is set up."""
    from oauth2_provider.settings import oauth2_settings  # noqa: PLC0415 - after setup

    monkeypatch.setattr(oauth2_settings, "CIMD_METADATA_FETCHER", _Documents)
    monkeypatch.setattr(_Documents, "fetched", [])
    document = {
        "client_id": METADATA,
        "client_name": "Example Agent",
        "redirect_uris": [REDIRECT],
        "token_endpoint_auth_method": "none",
    }
    monkeypatch.setattr(_Documents, "served", {METADATA: document})
    return _Documents


def test_a_client_comes_by_its_metadata_document_only_while_it_is_listed(
    web: WebFactory, cli: Cli, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser = web(accounts=("anna", "ben"))
    documents = _serve(monkeypatch)
    _verifier, challenge = _pkce()
    signed = _signed_in(browser.browser())
    unlisted = _authorize(signed, METADATA, challenge)
    assert unlisted.status_code == 400
    assert documents.fetched == []  # nothing fetched before an administrator listed it
    metadata = browser.client.get("/.well-known/oauth-authorization-server").json()
    assert metadata["client_id_metadata_document_supported"] is False
    _set(browser, "mcp.client_ids", METADATA)
    metadata = browser.client.get("/.well-known/oauth-authorization-server").json()
    assert metadata["client_id_metadata_document_supported"] is True
    start = _start(_authorize(signed, METADATA, challenge))
    assert (start["client"], start["origin"]) == ("Example Agent", METADATA)
    assert documents.fetched == [METADATA]
    tokens = _connect(browser, METADATA)
    assert tool_names(browser, tokens["access_token"])
    listed = cli("dir", "access", "--user", "ben")
    assert f"from {METADATA}" in listed.stdout
    # struck from the list, it signs nobody in any more
    _set(browser, "mcp.client_ids", "")
    assert _authorize(signed, METADATA, challenge).status_code == 400
    assert _refresh(browser.client, METADATA, tokens["refresh_token"]).status_code == 401


def test_the_clean_up_removes_clients_nobody_allowed_within_a_week(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    from oauth2_provider.models import get_application_model  # noqa: PLC0415 - after setup

    unused = _registered(browser, "Forgotten")
    used = _registered(browser, "Claude Code")
    _connect(browser, used)
    week = datetime.now(UTC) - timedelta(days=8)
    get_application_model().objects.update(created=week)
    store = access_store(browser)
    assert store.forget_clients(datetime.now(UTC) - timedelta(days=7)) == 1
    remaining = set(get_application_model().objects.values_list("client_id", flat=True))
    assert remaining == {used}
    assert unused not in remaining
    assert _connection(browser, "ben", used) is not None


def test_the_clean_up_removes_ended_tokens_and_codes_and_the_sign_in_goes_on(
    web: WebFactory,
) -> None:
    """DAT-17: rotated refresh tokens go a week after, a replay within it still ends the sign-in."""
    browser = web(accounts=("anna", "ben"))
    from oauth2_provider.models import (  # noqa: PLC0415 - after setup
        get_access_token_model,
        get_grant_model,
        get_refresh_token_model,
    )

    client_id = _registered(browser)
    first = _connect(browser, client_id)
    second = _refresh(browser.client, client_id, first["refresh_token"]).json()
    third = _refresh(browser.client, client_id, second["refresh_token"]).json()
    _verifier, challenge = _pkce()  # anna allows the client, hers never trades the code
    start = _start(_authorize(_signed_in(browser.browser(), "anna"), client_id, challenge))
    _back(_answer(_signed_in(browser.browser(), "anna"), start))
    now = datetime.now(UTC)
    refresh = get_refresh_token_model().objects
    old, recent = refresh.filter(revoked__isnull=False).order_by("revoked")
    current = refresh.get(revoked__isnull=True)
    refresh.filter(pk=old.pk).update(revoked=now - timedelta(days=8))
    refresh.filter(pk=recent.pk).update(revoked=now - timedelta(days=6))
    ben = get_access_token_model().objects.filter(user__username="ben")
    ben.update(expires=now - timedelta(minutes=1))
    get_grant_model().objects.update(expires=now - timedelta(minutes=1))
    assert access_store(browser).forget_tokens(now) == 2  # the old refresh token, anna's code
    assert set(refresh.values_list("pk", flat=True)) == {recent.pk, current.pk}
    assert ben.count() == 1  # expired, but its refresh token still needs it
    assert not get_grant_model().objects.exists()
    # the current refresh token works on, and a replay within the week still ends the sign-in
    fourth = _refresh(browser.client, client_id, third["refresh_token"])
    assert fourth.status_code == 200, fourth.content
    assert _refresh(browser.client, client_id, first["refresh_token"]).status_code == 400
    assert _refresh(browser.client, client_id, second["refresh_token"]).status_code == 400
    assert _refresh(browser.client, client_id, fourth.json()["refresh_token"]).status_code == 400


def test_an_mcp_client_without_a_token_learns_the_way_to_sign_in(web: WebFactory) -> None:
    """MCP-05: the 401 names the resource's metadata, which names this program's sign-in."""
    browser = web(accounts=("anna",))
    answer = raw(browser, "POST", "/mcp", {"Content-Type": "application/json"})
    assert answer.status_code == 401
    resource = browser.client.get("/.well-known/oauth-protected-resource/mcp").json()
    assert resource["resource"] == RESOURCE
    server = browser.client.get("/.well-known/oauth-authorization-server").json()
    assert server["issuer"] == resource["authorization_servers"][0] == BASE
    assert server["authorization_endpoint"] == f"{BASE}/o/authorize/"


def test_an_inactive_user_s_connection_gets_no_new_token(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    client_id = _registered(browser)
    tokens = _connect(browser, client_id)
    from web_client import account_model  # noqa: PLC0415 - after setup

    account_model().objects.filter(username="ben").update(is_active=False)
    from app.platform.versions import ACCOUNTS, raise_version  # noqa: PLC0415 - after setup

    raise_version(ACCOUNTS)
    assert _refresh(browser.client, client_id, tokens["refresh_token"]).status_code == 400


def test_an_expired_connection_gets_no_new_token(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    from app.modules.accounts.adapters.accesses.models import Access as Row  # noqa: PLC0415 - Django set up by `web`

    client_id = _registered(browser)
    tokens = _connect(browser, client_id)
    Row.objects.filter(kind="connection").update(expires=datetime.now(UTC) - timedelta(days=1))
    assert _refresh(browser.client, client_id, tokens["refresh_token"]).status_code == 400
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert raw(browser, "POST", "/mcp", headers).status_code == 401
