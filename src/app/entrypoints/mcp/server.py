"""The MCP server over stdio (MCP-05): the SDK's low-level server around tools.py and calls.py.

`myprog mcp --profile …` runs it for one local client, started with `docker exec -i`; the client's
process boundary is the security boundary, there is no sign-in (MCP-02). Standard output belongs
to the protocol: while it serves, the SDK points file descriptor 1 at stderr, so a stray line
lands in the log, never on the wire. Over the network http.py serves the same tools (`serving`).

The use cases are synchronous and use Django's database connections, so every call runs in one
thread of its own (`sync_to_async(thread_sensitive=True)`), with stale connections closed around
it, as MCP over the network needs it too. Meanwhile the loop keeps answering the client.
"""

import asyncio
import logging
from collections.abc import Callable, Mapping, Sequence

# Any (QUA-02): the MCP library's server is generic over a lifespan state the program does not use.
from typing import Any

from asgiref.sync import sync_to_async
from django.db import close_old_connections
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from app.entrypoints.application import Application, Terminal
from app.entrypoints.mcp.calls import Agent, Answer, Caller
from app.entrypoints.mcp.tools import (
    POLL_SECONDS,
    PROFILES,
    ToolShape,
    profile_requester,
    tools,
)
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.requester import READ
from app.kernel.threads import ProgramThread
from app.platform.call_limit import CallLimit
from app.platform.event_loop import quiet_cancelled_wakeups

logger = logging.getLogger(__name__)


class McpSession:
    """The session command `mcp` (MCP-01): a server over stdio until the client goes.

    Args:
        limit: Counts the calls of expensive commands, shared with the API (UI-18).
        schedule_changes: Reads `mcp.schedule_changes` as it is now.
    """

    def __init__(self, limit: CallLimit, schedule_changes: Callable[[], bool]) -> None:
        self._limit = limit
        self._schedule_changes = schedule_changes
        self._jobs: list[ProgramThread] = []

    def __call__(self, app: Application, terminal: Terminal, words: Sequence[str]) -> ExitCode:
        """Serves one client over the process's standard input and output.

        Args:
            app: The wired program.
            terminal: Unused: the SDK takes the process's streams itself.
            words: The value of `--profile`.

        Returns:
            0 once the client closed the connection.
        """
        del terminal
        profile = words[0] if words else READ
        if profile not in PROFILES:
            raise ValueError(profile)
        caller = Caller(
            app,
            Agent(profile_requester(profile), profile),
            take=self._limit.take,
            schedule_changes=self._schedule_changes,
            run_job=lambda job: self._run_job(app, job),
        )
        logger.info(Event.MCP_STARTED, extra={"profile": profile})
        self._limit.start()
        try:
            asyncio.run(_serve(build(app, caller)))
        except KeyboardInterrupt:
            pass
        finally:
            self._limit.stop()
            for job in self._jobs:  # a job without `serve` runs to its end here
                job.join()
            logger.info(Event.MCP_STOPPED, extra={"profile": profile})
        return ExitCode.SUCCESS

    def _run_job(self, app: Application, job: int) -> None:
        """Runs a queued job in a thread when no `serve` takes it, as the CLI would itself."""
        queue = app.queue
        if queue is None:  # pragma: no cover - a queued command needs it
            return
        executor = queue.executor(logging.WARNING)
        thread = ProgramThread(
            target=executor.run_one, args=(job, lambda: False), name=f"mcp-job-{job}"
        )
        self._jobs.append(thread)
        thread.start()


def build(app: Application, caller: Caller) -> Server[Any]:
    """The SDK's server with this program's tools, for one agent (stdio, MCP-05).

    Args:
        app: The wired program.
        caller: Runs the calls.
    """
    return serving(app, lambda: caller, caller.agent.profile)


def serving(
    app: Application,
    caller_of: Callable[[], Caller],
    profile: str | None,
    guard: Callable[[str, Callable[[], Answer]], Answer] | None = None,
) -> Server[Any]:
    """The SDK's server with this program's tools, for the agent of each request.

    Args:
        app: The wired program.
        caller_of: The caller of the request being answered: one for stdio, over the network
            the one the door signed in (http.py).
        profile: The local profile, for the instructions; `None` over the network.
        guard: Runs each tool call in the database thread, by the tool's name: over the network
            once (entrypoints/mcp/once.py); `None` runs it as it is.
    """

    async def list_tools(
        _context: object, _params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        caller = caller_of()
        on = await in_thread(caller.schedule_changes)
        shapes = tools(app.commands, caller.agent.requester, app.translator, schedule_changes=on)
        return types.ListToolsResult(tools=[_tool(shape) for shape in shapes])

    async def call_tool(
        _context: object, params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        caller = caller_of()
        name, values = params.name, params.arguments or {}

        def work() -> Answer:
            return caller(name, values)

        answer = await in_thread(work if guard is None else lambda: guard(name, work))
        return _result(answer)

    return Server(
        app.program.name,
        version=app.program.version,
        instructions=instructions(app, profile),
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


def instructions(app: Application, profile: str | None) -> str:
    """What the server tells the agent first, in English (MCP-01)."""
    program = app.program.name
    seen = f"with the profile {profile}" if profile else "with the role of its access"
    return (
        f"{program}, version {app.program.version}, {seen}. Every tool is a command of "
        f"{program}'s CLI and behaves the same; `status` tells how the program is, `dir_event` "
        "and `type_error` show what went wrong (profile operate). A tool that asks first only "
        "shows what would happen until it is called again with `yes: true`: show that to the "
        "user before. A long command answers with its job's number; follow it with `type_job`, "
        f"every {POLL_SECONDS} seconds at most."
    )


async def _serve(server: Server[Any]) -> None:
    quiet_cancelled_wakeups()  # anyio's race (platform/event_loop.py)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


async def in_thread[T](work: Callable[[], T]) -> T:
    """Runs synchronous work in the one thread the database work of this server uses."""

    def closing() -> T:
        close_old_connections()
        try:
            return work()
        finally:
            close_old_connections()

    return await sync_to_async(closing, thread_sensitive=True)()


def _tool(shape: ToolShape) -> types.Tool:
    hints = shape.annotations
    return types.Tool(
        name=shape.name,
        title=hints.title,
        description=shape.description,
        input_schema=shape.input_schema,
        output_schema=shape.output_schema,
        annotations=types.ToolAnnotations(
            title=hints.title,
            read_only_hint=hints.read_only,
            destructive_hint=hints.destructive,
            idempotent_hint=hints.idempotent,
            open_world_hint=hints.open_world,
        ),
    )


def _result(answer: Answer) -> types.CallToolResult:
    content: list[types.ContentBlock] = [types.TextContent(text=text) for text in answer.texts]
    if answer.attachment is not None:
        file = answer.attachment
        content.append(
            types.EmbeddedResource(
                resource=types.TextResourceContents(
                    uri=f"file:///{file.name}", mime_type=file.media_type, text=file.text
                )
            )
        )
    structured: Mapping[str, object] | None = answer.structured
    return types.CallToolResult(
        content=content, structured_content=structured, is_error=answer.error
    )
