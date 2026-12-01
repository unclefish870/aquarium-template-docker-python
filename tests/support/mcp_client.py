"""A client of MCP over the network for the tests (MCP-05, block `external-access`).

The ASGI application that `serve` hands to its second Granian runs in the test's process: the
program's door in front of the SDK's Streamable HTTP app, with the lifespan that starts the SDK's
session manager. The official SDK's client calls it with a bearer token, as an agent on another
machine would.
"""

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator, Awaitable, Callable, MutableMapping
from datetime import UTC, datetime
from typing import Any

import httpx2
from mcp import ClientSession, types
from mcp.client.streamable_http import streamable_http_client

from app.entrypoints.mcp.http import Asgi, http_app
from app.modules.accounts.accesses import AccessKind, AccessStore
from web_client import Web

OUTSIDE = "192.0.2.7"  # an address of the documentation range: not loopback
BASE = "http://localhost"

type Work[T] = Callable[[ClientSession], Awaitable[T]]


def access_store(web: Web) -> AccessStore:
    store = web.site.parts.accesses
    assert store is not None
    return store


def access_token(web: Web, user: str = "ben", role: str = "read", name: str = "agent") -> str:
    now = datetime.now(UTC)
    made = access_store(web).create(
        user=user, name=name, kind=AccessKind.TOKEN, role=role, expires=None, now=now
    )
    assert made.token is not None
    return made.token


@contextlib.asynccontextmanager
async def running(app: Asgi) -> AsyncIterator[None]:
    """The ASGI lifespan, as Granian runs it: the door hands it to the SDK's session manager."""
    inbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    outbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def receive() -> dict[str, Any]:
        return await inbox.get()

    async def send(message: MutableMapping[str, Any]) -> None:
        await outbox.put(dict(message))

    async def lifespan() -> None:
        await app({"type": "lifespan", "asgi": {"version": "3.0"}}, receive, send)

    task = asyncio.create_task(lifespan())
    await inbox.put({"type": "lifespan.startup"})
    assert (await outbox.get())["type"] == "lifespan.startup.complete"
    try:
        yield
    finally:
        await inbox.put({"type": "lifespan.shutdown"})
        assert (await outbox.get())["type"] == "lifespan.shutdown.complete"
        await task


def http_client(app: Asgi, headers: dict[str, str], address: str) -> httpx2.AsyncClient:
    transport = httpx2.ASGITransport(app=app, client=(address, 40000))
    return httpx2.AsyncClient(transport=transport, base_url=BASE, headers=headers)


def mcp_session[T](
    web: Web, token: str, work: Work[T], *, address: str = OUTSIDE, path: str = "/mcp"
) -> T:
    """Runs `work` in an MCP session of the SDK's client with the bearer token, at `path`."""
    app = http_app(web.site)

    headers = {"Authorization": f"Bearer {token}"}

    async def go() -> T:
        async with (
            running(app),
            http_client(app, headers, address) as http,
            streamable_http_client(f"{BASE}{path}", http_client=http) as streams,
            ClientSession(streams[0], streams[1]) as session,
        ):
            await session.initialize()
            return await work(session)

    return asyncio.run(go())


def raw(
    web: Web,
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    *,
    address: str = OUTSIDE,
) -> httpx2.Response:
    """One plain HTTP request to the door, without the SDK's client."""
    app = http_app(web.site)
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}

    async def go() -> httpx2.Response:
        async with running(app), http_client(app, headers or {}, address) as http:
            content = json.dumps(body) if method == "POST" else None
            return await http.request(method, path, content=content)

    return asyncio.run(go())


def tool_names(web: Web, token: str) -> set[str]:
    async def listed(session: ClientSession) -> set[str]:
        return {tool.name for tool in (await session.list_tools()).tools}

    return mcp_session(web, token, listed)


def call_tool(web: Web, token: str, tool: str, /, **arguments: object) -> types.CallToolResult:
    async def called(session: ClientSession) -> types.CallToolResult:
        return await session.call_tool(tool, arguments)

    return mcp_session(web, token, called)


def texts(result: types.CallToolResult) -> list[str]:
    return [block.text for block in result.content if isinstance(block, types.TextContent)]
