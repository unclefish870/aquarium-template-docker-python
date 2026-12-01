"""Request IDs: a request sent again changes nothing twice (DAT-11).

Several processes write the databases at the same time, and a process may end in the middle of a
request: killed, or restarted when it froze. The steward in front of the web workers then sends the
request again with the same request ID (entrypoints/web/steward.py), and the program must not do it
twice. So the answer of a request that changes data is stored with its ID in the transaction of the
change itself: either both are committed or neither. A request that comes again finds its answer
(`answered`) and gets it as it was, without running again (entrypoints/web/once.py).

Each database a request may change has the table: the core database and the program database
(DAT-03). The answer goes into the one that holds the change, its main database.

An ID is a random 63-bit number, written as 16 hexadecimal digits (`text`): rows of requests at
the same time land on different pages of the table, so their commits do not conflict. The answers
are kept for `KEEP` and then removed (`forget`), long after anyone sends again.

Django is imported inside the functions, once it is set up in this process.
"""

import json
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.platform.files import parse_json
from app.platform.orm import retried, translated
from app.platform.routers import CORE, PROGRAM

# The header that carries the request ID from the steward to the web worker, and back to the caller.
HEADER = "X-Request-Id"
# How long an answer is kept for a request sent again.
KEEP = timedelta(hours=1)
_DIGITS = 16
_LARGEST = 2**63 - 1
_TEXT = re.compile(rf"[0-9a-f]{{{_DIGITS}}}")


@dataclass(frozen=True, slots=True)
class Answer:
    """What a request answered.

    Attributes:
        status: The HTTP status, or the exit code of a command line.
        headers: The headers as they were sent, cookies as `Set-Cookie` lines, in their order.
        body: The answer as it was sent.
    """

    status: int
    headers: tuple[tuple[str, str], ...]
    body: bytes


def new_key() -> int:
    """A new request ID: 63 random bits, never 0."""
    return secrets.randbelow(_LARGEST) + 1


def text(key: int) -> str:
    """The request ID as it is sent: 16 hexadecimal digits."""
    return f"{key:0{_DIGITS}x}"


def key_of(sent: str | None) -> int | None:
    """The request ID a header carries; `None` without one or for one the steward never makes."""
    if sent is None or not _TEXT.fullmatch(sent):
        return None
    key = int(sent, 16)
    return key if 1 <= key <= _LARGEST else None


def answered(key: int, using: str = CORE) -> Answer | None:
    """The stored answer of a request in one database, read in the transaction that runs now.

    Read inside the transaction of the change: when another process answers the same request at
    the same time, one of the two commits loses and runs again, and then finds the answer.

    Args:
        key: The request ID.
        using: The database: `CORE` or `PROGRAM`.
    """
    row_type = _model(using)
    with translated(using):
        row = row_type.objects.using(using).filter(key=key).first()
    if row is None:
        return None
    pairs = parse_json(row.headers)
    if not isinstance(pairs, list):
        raise TypeError(f"request {text(key)}: its stored headers are no list")
    headers = tuple((str(pair[0]), str(pair[1])) for pair in pairs)
    return Answer(row.status, headers, bytes(row.body))


def record(key: int, answer: Answer, at: datetime, using: str = CORE) -> None:
    """Stores the answer of a request in the transaction of its change (`retrying()`).

    Args:
        key: The request ID.
        answer: What the request answered.
        at: When.
        using: The main database of the request: the one that holds its change.

    Raises:
        RuntimeError: No transaction is open: the answer would not be part of the change.
    """
    from django.db import connections  # noqa: PLC0415 - Django is set up here

    if not connections[using].in_atomic_block:
        raise RuntimeError(f"request {text(key)}: its answer belongs in the change's transaction")
    row_type = _model(using)
    with translated(using):
        row_type.objects.using(using).create(
            key=key,
            at=at,
            status=answer.status,
            headers=json.dumps([list(pair) for pair in answer.headers], ensure_ascii=False),
            body=answer.body,
        )


def forget(before: datetime) -> int:
    """Removes the answers of requests answered before `before` in both databases.

    Returns:
        How many.
    """
    removed = 0
    for using in (CORE, PROGRAM):
        rows = _model(using).objects.using(using)
        with translated(using):
            count, _ = retried(rows.filter(at__lt=before).delete, using)
        removed += int(count)
    return removed


def _model(using: str) -> Any:  # Any (QUA-02): Django's model class, imported here
    from app.platform.answers.models import ProgramAnswer  # noqa: PLC0415 - Django is set up
    from app.platform.models import RequestAnswer  # noqa: PLC0415 - Django is set up

    return ProgramAnswer if using == PROGRAM else RequestAnswer
