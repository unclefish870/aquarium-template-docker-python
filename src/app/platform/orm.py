"""What the adapters on Django's ORM share (DAT-03, ARC-09).

Django's database errors become the program's `DatabaseError`, as SQLite's did, so that the
callers keep their handling; the datetimes and JSON values come in the form Django stores them.
Django is imported only inside the functions: `serve` imports the platform but never Django.

Every write transaction runs in `retrying()` (DAT-11): several processes write the databases at
the same time through the database engine, and a transaction that lost against another commit is
run again whole. An adapter of a program app (`ProgramApp`) passes `PROGRAM`: Django's plain
`transaction.atomic()` opens its transaction on the core database, and the writes to
`program.sqlite` would run outside it.
"""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.platform.database import Attempt, DatabaseBusyError, DatabaseError, attempts, is_busy
from app.platform.files import parse_json
from app.platform.routers import CORE


@contextmanager
def translated(alias: str = CORE) -> Iterator[None]:
    """Turns an error of Django's database into the program's `DatabaseError`.

    A conflict with other writers becomes `DatabaseBusyError`: the request may be sent again.

    Args:
        alias: The database the error names: `PROGRAM` in the adapters of program apps.
    """
    from django.db import Error  # noqa: PLC0415 - Django is set up where this is used

    try:
        yield
    except Error as error:
        from django.db import connections  # noqa: PLC0415 - Django is set up

        file = str(connections[alias].settings_dict.get("NAME", ""))
        if is_busy(error):  # lost against other writers outside `retrying()` (DAT-11)
            raise DatabaseBusyError("database_busy", file=file, tries=1) from error
        raise DatabaseError("database_failed", file=file, detail=str(error)) from error


def retrying(using: str = CORE) -> Iterator[Attempt[None]]:
    """The tries of one transaction on a database, until one commits (DAT-11).

    Used as `for attempt in retrying(): with translated(), attempt: ...`: the block is the
    whole transaction, `transaction.atomic()` inside, and runs again after a conflict. Never
    `return`, `break` or `yield` inside the block: a commit that lost would go unnoticed
    (`Attempt.committed`); a value goes out with `retried()`. What it
    does besides the database, such as writing a file or sending a mail, goes after the loop or
    into `transaction.on_commit()`, or it would happen once per try. Inside a transaction that
    is already open it runs once, and a conflict goes up to the outermost one, which runs
    everything again.

    Args:
        using: The database: `CORE`, or `PROGRAM` in the adapters of program apps (DAT-03).

    Raises:
        DatabaseBusyError: The transaction lost for `RETRY_SECONDS`.
    """
    from django.db import connections, transaction  # noqa: PLC0415 - Django is set up here

    connection = connections[using]
    nested = connection.in_atomic_block
    yield from attempts(
        lambda: transaction.atomic(using=using),
        Path(connection.settings_dict.get("NAME", "")),
        again=not nested,
        retried=None if nested else getattr(connection, "retried", None),
    )


def retried[T](work: Callable[[], T], using: str = CORE) -> T:
    """Runs `work` as one transaction, run again whole after a conflict (`retrying`).

    For one write that Django runs in a transaction of its own, such as `delete()`,
    `bulk_create()` or `update_or_create()`: outside `retrying()` a conflict would end it.
    """
    for attempt in retrying(using):
        with attempt:
            result = work()
        if attempt.committed:  # never return inside the `with` (`Attempt.committed`)
            return result
    raise AssertionError  # pragma: no cover - `retrying` ends in a return or an error


def older(rows: Any, before: datetime) -> Any:  # Any (QUA-02): Django's manager and QuerySet
    """The rows whose `at` lies before `before`, the newest row of the table always left out.

    For a table whose running ID is an order or a cursor, such as `after=<id>` (DAT-11): SQLite
    gives the next ID after the largest one there is, so removing the newest row would hand its
    ID out again.
    """
    from django.db.models import Max  # noqa: PLC0415 - Django is set up where this is used

    newest = rows.aggregate(newest=Max("pk"))["newest"]
    return rows.none() if newest is None else rows.filter(at__lt=before).exclude(pk=newest)


def beyond(rows: Any, most: int) -> Any:  # Any (QUA-02): Django's manager and QuerySet
    """The oldest rows beyond the newest `most`, by their running ID; the newest row stays.

    The other bound of a table next to `older`: a flood inside the days a table keeps its rows
    must not fill the disk. A table of at most `most` rows has none beyond it.
    """
    # The ID of the `most`-th newest row: every row below it is one too many.
    edge = list(rows.order_by("-pk").values_list("pk", flat=True)[most - 1 : most])
    return rows.none() if not edge else rows.filter(pk__lt=edge[0])


def json_value(value: object) -> object:
    """A value as JSON keeps it: keys sorted, anything else as its text (FMT-08)."""
    return parse_json(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str))


def stored_datetime(value: datetime) -> str:
    """A datetime as Django stores it in SQLite: UTC, without the offset, for raw SQL."""
    return str(value.astimezone(UTC).replace(tzinfo=None))
