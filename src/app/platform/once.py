"""One request that changes data: its main database and what follows its commit (DAT-11).

The web runs every request that may change data in one transaction (entrypoints/web/once.py), so
that its answer is stored in the commit of its change. Two databases can never commit together
(DAT-03): SQLite with sqlite-multiwriter refuses a conflicting commit only when it commits, so a
second commit after the first may still fail. So each request has one main database, the one with
its change, and stores its answer there. What it writes into the other one besides the change
follows after the commit, in a small transaction of its own that is tried again alone:

- `after_change(write)`: a write that belongs to the change but lies in the core database, such
  as the audit entry of a command (LOG-14). In a request whose change lies in the core database it
  runs at once, in the same transaction; in one that changed the program database it follows the
  commit.
- `after_commit(write)`: a write that is no part of the change at all, such as when an access was
  last used (UI-18); it always follows the commit.

A follow-up runs only after the commit of a request that ran; a request sent again gets its stored
answer and runs none, so none happens twice. If the process ends between the commit and its
follow-ups, they are lost: the change itself stays exactly once.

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
        written: The databases the request has written so far, by alias.
        tables: The tables it has written so far, as `alias.table`, for the log of a conflict.
        followups: The writes that run after the commit, in their order.
        answered: What runs once its answer goes out, such as its log line and its counts.
    """

    written: set[str] = field(default_factory=set)
    tables: set[str] = field(default_factory=set)
    followups: list[Write] = field(default_factory=list)
    answered: list[Callable[[], None]] = field(default_factory=list)


_SCOPE: ContextVar[Scope | None] = ContextVar("once_scope", default=None)


@contextmanager
def scope() -> Iterator[Scope]:
    """Marks the code inside as one request that may change data."""
    current = Scope()
    token = _SCOPE.set(current)
    try:
        yield current
    finally:
        _SCOPE.reset(token)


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


def after_change(write: Write, program: str) -> None:
    """Runs a core write of the change now, or after the commit when the change lies in `program`.

    Args:
        write: The write into the core database.
        program: The alias of the program database (`routers.PROGRAM`).
    """
    current = _SCOPE.get()
    if current is not None and program in current.written:
        current.followups.append(write)
    else:
        write()


def after_commit(write: Write) -> None:
    """Runs a write that is no part of any change after the commit; at once outside a request."""
    current = _SCOPE.get()
    if current is None:
        write()
    else:
        current.followups.append(write)


def follow(current: Scope) -> None:
    """Runs the follow-ups of a committed request, each on its own; an error is only logged."""
    for write in current.followups:
        try:
            write()
        except Exception as error:  # one failing follow-up never keeps the others back
            logger.warning(Event.FOLLOWUP_FAILED, extra={"detail": str(error)})
    current.followups.clear()
