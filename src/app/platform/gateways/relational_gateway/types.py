"""The column types that behave the same on every external database (DAT-13).

Databases hold text, times and numbers differently: one refuses a text that is too long, another
cuts it or keeps it; one knows time zones, the others do not. A model and a revision use only the
types named here, so that a program moves from one database to another without a change, and a
value comes back as it was written:

| Content | Type |
| --- | --- |
| text up to a length | `ShortText(length)` |
| text of any length | `LongText()` |
| bytes | `Bytes()` |
| a moment, always UTC | `UtcMoment()` |
| an exact decimal, such as money | `Exact(precision, scale)` |
| a whole number, also one that counts up | `BigNumber()` |
| a number with a fraction, such as a measurement | `FloatNumber()` |
| a nested value | `JsonValue()` |
| yes or no, day, an identifier | SQLAlchemy's `Boolean`, `Date`, `Uuid` |
| one of a few values | SQLAlchemy's `Enum(..., native_enum=False, length=...)` |

A value that does not fit is refused before it reaches the database (`external_db_value`), with
the same error on every one. What a single database adds (arrays, `JSONB`, its own enums) stays
out; a list is a table of its own or a `JsonValue`, which keeps its values, not the order of its
keys. SQLAlchemy's `Integer` stays out as well: it ends at two billion on a server and not on
SQLite. An `Enum` compares by code point everywhere, like the texts.

The order of texts is each database's own, by code point or by a language. A sum of `Exact` is
`exact_sum(column)`, exact on every database; SQL's `func.sum` adds with 15 digits on SQLite and
loses cents behind large amounts. The order of a `Uuid` is each database's own too: an identifier
is never a key to sort, page or compare by.

A SQLite file says too little about its columns: `Exact` and `JsonValue` have names of their own
there, so that a table read from the file, as a migration that copies it and the backup do, has the
same columns again. Its primary keys that count up never give a number twice, as on the servers
(`AUTOINCREMENT`); every table made there gets it by itself.

Only the adapters (`modules/*/adapters/sql_*.py`), the revisions and the gateway's migrations and
backup import this file; it loads SQLAlchemy.
"""

import math
from collections.abc import Iterable
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Connection,
    DateTime,
    Dialect,
    Double,
    Enum,  # aquarium:part database-servers
    Integer,
    LargeBinary,
    Numeric,
    String,
    Table,
    Text,
    TypeDecorator,
    event,
)
from sqlalchemy.dialects import (
    mysql,  # aquarium:part database-servers
    sqlite,
)
from sqlalchemy.dialects.sqlite.base import ischema_names
from sqlalchemy.exc import DontWrapMixin
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import QueryableAttribute
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.functions import FunctionElement
from sqlalchemy.sql.operators import OperatorType
from sqlalchemy.types import TypeEngine

from app.kernel.errors import RefusedError
from app.platform.gateways.relational_gateway.dialects import (
    CHARSET,  # aquarium:part database-servers
    COLLATIONS,  # aquarium:part database-servers
    DECIMAL_COLLATION,
    DECIMAL_SUM,
    WITH_TIME_ZONES,
)

# The most every database of the family of programs holds, so that a model fits each of them.
MOST_DIGITS = 65  # of an exact number
MOST_FRACTION = 30  # ... after the point
MOST_LEVELS = 30  # of a nested value
WHOLE = range(-(2**63), 2**63)  # the whole numbers every database keeps digit by digit
# The names of two kinds of columns in a SQLite file; the TEXT in them makes SQLite keep the text.
SQLITE_EXACT = "DECIMAL_TEXT"
SQLITE_JSON = "JSON_TEXT"


class UnfitValueError(RefusedError, DontWrapMixin):
    """A value its column cannot hold; it would be refused again, and never reached the database."""


def _unfit(reason: str) -> UnfitValueError:
    return UnfitValueError("external_db_value", detail=reason)


def _text(value: str) -> str:
    if "\0" in value:  # not every database holds one
        raise _unfit("text with a null character")
    try:
        value.encode()
    except UnicodeEncodeError:  # half of a pair that stands for one character
        raise _unfit("text that is no Unicode") from None
    return value


class ShortText(TypeDecorator[str]):
    """Text of at most `length` characters; a longer one is refused, never cut.

    # aquarium:begin part database-servers
    An index holds at most 768 characters on MariaDB and MySQL, all its columns together.

    # aquarium:end part database-servers
    Args:
        length: The most characters.
    """

    impl = String
    cache_ok = True

    def __init__(self, length: int) -> None:
        super().__init__(length)
        self.length = length

    # aquarium:begin part database-servers
    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[str]:
        """A column by code point on MariaDB and MySQL, whatever the server's own collation."""
        if dialect.name in COLLATIONS:
            return dialect.type_descriptor(
                mysql.VARCHAR(self.length, charset=CHARSET, collation=COLLATIONS[dialect.name])
            )
        return self.impl_instance

    # aquarium:end part database-servers
    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:  # noqa: ARG002 - SQLAlchemy's signature
        """Refuses a longer text; SQLite would keep it."""
        if value is not None and len(value) > self.length:
            raise _unfit(f"text longer than {self.length} characters")
        return None if value is None else _text(value)

    # Any (QUA-02): the type of what is compared, as SQLAlchemy declares it.
    def coerce_compared_value(self, op: OperatorType | None, value: object) -> Any:
        """What a query compares the column with may be longer: it matches nothing, no error."""
        if isinstance(value, str):
            return LongText()
        return super().coerce_compared_value(op, value)

    def __repr__(self) -> str:
        """As a revision writes it."""
        return f"ShortText({self.length})"


class LongText(TypeDecorator[str]):
    """Text of any length; it has no index and no default in the database."""

    impl = Text
    cache_ok = True

    # aquarium:begin part database-servers
    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[str]:
        """`LONGTEXT` on MariaDB and MySQL, whose `TEXT` ends at 64 KiB."""
        if dialect.name in COLLATIONS:
            return dialect.type_descriptor(
                mysql.LONGTEXT(charset=CHARSET, collation=COLLATIONS[dialect.name])
            )
        return self.impl_instance  # not `type_descriptor`, which makes it a VARCHAR for psycopg

    # aquarium:end part database-servers
    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:  # noqa: ARG002 - SQLAlchemy's signature
        """Refuses a null character."""
        return None if value is None else _text(value)

    def __repr__(self) -> str:
        """As a revision writes it."""
        return "LongText()"


class Bytes(TypeDecorator[bytes]):
    """Bytes; a large file belongs behind the file gateway, with its path here (DAT-01)."""

    impl = LargeBinary
    cache_ok = True

    # aquarium:begin part database-servers
    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[bytes]:
        """`LONGBLOB` on MariaDB and MySQL, whose `BLOB` ends at 64 KiB."""
        if dialect.name in COLLATIONS:
            return dialect.type_descriptor(mysql.LONGBLOB())
        return self.impl_instance

    # aquarium:end part database-servers
    def __repr__(self) -> str:
        """As a revision writes it."""
        return "Bytes()"


class UtcMoment(TypeDecorator[datetime]):
    """A moment to the microsecond, written and read in UTC; one without a time zone is refused."""

    impl = DateTime
    cache_ok = True

    def __init__(self) -> None:
        super().__init__(timezone=True)

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[datetime]:
        """A database that knows no time zones holds the time in UTC without saying so."""
        # aquarium:begin part database-servers
        if dialect.name in COLLATIONS:
            return dialect.type_descriptor(mysql.DATETIME(fsp=6))
        # aquarium:end part database-servers
        return dialect.type_descriptor(DateTime(timezone=dialect.name in WITH_TIME_ZONES))

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Turns any time zone into UTC."""
        if value is None:
            return None
        if value.utcoffset() is None:
            raise _unfit("time without a time zone")
        moment = value.astimezone(UTC)
        return moment if dialect.name in WITH_TIME_ZONES else moment.replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:  # noqa: ARG002 - SQLAlchemy's signature
        """Gives it back in UTC, also when the database tells it in the session's time zone."""
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    def __repr__(self) -> str:
        """As a revision writes it."""
        return "UtcMoment()"


class Exact(TypeDecorator[Decimal]):
    """A decimal kept digit by digit, such as money; one with more digits is refused, not rounded.

    SQLite has no such number: it is a text there that compares and sorts by its value on the
    gateway's connections, and another program that opens the file reads the text.

    Args:
        precision: The most digits, before and after the point together; at most 65.
        scale: How many of them are after the point; at most 30.
    """

    impl = Numeric
    cache_ok = True

    def __init__(self, precision: int, scale: int) -> None:
        if not (0 <= scale <= min(precision, MOST_FRACTION) and 1 <= precision <= MOST_DIGITS):
            raise ValueError(f"Exact({precision}, {scale}): no database holds it")
        super().__init__(precision, scale)
        self.precision = precision
        self.scale = scale

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Decimal] | TypeEngine[str]:
        """A text with the order of numbers on SQLite."""
        if dialect.name == "sqlite":
            return dialect.type_descriptor(_SqliteExact(self.precision, self.scale))
        return self.impl_instance

    def process_bind_param(self, value: Decimal | int | None, dialect: Dialect) -> object:
        """Refuses a number with more digits; a whole number is one too, a float never."""
        if value is None:
            return None
        if isinstance(value, float):
            raise _unfit("a float where an exact decimal belongs")
        number = Decimal(value)
        if not number.is_finite():
            raise _unfit("not a number")
        fraction, whole = _digits(number)
        if fraction > self.scale or whole > self.precision - self.scale:
            raise _unfit(f"more digits than {self.precision} with {self.scale} after the point")
        number = number or Decimal(0)  # never a minus before a zero
        return f"{number:.{self.scale}f}" if dialect.name == "sqlite" else number

    def process_result_value(self, value: object, dialect: Dialect) -> Decimal | None:  # noqa: ARG002 - SQLAlchemy's signature
        """Gives it back with its digits after the point; SQLite's sum is a float.

        Raises:
            UnfitValueError: Another program wrote a text, `NaN` or an infinite number there.
        """
        if value is None:
            return None
        try:
            number = Decimal(str(value))
        except InvalidOperation:  # another program wrote a text there
            raise _unfit("no number in a column of exact decimals") from None
        if not number.is_finite():  # formatting would keep NaN and Infinity as they are
            raise _unfit("not a number")
        return Decimal(f"{number:.{self.scale}f}")

    def __repr__(self) -> str:
        """As a revision writes it."""
        return f"Exact({self.precision}, {self.scale})"


class _ExactSum(FunctionElement[Decimal | None]):
    """`SUM` of an `Exact` column; on SQLite the gateway's own sum of exact decimals."""

    inherit_cache = True
    name = "exact_sum"

    def __init__(self, column: ColumnElement[Any]) -> None:
        super().__init__(column)
        self.type = column.type


@compiles(_ExactSum)
def _sum(element: _ExactSum, compiler: Any, **options: object) -> str:
    return f"SUM({compiler.process(element.clauses, **options)})"


@compiles(_ExactSum, "sqlite")
def _sum_on_sqlite(element: _ExactSum, compiler: Any, **options: object) -> str:
    return f"{DECIMAL_SUM}({compiler.process(element.clauses, **options)})"


def exact_sum(
    column: ColumnElement[Any] | QueryableAttribute[Any],
) -> ColumnElement[Decimal | None]:
    """The sum of an `Exact` column, digit by digit on every database, `None` without a row.

    For every sum of exact decimals, such as money, in place of `func.sum`: SQLite's own `SUM`
    adds them as floats with 15 digits.

    Raises:
        TypeError: The column is no `Exact`.
    """
    element = column.expression if isinstance(column, QueryableAttribute) else column
    if not isinstance(element.type, Exact):
        raise TypeError(f"exact_sum needs a column of Exact, not {element.type!r}")
    return _ExactSum(element)


def _digits(number: Decimal) -> tuple[int, int]:
    """The digits a number needs after and before the point, zeros at either end left out.

    Not `normalize`, which rounds to the 28 digits of Python's own context.
    """
    if not number:
        return 0, 0
    _sign, digits, exponent = number.as_tuple()
    most = len(digits)
    while digits[most - 1] == 0:
        most -= 1
    power = int(exponent) + len(digits) - most
    first = next(place for place, digit in enumerate(digits) if digit)
    return max(0, -power), max(0, most - first + power)


class BigNumber(TypeDecorator[int]):
    """A whole number of 64 bits, also as a primary key the database counts up itself.

    A larger one is refused: SQLite's driver would end in an error of its own.
    """

    impl = BigInteger
    cache_ok = True

    def process_bind_param(self, value: int | None, dialect: Dialect) -> int | None:  # noqa: ARG002 - SQLAlchemy's signature
        """Refuses what 64 bits do not hold, and a number with a fraction."""
        if value is not None and not (isinstance(value, int) and value in WHOLE):
            raise _unfit("not a whole number of 64 bits")
        return value

    # Any (QUA-02): the type of what is compared, as SQLAlchemy declares it.
    def coerce_compared_value(self, op: OperatorType | None, value: object) -> Any:
        """A query may compare or multiply the column with a number that has a fraction."""
        if isinstance(value, int):
            return self
        return self.impl_instance.coerce_compared_value(op, value)

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[int]:
        """`INTEGER` on SQLite: it has 64 bits there, and only it counts up."""
        return dialect.type_descriptor(Integer() if dialect.name == "sqlite" else BigInteger())

    def __repr__(self) -> str:
        """As a revision writes it."""
        return "BigNumber()"


class FloatNumber(TypeDecorator[float]):
    """A number with a fraction in 64 bits, such as a measurement; for money there is `Exact`.

    What is no number and the infinite ones are refused: not every database holds them, and SQLite
    would keep nothing in their place.
    """

    impl = Double
    cache_ok = True

    def process_bind_param(self, value: float | None, dialect: Dialect) -> float | None:  # noqa: ARG002 - SQLAlchemy's signature
        """Refuses a number that is not finite; a zero never keeps a minus."""
        if value is None:
            return None
        number = float(value)
        if not math.isfinite(number):
            raise _unfit("not a finite number")
        return number or 0.0

    def __repr__(self) -> str:
        """As a revision writes it."""
        return "FloatNumber()"


class JsonValue(TypeDecorator[object]):
    """A nested value of dicts, lists, texts, numbers, `True`, `False` and `None`.

    `None` as the whole value is no value (`NULL`). Refused is what one of the databases changes or
    does not hold: a whole number beyond 64 bits, a number that is not finite, a text with a null
    character, and more than 30 levels.
    """

    impl = JSON
    cache_ok = True

    def __init__(self) -> None:
        super().__init__(none_as_null=True)

    # Any (QUA-02): JSON holds values of every type, as SQLAlchemy declares it.
    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Any]:
        """A text on SQLite, which would turn a single number into one of its own."""
        if dialect.name == "sqlite":
            # Not `type_descriptor`, which takes SQLAlchemy's own column for it.
            return _SqliteJson(none_as_null=True)
        return self.impl_instance

    def process_bind_param(self, value: object, dialect: Dialect) -> object:  # noqa: ARG002 - SQLAlchemy's signature
        """Refuses a value that would not come back the same from every database."""
        _check_nested(value)
        return value

    # Any (QUA-02): the type of what is compared, as SQLAlchemy declares it.
    def coerce_compared_value(self, op: OperatorType | None, value: object) -> Any:
        """Lets a query reach into the value (`column["key"]`)."""
        return self.impl_instance.coerce_compared_value(op, value)

    def __repr__(self) -> str:
        """As a revision writes it."""
        return "JsonValue()"


def _check_nested(value: object) -> None:
    """Level by level, so that a deep value is refused and never ends Python's own stack."""
    level = [value]
    for _depth in range(MOST_LEVELS + 1):
        nested = [item for item in level if isinstance(item, dict | list | tuple)]
        for item in level:
            _check_item(item)
        if not nested:
            return
        level = [below for item in nested for below in _below(item)]
    raise _unfit(f"a nested value with more than {MOST_LEVELS} levels")


def _below(item: dict[object, object] | list[object] | tuple[object, ...]) -> Iterable[object]:
    return item.values() if isinstance(item, dict) else item


def _check_item(item: object) -> None:
    """Refuses one part of a nested value that a database would change; not what is below it."""
    match item:
        case None | bool() | list() | tuple():
            pass
        case str():
            _text(item)
        case int() | float():
            if not (item in WHOLE if isinstance(item, int) else math.isfinite(item)):
                raise _unfit("a number in a nested value that is too large or not finite")
        case dict():
            for key in item:
                if not isinstance(key, str):
                    raise _unfit("a nested value with a key that is no text")
                _text(key)
        case _:
            raise _unfit(f"{type(item).__name__} in a nested value")


class _SqliteExact(Text):
    """The column of an `Exact` in a SQLite file: its digits in its name, its order in SQLite."""

    def __init__(self, precision: int, scale: int) -> None:
        super().__init__(collation=DECIMAL_COLLATION)
        self.precision = precision
        self.scale = scale


class _SqliteJson(sqlite.JSON):
    """The column of a `JsonValue` in a SQLite file."""


def _name_exact(element: _SqliteExact, _compiler: object, **_options: object) -> str:
    return f"{SQLITE_EXACT}({element.precision}, {element.scale}) COLLATE {DECIMAL_COLLATION}"


def _name_json(_element: _SqliteJson, _compiler: object, **_options: object) -> str:
    return SQLITE_JSON


# aquarium:begin part database-servers
# Any (QUA-02): SQLAlchemy's compiler of types, which has no type of its own to name here.
def _name_choice(element: Enum, compiler: Any, **options: object) -> str:
    """The texts of a choice by code point on MariaDB and MySQL, as `ShortText` has them."""
    named = str(compiler.visit_enum(element, **options))
    if element.native_enum:
        return named
    return f"{named} CHARACTER SET {CHARSET} COLLATE {COLLATIONS[compiler.dialect.name]}"


# aquarium:end part database-servers
compiles(Enum, *COLLATIONS)(_name_choice)  # aquarium:part database-servers
compiles(_SqliteExact, "sqlite")(_name_exact)
compiles(_SqliteJson, "sqlite")(_name_json)
# What a column of these names is when SQLAlchemy reads it from a SQLite file.
ischema_names[SQLITE_EXACT] = Exact
ischema_names[SQLITE_JSON] = JsonValue


def _never_twice(table: Table, connection: Connection, **_options: object) -> None:
    """A primary key that counts up gives no number twice on SQLite either.

    Without it SQLite gives the number of a removed last row again.
    """
    if connection.dialect.name == "sqlite" and table.autoincrement_column is not None:
        table.dialect_options["sqlite"]["autoincrement"] = True


event.listen(Table, "before_create", _never_twice)
