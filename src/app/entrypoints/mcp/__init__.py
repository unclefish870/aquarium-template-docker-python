"""The MCP server (MCP-01): every catalog command an AI agent may run, as an MCP tool."""

from collections.abc import Callable, Sequence

from app.entrypoints.application import Application, Session, Terminal
from app.kernel.exit_codes import ExitCode
from app.platform.call_limit import CallLimit


def mcp_session(limit: CallLimit, schedule_changes: Callable[[], bool]) -> Session:
    """The session command `mcp`; it loads the MCP SDK only when it starts, not at every start.

    Args:
        limit: Counts the calls of expensive commands, shared with the API (UI-18).
        schedule_changes: Reads `mcp.schedule_changes` as it is now.
    """

    def run(app: Application, terminal: Terminal, words: Sequence[str]) -> ExitCode:
        from app.entrypoints.mcp.server import McpSession  # noqa: PLC0415 - the SDK only here

        return McpSession(limit, schedule_changes)(app, terminal, words)

    return run
