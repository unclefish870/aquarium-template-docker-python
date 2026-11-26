"""Retries on the way out (STK-02): stamina, with the program's own log line.

The file gateway, the relational database gateway, the notifications and the tool runner try again
through this module, the one place that imports stamina. Its own hook would log every retry as a
warning in a form of its own and with the arguments of the call, which can be a path or an address
with a password. The program logs one event instead, `retry_scheduled`, at INFO: which call is tried
again, after which try, why and how long it waits. Whoever gives up says so itself, as a warning
or an error, so that a command line stays quiet while it still tries.
"""

import logging

import stamina
from stamina import instrumentation

from app.kernel.events import Event

logger = logging.getLogger(__name__)

retry = stamina.retry
retry_context = stamina.retry_context


def _log(details: instrumentation.RetryDetails) -> None:
    """One retry that is about to wait: never the arguments of the call."""
    logger.info(
        Event.RETRY_SCHEDULED,
        extra={
            "call": details.name,
            "attempt": details.retry_num,
            "seconds": round(details.wait_for, 3),
            "cause": type(details.caused_by).__name__,
        },
    )


instrumentation.set_on_retry_hooks([_log])
