"""The column types that behave the same on every external database (DAT-13).

PostgreSQL, MariaDB, MySQL and SQLite hold text, times and numbers differently: one refuses a text
that is too long, another cuts it or keeps it; one knows time zones, the others do not. A model
and a revision use only the types named here, so that a program moves from one database to another
without a change, and a value comes back as it was written:

| Content | Type |
| --- | --- |
| text up to a length | `ShortText(length)` |
| text of any length | `LongText()` |
| bytes | `Bytes()` |
| a moment, always UTC | `UtcMoment()` |
| an exact decimal, such as money | `Exact(precision, scale)` |
| a number that counts past two billion | `BigNumber()` |
| whole number, number with a fraction | SQLAlchemy's `Integer`, `Double` |
| yes or no, day | SQLAlchemy's `Boolean`, `Date` |
| one of a few values | SQLAlchemy's `Enum(..., native_enum=False, length=...)` |
| an identifier, a nested value | SQLAlchemy's `Uuid`, `JSON` |

A value that does not fit is refused before it reaches the database (`external_db_value`), with
the same error on every one. What a single database adds (arrays, `JSONB`, its own enums) stays
out; a list is a table of its own or `JSON`. JSON keeps its values, not the order of its keys.

The order of texts is each database's own: PostgreSQL sorts by the language of the database, the
others by code point. A sum of `Exact` is exact on the servers; SQLite adds with 15 digits.

Only the adapters (`modules/*/adapters/sql_*.py`) and the revisions import this file; it loads
SQLAlchemy.
"""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    Dialect,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    TypeDecorator,
)
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import DontWrapMixin
from sqlalchemy.sql.operators import OperatorType
from sqlalchemy.types import TypeEngine

from app.kernel.errors import RefusedError
from app.platform.gateways.relational_gateway.dialects import (
    CHARSET,
    COLLATIONS,
    DECIMAL_COLLATION,
)

MOST_DIGITS = 65  # MariaDB and MySQL hold no more in an exact number
MOST_FRACTION = 30  # ... and no more after the point


class UnfitValueError(RefusedError, DontWrapMixin):
    """A value its column cannot hold; it would be refused again, and never reached the database."""


def _unfit(reason: str) -> UnfitValueError:
    return UnfitValueError("external_db_value", detail=reason)


def _text(value: str) -> str:
    if "\0" in value:  # PostgreSQL holds none
        raise _unfit("text with a null character")
    return value


class ShortText(TypeDecorator[str]):
    """Text of at most `length` characters; a longer one is refused, never cut.

    An index holds at most 768 characters on MariaDB and MySQL, all its columns together.

    Args:
        length: The most characters.
    """

    impl = String
    cache_ok = True

    def __init__(self, length: int) -> None:
        super().__init__(length)
        self.length = length

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[str]:
        """A column by code point on MariaDB and MySQL, whatever the server's own collation."""
        if dialect.name in COLLATIONS:
            return dialect.type_descriptor(
                mysql.VARCHAR(self.length, charset=CHARSET, collation=COLLATIONS[dialect.name])
            )
        return self.impl_instance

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

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[str]:
        """`LONGTEXT` on MariaDB and MySQL, whose `TEXT` ends at 64 KiB."""
        if dialect.name in COLLATIONS:
            return dialect.type_descriptor(
                mysql.LONGTEXT(charset=CHARSET, collation=COLLATIONS[dialect.name])
            )
        return self.impl_instance  # not `type_descriptor`, which makes it a VARCHAR for psycopg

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

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[bytes]:
        """`LONGBLOB` on MariaDB and MySQL, whose `BLOB` ends at 64 KiB."""
        if dialect.name in COLLATIONS:
            return dialect.type_descriptor(mysql.LONGBLOB())
        return self.impl_instance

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
        """`timestamptz` on PostgreSQL; the others hold the time in UTC without saying so."""
        if dialect.name in COLLATIONS:
            return dialect.type_descriptor(mysql.DATETIME(fsp=6))
        return dialect.type_descriptor(DateTime(timezone=dialect.name == "postgresql"))

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Turns any time zone into UTC."""
        if value is None:
            return None
        if value.utcoffset() is None:
            raise _unfit("time without a time zone")
        moment = value.astimezone(UTC)
        return moment if dialect.name == "postgresql" else moment.replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:  # noqa: ARG002 - SQLAlchemy's signature
        """Gives it back in UTC; PostgreSQL tells it in the session's time zone."""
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
            return dialect.type_descriptor(Text(collation=DECIMAL_COLLATION))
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
        """Gives it back with its digits after the point; SQLite's sum is a float."""
        if value is None:
            return None
        try:
            return Decimal(f"{Decimal(str(value)):.{self.scale}f}")
        except InvalidOperation:  # another program wrote a text there
            raise _unfit("no number in a column of exact decimals") from None

    def __repr__(self) -> str:
        """As a revision writes it."""
        return f"Exact({self.precision}, {self.scale})"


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
    """A whole number of 64 bits, also as a primary key the database counts up itself."""

    impl = BigInteger
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[int]:
        """`INTEGER` on SQLite: it has 64 bits there, and only it counts up."""
        return dialect.type_descriptor(Integer() if dialect.name == "sqlite" else BigInteger())

    def __repr__(self) -> str:
        """As a revision writes it."""
        return "BigNumber()"
