"""MCP over the network (MCP-05): the SDK's Streamable HTTP app behind the program's own door.

`serve` runs it, only with the block `external-access`, in a second Granian process with
`--interface asgi` on port 8081 (`app.processes:mcp`); Django stays WSGI on 8080. The door in
front is the program's, not the SDK's, because it needs what only the program knows: the host
names Django answers to (DNS rebinding, SEC-08), the client's address for the sign-in throttle,
and the origin of each request for the metadata (RFC 9728). A bearer token passes the same check
as at the API's door (UI-18), in the database thread; the tools then run with what the access's
role and its user's role grant now, never `admin` (MCP-02).

The SDK serves statelessly with JSON answers: no session in memory per client, no stream held
open through a proxy. A long command answers with its job at once (MCP-01), so the server never
needs to send on its own.
"""

import json
from collections.abc import Awaitable, Callable, MutableMapping
from contextvars import ContextVar
from dataclasses import replace
from http import HTTPStatus
from typing import Any
from urllib.parse import urlsplit

from mcp.server.transport_security import TransportSecuritySettings

from app.catalog.model import ErrorOutput, ErrorReport
from app.catalog.schema import to_json
from app.entrypoints.mcp.calls import Agent, Caller
from app.entrypoints.mcp.server import in_thread, serving
from app.entrypoints.web.api_calls import exit_code_of
from app.entrypoints.web.outside.door import BearerCheck, Turned, requester_of_access
from app.entrypoints.web.protection import host_allowed
from app.entrypoints.web.site import Site
from app.modules.accounts.accesses import Door, Refusal

# The ASGI interface, as Granian calls it (no framework's types: the door needs none).
type Scope = MutableMapping[str, Any]
type Message = MutableMapping[str, Any]
type Receive = Callable[[], Awaitable[Message]]
type Send = Callable[[Message], Awaitable[None]]
type Asgi = Callable[[Scope, Receive, Send], Awaitable[None]]

PORT = 8081  # the container's port for MCP over the network (MCP-05); the web keeps 8080
PATH = "/mcp"
# RFC 9728 in its path form: where a client looks for how to get a token for `/mcp`. Django
# answers it too, for a reverse proxy that sends only `/mcp` here (entrypoints/web/urls.py).
METADATA_PATH = "/.well-known/oauth-protected-resource/mcp"
_BEARER = "bearer"
# The agent the door signed in, for the tools of this request.
_AGENT: ContextVar[Agent | None] = ContextVar("mcp_agent", default=None)


def http_app(site: Site, check: BearerCheck | None = None) -> Asgi:
    """The ASGI application of MCP over the network: the door, then the SDK's app.

    Args:
        site: The web's shared state: the throttle, the accesses, the roles, the call limit.
        check: Signs a bearer token in; the API's door uses the same kind.
    """
    app = site.app

    def caller_of() -> Caller:
        agent = _AGENT.get()
        if agent is None:  # pragma: no cover - the door lets no call through without one
            raise RuntimeError(PATH)
        return Caller(
            app,
            agent,
            take=site.parts.call_limit.take,
            schedule_changes=lambda: site.parts.live.current().mcp.schedule_changes,
            run_job=_worker_takes_it,
        )

    inner = serving(app, caller_of, None).streamable_http_app(
        streamable_http_path=PATH,
        stateless_http=True,
        json_response=True,
        # The door checks the host and the origin as Django does; the SDK's own check would
        # know only 127.0.0.1.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return McpDoor(inner, site, check or BearerCheck())


def _worker_takes_it(_job: int) -> None:
    """Under `serve` the worker process runs every queued job; nothing to start here."""


class McpDoor:
    """The program's door in front of the SDK's app: host, origin, metadata and bearer token.

    Args:
        inner: The SDK's Streamable HTTP app; it gets every request the door lets through, and
            the lifespan, which runs its session manager.
        site: The web's shared state.
        check: Signs a bearer token in, as the API's door does.
    """

    def __init__(self, inner: Asgi, site: Site, check: BearerCheck) -> None:
        self._inner = inner
        self._site = site
        self._check = check

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answers one request, or hands it to the SDK with its agent."""
        if scope["type"] != "http":  # the lifespan
            await self._inner(scope, receive, send)
            return
        headers = {
            name.decode("latin-1").lower(): value.decode("latin-1")
            for name, value in scope.get("headers", ())
        }
        host = headers.get("host", "")
        refused = self._refused_by_host(host, headers.get("origin"))
        if refused is not None:
            await self._error(send, *refused)
            return
        base = f"{scope.get('scheme', 'http')}://{host}"
        path = scope.get("path", "")
        if path == METADATA_PATH:
            await _send_json(send, HTTPStatus.OK, await in_thread(lambda: resource_metadata(base)))
        elif path != PATH:
            await self._error(send, HTTPStatus.NOT_FOUND, "mcp_not_here")
        else:
            await self._signed_in(scope, receive, send, headers, base)

    def _refused_by_host(self, host: str, origin: str | None) -> tuple[HTTPStatus, str] | None:
        """Refuses a host name and a page's origin Django would refuse (DNS rebinding, SEC-08)."""
        if not host_allowed(host, self._site.allowed_hosts):
            return HTTPStatus.BAD_REQUEST, "mcp_host_refused"
        if origin is not None and not _origin_allowed(origin, self._site.allowed_hosts):
            return HTTPStatus.FORBIDDEN, "mcp_origin_refused"
        return None

    async def _signed_in(
        self, scope: Scope, receive: Receive, send: Send, headers: dict[str, str], base: str
    ) -> None:
        """Hands a call with a working bearer token to the SDK, with its agent; refuses others."""
        scheme, _, token = headers.get("authorization", "").partition(" ")
        if scheme.lower() != _BEARER:
            await self._unauthorized(send, base, HTTPStatus.UNAUTHORIZED, error=False)
            return
        client = scope.get("client")
        address = str(client[0]) if client else "unknown"
        secure = scope.get("scheme") == "https"
        signed_in = await in_thread(lambda: self._sign_in(token, address, secure=secure))
        if isinstance(signed_in, Turned):
            if signed_in.refusal == Refusal.THROTTLED:
                await self._unauthorized(
                    send, base, HTTPStatus.TOO_MANY_REQUESTS, wait=signed_in.wait
                )
            else:
                await self._unauthorized(send, base, HTTPStatus.UNAUTHORIZED)
            return
        agent = _AGENT.set(signed_in)
        try:
            await self._inner(scope, receive, send)
        finally:
            _AGENT.reset(agent)

    def _sign_in(self, token: str, address: str, *, secure: bool) -> Agent | Turned:
        """The agent of a bearer token: its access's user with what the roles grant now."""
        web = self._site
        signed_in = self._check.sign_in(web, token, address, Door.MCP)
        if isinstance(signed_in, Turned):
            return signed_in
        access, _user = signed_in
        self._check.admitted(web, access, address, secure=secure)
        requester = replace(requester_of_access(web, access.user, access), agent=True)
        # The calls count per user and per access, as at the API's door (UI-18).
        return Agent(requester, None, (access.user, f"access:{access.id}"))

    async def _unauthorized(
        self, send: Send, base: str, status: HTTPStatus, *, error: bool = True, wait: int = 0
    ) -> None:
        """401 (or 429) with `WWW-Authenticate`, which names where to get a token (RFC 9728)."""
        metadata = f"{base}{METADATA_PATH}"
        flag = ' error="invalid_token",' if error and status == HTTPStatus.UNAUTHORIZED else ""
        extra = [("www-authenticate", f'Bearer{flag} resource_metadata="{metadata}"')]
        if wait:
            extra.append(("retry-after", str(wait)))
            await self._error(send, status, "access_wait", extra, seconds=wait)
            return
        await self._error(send, status, "access_token_invalid", extra)

    async def _error(
        self,
        send: Send,
        status: HTTPStatus,
        key: str,
        headers: list[tuple[str, str]] | None = None,
        **values: object,
    ) -> None:
        """An `ErrorReport`, as the API answers one (UI-18).

        The text comes in the program's language, which the stored settings hold: read in the
        database thread.
        """
        site = self._site
        text = await in_thread(lambda: site.translator.text(f"error.{key}", **values))
        report = to_json(ErrorOutput(ErrorReport(text, int(exit_code_of(status)), None, None)), 1)
        await _send_json(send, status, report, headers)


def resource_metadata(base: str) -> dict[str, object]:
    """The metadata of `/mcp` as a protected resource (RFC 9728), as Django gives it.

    Args:
        base: The scheme and host the client used, without a path.
    """
    from oauth2_provider.settings import oauth2_settings  # noqa: PLC0415 - Django is set up now

    scopes = oauth2_settings.SCOPES_BACKEND_CLASS().get_available_scopes()
    return {
        "resource": f"{base}{PATH}",
        "authorization_servers": [base],
        "scopes_supported": sorted(scopes),
        "bearer_methods_supported": list(
            oauth2_settings.OAUTH2_PROTECTED_RESOURCE_BEARER_METHODS_SUPPORTED
        ),
    }


def _origin_allowed(origin: str, names: frozenset[str]) -> bool:
    """Whether a browser page of this origin may call: one of the program's own host names."""
    parts = urlsplit(origin)
    return parts.scheme in {"http", "https"} and host_allowed(parts.netloc, names)


async def _send_json(
    send: Send,
    status: HTTPStatus,
    body: object,
    headers: list[tuple[str, str]] | None = None,
) -> None:
    content = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
    fields = [
        ("content-type", "application/json"),
        ("content-length", str(len(content))),
        ("cache-control", "no-store"),
        *(headers or ()),
    ]
    await send(
        {
            "type": "http.response.start",
            "status": int(status),
            "headers": [
                (name.encode("latin-1"), value.encode("latin-1")) for name, value in fields
            ],
        }
    )
    await send({"type": "http.response.body", "body": content})
