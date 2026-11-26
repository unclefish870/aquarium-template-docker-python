"""A race of anyio that the event loops of the stewards and of MCP would log as an error, quieted.

anyio waits for a socket with `loop.add_reader(sock, future.set_result, None)`. When that wait is
cancelled in the same moment the socket becomes readable, as when a web worker ends hard while a
steward reads from it, asyncio still calls `set_result` on the cancelled future and hands an
`InvalidStateError` to the loop's exception handler, which logs an error with an error ID. Nothing
is lost: the wait was over already, and the steward sends the request again. The handler here logs
exactly that case on debug and passes everything else on unchanged. anyio's issue #1480 describes
the race; once a release of anyio fixes it, this module goes.
"""

import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)

type Context = dict[str, Any]
"""What asyncio hands an exception handler (Any, QUA-02: asyncio's own mapping)."""


def quiet_cancelled_wakeups(loop: asyncio.AbstractEventLoop | None = None) -> None:
    """Installs the handler on the running loop, or on `loop`, in front of the one it had."""
    target = loop or asyncio.get_running_loop()
    before = target.get_exception_handler()

    def handle(found: asyncio.AbstractEventLoop, context: Context) -> None:
        if cancelled_wakeup(context):
            logger.debug("a cancelled wait for a socket was woken: %s", context.get("message"))
        elif before is not None:
            before(found, context)
        else:
            found.default_exception_handler(context)

    target.set_exception_handler(handle)


def cancelled_wakeup(context: Context) -> bool:
    """Whether the error is `set_result` called on a future that was cancelled, and nothing else."""
    if not isinstance(context.get("exception"), asyncio.InvalidStateError):
        return False
    # asyncio's `Handle` keeps its callback there; a bound `Future.set_result` names its future.
    callback = getattr(context.get("handle"), "_callback", None)
    future = getattr(callback, "__self__", None)
    return (
        getattr(callback, "__name__", "") == "set_result"
        and isinstance(future, asyncio.Future)
        and future.cancelled()
    )
