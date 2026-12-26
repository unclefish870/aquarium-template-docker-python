"""The relational database gateway (DAT-13): silent without a host, pool, retries, refusals.

What every supported database must do is in `tests/contract/test_relational_gateway_contract.py`.
"""

import contextlib
import os
import socket  # aquarium:part database-servers
import sqlite3
import traceback
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace  # aquarium:part database-servers
from typing import Literal  # aquarium:part database-servers

import pymysql  # aquarium:part database-servers
import pytest
import sqlalchemy as sa
import stamina
from sqlalchemy import Engine, StaticPool, create_engine, event, text
from sqlalchemy.exc import (
    DBAPIError,
    InvalidRequestError,  # aquarium:part database-servers
    OperationalError,
)

from app.kernel.errors import (
    AdapterError,
    ConfigError,
    RefusedError,  # aquarium:part database-servers
)
from app.kernel.settings import ExternalDbSettings
from app.modules.system.adapters.external_db_status import ExternalDatabaseConnection
from app.platform import volumes, waiting_board
from app.platform.config_files import ConfigFiles
from app.platform.gateways.relational_gateway import dialects, portable
from app.platform.gateways.relational_gateway.connection import (
    ATTEMPTS,  # aquarium:part database-servers
    ExternalDatabase,
    ExternalDatabaseMissingError,
    ExternalDatabaseUnavailableError,
    refusal,
)
from app.platform.gateways.relational_gateway.dialects import (
    capabilities_of,
    migration_lock,
    open_sqlite,
    require_server,  # aquarium:part database-servers
)
from app.platform.gateways.relational_gateway.health import ExternalDatabaseProbe
from app.platform.gateways.relational_gateway.migration import ExternalMigrations
from app.platform.gateways.relational_gateway.model import Base
from app.platform.waiting_board import BoardView, board_path

NONE = ExternalDbSettings(
    host="",  # aquarium:part database-servers
    port=5432,  # aquarium:part database-servers
    name="",
    user="",  # aquarium:part database-servers
    dialect="postgresql+psycopg",  # aquarium:part database-servers
    migrate="start",
    pool_size=2,
    max_overflow=1,
)
# aquarium:begin part database-servers
PASSWORD = "very-secret-password"


def _closed_port() -> int:
    """A port on this machine where nothing listens: connecting is refused at once."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


# aquarium:end part database-servers


def _memory() -> Engine:
    return create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )


@pytest.fixture
def memory() -> Iterator[ExternalDatabase]:
    database = ExternalDatabase(
        NONE,
        lambda: None,  # aquarium:part database-servers
        engine=_memory,
    )
    with database.engine().begin() as connection:
        connection.execute(text("CREATE TABLE runs (id INTEGER PRIMARY KEY, folder TEXT)"))
    yield database
    database.close()


def test_without_a_database_the_gateway_is_silent() -> None:
    database = ExternalDatabase(
        NONE,
        lambda: pytest.fail("the secret is read"),  # aquarium:part database-servers
    )
    assert not database.configured
    assert database.check().reachable is False
    with pytest.raises(ExternalDatabaseMissingError) as raised, database.transaction():
        pass
    assert raised.value.message_key == "external_db_missing"
    assert raised.value.exit_code == 3


def test_a_connection_that_broke_off_is_unavailable(memory: ExternalDatabase) -> None:
    broken = OperationalError("SELECT 1", {}, OSError("gone"), connection_invalidated=True)
    with (
        pytest.raises(ExternalDatabaseUnavailableError) as raised,
        memory.transaction(),
    ):
        raise broken
    assert raised.value.__cause__ is None  # it would quote the server's message (LOG-11)
    assert raised.value.exit_code == 4


def test_a_statement_waits_outside_on_the_web_workers_board(
    memory: ExternalDatabase, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The steward does not count a request whose thread waits for the database as a short one."""
    monkeypatch.setattr(waiting_board, "_board", None)  # the test's board alone, gone after it
    waiting_board.open_board(tmp_path)
    view = BoardView(board_path(tmp_path, os.getppid()))
    view.look()
    seen: list[int] = []
    try:
        event.listen(memory.engine(), "after_cursor_execute", lambda *_a: seen.append(-1))
        event.listen(
            memory.engine(), "before_cursor_execute", lambda *_a: seen.append(view.waiting())
        )
        with memory.transaction() as session:
            session.execute(text("INSERT INTO runs (folder) VALUES ('photos')"))
            assert view.waiting() == 0  # between statements it works, inside
        with pytest.raises(AdapterError), memory.transaction() as session:
            session.execute(text("SELECT * FROM missing"))
        assert view.waiting() == 0  # a refused statement leaves the board too
    finally:
        view.close()
    assert 1 in seen


def test_a_refused_statement_names_only_its_kind(memory: ExternalDatabase) -> None:
    """The server's message may quote a value: neither the error nor its traceback carries it."""
    with pytest.raises(AdapterError) as raised, memory.transaction() as session:
        session.execute(text("SELECT * FROM missing_secret_value"))
    assert raised.value.message_key == "external_db_refused"
    assert raised.value.params["detail"] == "OperationalError"
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__
    assert "missing_secret_value" not in "".join(traceback.format_exception(raised.value))


# aquarium:begin part database-servers
class _DriverError(Exception):
    """A driver's error with its SQLSTATE, as psycopg raises one."""

    def __init__(self, sqlstate: str | None) -> None:
        super().__init__("a server message that may quote a value")
        self.sqlstate = sqlstate


@pytest.mark.parametrize(
    ("sqlstate", "temporary"),
    [
        ("08006", True),  # connection failure
        ("40001", True),  # serialization failure
        ("40P01", True),  # deadlock
        ("53100", True),  # disk full
        ("55P03", True),  # lock not available
        ("57014", True),  # statement timeout
        ("57P01", True),  # administrator shutdown
        ("58030", True),  # I/O error
        (None, True),  # another driver, without a SQLSTATE
        ("42P01", False),  # table does not exist
        ("42501", False),  # permission denied
        ("22P02", False),  # invalid text representation
        ("23505", False),  # unique violation
        ("55000", False),  # object not in the required state
    ],
)
def test_a_refusal_is_temporary_only_when_a_later_attempt_may_pass(
    sqlstate: str | None, *, temporary: bool
) -> None:
    error = refusal(DBAPIError("SELECT 1", {}, _DriverError(sqlstate)), "key", database="db")
    assert error.temporary is temporary
    assert isinstance(error, RefusedError) is not temporary
    assert (error.message_key, error.params) == (
        "key",
        {"database": "db", "detail": "_DriverError"},
    )
    assert error.exit_code == 4


# aquarium:end part database-servers


def _of_sqlite(code: int) -> sqlite3.Error:
    error = sqlite3.OperationalError("a message that may quote a value")
    error.sqlite_errorcode = code
    return error


@pytest.mark.parametrize(
    ("error", "temporary"),
    [
        # aquarium:begin part database-servers
        (pymysql.err.OperationalError(1205, "lock wait", sqlstate="HY000"), True),
        (pymysql.err.OperationalError(1213, "deadlock", sqlstate="40001"), True),
        (pymysql.err.OperationalError(1290, "read-only server", sqlstate="HY000"), True),
        (pymysql.err.OperationalError(1040, "too many connections", sqlstate="08004"), True),
        (pymysql.err.OperationalError(1412, "definition has changed", sqlstate="HY000"), True),
        (pymysql.err.OperationalError(1684, "being modified", sqlstate="HY000"), True),
        (pymysql.err.OperationalError(2006, "server has gone away"), True),
        (pymysql.err.OperationalError(2013, "lost connection"), True),
        (pymysql.err.InterfaceError(0, ""), True),  # the connection is closed
        (pymysql.err.InternalError("Packet sequence number wrong"), True),
        (pymysql.err.IntegrityError(1062, "duplicate", sqlstate="23000"), False),
        (pymysql.err.DataError(1406, "too long", sqlstate="22001"), False),
        (pymysql.err.ProgrammingError(1146, "no table", sqlstate="42S02"), False),
        (pymysql.err.OperationalError(4025, "a check failed", sqlstate="23000"), False),
        (pymysql.err.OperationalError(3819, "a check failed", sqlstate="HY000"), False),
        # aquarium:end part database-servers
        (_of_sqlite(sqlite3.SQLITE_BUSY), True),
        (_of_sqlite(sqlite3.SQLITE_BUSY_SNAPSHOT), True),
        (_of_sqlite(sqlite3.SQLITE_FULL), True),
        (_of_sqlite(sqlite3.SQLITE_CONSTRAINT_UNIQUE), False),
        (_of_sqlite(sqlite3.SQLITE_ERROR), False),  # no such table
        (_of_sqlite(sqlite3.SQLITE_READONLY), False),
    ],
)
def test_the_numbers_of_the_databases_tell_it_too(error: Exception, *, temporary: bool) -> None:
    assert refusal(DBAPIError("SELECT 1", {}, error), "key").temporary is temporary


# aquarium:begin part database-servers
type Dialect = Literal["postgresql+psycopg", "mariadb+pymysql", "mysql+pymysql", "sqlite"]


@pytest.mark.parametrize(
    ("dialect", "port", "expected"),
    [
        ("postgresql+psycopg", 0, 5432),
        ("mariadb+pymysql", 0, 3306),
        ("mysql+pymysql", 0, 3306),
        ("mysql+pymysql", 3307, 3307),
    ],
)
def test_port_0_is_the_usual_one_of_the_database(
    dialect: Dialect, port: int, expected: int
) -> None:
    settings = replace(NONE, host="db", port=port, name="aquarium", user="app", dialect=dialect)
    database = ExternalDatabase(settings, lambda: PASSWORD)
    try:
        assert database.engine().url.port == expected
        assert database.shown == f"aquarium on db:{expected}"
    finally:
        database.close()


def _server(name: str, *version: int, mariadb: bool = False) -> SimpleNamespace:
    dialect = SimpleNamespace(name=name, server_version_info=version, is_mariadb=mariadb)
    return SimpleNamespace(dialect=dialect)


def test_a_server_too_old_or_of_another_kind_is_refused() -> None:
    for fitting in (
        _server("mariadb", 10, 11, 2, mariadb=True),
        _server("mariadb", 12, 3, 4, mariadb=True),
        _server("mysql", 8, 4, 0),
        _server("postgresql", 14, 1),
        _server("sqlite", 3, 50, 0),
    ):
        require_server(fitting)  # type: ignore[arg-type]  # only the dialect is read
    with pytest.raises(ConfigError) as old:
        require_server(_server("mariadb", 10, 6, 18, mariadb=True))  # type: ignore[arg-type]
    assert old.value.message_key == "external_db_server_old"
    assert old.value.params == {"database": "MariaDB", "found": "10.6.18", "least": "10.11"}
    with pytest.raises(ConfigError) as older:
        require_server(_server("mysql", 8, 0, 44))  # type: ignore[arg-type]
    assert older.value.params["least"] == "8.4"
    with pytest.raises(ConfigError) as other:
        require_server(_server("mysql", 12, 3, 4, mariadb=True))  # type: ignore[arg-type]
    assert other.value.message_key == "external_db_other_server"
    assert other.value.params == {"expected": "MySQL", "found": "MariaDB"}


@pytest.mark.parametrize(
    ("dialect", "expected"),
    [("mariadb+pymysql", ConfigError), ("mysql+pymysql", InvalidRequestError)],
)
def test_only_where_mariadb_is_set_the_drivers_word_means_another_server(
    monkeypatch: pytest.MonkeyPatch, dialect: Dialect, expected: type[Exception]
) -> None:
    """With another database it is a mistake of the program, never hidden as one of the setting."""
    settings = replace(NONE, host="db", name="aquarium", user="app", dialect=dialect)
    database = ExternalDatabase(settings, lambda: PASSWORD)

    def refuses() -> None:
        raise InvalidRequestError("MySQL version 9.7.4 is not a MariaDB variant.")

    monkeypatch.setattr(database.engine(), "connect", refuses)
    try:
        with pytest.raises(expected), database.transaction():
            pass
    finally:
        database.close()


def test_the_check_refuses_a_server_that_is_another_than_set(
    memory: ExternalDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The status never shows a database as reachable that the program cannot work with."""

    def another(_connection: object) -> None:
        raise ConfigError("external_db_other_server", expected="MySQL", found="MariaDB")

    assert memory.check().reachable
    monkeypatch.setattr(dialects, "require_server", another)
    assert not memory.check().reachable


# aquarium:end part database-servers


# A SQLite file


def _file(name: Path | str) -> ExternalDbSettings:
    return replace(
        NONE,
        name=str(name),
        dialect="sqlite",  # aquarium:part database-servers
    )


@pytest.fixture
def filed(tmp_path: Path) -> Iterator[ExternalDatabase]:
    database = ExternalDatabase(
        _file(tmp_path / "photos of 2026.sqlite"),
        lambda: pytest.fail("a file has no password"),  # aquarium:part database-servers
    )
    yield database
    database.close()


def test_a_sqlite_file_needs_its_path_only_and_is_plain_sqlite(filed: ExternalDatabase) -> None:
    assert filed.configured
    assert filed.file is not None
    assert filed.shown == str(filed.file)
    with filed.connection() as connection:
        mode = connection.exec_driver_sql("PRAGMA journal_mode").scalar()
        assert mode == "delete"  # a file another program keeps stays as it is
        with migration_lock(connection):  # the program's own is migrated, and has WAL from then on
            pass
    with filed.transaction() as session:
        session.execute(text("CREATE TABLE runs (id INTEGER PRIMARY KEY)"))
        session.execute(text("INSERT INTO runs VALUES (1)"))
        assert session.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert session.execute(text("PRAGMA foreign_keys")).scalar() == 1
        # Another program reads and writes the same file, with its locks beside it.
        assert filed.file.with_name(filed.file.name + "-shm").is_file()
    with sqlite3.connect(filed.file) as other:
        assert other.execute("SELECT count(*) FROM runs").fetchone() == (1,)
        other.execute("INSERT INTO runs VALUES (2)")
    other.close()
    with filed.transaction() as session:
        assert session.execute(text("SELECT count(*) FROM runs")).scalar() == 2


def test_a_sqlite_file_on_a_share_or_without_its_path_is_refused(
    filed: ExternalDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    filed.require_place()
    for kind in ("nfs4", "cifs", "fuse.shfs"):
        monkeypatch.setattr(volumes, "file_system", lambda _folder, kind=kind: kind)
        with pytest.raises(ConfigError) as raised:
            filed.require_place()
        assert raised.value.message_key == "external_db_file_network"
        assert raised.value.params == {"file": str(filed.file), "type": kind}
        with pytest.raises(ConfigError), filed.transaction():
            pass
    nameless = ExternalDatabase(
        _file("aquarium"),
        lambda: None,  # aquarium:part database-servers
    )
    with pytest.raises(ConfigError) as raised:
        nameless.require_place()
    assert raised.value.message_key == "external_db_path"


def test_a_link_to_a_sqlite_file_on_a_share_is_refused_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    share = tmp_path / "share"
    share.mkdir()
    (share / "x.sqlite").touch()
    link = tmp_path / "x.sqlite"
    link.symlink_to(share / "x.sqlite")
    monkeypatch.setattr(volumes, "file_system", lambda at: "nfs4" if at == share else "ext4")
    linked = ExternalDatabase(
        _file(link),
        lambda: None,  # aquarium:part database-servers
    )
    with pytest.raises(ConfigError) as raised:
        linked.require_place()
    assert raised.value.params == {"file": str(link), "type": "nfs4"}


def test_a_sqlite_file_another_process_migrates_for_too_long_is_told(
    filed: ExternalDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dialects, "LOCK_SECONDS", 0)
    assert filed.file is not None
    with filed.connection() as first, migration_lock(first):
        pass  # the file has WAL from here on
    with filed.connection() as holding, migration_lock(holding), filed.connection() as waiting:
        with pytest.raises(AdapterError) as raised, migration_lock(waiting):
            pass
        assert raised.value.message_key == "external_db_migrating"


@pytest.mark.parametrize("broken", ["no folder", "no database"])
def test_a_sqlite_file_that_cannot_be_opened_is_unavailable(tmp_path: Path, broken: str) -> None:
    file = tmp_path / ("missing/x.sqlite" if broken == "no folder" else "x.sqlite")
    if broken == "no database":
        file.write_text("a text of another program, long enough for a header\n" * 100)
    database = ExternalDatabase(
        _file(file),
        lambda: None,  # aquarium:part database-servers
    )
    try:
        with (
            stamina.set_testing(True, attempts=1, cap=True),
            pytest.raises(ExternalDatabaseUnavailableError) as raised,
            database.transaction(),
        ):
            pass
        assert raised.value.message_key == "external_db_file_unavailable"
        assert raised.value.params == {"file": str(file)}
        assert not database.check().reachable
    finally:
        database.close()


def test_exact_decimals_sort_by_value_and_foreign_texts_come_last(tmp_path: Path) -> None:
    connection = open_sqlite(tmp_path / "x.sqlite")
    try:
        connection.execute("CREATE TABLE p (price TEXT COLLATE aquarium_decimal)")
        texts = ["10", "9.5", "-1", "free", "1e1", "NaN"]
        connection.executemany("INSERT INTO p VALUES (?)", [(text,) for text in texts])
        rows = connection.execute("SELECT price FROM p ORDER BY price, rowid").fetchall()
        assert [row[0] for row in rows] == ["-1", "9.5", "10", "1e1", "NaN", "free"]
    finally:
        connection.close()


def test_the_check_measures_the_answer(memory: ExternalDatabase) -> None:
    check = memory.check()
    assert check.reachable
    assert check.seconds is not None
    assert check.seconds >= 0


# aquarium:begin part database-servers
def test_the_url_is_built_from_the_parts_with_the_secret() -> None:
    settings = replace(NONE, host="db", port=5433, name="aquarium", user="app")
    database = ExternalDatabase(settings, lambda: PASSWORD)
    engine = database.engine()
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert (engine.url.host, engine.url.port, engine.url.database) == ("db", 5433, "aquarium")
        assert (engine.url.username, engine.url.password) == ("app", PASSWORD)
        assert PASSWORD not in str(engine.url)
        assert PASSWORD not in repr(engine)
        assert engine.pool.size() == 2  # type: ignore[attr-defined]  # SQLAlchemy's `QueuePool`
        assert database.shown == "aquarium on db:5433"
    finally:
        database.close()


@pytest.mark.parametrize(
    ("name", "user", "missing"), [("", "app", "DB_NAME"), ("", "", "DB_NAME, DB_USER")]
)
def test_a_missing_part_is_named(name: str, user: str, missing: str) -> None:
    database = ExternalDatabase(replace(NONE, host="db", name=name, user=user), lambda: None)
    with pytest.raises(ConfigError) as raised:
        database.engine()
    assert raised.value.message_key == "external_db_incomplete"
    assert raised.value.params == {"missing": missing}


@pytest.mark.texts
def test_an_unreachable_database_is_tried_again_then_named() -> None:
    settings = replace(NONE, host="127.0.0.1", port=_closed_port(), name="aquarium", user="app")
    database = ExternalDatabase(settings, lambda: PASSWORD)
    try:
        with (
            stamina.set_testing(True, attempts=ATTEMPTS, cap=True),
            pytest.raises(ExternalDatabaseUnavailableError) as raised,
            database.transaction(),
        ):
            pass
        assert raised.value.params == {"database": "aquarium", "host": "127.0.0.1"}
        assert "app" not in raised.value.params.values()
        assert database.check().reachable is False
    finally:
        database.close()


# aquarium:end part database-servers


def test_a_child_drops_the_inherited_pool(memory: ExternalDatabase) -> None:
    pool = memory.engine().pool
    memory.forget_inherited()
    try:
        assert memory.engine().pool is not pool
        assert memory.check().reachable
    finally:
        pool.dispose()  # in a real child the parent closes these


def test_the_probe_and_the_status_ask_the_database(memory: ExternalDatabase) -> None:
    assert ExternalDatabaseProbe(memory).name == "external_db"
    assert ExternalDatabaseProbe(memory).healthy()
    migrations = ExternalMigrations(memory, stamp=Path("/nowhere"), files=ConfigFiles(Path("/")))
    connection = ExternalDatabaseConnection(memory, migrations).status()
    assert (connection.name, connection.configured, connection.reachable) == (
        "external_db",
        True,
        True,
    )
    assert connection.capabilities == capabilities_of("sqlite")
    without = ExternalDatabase(
        NONE,
        lambda: None,  # aquarium:part database-servers
    )
    none = ExternalDatabaseConnection(without, migrations).status()
    assert (none.configured, none.reachable, none.target, none.seconds, none.capabilities) == (
        False,
        None,
        None,
        None,
        None,
    )


def test_the_base_names_every_key_and_index() -> None:
    convention = Base.metadata.naming_convention
    assert {"ix", "uq", "ck", "fk", "pk"} <= set(convention)


def test_the_sum_of_exact_decimals_on_sqlite_keeps_every_digit_and_refuses_other_text() -> None:
    with contextlib.closing(sqlite3.connect(":memory:")) as connection:
        dialects.prepare_sqlite(connection)
        connection.execute("CREATE TABLE money (amount TEXT)")
        total = f"SELECT {dialects.DECIMAL_SUM}(amount) FROM money"  # noqa: S608 - a name of the gateway
        assert connection.execute(total).fetchone() == (None,)  # no row, no sum, as SUM gives
        many = "9" * 60 + ".25"  # more digits than Python's own 28
        rows = [(many,), ("0.75",), (None,), ("-1",)]
        connection.executemany("INSERT INTO money VALUES (?)", rows)
        assert connection.execute(total).fetchone() == ("9" * 60 + ".00",)
        connection.execute("INSERT INTO money VALUES ('abc')")
        with pytest.raises(sqlite3.OperationalError):
            connection.execute(total).fetchone()


def test_a_row_names_the_column_of_a_value_no_other_database_holds() -> None:
    columns = [
        portable.Column("amount", "decimal", sa.Numeric()),
        portable.Column("ratio", "float", sa.Double()),
        portable.Column("extra", "json", sa.JSON()),
    ]
    line = portable.write_row(columns)
    assert line([Decimal("0.10"), 1.5, {"a": [1]}]) == '["0.10",1.5,{"a":[1]}]'
    for row, column in (
        ([Decimal("NaN"), None, None], "amount"),
        ([Decimal("-Infinity"), None, None], "amount"),
        ([None, float("inf"), None], "ratio"),
        ([None, None, {"a": [float("nan")]}], "extra"),
    ):
        with pytest.raises(portable.ValueWithoutKindError) as raised:
            line(row)
        assert raised.value.column == column


@pytest.mark.parametrize(
    ("dialect", "kind"),
    [
        ("postgresql", "decimal"),  # aquarium:part database-servers
        ("mysql", None),  # aquarium:part database-servers
        ("sqlite", None),
    ],
)
def test_a_numeric_without_precision_is_a_decimal_only_where_the_database_keeps_it(
    dialect: str, kind: str | None
) -> None:
    found = portable.column_of("amount", sa.NUMERIC(), dialect)
    assert (found.kind if found else None) == kind
    double = portable.column_of("ratio", sa.DOUBLE_PRECISION(), dialect)
    assert double is not None
    assert double.kind == "float"
