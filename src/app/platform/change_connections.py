"""The connections of a request that may change data, apart from the thread's others (DAT-11).

The database engine serializes the transactions of a connection that lost against other commits,
its hot-spot turn: once a connection whose transactions stay open for more than a few
milliseconds, as a whole request does (entrypoints/web/once.py), lost twice in a row, each of its
next 256 transactions, the ones that only read included, first waits for the one turn of the
database that every process shares, for up to a second. A thread of a web worker answers requests
of every kind; with one connection, the requests that only read would wait behind the requests
that change data, and every request of the container would stall in step with them.

So each thread has its own second connection to each database for the requests that may change
data: only they ever lose a commit and wait for a turn; the thread's other connections serve the
requests that only read, which never wait. `active()` puts the second ones in place of Django's
for the block and Django's back after it; whatever runs in the block uses them through
`connections` as before. They stay open like Django's (DAT-14), are checked as Django checks its
own at the start of a request, open the new file after a restore (sqlite_backend), and close with
the thread's others (`close`: kernel/threads.py, platform/django_setup.py).

Django is imported inside the functions: `serve` imports the platform but never Django.
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from app.platform.routers import CORE, PROGRAM


class _Own(threading.local):
    """This thread's connections for changes, by alias; `None` until the first is needed."""

    connections: dict[str, Any] | None = None  # Any (QUA-02): Django's DatabaseWrapper


_OWN = _Own()


@contextmanager
def active() -> Iterator[None]:
    """This thread's connections for changes in place of Django's, for the block."""
    from django.db import connections  # noqa: PLC0415 - Django is set up here

    own = _OWN.connections
    if own is None:
        own = _OWN.connections = {
            alias: connections.create_connection(alias) for alias in (CORE, PROGRAM)
        }
    for connection in own.values():
        # What Django's `close_old_connections` does with its own at the start of a request.
        connection.close_if_unusable_or_obsolete()
    kept = {alias: connections[alias] for alias in own}
    for alias, connection in own.items():
        connections[alias] = connection
    try:
        yield
    finally:
        for alias, connection in kept.items():
            connections[alias] = connection


def close() -> None:
    """Closes this thread's connections for changes; the next `active()` opens new ones."""
    own, _OWN.connections = _OWN.connections, None
    for connection in (own or {}).values():
        connection.close()
