"""What the adapters on Django's ORM share (DAT-03, ARC-09).

Django's database errors become the program's `DatabaseError`, as SQLite's did, so that the
callers keep their handling; the datetimes and JSON values come in the form Django stores them.
Django is imported only inside the functions: `serve` imports the platform but never Django.

An adapter of a program app (`ProgramApp`) writes in `program_transaction()`: Django's plain
`transaction.atomic()` opens its transaction on the core database, and the writes to
`program.sqlite` would run outside it.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from app.platform.database import DatabaseError
from app.platform.files import parse_json
from app.platform.routers import CORE, PROGRAM


@contextmanager
def translated(alias: str = CORE) -> Iterator[None]:
    """Turns an error of Django's database into the program's `DatabaseError`.

    Args:
        alias: The database the error names: `PROGRAM` in the adapters of program apps.
    """
    from django.db import Error  # noqa: PLC0415 - Django is set up where this is used

    try:
        yield
    except Error as error:
        from django.db import connections  # noqa: PLC0415

        file = str(connections[alias].settings_dict.get("NAME", ""))
        raise DatabaseError("database_failed", file=file, detail=str(error)) from error


@contextmanager
def program_transaction() -> Iterator[None]:
    """One transaction on the program database, `/config/program.sqlite` (DAT-03).

    There is none across both databases: a use case that writes to both commits one after the
    other, the program's data first.
    """
    from django.db import transaction  # noqa: PLC0415 - Django is set up where this is used

    with transaction.atomic(using=PROGRAM):
        yield


def json_value(value: object) -> object:
    """A value as JSON keeps it: keys sorted, anything else as its text (FMT-08)."""
    return parse_json(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str))


def stored_datetime(value: datetime) -> str:
    """A datetime as Django stores it in SQLite: UTC, without the offset, for Spezial-SQL."""
    return str(value.astimezone(UTC).replace(tzinfo=None))
