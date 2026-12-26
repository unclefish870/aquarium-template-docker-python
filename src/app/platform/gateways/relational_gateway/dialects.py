"""The databases behind the relational database gateway, and how each is spoken to (DAT-13).

What they do differently is here, and only here: the settings of a connection, the errors that may
pass, and the lock while one process migrates; how the backup reads and replaces each is in
replacing.py. Everything else of the program acts on the capabilities, never on the dialect's name.

# aquarium:begin part database-servers
- PostgreSQL, MariaDB and MySQL are servers: each has its port and the oldest version the program
  works with.
- MariaDB and MySQL get the same session on every server, whatever its own settings say: strict
  mode (a value that does not fit is refused, never cut), a 0 in a column that counts up stays 0
  as on the others, UTC, InnoDB, and the isolation
  `READ COMMITTED` that PostgreSQL has by default. PyMySQL encrypts the connection by itself when
  the server offers TLS, as libpq does; neither checks the server's certificate.
# aquarium:end part database-servers
- SQLite is a file on a local disk of this machine, also one another program uses: plain SQLite
  with foreign keys, through SQLite's own VFS, never through the database engine, which keeps its
  locks where another container does not see them (DAT-11). The migrations turn the program's own
  file to WAL, which it then keeps; a foreign file stays as it is. A network or FUSE file system is
  refused: its locks do not hold.

Nothing here imports SQLAlchemy when it is loaded.
"""

import hashlib  # aquarium:part database-servers
import sqlite3
from collections.abc import Iterator
from contextlib import (
    contextmanager,
    suppress,  # aquarium:part database-servers
)
from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation
from pathlib import Path
from typing import TYPE_CHECKING

from app.kernel.databases import DatabaseCapabilities
from app.kernel.errors import AdapterError, ConfigError
from app.platform import retries, volumes

if TYPE_CHECKING:
    from sqlalchemy import Connection

# aquarium:begin part database-servers
# The charset and the collation of a text on MariaDB and MySQL: by code point, with capitals,
# accents and trailing spaces told apart, as PostgreSQL and SQLite compare (`utf8mb4_bin` would
# take "a" and "a " for the same).
CHARSET = "utf8mb4"
COLLATIONS = {"mariadb": "utf8mb4_nopad_bin", "mysql": "utf8mb4_0900_bin"}
# aquarium:end part database-servers
# How a SQLite column of exact decimals compares and sorts (types.py); every connection has it.
DECIMAL_COLLATION = "aquarium_decimal"
# The databases whose moments know their time zone (types.py).
WITH_TIME_ZONES = frozenset({"postgresql"})  # aquarium:part database-servers
# aquarium:without database-servers WITH_TIME_ZONES: frozenset[str] = frozenset()
# The sum of exact decimals on SQLite, whose own SUM adds them as floats with 15 digits.
DECIMAL_SUM = "aquarium_decimal_sum"
# aquarium:begin part database-servers
# The key of PostgreSQL's advisory lock while a process migrates; any fixed number ("AQUA").
LOCK_KEY = 0x41515541
# aquarium:end part database-servers
# How long a process waits for another one's migrations.
LOCK_SECONDS = 3600
# aquarium:begin part database-servers
# PostgreSQL waits for good; MariaDB and MySQL this long for the lock lost with a connection.
AGAIN_SECONDS = 10
# aquarium:end part database-servers
SQLITE_BUSY_SECONDS = 5.0  # how long a statement waits for another process's transaction

# aquarium:begin part database-servers
_SESSION = (
    "SET SESSION sql_mode = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,STRICT_ALL_TABLES,"
    "NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION,"
    "NO_AUTO_VALUE_ON_ZERO', "
    "time_zone = '+00:00', default_storage_engine = InnoDB"
)

# SQLSTATEs of a refusal a later attempt may pass: the classes connection exception, transaction
# rollback, insufficient resources, operator intervention and system error, and a lock not
# available.
_PASSING_CLASSES = frozenset({"08", "40", "53", "57", "58"})
_PASSING_STATES = frozenset({"55P03"})
# The same on MariaDB and MySQL, which give most of them the SQLSTATE HY000 or none: no disk
# space, no memory, a lock not given in time, a read-only server (a failover), a statement ended
# by its time limit or an administrator, too many connections of one account.
_PASSING_MYSQL = frozenset(
    {1020, 1021, 1037, 1038, 1041, 1203, 1205, 1226, 1290, 1317, 1836, 1969, 3024, 4031}
)
# ... and a table another process creates or changes at this very moment.
_CHANGING_MYSQL = frozenset({1412, 1684})
_CLIENT_ERRORS = range(2000, 3000)  # the client's own: the connection is gone or was not made
# aquarium:end part database-servers
# SQLite's result codes BUSY, LOCKED, NOMEM, INTERRUPT, IOERR, FULL and PROTOCOL (a race for the
# locks), without their extensions.
_PASSING_SQLITE = frozenset({5, 6, 7, 9, 10, 13, 15})


@dataclass(frozen=True, slots=True)
class Database:
    """One supported database.

    Attributes:
        title: Its name in messages.
        capabilities: What it can do.
        # aquarium:begin part database-servers
        port: The port its server listens on by default; `None` for a file.
        least: The oldest version of the server the program works with; `None` for any.
        # aquarium:end part database-servers
    """

    title: str
    capabilities: DatabaseCapabilities
    # aquarium:begin part database-servers
    port: int | None = None
    least: tuple[int, ...] | None = None
    # aquarium:end part database-servers


# By SQLAlchemy's name of the dialect, without the driver.
DATABASES = {
    # aquarium:begin part database-servers
    "postgresql": Database(
        "PostgreSQL",
        DatabaseCapabilities(
            "postgresql",
            transactional_ddl=True,
            migration_lock=True,
            backup=True,
            alter_in_place=True,
        ),
        5432,
    ),
    "mariadb": Database(
        "MariaDB",
        DatabaseCapabilities(
            "mariadb",
            transactional_ddl=False,
            migration_lock=True,
            backup=True,
            alter_in_place=True,
        ),
        3306,
        (10, 11),
    ),
    "mysql": Database(
        "MySQL",
        DatabaseCapabilities(
            "mysql", transactional_ddl=False, migration_lock=True, backup=True, alter_in_place=True
        ),
        3306,
        (8, 4),
    ),
    # aquarium:end part database-servers
    "sqlite": Database(
        "SQLite",
        DatabaseCapabilities(
            "sqlite",
            transactional_ddl=True,
            migration_lock=True,
            backup=True,
            alter_in_place=False,
        ),
    ),
}


def capabilities_of(dialect: str) -> DatabaseCapabilities:
    """What a database of this dialect can do, such as `sqlite` (without the driver).

    A database not named here is held to nothing.
    """
    known = DATABASES.get(dialect)
    return (
        known.capabilities
        if known is not None
        else DatabaseCapabilities(
            dialect,
            transactional_ddl=False,
            migration_lock=False,
            backup=False,
            alter_in_place=False,
        )
    )


def may_pass(error: BaseException) -> bool:
    """Whether a later attempt of a refused statement may pass, by the driver's error.

    Args:
        error: The driver's own error, not SQLAlchemy's.

    Returns:
        By its SQLSTATE or the number the database gave; an error that tells neither, from another
        driver, counts as one that may pass.
    """
    code = getattr(error, "sqlite_errorcode", None)
    if isinstance(error, sqlite3.Error) and code is not None:
        return code & 0xFF in _PASSING_SQLITE
    # aquarium:begin part database-servers
    state = getattr(error, "sqlstate", None)
    if state and (state[:2] in _PASSING_CLASSES or state in _PASSING_STATES):
        return True
    if type(error).__module__.startswith("pymysql"):
        number = error.args[0] if error.args else 0
        if not isinstance(number, int) or number == 0:  # the driver lost track of the connection
            return True
        return number in _PASSING_MYSQL | _CHANGING_MYSQL or number in _CLIENT_ERRORS
    return not state
    # aquarium:end part database-servers
    # aquarium:without database-servers return True


# aquarium:begin part database-servers
def being_changed(error: BaseException) -> bool:
    """Whether the server refused to read a table because another process just changes it.

    MariaDB and MySQL do so for the moment a migration creates a table; the next look finds it.

    Args:
        error: SQLAlchemy's error, whose `orig` is the driver's, or any other.
    """
    original = getattr(error, "orig", None)
    if original is None or not type(original).__module__.startswith("pymysql"):
        return False
    return bool(original.args) and original.args[0] in _CHANGING_MYSQL


def require_server(connection: Connection) -> None:
    """Refuses a server that is another database than set, or one too old for the program.

    Raises:
        ConfigError: `external_db_other_server` or `external_db_server_old`.
    """
    dialect = connection.dialect
    database = DATABASES.get(dialect.name)
    if dialect.name == "mysql" and getattr(dialect, "is_mariadb", False):
        raise ConfigError("external_db_other_server", expected="MySQL", found="MariaDB")
    version = dialect.server_version_info
    if database is None or database.least is None or not version:
        return
    if tuple(version[: len(database.least)]) < database.least:
        raise ConfigError(
            "external_db_server_old",
            database=database.title,
            found=_dotted(tuple(version)),
            least=_dotted(database.least),
        )


def connect_args(dialect: str, timeout: int) -> dict[str, object]:
    """What the driver of a server gets besides the address: the time limit and the session."""
    if dialect not in COLLATIONS:
        return {"connect_timeout": timeout}
    return {
        "connect_timeout": timeout,
        "charset": CHARSET,
        "collation": COLLATIONS[dialect],
        "init_command": _SESSION,
    }


# aquarium:end part database-servers
def require_local(file: Path) -> None:
    """Refuses a SQLite file that is not on a local disk of this machine.

    Raises:
        ConfigError: The path is not absolute (`external_db_path`), or its folder is on a network
            or FUSE file system, whose locks SQLite cannot rely on (`external_db_file_network`).
    """
    if not file.is_absolute():
        raise ConfigError("external_db_path", path=str(file))
    kind = volumes.file_system(file.resolve().parent)  # also behind a symbolic link
    if volumes.is_network(kind):
        raise ConfigError("external_db_file_network", file=str(file), type=kind or "")


def open_sqlite(file: Path) -> sqlite3.Connection:
    """A connection to a SQLite file as every process of the gateway opens it.

    Transactions hold every statement, the changes of tables too; a transaction sees one state of
    the data and takes the lock for writing with its first change.
    """
    connection = sqlite3.connect(
        f"{file.as_uri()}?vfs=unix",
        uri=True,
        timeout=SQLITE_BUSY_SECONDS,
        check_same_thread=False,  # the pool hands it from thread to thread, never to two at once
        autocommit=True,
    )
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA schema_version")  # reads the file: is it a database at all?
        prepare_sqlite(connection)
        connection.autocommit = False
    except BaseException:
        connection.close()
        raise
    return connection


def prepare_sqlite(connection: sqlite3.Connection) -> None:
    """Gives a SQLite connection what the gateway's types need: order and sum of exact decimals."""
    connection.create_collation(DECIMAL_COLLATION, _compare_decimals)
    connection.create_aggregate(DECIMAL_SUM, 1, _DecimalSum)  # type: ignore[arg-type]  # typeshed knows only aggregates of int


@contextmanager
def migration_lock(connection: Connection) -> Iterator[None]:
    """Lets one process migrate at a time; the next one waits, then finds the work done.

    # aquarium:begin part database-servers
    PostgreSQL's lock ends with the transaction the caller has begun. MariaDB and MySQL hold it
    for the session, named by the database, as each change of a table there ends the transaction.
    # aquarium:end part database-servers
    SQLite's is its one lock for writing, taken at once, after the file has WAL. While SQLite
    migrates, its foreign keys are not enforced, as a changed table is a new one that takes the old
    one's place; they are checked before the end.

    Raises:
        AdapterError: `external_db_migrating`, another process still migrates after
            `LOCK_SECONDS`.
    """
    match connection.dialect.name:
        # aquarium:begin part database-servers
        case "postgresql":
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            yield
        case "mariadb" | "mysql":
            with _named_lock(connection):
                yield
        # aquarium:end part database-servers
        case "sqlite":
            with _sqlite_lock(connection):
                yield
        case _:
            yield


@contextmanager
def kept_counters(connection: Connection) -> Iterator[None]:
    """Keeps the last numbers SQLite gave while a migration copies tables.

    The copy of a table counts on from its highest row and would give the number of a removed last
    row again.
    # aquarium:begin part database-servers
    The servers change a table in place and keep its counter.
    # aquarium:end part database-servers
    """
    # aquarium:begin part database-servers
    if connection.dialect.name != "sqlite":
        yield
        return
    # aquarium:end part database-servers
    before = sqlite_counters(connection)
    yield
    for table, last in sqlite_counters(connection).items():
        if before.get(table, 0) > last:
            set_sqlite_counter(connection, table, before[table])


def sqlite_counters(connection: Connection) -> dict[str, int]:
    """The last number of every table whose primary key counts up, 0 where none was given."""
    tables = connection.exec_driver_sql(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND sql LIKE '%AUTOINCREMENT%'"
    ).scalars()
    counted = {str(name): 0 for name in tables}
    if counted:  # only then SQLite has this table
        found = connection.exec_driver_sql("SELECT name, seq FROM sqlite_sequence").all()
        counted |= {name: last for name, last in found if name in counted}
    return counted


def set_sqlite_counter(connection: Connection, table: str, last: int) -> None:
    """Makes the table count on after `last`."""
    connection.exec_driver_sql("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
    connection.exec_driver_sql(
        "INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (table, last)
    )


# aquarium:begin part database-servers
def session_of(connection: Connection) -> int:
    """The number of the connection's session on MariaDB and MySQL."""
    return int(connection.exec_driver_sql("SELECT connection_id()").scalar_one())


def hold_again(connection: Connection, before: int) -> int:
    """Holds the lock of `migration_lock` on MariaDB and MySQL also after a lost connection.

    The server may not have noticed the loss: the old session is ended, so that its last statement
    is over and its lock free.

    Args:
        connection: The connection, perhaps with a new session.
        before: The session that took the lock.

    Returns:
        The session that holds it now.

    Raises:
        DBAPIError: The server does not answer, or another process took the lock and keeps it.
    """
    from sqlalchemy.exc import DBAPIError, OperationalError  # noqa: PLC0415 - only with a database

    name, session = _lock_name(connection), session_of(connection)
    holder = connection.exec_driver_sql("SELECT IS_USED_LOCK(%s)", (name,)).scalar()
    if holder == session:
        return session
    if holder == before:
        with suppress(DBAPIError):  # it ended meanwhile
            connection.exec_driver_sql(f"KILL {int(before)}").close()
    given = connection.exec_driver_sql("SELECT GET_LOCK(%s, %s)", (name, AGAIN_SECONDS)).scalar()
    connection.commit()
    if given != 1:
        held = TimeoutError("another process holds the lock")
        raise OperationalError(statement="GET_LOCK", params=None, orig=held)
    return session


def _lock_name(connection: Connection) -> str:
    database = str(connection.engine.url.database)
    return f"aquarium-{hashlib.sha256(database.encode()).hexdigest()[:16]}"  # at most 64 signs


@contextmanager
def _named_lock(connection: Connection) -> Iterator[None]:
    name = _lock_name(connection)
    from sqlalchemy.exc import DBAPIError  # noqa: PLC0415 - only with a database

    given = connection.exec_driver_sql("SELECT GET_LOCK(%s, %s)", (name, LOCK_SECONDS)).scalar()
    connection.commit()  # the migrations begin their own transactions
    if given != 1:
        raise AdapterError("external_db_migrating")
    try:
        yield
    finally:
        with suppress(DBAPIError):  # with a lost connection the lock is gone too
            connection.rollback()
            connection.exec_driver_sql("SELECT RELEASE_LOCK(%s)", (name,)).close()
            connection.commit()


# aquarium:end part database-servers
@contextmanager
def _sqlite_lock(connection: Connection) -> Iterator[None]:
    """The transaction itself, begun with the lock for writing; the caller ends it."""
    driver = connection.connection.driver_connection
    if not isinstance(driver, sqlite3.Connection):  # pragma: no cover - the dialect has no other
        raise TypeError(type(driver))
    waits = driver.execute("PRAGMA busy_timeout").fetchone()[0]
    mode = driver.autocommit
    driver.rollback()
    # A pragma for foreign keys counts outside a transaction only, and `autocommit` begins none.
    driver.autocommit = True
    try:
        driver.execute("PRAGMA foreign_keys = OFF")
        driver.execute(f"PRAGMA busy_timeout = {LOCK_SECONDS * 1000}")
        _keep_wal(driver)
        _begin_writing(driver)
        yield
        broken = driver.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise AdapterError("external_db_keys_broken", table=str(broken[0][0]))
        driver.execute("COMMIT")
    finally:
        if driver.in_transaction:
            driver.execute("ROLLBACK")
        driver.execute(f"PRAGMA busy_timeout = {int(waits)}")
        driver.execute("PRAGMA foreign_keys = ON")
        driver.autocommit = mode


def _begin_writing(driver: sqlite3.Connection) -> None:
    """Takes SQLite's one lock for writing, as long as another process may migrate."""
    try:
        driver.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as error:
        if error.sqlite_errorcode & 0xFF != sqlite3.SQLITE_BUSY:
            raise
        raise AdapterError("external_db_migrating") from None


@retries.retry(on=sqlite3.OperationalError, attempts=20, timeout=SQLITE_BUSY_SECONDS)
def _keep_wal(driver: sqlite3.Connection) -> None:
    """Turns the file to WAL, once and for good, so that readers and a writer never wait.

    When two processes do it at the same moment, SQLite refuses one at once, without waiting.
    """
    driver.execute("PRAGMA journal_mode = WAL")


def _compare_decimals(left: str, right: str) -> int:
    """Compares two numbers by their value; a text another program wrote there comes after them."""
    first, second = _number(left), _number(right)
    if first is None or second is None:
        return (first is None) - (second is None) or (left > right) - (left < right)
    return (first > second) - (first < second)


class _DecimalSum:
    """SQLite's aggregate `aquarium_decimal_sum`: adds exact decimals digit by digit.

    Like SQL's `SUM`, it leaves out `NULL` and gives `NULL` for no number at all. A text another
    program wrote there stops the query instead of counting as 0.
    """

    # Room for many sums of the most digits a column has (65): no digit is ever rounded away.
    _CONTEXT = Context(prec=200)

    def __init__(self) -> None:
        self.total: Decimal | None = None

    def step(self, value: object) -> None:
        """Adds one value of the column."""
        if value is None:
            return
        number = _number(str(value))
        if number is None:
            raise ValueError("no number in a column of exact decimals")
        self.total = number if self.total is None else self._CONTEXT.add(self.total, number)

    def finalize(self) -> str | None:
        """The sum as a text, which the column's type reads back as a decimal."""
        return None if self.total is None else f"{self.total:f}"


def _number(text: str) -> Decimal | None:
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


# aquarium:begin part database-servers
def _dotted(version: tuple[object, ...]) -> str:
    return ".".join(str(part) for part in version)


# aquarium:end part database-servers
