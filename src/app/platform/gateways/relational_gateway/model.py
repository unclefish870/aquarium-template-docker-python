"""The declarative base of the tables in the external database (DAT-13).

Every model of a module derives from `Base`, so that all tables share one `MetaData`, which the
migrations compare with the database. The naming convention gives every key, index and check a
fixed name: without it the database names them itself, and a later migration cannot find them to
change or remove them. A column whose type follows from its annotation gets the one that behaves
the same on every database (types.py); a text needs its type, `ShortText(length)` or `LongText()`.

Only the adapters (`modules/*/adapters/sql_*.py`) import this file; it loads SQLAlchemy.
"""

from datetime import datetime

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

from app.platform.gateways.relational_gateway.types import (
    BigNumber,
    Bytes,
    FloatNumber,
    UtcMoment,
)

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """The base of every model in the external database."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy's own name
        int: BigNumber(),
        float: FloatNumber(),
        datetime: UtcMoment(),
        bytes: Bytes(),
    }
