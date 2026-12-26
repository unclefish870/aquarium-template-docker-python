"""The form the external database has in a backup, the same from every database (BAK-02, DAT-13).

A backup of any of the databases restores into any other. So a value never travels as one
database writes it: every column has one of ten kinds, read from the database and not from the
models, which are those of this version while the tables may be older. A kind has one type of the
gateway (types.py), which reads and writes the value, and one form in the file:

| Kind | In the file |
| --- | --- |
| `text`, `integer`, `float`, `boolean` | as JSON has them |
| `json` | the value itself, its keys sorted |
| `bytes` | Base64 |
| `moment` | ISO 8601 in UTC, to the microsecond |
| `date` | ISO 8601 |
| `decimal` | its digits as a text |
| `uuid` | with its hyphens |

`null` is SQL's `NULL` in every kind. A column of any other type has no kind: the backup refuses it
by name instead of leaving it out. A value no other database holds (`NaN`, an infinite number)
stops the backup with its column's name.

# aquarium:begin part database-servers
One exception keeps an update possible: PostgreSQL's `NUMERIC` without precision, which an older
version may have made for money, is a `decimal` read digit by digit, so that the backup before the
migration that gives it one of the gateway's types passes.
# aquarium:end part database-servers
"""

import base64
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects import mysql  # aquarium:part database-servers
from sqlalchemy.types import TypeEngine

from app.platform.files import parse_json
from app.platform.gateways.relational_gateway.types import (
    WHOLE,
    BigNumber,
    Bytes,
    Exact,
    FloatNumber,
    JsonValue,
    LongText,
    ShortText,
    UtcMoment,
)

# aquarium:begin part database-servers
# MariaDB has no type for JSON: such a column is a text with a collation no text of the gateway has.
_MARIADB_JSON = "utf8mb4_bin"
# aquarium:end part database-servers
_UUID_SIGNS = 32  # of an identifier where the database has no type for it
_MICROSECONDS = 6  # aquarium:part database-servers
# Any (QUA-02): the values of the ten kinds have no common type, and SQLAlchemy's is invariant.
type _AnyType = TypeEngine[Any]


class ValueWithoutKindError(ValueError):
    """A value no other database holds, such as a number that is not finite.

    Attributes:
        column: The name of its column.
    """

    def __init__(self, column: str) -> None:
        super().__init__(column)
        self.column = column


@dataclass(frozen=True, slots=True)
class Column:
    """One column of a table as the backup moves it.

    Attributes:
        name: Its name in the database.
        kind: Its kind in the file, see above.
        type: The type that reads and writes it.
    """

    name: str
    kind: str
    type: _AnyType


def column_of(name: str, found: TypeEngine[object], dialect: str) -> Column | None:
    """The column for a type SQLAlchemy read from the database; `None` for one without a kind.

    Args:
        name: The column's name.
        found: Its type.
        dialect: SQLAlchemy's name of the database.
    """
    if isinstance(found, sa.DateTime) and not _in_utc(found, dialect):
        return None
    # aquarium:begin part database-servers
    if dialect == "postgresql" and _unbounded_decimal(found):
        return Column(name, "decimal", sa.Numeric(asdecimal=True))
    # aquarium:end part database-servers
    known = _kind(found)
    return None if known is None else Column(name, *known)


def _kind(found: TypeEngine[object]) -> tuple[str, _AnyType] | None:  # noqa: C901, PLR0911, PLR0912 - one line per kind
    match found:
        case sa.Enum():  # the database's own lists
            return None
        # aquarium:begin part database-servers
        case mysql.SET():
            return None
        case mysql.LONGTEXT() if found.collation == _MARIADB_JSON:
            return "json", JsonValue()
        case mysql.LONGBLOB():
            return "bytes", Bytes()
        # aquarium:end part database-servers
        case sa.Uuid():
            return "uuid", sa.Uuid()
        case sa.CHAR():
            return ("uuid", sa.Uuid()) if found.length == _UUID_SIGNS else None
        # aquarium:without database-servers case sa.Boolean():
        case sa.Boolean() | mysql.TINYINT(display_width=1):  # aquarium:part database-servers
            return "boolean", sa.Boolean()
        case JsonValue() | sa.JSON():
            return "json", JsonValue()
        case sa.String():
            return "text", LongText() if found.length is None else ShortText(found.length)
        case sa.LargeBinary():
            return "bytes", Bytes()
        case sa.DateTime():
            return "moment", UtcMoment()
        case sa.Date():
            return "date", sa.Date()
        case sa.Double():
            return "float", FloatNumber()
        case Exact():
            return "decimal", found
        case sa.Float():
            return None
        case sa.Numeric(precision=int(), scale=int()):
            return _exact(found)
        case sa.Integer():
            return "integer", BigNumber()
        case _:
            return None


# aquarium:begin part database-servers
def _unbounded_decimal(found: TypeEngine[object]) -> bool:
    """PostgreSQL's `NUMERIC` without precision: as many digits as a value has."""
    return (
        isinstance(found, sa.Numeric)
        and not isinstance(found, sa.Float)
        and found.precision is None
    )


# aquarium:end part database-servers
def _in_utc(found: sa.DateTime, dialect: str) -> bool:
    """Whether the column is a moment of the gateway and keeps it to the microsecond."""
    # aquarium:without database-servers del found  # SQLite has only one kind of time
    match dialect:
        # aquarium:begin part database-servers
        case "postgresql":
            return bool(found.timezone)
        case "mariadb" | "mysql":
            return isinstance(found, mysql.DATETIME) and found.fsp == _MICROSECONDS
        # aquarium:end part database-servers
        case "sqlite":  # it has only one kind of time
            return True
        case _:
            return False


def _exact(found: sa.Numeric[Decimal]) -> tuple[str, _AnyType] | None:
    try:
        return "decimal", Exact(found.precision or 0, found.scale or 0)
    except ValueError:  # more digits than every database holds
        return None


def write_row(columns: Iterable[Column]) -> Callable[[Iterable[object]], str]:
    """Makes the function that turns a row, as the types read it, into its line.

    It raises `ValueWithoutKindError` with the column of a value no kind has, such as a number
    that is not finite.
    """
    named = [(column.name, _WRITERS.get(column.kind)) for column in columns]

    def line(row: Iterable[object]) -> str:
        values = []
        for (name, writer), value in zip(named, row, strict=True):
            try:
                values.append(value if value is None or writer is None else writer(value))
            except (ValueError, OverflowError) as error:
                raise ValueWithoutKindError(name) from error
        try:
            return _dumped(values)
        except ValueError:  # a float that is not finite, also one inside a nested value
            for (name, _writer), value in zip(named, values, strict=True):
                try:
                    _dumped(value)
                except ValueError:
                    raise ValueWithoutKindError(name) from None
            raise

    return line


def _dumped(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def read_row(columns: Iterable[Column]) -> Callable[[bytes], list[object]]:
    """Makes the function that turns a line back into the values for the types.

    It raises `ValueError` for a line that is none: a backup may come from a stranger.
    """
    readers = [_READERS[column.kind] for column in columns]

    def row(line: bytes) -> list[object]:
        values = parse_json(line.decode("utf-8"))
        if not isinstance(values, list):
            raise ValueError("a row")
        return [
            None if value is None else reader(value)
            for reader, value in zip(readers, values, strict=True)
        ]

    return row


def _only[T](kind: type[T]) -> Callable[[object], T]:
    """The value as it is, when it is exactly of this type: `True` is no whole number."""

    def same(value: object) -> T:
        if type(value) is not kind:
            raise ValueError(kind.__name__)
        return value

    return same


def _whole(value: object) -> int:
    number = _only(int)(value)
    if number not in WHOLE:
        raise ValueError("a whole number of 64 bits")
    return number


def _from_text[T](read: Callable[[str], T]) -> Callable[[object], T]:
    def value(text: object) -> T:
        if not isinstance(text, str):
            raise ValueError("a text")
        return read(text)

    return value


def _moment(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    if moment.utcoffset() is None:
        raise ValueError("a moment without a time zone")
    return moment


def _decimal(text: str) -> Decimal:
    if not text.removeprefix("-").replace(".", "", 1).isdecimal():
        raise ValueError("a decimal")
    return Decimal(text)


def _decimal_text(value: object) -> str:
    """The digits of an exact decimal; `NaN` and an infinite number have none."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("a finite decimal")
    return f"{value:f}"


def _float(value: object) -> float:
    if type(value) not in (int, float):
        raise ValueError("a number")
    return float(value)  # type: ignore[arg-type]  # a number, see above


# Any (QUA-02) would say the same: each writer gets what its kind's type reads.
_WRITERS: dict[str, Callable[[object], object]] = {
    "bytes": lambda value: base64.b64encode(value).decode("ascii"),  # type: ignore[arg-type]
    "moment": lambda value: value.astimezone(UTC).isoformat(timespec="microseconds"),  # type: ignore[attr-defined]
    "date": lambda value: value.isoformat(),  # type: ignore[attr-defined]
    "decimal": _decimal_text,
    "uuid": str,
}
_READERS: dict[str, Callable[[object], object]] = {
    "text": _only(str),
    "integer": _whole,
    "float": _float,
    "boolean": _only(bool),
    "json": lambda value: value,
    "bytes": _from_text(lambda text: base64.b64decode(text, validate=True)),
    "moment": _from_text(_moment),
    "date": _from_text(date.fromisoformat),
    "decimal": _from_text(_decimal),
    "uuid": _from_text(UUID),
}
