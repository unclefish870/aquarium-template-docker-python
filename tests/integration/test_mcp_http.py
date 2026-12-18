"""MCP over the network through the wired program (MCP-02, MCP-04, MCP-05, UI-18, LOG-14).

The ASGI application that `serve` hands to its second Granian runs in this process: the
program's door in front of the SDK's Streamable HTTP app, with the lifespan that starts the SDK's
session manager. A client of the official SDK calls it with an access's bearer token, as an agent
on another machine would, against temporary volumes.
"""

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime

import httpx2
import pytest
from mcp import ClientSession, types

from app.entrypoints.mcp.http import METADATA_PATH, http_app
from app.entrypoints.mcp.stewarded import StewardedAsgi
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.requester import TERMINAL
from app.modules.accounts import AccountReport
from app.platform import request_ids
from app.platform.audit import AuditLog
from conftest import logged
from mcp_client import (
    BASE,
    OUTSIDE,
    access_token,
    call_tool,
    http_client,
    mcp_session,
    raw,
    running,
    texts,
    tool_names,
)
from web_client import WebFactory


def test_a_call_without_a_token_learns_where_to_get_one(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    answer = raw(browser, "POST", "/mcp", {"Content-Type": "application/json"})
    assert answer.status_code == 401
    metadata = f"{BASE}{METADATA_PATH}"
    assert answer.headers["WWW-Authenticate"] == f'Bearer resource_metadata="{metadata}"'
    assert set(answer.json()) == {"schema_version", "error"}
    assert answer.json()["error"]["exit_code"] == ExitCode.USAGE


def test_the_metadata_of_mcp_is_the_same_on_both_ports(web: WebFactory) -> None:
    browser = web(accounts=("anna",))
    here = raw(browser, "GET", METADATA_PATH)
    assert here.status_code == 200
    django = browser.client.get(METADATA_PATH)
    assert django.status_code == 200
    assert here.json() == django.json()
    assert here.json()["resource"] == f"{BASE}/mcp"
    assert here.json()["authorization_servers"] == [BASE]
    assert "admin" not in here.json()["scopes_supported"]


def test_below_a_base_path_mcp_answers_there_and_directly(web: WebFactory) -> None:
    """SEC-07: `/aquarium/mcp` through the reverse proxy, `/mcp` at the container."""
    browser = web(accounts=("anna", "ben"), base_path="/aquarium")
    answer = raw(browser, "POST", "/aquarium/mcp", {"Content-Type": "application/json"})
    assert answer.status_code == 401
    metadata = f"{BASE}/.well-known/oauth-protected-resource/aquarium/mcp"  # RFC 9728
    assert answer.headers["WWW-Authenticate"] == f'Bearer resource_metadata="{metadata}"'
    document = raw(browser, "GET", f"/aquarium{METADATA_PATH}").json()
    assert document["resource"] == f"{BASE}/aquarium/mcp"
    assert document["authorization_servers"] == [f"{BASE}/aquarium"]
    assert raw(browser, "GET", METADATA_PATH).json()["resource"] == f"{BASE}/mcp"
    token = access_token(browser)
    assert "dir_job" in mcp_session(browser, token, _listed, path="/aquarium/mcp")
    assert "dir_job" in mcp_session(browser, token, _listed)
    assert raw(browser, "POST", "/aquariumx/mcp").status_code == 404
    assert raw(browser, "POST", "/other/mcp").status_code == 404


async def _listed(session: ClientSession) -> set[str]:
    return {tool.name for tool in (await session.list_tools()).tools}


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Host": "evil.example"}, 400),  # DNS rebinding: a name the program does not answer to
        ({"Origin": "https://evil.example"}, 403),  # a page of another site in a browser
    ],
)
def test_the_door_refuses_foreign_hosts_and_origins(
    web: WebFactory, headers: dict[str, str], status: int
) -> None:
    browser = web(accounts=("anna", "ben"))
    token = access_token(browser)
    answer = raw(browser, "POST", "/mcp", {"Authorization": f"Bearer {token}", **headers})
    assert answer.status_code == status
    assert set(answer.json()) == {"schema_version", "error"}


# A client behind the proxy, which is the test client's address.
CLIENT = "198.51.100.9"
_FORWARDED = {"X-Forwarded-For": CLIENT, "X-Forwarded-Proto": "https"}


def test_a_trusted_proxy_names_the_client_and_https(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    """SEC-07: the metadata and the sign-in throttle see the client, not the proxy."""
    browser = web({"WEB_TRUSTED_PROXIES": "192.0.2.0/24"}, accounts=("anna", "ben"))
    metadata = raw(browser, "GET", METADATA_PATH, _FORWARDED)
    assert metadata.json()["resource"] == "https://localhost/mcp"
    assert metadata.json()["authorization_servers"] == ["https://localhost"]
    wrong = raw(browser, "POST", "/mcp", {"Authorization": "Bearer wrong", **_FORWARDED})
    assert wrong.status_code == 401
    assert 'resource_metadata="https://localhost/' in wrong.headers["WWW-Authenticate"]
    assert logged(events, Event.ACCESS_REFUSED)["client"] == CLIENT


def test_another_machine_names_neither_a_client_nor_https(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web({"WEB_TRUSTED_PROXIES": "10.0.0.0/8"}, accounts=("anna", "ben"))
    metadata = raw(browser, "GET", METADATA_PATH, _FORWARDED)
    assert metadata.json()["resource"] == f"{BASE}/mcp"
    assert logged(events, Event.PROXY_NOT_TRUSTED) == {"client": OUTSIDE}
    raw(browser, "POST", "/mcp", {"Authorization": "Bearer wrong", **_FORWARDED})
    assert logged(events, Event.ACCESS_REFUSED)["client"] == OUTSIDE


def test_the_door_answers_only_at_mcp(web: WebFactory) -> None:
    assert raw(web(accounts=("anna",)), "GET", "/api/v1/session").status_code == 404


def test_a_wrong_token_is_refused_and_counts_in_the_sign_in_throttle(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web(accounts=("anna", "ben"))
    token = access_token(browser)
    wrong = raw(browser, "POST", "/mcp", {"Authorization": "Bearer wrong"})
    assert wrong.status_code == 401
    assert 'error="invalid_token"' in wrong.headers["WWW-Authenticate"]
    assert logged(events, Event.ACCESS_REFUSED)["reason"] == "unknown"
    waiting = raw(browser, "POST", "/mcp", {"Authorization": f"Bearer {token}"})
    assert waiting.status_code == 429
    assert int(waiting.headers["Retry-After"]) >= 1
    assert b"wrong access tokens" in waiting.content  # not passwords
    same = browser.browser()
    same.client.defaults["REMOTE_ADDR"] = OUTSIDE
    assert same.sign_in().status_code == 429  # the same throttle as the API's and the sign-in
    other = raw(browser, "POST", "/mcp", {"Authorization": "Bearer wrong"}, address="192.0.2.8")
    assert other.status_code == 401  # per address


def test_a_read_access_lists_the_tools_of_its_role_and_never_the_closed_ones(
    web: WebFactory,
) -> None:
    browser = web(accounts=("anna", "ben"))
    tools = tool_names(browser, access_token(browser, "ben", "read"))
    assert {"status", "dir_job", "type_job", "set"} <= tools
    assert not {"dir_event", "type_error", "backup", "stop_job"} & tools
    assert not {"edit_password", "new_access", "del_access", "mcp", "serve"} & tools


def test_an_access_of_an_administrator_never_reaches_admin(web: WebFactory) -> None:
    browser = web(accounts=("anna",))
    tools = tool_names(browser, access_token(browser, "anna", "operate"))
    assert {"dir_event", "type_error", "stop_job"} <= tools
    assert not {"backup", "restore", "del_user", "new_user", "edit_role"} & tools
    assert not {"edit_password", "new_access"} & tools


def test_the_tools_shrink_with_the_role_of_the_user(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.site.call(
        AccountReport, "edit_user", "ben", role="operate", requester=TERMINAL, confirmed=True
    )
    token = access_token(browser, "ben", "operate")
    assert "stop_job" in tool_names(browser, token)
    browser.site.call(
        AccountReport, "edit_user", "ben", role="read", requester=TERMINAL, confirmed=True
    )
    tools = tool_names(browser, token)
    assert "stop_job" not in tools
    assert "dir_job" in tools


def test_a_change_is_audited_with_the_user_and_the_access(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web(accounts=("anna", "ben"))
    token = access_token(browser, "ben", "read", name="desk")
    changed = call_tool(browser, token, "set", key="ui.theme", value="dark", user="ben")
    assert not changed.is_error, texts(changed)
    (entry,) = AuditLog(lambda: datetime.now(UTC)).latest(1)
    assert (entry.actor, entry.way, entry.command, entry.access) == ("ben", "mcp", "set", "desk")
    call = logged(events, Event.MCP_CALL)
    assert (call["tool"], call["user"], call["access"], call["profile"]) == (
        "set",
        "ben",
        "desk",
        "",
    )
    assert token not in events.text


def test_a_tool_of_the_role_runs_and_one_above_it_is_refused(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = access_token(browser, "ben", "read")
    status = call_tool(browser, token, "status")
    assert not status.is_error
    assert status.structured_content is not None
    refused = call_tool(browser, token, "dir_event")
    assert refused.is_error
    assert json.loads(texts(refused)[-1])["error"]["exit_code"] == ExitCode.USAGE


def test_calls_count_per_user_and_per_access(
    web: WebFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser = web(accounts=("anna", "ben", "cleo"))
    moment = datetime.now(UTC)  # every call in one minute, even when the clock turns one
    monkeypatch.setattr(browser.site.parts.call_limit, "_now", lambda: moment)
    app = browser.site.app
    commands = tuple(
        replace(c, calls_per_minute=1) if c.key == "status" else c for c in app.commands
    )
    browser.site.app = replace(app, commands=commands)
    first = access_token(browser, "ben", name="one")
    second = access_token(browser, "ben", name="two")
    assert not call_tool(browser, first, "status").is_error
    throttled = call_tool(browser, second, "status")  # the user's minute is used up
    assert throttled.is_error
    assert json.loads(texts(throttled)[-1])["error"]["exit_code"] == ExitCode.BLOCKED
    assert not call_tool(browser, access_token(browser, "cleo"), "status").is_error


def test_an_export_comes_with_its_ended_job_from_the_user_s_files(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = access_token(browser, "ben", "read")
    queued = call_tool(browser, token, "export_job")
    assert queued.structured_content is not None, texts(queued)
    job = queued.structured_content["job"]
    browser.wait()  # the worker process of `serve` would run it
    ended = call_tool(browser, token, "type_job", job=job)
    resources = [b.resource for b in ended.content if isinstance(b, types.EmbeddedResource)]
    assert len(resources) == 1
    assert isinstance(resources[0], types.TextResourceContents)
    assert resources[0].mime_type == "text/csv"
    other = call_tool(
        browser, access_token(browser, "anna", "read", name="anna"), "type_job", job=job
    )
    assert not [b for b in other.content if isinstance(b, types.EmbeddedResource)]


def _issued_for(token: str, resource: str) -> None:
    """Gives a token a resource indicator (RFC 8707), as a token of the MCP sign-in has one."""
    from oauth2_provider.models import get_access_token_model  # noqa: PLC0415 - after setup

    from app.modules.accounts.adapters.django_accesses import checksum  # noqa: PLC0415 - after setup

    rows = get_access_token_model().objects.filter(token_checksum=checksum(token))
    assert rows.update(resource=[resource]) == 1


def test_a_token_works_only_at_the_door_it_was_issued_for(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    for_mcp = access_token(browser, "ben", name="mcp")
    _issued_for(for_mcp, f"{BASE}/mcp")
    assert "status" in tool_names(browser, for_mcp)
    api = browser.client.get("/api/v1/session", HTTP_AUTHORIZATION=f"Bearer {for_mcp}")
    assert api.status_code == 401
    for_api = access_token(browser, "ben", name="api")
    _issued_for(for_api, f"{BASE}/api/v1/")
    refused = raw(browser, "POST", "/mcp", {"Authorization": f"Bearer {for_api}"})
    assert refused.status_code == 401
    other = browser.browser()
    other.client.defaults["REMOTE_ADDR"] = "192.0.2.9"
    answer = other.client.get("/api/v1/session", HTTP_AUTHORIZATION=f"Bearer {for_api}")
    assert answer.status_code == 200


def test_a_changing_call_sent_again_with_its_request_id_runs_once(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    """DAT-11: MCP's steward sends a call again with the same ID; the program changes once."""
    browser = web(accounts=("anna", "ben"))
    token = access_token(browser, "ben", "read", name="desk")
    folder = browser.site.app.paths.in_flight
    folder.mkdir(parents=True, exist_ok=True)
    app = StewardedAsgi(http_app(browser.site), folder)
    key = request_ids.text(request_ids.new_key())
    call = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "tools/call",
        "params": {"name": "set", "arguments": {"key": "ui.theme", "value": "dark", "user": "ben"}},
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "X-Request-Id": key,
        "X-Aquarium-Client": OUTSIDE,
    }

    async def twice() -> list[httpx2.Response]:
        async with running(app), http_client(app, headers, OUTSIDE) as http:
            return [await http.post("/mcp", content=json.dumps(call)) for _ in range(2)]

    first, again = asyncio.run(twice())
    assert first.status_code == again.status_code == 200
    assert first.headers["x-aquarium-answer"] == "program"
    assert first.json() == again.json()
    assert first.json()["result"]["isError"] is False
    entries = AuditLog(lambda: datetime.now(UTC)).latest(10)
    assert [(e.actor, e.command) for e in entries].count(("ben", "set")) == 1
    assert logged(events, Event.REQUEST_REPEATED)["request_id"] == key
    assert list(folder.iterdir()) == []  # no request runs anymore
