"""One request that changes data: its main database and what follows its commit (DAT-11).

The web runs every request that may change data in one transaction (entrypoints/web/once.py), so
that its answer is stored in the commit of its change. Two databases can never commit together
(DAT-03): SQLite with the database engine refuses a conflicting commit only when it commits, so a
second commit after the first may still fail. So each request has one main database, the one with
its change, and stores its answer there. What it writes into the other one besides the change
follows after the commit, in a small transaction of its own that is tried again alone:

- `after_commit(write)`: a write that follows the change, such as when an access was last used
  (UI-18), or moving the audit entry of a change of the program database into the core database:
  that entry is written into the change's own transaction first (platform/audit.py), so that no
  end of the process between the commit and its follow-ups loses it. `changed(alias)` tells
  which database a request has written.
- `after_end(write)`: a write that stays whether the request commits or rolls back, such as the
  audit entry of a call that failed (LOG-14); it runs once the transaction has ended either way.

A follow-up runs only after the commit of a request that ran; a request sent again gets its stored
answer and runs none, so none happens twice. After a commit that lost, neither kind runs: the
request comes again and writes them then. If the process ends between the commit and its
follow-ups, they are lost: the change itself stays exactly once.

- `when_over(release)`: what the request holds until all of that is done, such as the lock of an
  upload; it runs last and in any case, also after a commit that lost.

Outside such a request (the CLI, jobs, a request that only reads) every write runs at once. The
request's log line and counts wait for its answer to go out (`when_answered`).
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from app.kernel.events import Event

logger = logging.getLogger(__name__)

type Write = Callable[[], None]
"""A write into the core database that follows a commit; it handles its own errors."""


@dataclass(slots=True)
class Scope:
    """One request that may change data.

    Attributes:
        key: The request ID, `None` for a request without one.
        written: The databases the request has written so far, by alias.
        tables: The tables it has written so far, as `alias.table`, for the log of a conflict.
        followups: The writes that run after the commit, in their order.
        ended: The writes that run once the transaction ended, committed or rolled back.
        answered: What runs once its answer goes out, such as its log line and its counts.
        over: What the request lets go of at its very end, however it ended.
    """

    key: int | None = None
    written: set[str] = field(default_factory=set)
    tables: set[str] = field(default_factory=set)
    followups: list[Write] = field(default_factory=list)
    ended: list[Write] = field(default_factory=list)
    answered: list[Callable[[], None]] = field(default_factory=list)
    over: list[Callable[[], None]] = field(default_factory=list)


_SCOPE: ContextVar[Scope | None] = ContextVar("once_scope", default=None)


@contextmanager
def scope(key: int | None = None) -> Iterator[Scope]:
    """Marks the code inside as one request that may change data, with its request ID."""
    current = Scope(key)
    token = _SCOPE.set(current)
    try:
        yield current
    finally:
        _SCOPE.reset(token)
        _each(current.over)


def request() -> int | None:
    """The ID of the request that runs now; `None` outside one or for one without an ID.

    A request the steward sends again has the same ID: what it counts outside the transaction,
    such as an API call (platform/call_limit.py), counts once for all its tries.
    """
    current = _SCOPE.get()
    return None if current is None else current.key


def wrote(alias: str, table: str) -> None:
    """Notes that the request wrote a table of a database; the web's tracker calls it."""
    current = _SCOPE.get()
    if current is not None:
        current.written.add(alias)
        current.tables.add(f"{alias}.{table}")


def when_answered(note: Callable[[], None]) -> None:
    """Runs `note` once the request's answer goes out; at once outside a request that changes.

    A request whose commit lost answers 503 and comes again from the steward: what it would have
    logged or counted then belongs to the try that answers, so nothing is counted twice.
    """
    current = _SCOPE.get()
    if current is None:
        note()
    else:
        current.answered.append(note)


def answer(current: Scope) -> None:
    """Runs what waited for the answer to go out."""
    for note in current.answered:
        note()
    current.answered.clear()


def changed(alias: str) -> bool:
    """Whether a request that may change data runs now and has written the database `alias`.

    Args:
        alias: The database, `routers.CORE` or `routers.PROGRAM`.
    """
    current = _SCOPE.get()
    return current is not None and alias in current.written


def after_commit(write: Write) -> None:
    """Runs a write that is no part of any change after the commit; at once outside a request."""
    current = _SCOPE.get()
    if current is None:
        write()
    else:
        current.followups.append(write)


def after_end(write: Write) -> None:
    """Runs a write once the request has ended, committed or rolled back; at once outside one."""
    current = _SCOPE.get()
    if current is None:
        write()
    else:
        current.ended.append(write)


def when_over(release: Callable[[], None]) -> None:
    """Lets go of something at the very end of the request, however it ends; at once outside one.

    After the follow-ups and what waited for the end, and after a commit that lost too: a lock
    given back earlier would let another request see the state before them.
    """
    current = _SCOPE.get()
    if current is None:
        release()
    else:
        current.over.append(release)


def follow(current: Scope) -> None:
    """Runs the follow-ups of a committed request, each on its own; an error is only logged."""
    _each(current.followups)


def end(current: Scope) -> None:
    """Runs what waited for the request to end (`after_end`); never after a commit that lost."""
    _each(current.ended)


def _each(writes: list[Write]) -> None:
    for write in writes:
        try:
            write()
        except Exception as error:  # one failing follow-up never keeps the others back
            logger.warning(Event.FOLLOWUP_FAILED, extra={"detail": str(error)})
    writes.clear()
