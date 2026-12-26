"""Every database behind the relational database gateway behaves the same (DAT-13, QUA-09).

The contract of `ExternalDatabase`, its migrations and its column types: connection and health,
units of work, rows created, read, changed and removed, constraints, joins, pages, values that come
back as they were written, Alembic's upgrade with "expand first" and never a way back, and
capabilities that hold. It runs on a SQLite file, quickly, and on every other database
tests/support/external_databases.py finds; every test works in a database of its own. The backup
has a contract of its own: tests/contract/test_external_backup_contract.py.
"""

import ast
import logging
import threading
import traceback
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    MetaData,
    Uuid,
    func,
    insert,
    inspect,
    select,
    text,
    update,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.kernel import paging
from app.kernel.databases import DatabaseCapabilities
from app.kernel.errors import AdapterError, RefusedError, UnsupportedVersionError
from app.kernel.events import Event
from app.platform.config_files import ConfigFiles
from app.platform.gateways.relational_gateway.backup import ExternalBackup
from app.platform.gateways.relational_gateway.connection import ExternalDatabase
from app.platform.gateways.relational_gateway.dialects import (
    capabilities_of,
    migration_lock,
)
from app.platform.gateways.relational_gateway.health import ExternalDatabaseProbe
from app.platform.gateways.relational_gateway.migration import (
    STAMP,
    VERSIONS,
    ExternalMigrations,
    read_schema,
)
from app.platform.gateways.relational_gateway.model import NAMING_CONVENTION
from app.platform.gateways.relational_gateway.types import (
    BigNumber,
    Bytes,
    Exact,
    FloatNumber,
    JsonValue,
    LongText,
    ShortText,
    UtcMoment,
    exact_sum,
)
from external_databases import KINDS, empty_database


class Model(DeclarativeBase):
    """The tables of the contract, named by the gateway's convention."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Owner(Model):
    __tablename__ = "owner"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(ShortText(50), unique=True)


class Item(Model):
    __tablename__ = "item"
    __table_args__ = (CheckConstraint("amount >= 0", name="amount_positive"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("owner.id"))
    title: Mapped[str] = mapped_column(ShortText(100))
    amount: Mapped[int]


class Mood(StrEnum):
    CALM = "calm"
    WILD = "wild"


class Sample(Model):
    """A column of every type a model may use."""

    __tablename__ = "sample"
    id: Mapped[int] = mapped_column(BigNumber(), primary_key=True)
    short: Mapped[str | None] = mapped_column(ShortText(20), unique=True)
    long: Mapped[str | None] = mapped_column(LongText())
    content: Mapped[bytes | None] = mapped_column(Bytes())
    moment: Mapped[datetime | None] = mapped_column(UtcMoment())
    price: Mapped[Decimal | None] = mapped_column(Exact(38, 10), unique=True)
    ratio: Mapped[float | None] = mapped_column(FloatNumber())
    done: Mapped[bool | None] = mapped_column(Boolean)
    day: Mapped[date | None] = mapped_column(Date)
    mood: Mapped[Mood | None] = mapped_column(Enum(Mood, native_enum=False, length=10))
    key: Mapped[UUID | None] = mapped_column(Uuid)
    nested: Mapped[object | None] = mapped_column(JsonValue())
    count: Mapped[int | None] = mapped_column(BigNumber())


@dataclass
class Backend:
    """One database behind the gateway.

    Attributes:
        database: The gateway of this process.
        another: The gateway of another process on the same database, with a pool of its own.
        expected: What the database can do.
        config: A folder for the stamp of the migrations.
    """

    database: ExternalDatabase
    another: Callable[[], ExternalDatabase]
    expected: DatabaseCapabilities
    config: Path


# What each database can do: transactional DDL, a lock for the migrations, the backup, changing a
# column in place.
EXPECTED = {
    "sqlite": DatabaseCapabilities("sqlite", True, True, backup=True, alter_in_place=False),
    # aquarium:begin part database-servers
    "postgresql": DatabaseCapabilities("postgresql", True, True, backup=True, alter_in_place=True),
    "mariadb": DatabaseCapabilities("mariadb", False, True, backup=True, alter_in_place=True),
    "mysql": DatabaseCapabilities("mysql", False, True, backup=True, alter_in_place=True),
    # aquarium:end part database-servers
}


@pytest.fixture(params=KINDS)
def backend(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Backend]:
    config = tmp_path / "config"
    config.mkdir()
    with empty_database(request.param, tmp_path) as another:
        yield Backend(another(), another, EXPECTED[request.param], config)


@pytest.fixture
def database(backend: Backend) -> ExternalDatabase:
    """The gateway on a database with the tables of the contract."""
    with backend.database.connection() as connection, migration_lock(connection):
        Model.metadata.create_all(connection)
        connection.commit()
    return backend.database


def _owners(database: ExternalDatabase) -> list[str]:
    with database.transaction() as session:
        return list(session.scalars(select(Owner.name).order_by(Owner.name)))


def _items(database: ExternalDatabase) -> int:
    with database.transaction() as session:
        return session.scalar(select(func.count()).select_from(Item)) or 0


# Connection and health


def test_the_database_answers_and_its_probe_is_healthy(database: ExternalDatabase) -> None:
    check = database.check()
    assert check.reachable
    assert check.seconds is not None
    assert check.seconds >= 0
    assert ExternalDatabaseProbe(database).healthy()
    with database.connection() as connection:
        assert connection.exec_driver_sql("SELECT 1").scalar_one() == 1


def test_a_closed_pool_connects_again_at_the_next_unit_of_work(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        session.add(Owner(name="anna"))
    database.close()
    assert _owners(database) == ["anna"]
    assert database.check().reachable


# Units of work


def test_a_unit_of_work_sees_its_own_writes_and_is_committed_at_its_end(
    database: ExternalDatabase,
) -> None:
    with database.transaction() as session:
        session.add(Owner(name="anna"))
        session.flush()
        assert session.scalar(select(func.count()).select_from(Owner)) == 1
    assert _owners(database) == ["anna"]


def test_an_error_takes_back_every_statement_of_the_unit(database: ExternalDatabase) -> None:
    with pytest.raises(ValueError, match="stop"), database.transaction() as session:
        session.add(Owner(name="anna"))
        session.flush()
        session.execute(insert(Owner), [{"name": "ben"}, {"name": "cleo"}])
        raise ValueError("stop")
    assert _owners(database) == []


def test_another_unit_of_work_sees_nothing_before_the_commit(database: ExternalDatabase) -> None:
    with database.transaction() as writing:
        writing.add(Owner(name="anna"))
        writing.flush()
        assert _owners(database) == []  # another connection of the pool
    assert _owners(database) == ["anna"]


def test_a_refused_statement_takes_back_the_unit_and_names_only_its_kind(
    database: ExternalDatabase,
) -> None:
    with pytest.raises(RefusedError) as raised, database.transaction() as session:
        session.add(Owner(name="anna"))
        session.flush()
        session.add(Owner(name="anna"))
        session.flush()
    assert raised.value.message_key == "external_db_refused"
    assert "anna" not in str(raised.value)
    assert "anna" not in repr(raised.value.params)
    assert raised.value.__cause__ is None  # no traceback that quotes the server
    assert not raised.value.temporary  # the same row would be refused again
    assert _owners(database) == []


def test_a_row_another_process_holds_is_refused_for_now(
    backend: Backend, database: ExternalDatabase
) -> None:
    """A lock not given in time is a refusal a later attempt may pass."""
    limits = {
        "sqlite": "PRAGMA busy_timeout = 100",
        # aquarium:begin part database-servers
        "postgresql": "SET LOCAL lock_timeout = '100ms'",
        "mariadb": "SET SESSION innodb_lock_wait_timeout = 1",
        "mysql": "SET SESSION innodb_lock_wait_timeout = 1",
        # aquarium:end part database-servers
    }
    with database.transaction() as session:
        _owner(session)
    change = update(Owner).values(name="ben")
    with database.transaction() as holding:
        holding.execute(change)
        with pytest.raises(AdapterError) as raised, backend.another().transaction() as waiting:
            waiting.execute(text(limits[backend.expected.dialect]))
            waiting.execute(change)
    assert raised.value.message_key == "external_db_refused"
    assert raised.value.temporary
    assert _owners(database) == ["ben"]


# Rows


def test_a_row_is_created_read_changed_and_removed(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        owner = Owner(name="anna")
        session.add(owner)
        session.flush()
        session.add(Item(owner_id=owner.id, title="first", amount=3))
    with database.transaction() as session:
        item = session.scalars(select(Item)).one()
        assert (item.title, item.amount) == ("first", 3)
        item.amount = 5
    with database.transaction() as session:
        item = session.scalars(select(Item)).one()
        assert item.amount == 5
        session.delete(item)
    assert _items(database) == 0
    assert _owners(database) == ["anna"]


def test_many_rows_go_in_at_once(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        session.execute(insert(Owner), [{"name": f"owner {n:04}"} for n in range(1000)])
    with database.transaction() as session:
        assert session.scalar(select(func.count()).select_from(Owner)) == 1000
        assert session.scalar(select(func.max(Owner.name))) == "owner 0999"


# Constraints


def _owner(session: Session, name: str = "anna") -> int:
    owner = Owner(name=name)
    session.add(owner)
    session.flush()
    return owner.id


@pytest.mark.parametrize(
    ("broken", "row"),
    [
        ("unique", lambda _owner: Owner(name="anna")),
        ("foreign key", lambda owner: Item(owner_id=owner + 99, title="x", amount=1)),
        ("not null", lambda owner: Item(owner_id=owner, title=None, amount=1)),
        ("check", lambda owner: Item(owner_id=owner, title="x", amount=-1)),
    ],
)
def test_every_constraint_refuses_a_row_that_breaks_it(
    database: ExternalDatabase, broken: str, row: Callable[[int], Model]
) -> None:
    with database.transaction() as session:
        owner = _owner(session)
    with pytest.raises(AdapterError) as raised, database.transaction() as session:
        session.add(Item(owner_id=owner, title="kept back too", amount=1))
        session.add(row(owner))
        session.flush()
    assert raised.value.message_key == "external_db_refused", broken
    assert _items(database) == 0
    assert _owners(database) == ["anna"]


def test_keys_and_checks_have_the_names_of_the_convention(database: ExternalDatabase) -> None:
    with database.connection() as connection:
        found = inspect(connection)
        # A key that counts has no name in SQLite.
        # aquarium:begin part database-servers
        # MariaDB and MySQL call every primary key PRIMARY.
        named = connection.dialect.name == "postgresql"
        assert found.get_pk_constraint("owner")["name"] == ("pk_owner" if named else None)
        # aquarium:end part database-servers
        # aquarium:without database-servers assert found.get_pk_constraint("owner")["name"] is None
        assert [c["name"] for c in found.get_unique_constraints("owner")] == ["uq_owner_name"]
        assert [k["name"] for k in found.get_foreign_keys("item")] == ["fk_item_owner_id_owner"]
        assert [c["name"] for c in found.get_check_constraints("item")] == [
            "ck_item_amount_positive"
        ]


# Values


BERLIN = timezone(timedelta(hours=1))


def _levels(number: int) -> object:
    """A list in a list, so many levels deep."""
    value: object = []
    for _ in range(number - 1):
        value = [value]
    return value


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("short", "\N{GRINNING FACE} Gr\xfc\xdfe"),
        ("short", ""),
        ("short", "ends with spaces  "),
        ("long", "x" * 70_000),
        ("content", bytes(range(256)) * 300),
        ("content", b""),
        ("moment", datetime(2026, 12, 12, 8, 1, 2, 345678, tzinfo=UTC)),
        ("moment", datetime(2039, 1, 1, tzinfo=UTC)),  # beyond the seconds of 32 bits
        ("moment", datetime(1969, 12, 31, 23, 59, 59, 1, tzinfo=UTC)),
        ("price", Decimal("1234567890123456789012345678.0123456789")),
        ("price", Decimal("-0.0000000001")),
        ("price", Decimal(0)),
        ("ratio", 0.1 + 0.2),
        ("ratio", 1.7976931348623157e308),
        ("ratio", 5e-324),
        ("done", True),
        ("done", False),
        ("day", date(2024, 2, 29)),
        ("mood", Mood.WILD),
        ("key", UUID("00112233-4455-6677-8899-aabbccddeeff")),
        ("nested", {"b": [1, None, 2.5, "\xe4"], "a": {"c": True}}),
        ("nested", []),
        ("nested", 7),
        ("nested", "7"),
        ("nested", {"whole": [2**63 - 1, -(2**63)], "far": 1e300}),
        ("count", 2**63 - 1),
        ("count", -(2**63)),
    ],
)
def test_a_value_comes_back_as_it_was_written(
    database: ExternalDatabase, column: str, value: object
) -> None:
    with database.transaction() as session:
        session.add(Sample(**{column: value}))
    with database.transaction() as session:
        row = session.scalars(select(Sample)).one()
        assert getattr(row, column) == value
        assert type(getattr(row, column)) is type(value)
        others = {c.key for c in inspect(Sample).columns} - {"id", column, "nested"}
        assert {getattr(row, other) for other in others} == {None}


def test_a_zero_never_keeps_a_minus(database: ExternalDatabase) -> None:
    """SQLite loses it; a value that differs by its sign would differ by the database."""
    with database.transaction() as session:
        session.add(Sample(ratio=-0.0))
    with database.transaction() as session:
        assert str(session.scalars(select(Sample.ratio)).one()) == "0.0"


def test_a_nested_value_of_thirty_levels_comes_back(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        session.add(Sample(nested=_levels(30)))
    with database.transaction() as session:
        assert session.scalars(select(Sample.nested)).one() == _levels(30)


def test_a_query_reaches_into_a_nested_value(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        session.add_all(Sample(short=name, nested={"name": name}) for name in ("anna", "ben"))
    with database.transaction() as session:
        # Any (QUA-02): a path into a nested value has no type of its own.
        nested: Any = Sample.nested
        found = select(Sample.short).where(nested["name"].as_string() == "ben")
        assert session.scalars(found).all() == ["ben"]


def test_a_moment_of_any_time_zone_comes_back_in_utc(database: ExternalDatabase) -> None:
    moment = datetime(2026, 12, 12, 9, 30, tzinfo=BERLIN)
    with database.transaction() as session:
        session.add(Sample(moment=moment))
    with database.transaction() as session:
        found = session.scalars(select(Sample.moment)).one()
        assert session.scalar(select(func.count()).where(Sample.moment == moment)) == 1
    assert found == moment
    assert found is not None
    assert found.tzinfo is UTC


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("short", "x" * 21),
        ("short", "null \0"),
        ("long", "null \0"),
        ("moment", datetime(2026, 12, 12)),
        ("price", Decimal("0.00000000001")),
        ("price", Decimal(10) ** 28),
        ("price", Decimal("NaN")),
        ("price", 0.5),
        ("short", "half \ud83d"),  # no character of Unicode
        ("ratio", float("nan")),
        ("ratio", float("-inf")),
        ("nested", {"a": [float("inf")]}),
        ("nested", [2**63]),
        ("nested", {"a": "null \0"}),
        ("nested", {1: "a key that is no text"}),
        ("nested", {"a": {3}}),
        ("nested", _levels(31)),
        ("count", 2**63),
        ("count", -(2**63) - 1),
        ("count", 1.5),
    ],
)
def test_a_value_that_does_not_fit_is_refused_before_it_is_written(
    database: ExternalDatabase, column: str, value: object
) -> None:
    with pytest.raises(RefusedError) as raised, database.transaction() as session:
        session.add(Sample(short="kept back too"))
        session.flush()
        session.add(Sample(**{column: value}))
        session.flush()
    assert raised.value.message_key == "external_db_value"
    assert repr(value) not in repr(raised.value.params)
    with database.transaction() as session:
        assert session.scalar(select(func.count()).select_from(Sample)) == 0


def test_texts_differ_by_capitals_accents_and_trailing_spaces(database: ExternalDatabase) -> None:
    names = ["anna", "Anna", "\xe4nna", "anna ", "anna  "]
    with database.transaction() as session:
        session.add_all(Sample(short=name, long=name) for name in names)  # all unique
    with database.transaction() as session:
        for name in names:
            assert session.scalars(select(Sample.short).where(Sample.short == name)).all() == [name]
            assert session.scalars(select(Sample.long).where(Sample.long == name)).all() == [name]
        longer = "x" * 100  # longer than the column: it matches nothing
        assert session.scalars(select(Sample.short).where(Sample.short == longer)).all() == []


def test_a_choice_is_compared_by_its_capitals(database: ExternalDatabase) -> None:
    """In a query written by hand: the type itself takes only its own values."""
    with database.transaction() as session:
        session.add(Sample(mood=Mood.WILD))
    with database.transaction() as session:
        for written, rows in (("WILD", 1), ("wild", 0), ("WILD ", 0)):
            found = text("SELECT count(*) FROM sample WHERE mood = :mood")
            assert session.scalar(found, {"mood": written}) == rows


def test_a_query_compares_a_whole_number_with_a_fraction(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        session.add_all(Sample(count=number) for number in (1, 2, 3))
    with database.transaction() as session:
        assert session.scalar(select(func.count()).where(Sample.count > 1.5)) == 2


def test_exact_decimals_compare_sort_and_add_by_their_value(database: ExternalDatabase) -> None:
    prices = [Decimal(text) for text in ("10.5", "9", "-3.25", "100", "0.1", "0.2")]
    with database.transaction() as session:
        session.add_all(Sample(price=price) for price in prices)
    with database.transaction() as session:
        assert session.scalars(select(Sample.price).order_by(Sample.price)).all() == sorted(prices)
        over = select(func.count()).where(Sample.price > Decimal("9.5"))
        assert session.scalar(over) == 2
        assert session.scalar(select(func.max(Sample.price))) == 100
        assert session.scalar(select(func.sum(Sample.price))) == sum(prices)
    with pytest.raises(RefusedError), database.transaction() as session:
        session.add(Sample(price=Decimal("9.00")))  # the same number as 9
        session.flush()


def test_the_sum_of_exact_decimals_keeps_every_cent(database: ExternalDatabase) -> None:
    """SQLite's own SUM adds floats with 15 digits: there the cent behind a large amount is lost."""
    prices = [Decimal("1234567890123456.78"), Decimal("0.01"), Decimal("-0.0000000001"), None]
    groups = [1, 2, 2, 2]
    with database.transaction() as session:
        assert session.scalar(select(exact_sum(Sample.price))) is None  # no row, no sum
        session.add_all(
            Sample(price=price, count=group, short=str(n))
            for n, (price, group) in enumerate(zip(prices, groups, strict=True))
        )
    with database.transaction() as session:
        total = session.scalar(select(exact_sum(Sample.price)))
        by_size = session.execute(
            select(Sample.count, exact_sum(Sample.price))
            .group_by(Sample.count)
            .order_by(Sample.count)
        ).all()
    assert total == Decimal("1234567890123456.7899999999")
    assert str(total) == "1234567890123456.7899999999"
    assert [tuple(row) for row in by_size] == [
        (1, Decimal("1234567890123456.78")),
        (2, Decimal("0.0099999999")),
    ]
    with pytest.raises(TypeError, match="Exact"):
        exact_sum(Sample.count)


def test_a_primary_key_of_64_bits_counts_up_by_itself(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        rows = [Sample(short="a"), Sample(short="b")]
        session.add_all(rows)
        session.flush()
        first, second = (row.id for row in rows)
        session.add(Sample(id=2**40, short="far"))
        session.flush()
    assert second == first + 1


def test_a_row_may_have_the_number_0(database: ExternalDatabase) -> None:
    """Some databases would give it the next number instead."""
    with database.transaction() as session:
        session.add(Sample(id=0, short="none"))
        session.flush()
        session.add(Sample(short="first"))
    with database.transaction() as session:
        assert session.scalars(select(Sample.id).order_by(Sample.id)).all() == [0, 1]


def test_the_number_of_a_removed_last_row_is_not_given_again(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        last = _owner(session)
    with database.transaction() as session:
        session.execute(text("DELETE FROM owner"))
    with database.transaction() as session:
        assert _owner(session) == last + 1


# Joins and pages


def test_a_join_and_an_outer_join_with_aggregates(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        anna, ben = _owner(session, "anna"), _owner(session, "ben")
        _owner(session, "cleo")
        session.add_all(
            [
                Item(owner_id=anna, title="a", amount=2),
                Item(owner_id=anna, title="b", amount=3),
                Item(owner_id=ben, title="c", amount=7),
            ]
        )
    with database.transaction() as session:
        inner = session.execute(
            select(Owner.name, func.count(Item.id), func.sum(Item.amount))
            .join(Item, Item.owner_id == Owner.id)
            .group_by(Owner.name)
            .order_by(Owner.name)
        ).all()
        outer = session.execute(
            select(Owner.name, func.count(Item.id))
            .outerjoin(Item, Item.owner_id == Owner.id)
            .group_by(Owner.name)
            .order_by(Owner.name)
        ).all()
    assert [tuple(row) for row in inner] == [("anna", 2, 5), ("ben", 1, 7)]
    assert [tuple(row) for row in outer] == [("anna", 2), ("ben", 1), ("cleo", 0)]


def test_pages_by_key_list_every_row_once_while_rows_change(database: ExternalDatabase) -> None:
    with database.transaction() as session:
        session.execute(insert(Owner), [{"name": f"o{n:02}"} for n in range(10)])
    seen: list[str] = []
    after: str | None = None
    for turn in range(10):
        start = paging.position(after, int)
        with database.transaction() as session:
            query = select(Owner.id, Owner.name).order_by(Owner.id).limit(3)
            if start is not None:
                query = query.where(Owner.id > start[0])
            page = [(row.id, row.name) for row in session.execute(query)]
            if turn == 1:  # between two pages: one row goes, a new one comes
                session.execute(text("DELETE FROM owner WHERE name = 'o07'"))
                session.add(Owner(name="new"))
        if not page:
            break
        seen += [name for _, name in page]
        after = paging.cursor((page[-1][0],))
    expected = [f"o{n:02}" for n in range(10) if n != 7]
    assert seen == [*expected, "new"]


# Migrations


FIRST = '''"""The owners."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "owner",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(50), nullable=False),
    )
'''
EXPAND = '''"""An address beside the name, and a table of notes; the previous version goes on."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.add_column("owner", sa.Column("email", sa.String(100), nullable=True))
    op.create_table(
        "note",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("text", sa.Text, nullable=False),
    )
'''
BROKEN = '''"""Fails halfway."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.create_table("half", sa.Column("id", sa.Integer, primary_key=True))
    raise RuntimeError("broken revision")
'''
SLOW = '''"""Takes a moment, so that a second process comes while the first migrates."""

import time

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table("owner", sa.Column("id", sa.Integer, primary_key=True))
    time.sleep(0.5)
'''
NARROWER = '''"""A column that must be filled from now on."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.alter_column("owner", "name", existing_type=sa.String(50), type_=sa.String(80))
'''


REFERRED = '''"""The owners and what they own."""

import sqlalchemy as sa
from alembic import op

from app.platform.gateways.relational_gateway import types

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "owner",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", types.ShortText(50), nullable=False),
        sa.Column("price", types.Exact(10, 2), nullable=True),
        sa.Column("nested", types.JsonValue(), nullable=True),
    )
    op.create_table(
        "item",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("owner_id", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owner.id"], name="fk_item_owner", ondelete="CASCADE"
        ),
    )
'''
WIDER = '''"""A longer name."""

from alembic import op

from app.platform.gateways.relational_gateway import types

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    with op.batch_alter_table("owner") as batch:
        batch.alter_column(
            "name",
            existing_type=types.ShortText(50),
            type_=types.ShortText(80),
            existing_nullable=False,
        )
'''


def _versions(folder: Path, *revisions: tuple[str, str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, source in revisions:
        (folder / name).write_text(source, encoding="utf-8")
    return folder


def _migrations(backend: Backend, database: ExternalDatabase, versions: Path) -> ExternalMigrations:
    files = ConfigFiles(backend.config, reserve=0)
    return ExternalMigrations(
        database, stamp=backend.config / STAMP, files=files, versions=versions
    )


def _tables(database: ExternalDatabase) -> set[str]:
    with database.connection() as connection:
        return set(inspect(connection).get_table_names())


def test_the_revisions_build_an_empty_database_and_record_their_heads(
    backend: Backend, tmp_path: Path
) -> None:
    versions = _versions(tmp_path / "v", ("0001_owner.py", FIRST), ("0002_expand.py", EXPAND))
    migrations = _migrations(backend, backend.database, versions)
    assert migrations.schema().state == "outdated"
    applied = migrations.upgrade()
    assert [revision.id for revision in applied] == ["0001", "0002"]
    assert {"owner", "note", "alembic_version"} <= _tables(backend.database)
    assert migrations.schema().state == "current"
    assert migrations.upgrade() == ()  # nothing more to do


def test_expand_first_keeps_the_rows_and_the_previous_versions_statements(
    backend: Backend, tmp_path: Path
) -> None:
    database = backend.database
    _migrations(backend, database, _versions(tmp_path / "v1", ("0001_owner.py", FIRST))).upgrade()
    previous = "INSERT INTO owner (name) VALUES ('anna')"  # the previous version's statement
    with database.transaction() as session:
        session.execute(text(previous))
    later = _versions(tmp_path / "v2", ("0001_owner.py", FIRST), ("0002_expand.py", EXPAND))
    _migrations(backend, database, later).upgrade()
    with database.transaction() as session:
        session.execute(text(previous))  # still works: nothing it needs has gone
        rows = session.execute(text("SELECT name, email FROM owner ORDER BY id")).all()
        session.execute(text("INSERT INTO note (text) VALUES ('new')"))
    assert [tuple(row) for row in rows] == [("anna", None), ("anna", None)]


def test_the_gateway_never_goes_back_to_an_earlier_revision(
    backend: Backend, tmp_path: Path
) -> None:
    database = backend.database
    later = _versions(tmp_path / "v2", ("0001_owner.py", FIRST), ("0002_expand.py", EXPAND))
    _migrations(backend, database, later).upgrade()
    earlier = _migrations(backend, database, _versions(tmp_path / "v1", ("0001_owner.py", FIRST)))
    assert earlier.schema().state == "too_new"
    with pytest.raises(UnsupportedVersionError):
        earlier.upgrade()
    with database.connection() as connection:
        assert read_schema(connection, later).applied == ("0002",)
    assert "note" in _tables(database)


def test_no_shipped_revision_has_a_way_back() -> None:
    for path in sorted(VERSIONS.glob("[0-9]*.py")):
        names = {node.name for node in ast.parse(path.read_text()).body if hasattr(node, "name")}
        assert "downgrade" not in names, path.name
        assert "upgrade" in names, path.name


def test_a_failed_revision_takes_back_its_run_or_keeps_what_was_recorded(
    backend: Backend, tmp_path: Path
) -> None:
    versions = _versions(
        tmp_path / "v", ("0001_owner.py", FIRST), ("0002_expand.py", EXPAND), ("0003_x.py", BROKEN)
    )
    migrations = _migrations(backend, backend.database, versions)
    with pytest.raises(RuntimeError, match="broken revision"):
        migrations.upgrade()
    tables = _tables(backend.database) & {"owner", "note", "half"}
    if backend.expected.transactional_ddl:
        assert tables == set()
        assert migrations.schema().applied == ()
        assert migrations.automatic
        return
    # The revisions before it are done and recorded; its own first change stays behind.
    assert tables == {"owner", "note", "half"}
    assert migrations.schema().applied == ("0002",)
    assert not migrations.automatic  # the start leaves it to `migrate external`
    with backend.database.connection() as connection:
        connection.exec_driver_sql("DROP TABLE half")
    (versions / "0003_x.py").write_text(
        BROKEN.replace('    raise RuntimeError("broken revision")\n', ""), encoding="utf-8"
    )
    again = _migrations(backend, backend.another(), versions)  # the lock was given back
    assert [revision.id for revision in again.upgrade()] == ["0003"]


def test_a_statement_of_a_revision_the_database_refuses_names_only_its_kind(
    backend: Backend, tmp_path: Path
) -> None:
    """The server quotes the value, which an error's traceback would carry into the log."""
    twice = """    op.execute("INSERT INTO owner (id, name) VALUES (1, 'secret value')")\n""" * 2
    versions = _versions(tmp_path / "v", ("0001_owner.py", FIRST + twice))
    with pytest.raises(AdapterError) as raised:
        _migrations(backend, backend.database, versions).upgrade()
    assert raised.value.message_key == "external_db_refused"
    assert "secret value" not in "".join(traceback.format_exception(raised.value))


# aquarium:begin part database-servers
@pytest.mark.parametrize("kind", ["mariadb", "mysql"])
def test_a_process_that_waited_for_a_restore_which_ended_halfway_changes_nothing(
    tmp_path: Path, kind: str
) -> None:
    with empty_database(kind, tmp_path) as another:
        database = another()
        with database.connection() as connection:
            connection.exec_driver_sql("CREATE TABLE aquarium_restore (backup VARCHAR(255))")
            connection.exec_driver_sql("INSERT INTO aquarium_restore VALUES ('safety.tar.gz')")
            connection.commit()
        migrations = ExternalMigrations(
            database,
            stamp=tmp_path / STAMP,
            files=ConfigFiles(tmp_path, reserve=0),
            versions=_versions(tmp_path / "v", ("0001_owner.py", FIRST)),
        )
        with pytest.raises(RefusedError) as raised:
            migrations._apply()  # the look before the lock was passed before the restore
        assert raised.value.message_key == "external_db_interrupted"
        assert _tables(database) == {"aquarium_restore"}


# aquarium:end part database-servers
def test_a_column_changes_in_a_table_others_refer_to(backend: Backend, tmp_path: Path) -> None:
    """SQLite makes a new table for it: the rows that refer to the old one stay, with their key."""
    database = backend.database
    versions = _versions(tmp_path / "v", ("0001_owner.py", REFERRED), ("0002_wider.py", WIDER))
    _migrations(
        backend, database, _versions(tmp_path / "v1", ("0001_owner.py", REFERRED))
    ).upgrade()
    with database.transaction() as session:
        for name in ("anna", "ben", "cleo"):
            session.execute(text("INSERT INTO owner (name) VALUES (:name)"), {"name": name})
        session.execute(text("DELETE FROM owner WHERE name = 'cleo'"))
        session.execute(text("INSERT INTO item (id, owner_id) VALUES (1, 1)"))
        session.execute(text("UPDATE owner SET price = 9 WHERE name = 'ben'"))
    with database.connection() as connection:
        before = [str(column["type"]) for column in inspect(connection).get_columns("owner")]
    _migrations(backend, database, versions).upgrade()
    with database.transaction() as session:
        assert session.execute(text("SELECT count(*) FROM item")).scalar_one() == 1
        session.execute(text("INSERT INTO owner (name, price) VALUES (:n, 10)"), {"n": "n" * 70})
        by_price = text("SELECT id FROM owner WHERE price IS NOT NULL ORDER BY price")
        # 9 before 10: a number still, not a text; and the number of a removed row stays its own.
        assert session.scalars(by_price).all() == [2, 4]
    with database.connection() as connection:
        after = [str(column["type"]) for column in inspect(connection).get_columns("owner")]
    assert after[2:] == before[2:]
    with pytest.raises(RefusedError), database.transaction() as session:  # the key still holds
        session.execute(text("INSERT INTO item (id, owner_id) VALUES (2, 99)"))


def test_two_processes_migrate_one_after_the_other_under_the_lock(
    backend: Backend, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    versions = _versions(tmp_path / "v", ("0001_owner.py", SLOW))
    processes = [_migrations(backend, backend.another(), versions) for _ in range(2)]
    start = threading.Barrier(2)
    applied: list[int] = []
    failed: list[BaseException] = []

    def migrate(migrations: ExternalMigrations) -> None:
        start.wait()
        try:
            applied.append(len(migrations.upgrade()))
        except BaseException as error:
            failed.append(error)

    with caplog.at_level(logging.INFO):
        threads = [threading.Thread(target=migrate, args=(m,)) for m in processes]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    assert failed == []
    assert sorted(applied) == [0, 1]  # the second found the work done
    done = [r for r in caplog.records if r.getMessage() == Event.MIGRATION_APPLIED]
    assert len(done) == 1


# What the database tells about itself


def test_the_capabilities_hold(backend: Backend, tmp_path: Path) -> None:
    database = backend.database
    capabilities = database.capabilities
    assert capabilities == backend.expected
    with database.connection() as connection:
        assert capabilities == capabilities_of(connection.dialect.name)
    versions = _versions(tmp_path / "v", ("0001_owner.py", FIRST), ("0002_wider.py", NARROWER))
    migrations = _migrations(backend, database, versions)
    if capabilities.alter_in_place:
        migrations.upgrade()
        assert migrations.schema().state == "current"
        with database.transaction() as session:
            wide = {"name": "n" * 70}  # fits the widened column only
            session.execute(text("INSERT INTO owner (name) VALUES (:name)"), wide)
    else:
        with pytest.raises(AdapterError):  # it needs a copy of the table: `batch_alter_table`
            migrations.upgrade()
        assert migrations.schema().applied == ()  # the run is taken back as a whole
    assert capabilities.backup
    assert ExternalBackup(database, versions).size() > 0
