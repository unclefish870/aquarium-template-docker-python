"""One call that may change data, run once with its answer in its commit (DAT-11).

The web's requests (entrypoints/web/once.py) and the tool calls of MCP over the network
(entrypoints/mcp/once.py) come from the steward with a request ID, and the steward sends a call
again with the same ID when it brought no answer. Each such call runs here as one transaction over
both databases (DAT-03), on the thread's connections for changes (platform/change_connections.py):

- An answer stored under its ID: the call ran and committed before; it gets that answer and runs
  no more.
- Otherwise it runs. Its answer is stored in the same commit as its change
  (platform/request_ids.py), in its main database: the program database when it wrote there, else
  the core database. What it writes into the core database besides a change of the program
  database follows the commit (platform/once.py).
- A failed answer (`Shape.failed`) rolls everything back and stores nothing: the call may come
  again. What stays either way (`once.after_end`, such as the audit entry of a failed call) is
  written after the rollback, as after a commit or an error.
- A commit that lost against another writer rolls everything back too and raises `LostCommit`;
  the caller answers so that the steward sends the call again.

Writing both databases in one call is an error of the program: the second commit could fail after
the first. From a Git checkout (the dev container and the tests) it raises `TwoDatabasesError`, in
the image it is logged and both commits go ahead, the program database first.

Django is imported inside the functions, once it is set up in this process.
"""

import logging
import re
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

from app.kernel.events import Event
from app.platform import change_connections, once, request_ids
from app.platform.database import is_busy
from app.platform.orm import translated
from app.platform.request_ids import Answer
from app.platform.routers import CORE, PROGRAM

logger = logging.getLogger(__name__)

# The statements that write, with their table; Django's savepoints and the reads do not count.
_TABLE = re.compile(
    r'\s*(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|REPLACE\s+INTO|UPDATE|DELETE\s+FROM)\s+"?(\w+)"?',
    re.IGNORECASE,
)


class LostCommit(Exception):  # noqa: N818 - a signal for the caller, no error of the program
    """The commit lost against another writer; everything rolled back, the call is to come again.

    Attributes:
        tables: The tables the call wrote, as `database.table`, for the log.
    """

    def __init__(self, tables: str) -> None:
        super().__init__(tables)
        self.tables = tables


class TwoDatabasesError(RuntimeError):
    """A call wrote the core database and the program database besides its follow-ups."""


@dataclass(frozen=True, slots=True)
class Shape[R]:
    """How a kind of call stores, replays and judges its answers.

    Attributes:
        answer_of: The answer to store, `None` for one that cannot be stored (a stream).
        replayed: The call's result from a stored answer.
        failed: An answer that rolls everything back and stores nothing, such as a 500.
        goes_out: Whether the answer reaches the caller, so that what waits for it runs
            (`once.when_answered`); not a 503, which the steward sends again.
        what: The call for the log, such as `POST /api/v1/…`.
    """

    answer_of: Callable[[R], Answer | None]
    replayed: Callable[[Answer], R]
    failed: Callable[[R], bool]
    goes_out: Callable[[R], bool]
    what: str


def run_once[R](key: int | None, run: Callable[[], R], shape: Shape[R], *, development: bool) -> R:
    """Runs a call that may change data once, its answer stored with its change.

    Args:
        key: The request ID, `None` for a call without one (it runs the same and stores nothing).
        run: The call.
        shape: How its answers are stored and judged.
        development: Running from a Git checkout: writing both databases raises.

    Returns:
        The call's result, or the one replayed from its stored answer.

    Raises:
        LostCommit: The commit lost against another writer; nothing of the call stays.
    """
    from django.db import transaction  # noqa: PLC0415 - Django is set up here

    with change_connections.active(), once.scope(key) as current:
        try:
            with translated(), transaction.atomic(using=CORE):
                result = _run(key, run, shape, current, development=development)
        except Exception as error:
            if not is_busy(error):
                once.end(current)  # the call ended for good: what stays either way
                raise
            tables = ",".join(sorted(current.tables))
            logger.info(Event.REQUEST_CONFLICT, extra={"call": shape.what, "tables": tables})
            raise LostCommit(tables) from error
        once.follow(current)
        once.end(current)
        if shape.goes_out(result):
            once.answer(current)
    return result


def _run[R](
    key: int | None,
    run: Callable[[], R],
    shape: Shape[R],
    current: once.Scope,
    *,
    development: bool,
) -> R:
    """The one try: both transactions open, the program database commits first."""
    from django.db import transaction  # noqa: PLC0415 - Django is set up here

    with transaction.atomic(using=PROGRAM), _tracked():
        if key is not None:
            stored = request_ids.answered(key, PROGRAM) or request_ids.answered(key, CORE)
            if stored is not None:
                logger.info(Event.REQUEST_REPEATED, extra={"request_id": request_ids.text(key)})
                return shape.replayed(stored)
        result = run()
        if shape.failed(result):
            transaction.set_rollback(True, using=PROGRAM)
            transaction.set_rollback(True, using=CORE)
            current.followups.clear()
            return result
        main = PROGRAM if PROGRAM in current.written else CORE
        if main == PROGRAM and CORE in current.written:
            _both_written(shape.what, development=development)
        answer = shape.answer_of(result) if key is not None else None
        if key is not None and answer is not None:
            request_ids.record(key, answer, datetime.now(UTC), main)
        return result


@contextmanager
def _tracked() -> Iterator[None]:
    """Notes which database a statement of the call writes (`once.wrote`)."""
    from django.db import connections  # noqa: PLC0415 - Django is set up here

    with ExitStack() as stack:
        for alias in (CORE, PROGRAM):
            stack.enter_context(connections[alias].execute_wrapper(_watching(alias)))
        yield


def _watching(alias: str) -> Callable[..., object]:
    def watch(execute: Callable[..., object], sql: str, *rest: object) -> object:
        written = _TABLE.match(sql)
        if written:
            once.wrote(alias, written.group(1))
        return execute(sql, *rest)

    return watch


def _both_written(what: str, *, development: bool) -> None:
    """A call wrote both databases; an error of the program (see the module's text)."""
    if development:
        raise TwoDatabasesError(
            f"{what} wrote the core database besides the program database: "
            "put the core write into once.after_commit() or once.after_end()"
        )
    logger.error(Event.REQUEST_TWO_DATABASES, extra={"call": what})
