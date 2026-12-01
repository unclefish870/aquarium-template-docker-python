"""Every database behind the relational database gateway behaves the same (DAT-13, QUA-09).

The contract of `ExternalDatabase` and its migrations: connection and health, units of work,
rows created, read, changed and removed, constraints, joins, pages, Alembic's upgrade with
"expand first" and never a way back, and capabilities that hold. It runs on SQLite, quickly, with
real transactions and foreign keys switched on, and on PostgreSQL, the database the program
supports, when `AQUARIUM_TEST_POSTGRES` names a user who may create databases (the end-to-end
script tests/e2e/database sets it). Every PostgreSQL test works in a database of its own, made
through the gateway's own settings and dropped afterwards.
"""

import ast
import logging
import os
import secrets
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from sqlalchemy import (
    CheckConstraint,
    Engine,
    ForeignKey,
    MetaData,
    String,
    create_engine,
    event,
    func,
    insert,
    inspect,
    make_url,
    select,
    text,
)
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.kernel import paging
from app.kernel.databases import DatabaseCapabilities
from app.kernel.errors import AdapterError, ConfigError, RefusedError, UnsupportedVersionError
from app.kernel.events import Event
from app.kernel.settings import ExternalDbSettings
from app.platform.config_files import ConfigFiles
from app.platform.gateways.relational_gateway.backup import ExternalBackup
from app.platform.gateways.relational_gateway.connection import ExternalDatabase, capabilities_of
from app.platform.gateways.relational_gateway.health import ExternalDatabaseProbe
from app.platform.gateways.relational_gateway.migration import (
    STAMP,
    VERSIONS,
    ExternalMigrations,
    read_schema,
)
from app.platform.gateways.relational_gateway.model import NAMING_CONVENTION

POSTGRES = os.environ.get("AQUARIUM_TEST_POSTGRES", "")


class Model(DeclarativeBase):
    """The tables of the contract, named by the gateway's convention."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Owner(Model):
    __tablename__ = "owner"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)


class Item(Model):
    __tablename__ = "item"
    __table_args__ = (CheckConstraint("amount >= 0", name="amount_positive"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("owner.id"))
    title: Mapped[str] = mapped_column(String(100))
    amount: Mapped[int]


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


def _sqlite_engine(file: Path) -> Callable[[], Engine]:
    """SQLite with transactions that hold DDL too, and with foreign keys checked, as PostgreSQL."""

    def make() -> Engine:
        engine = create_engine(f"sqlite:///{file}", connect_args={"autocommit": False})

        @event.listens_for(engine, "connect")
        def keys(connection: object, _record: object) -> None:
            connection.autocommit = True  # type: ignore[attr-defined]  # a pragma outside it
            connection.execute("PRAGMA foreign_keys = ON")  # type: ignore[attr-defined]  # SQLite's own connection below SQLAlchemy's
            connection.autocommit = False  # type: ignore[attr-defined]  # SQLite's own connection below SQLAlchemy's

        return engine

    return make


SQLITE_SETTINGS = ExternalDbSettings(
    host="",
    port=5432,
    name="contract",
    user="",
    dialect="postgresql+psycopg",
    migrate="start",
    pool_size=2,
    max_overflow=1,
)


@pytest.fixture(scope="module")
def server() -> Iterator[Engine | None]:
    if not POSTGRES:
        yield None
        return
    engine = create_engine(POSTGRES, isolation_level="AUTOCOMMIT")
    yield engine
    engine.dispose()


def _postgresql(server: Engine) -> tuple[Callable[[], ExternalDatabase], Callable[[], None]]:
    """A new database on the server and gateways on it, made from settings as the program does."""
    name = f"contract_{secrets.token_hex(4)}"
    with server.connect() as connection:
        connection.exec_driver_sql(f"CREATE DATABASE {name}")
    url = make_url(POSTGRES)
    settings = ExternalDbSettings(
        host=url.host or "",
        port=url.port or 5432,
        name=name,
        user=url.username or "",
        dialect="postgresql+psycopg",
        migrate="start",
        pool_size=2,
        max_overflow=1,
    )

    def gateway() -> ExternalDatabase:
        return ExternalDatabase(settings, lambda: url.password)

    def drop() -> None:
        with server.connect() as connection:
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")

    return gateway, drop


@pytest.fixture(params=["sqlite", "postgresql"])
def backend(
    request: pytest.FixtureRequest, tmp_path: Path, server: Engine | None
) -> Iterator[Backend]:
    config = tmp_path / "config"
    config.mkdir()
    made: list[ExternalDatabase] = []
    drop: Callable[[], None] = lambda: None  # noqa: E731 - nothing to drop for a file
    if request.param == "sqlite":
        engine = _sqlite_engine(tmp_path / "external.sqlite")

        def another() -> ExternalDatabase:
            made.append(ExternalDatabase(SQLITE_SETTINGS, lambda: None, engine=engine))
            return made[-1]

        expected = DatabaseCapabilities("sqlite", True, False, backup=False, alter_in_place=False)
    else:
        if server is None:
            pytest.skip("needs PostgreSQL: AQUARIUM_TEST_POSTGRES")
        gateway, drop = _postgresql(server)

        def another() -> ExternalDatabase:
            made.append(gateway())
            return made[-1]

        expected = DatabaseCapabilities("postgresql", True, True, backup=True, alter_in_place=True)
    yield Backend(another(), another, expected, config)
    for database in made:
        database.close()
    drop()


@pytest.fixture
def database(backend: Backend) -> ExternalDatabase:
    """The gateway on a database with the tables of the contract."""
    with backend.database.connection() as connection:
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
    backend: Backend, database: ExternalDatabase
) -> None:
    with pytest.raises(AdapterError) as raised, database.transaction() as session:
        session.add(Owner(name="anna"))
        session.flush()
        session.add(Owner(name="anna"))
        session.flush()
    assert raised.value.message_key == "external_db_refused"
    assert "anna" not in str(raised.value)
    assert "anna" not in repr(raised.value.params)
    assert raised.value.__cause__ is None  # no traceback that quotes the server
    # PostgreSQL tells by its SQLSTATE that the same row would be refused again.
    assert isinstance(raised.value, RefusedError) is (backend.expected.dialect == "postgresql")
    assert _owners(database) == []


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
        assert found.get_pk_constraint("owner")["name"] == "pk_owner"
        assert [c["name"] for c in found.get_unique_constraints("owner")] == ["uq_owner_name"]
        assert [k["name"] for k in found.get_foreign_keys("item")] == ["fk_item_owner_id_owner"]
        assert [c["name"] for c in found.get_check_constraints("item")] == [
            "ck_item_amount_positive"
        ]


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


def test_a_failed_revision_takes_back_its_whole_run_where_ddl_is_transactional(
    backend: Backend, tmp_path: Path
) -> None:
    if not backend.database.capabilities.transactional_ddl:
        pytest.skip("the database keeps the DDL of a failed run")
    versions = _versions(
        tmp_path / "v", ("0001_owner.py", FIRST), ("0002_expand.py", EXPAND), ("0003_x.py", BROKEN)
    )
    migrations = _migrations(backend, backend.database, versions)
    with pytest.raises(RuntimeError, match="broken revision"):
        migrations.upgrade()
    assert _tables(backend.database) & {"owner", "note", "half"} == set()
    assert migrations.schema().applied == ()


def test_two_processes_migrate_one_after_the_other_under_the_lock(
    backend: Backend, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    if not backend.database.capabilities.migration_lock:
        pytest.skip("the database has no lock for the migrations")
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
        with pytest.raises(DBAPIError):  # it needs a copy of the table: `batch_alter_table`
            migrations.upgrade()
        assert migrations.schema().applied == ()  # the run is taken back as a whole
    backup = ExternalBackup(database, versions)
    if capabilities.backup:
        assert backup.size() > 0
    else:
        with pytest.raises(ConfigError) as raised:
            backup.size()
        assert raised.value.message_key == "external_backup_unsupported"
