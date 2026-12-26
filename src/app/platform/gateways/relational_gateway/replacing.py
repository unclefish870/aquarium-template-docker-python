"""How each of the databases is read and replaced as a whole, for the backup (BAK-02, DAT-13).

`backup.py` writes and loads the rows the same way on every database. What differs is here:

- **Reading** every table from the same moment, while the program writes.
- **Replacing**: the program's objects go, the caller builds and loads new ones, and when it fails
  the database is as before. One whose changes of tables belong to a transaction does it in one.
# aquarium:begin part database-servers
  MariaDB and MySQL commit every change of a table at once, so the old tables stay in the
  database under other names until the new ones are complete, and come back when anything fails.
  Meanwhile the table `aquarium_restore` holds the name of the backup made before. Removing it is
  the one step from which on the new state counts; only then the old tables go. If the old state
  does not come back, as when the server or this process ends in between, it stays behind: the
  program then refuses to work with the database until a backup is restored (`interrupted`). An
  answer of the server may be lost although it did what it was asked, so what puts the old state
  back looks at what is there, never at what was last answered.
# aquarium:end part database-servers
- **Loading**: the foreign keys wait until every row is there, so that the order of the tables, a
  key on its own table and a cycle of them do not matter; triggers do not act on the rows.
- **Counters**: the last number every table gave, so that no number is given twice.
"""

import logging  # aquarium:part database-servers
import re  # aquarium:part database-servers
from collections import deque  # aquarium:part database-servers
from collections.abc import Iterator, Mapping
from contextlib import (
    AbstractContextManager,
    contextmanager,
    suppress,  # aquarium:part database-servers
)
from dataclasses import dataclass, field  # aquarium:part database-servers

# Any (QUA-02): the values of a row, each of its column's type.
from typing import TYPE_CHECKING, Any, Protocol

# aquarium:begin part database-servers
from sqlalchemy import and_, column, exists, inspect, literal, select, table
from sqlalchemy.exc import DBAPIError

from app.kernel.events import Event
from app.platform import retries

# aquarium:end part database-servers
from app.platform.gateways.relational_gateway.dialects import (
    LOCK_KEY,  # aquarium:part database-servers
    capabilities_of,
    hold_again,  # aquarium:part database-servers
    migration_lock,
    session_of,  # aquarium:part database-servers
    set_sqlite_counter,
    sqlite_counters,
)

if TYPE_CHECKING:
    from sqlalchemy import Connection, Table

logger = logging.getLogger(__name__)  # aquarium:part database-servers

# The statements are built from fixed text and from names the database itself gave, each quoted.
# ruff: noqa: S608  # aquarium:part database-servers

ALEMBIC_TABLE = "alembic_version"
# aquarium:begin part database-servers
MARKER = "aquarium_restore"  # there while MariaDB or MySQL is being replaced
ASIDE = "aquarium_old_"  # the old tables meanwhile
BACK_SECONDS = 60.0  # how long a restore waits for a lost server to put the old state back
# aquarium:end part database-servers


class Server(Protocol):
    """One kind of database, as the backup reads and replaces it."""

    def tables(self, connection: Connection) -> list[str]:
        """The program's tables by name, without those of Alembic and of a restore."""
        ...

    def size(self, connection: Connection) -> int:
        """The bytes of the tables with their indexes, as the database counts them."""
        ...

    def reading(self, connection: Connection) -> AbstractContextManager[None]:
        """Every statement of the block reads the same moment, and none can write."""
        ...

    def counters(self, connection: Connection) -> dict[str, int]:
        """The last number each table with a counter gave; 0 where none was given."""
        ...

    def set_counters(self, connection: Connection, last: Mapping[str, int]) -> None:
        """Makes each table with a counter count on after its number, from 1 without one."""
        ...

    def replacing(self, connection: Connection, safety: str) -> AbstractContextManager[None]:
        """The block replaces everything; kept when it ends, taken back when it fails."""
        ...

    def loading(self, connection: Connection) -> AbstractContextManager[None]:
        """Rows go in in any order; the foreign keys are checked when the block ends."""
        ...

    def settle(self, connection: Connection) -> None:
        """Ends a step of a replacement where a transaction cannot hold all of it."""
        ...

    def most_sent(self, connection: Connection) -> int | None:
        """The bytes one statement may have; `None` without such a limit."""
        ...

    def insert(self, connection: Connection, into: Table, rows: list[dict[str, Any]]) -> None:
        """Adds rows, many in one statement where the driver does not do that itself."""
        ...


class UnportableError(Exception):
    """Something only this database has, which no backup for the others can hold."""

    def __init__(self, name: str, kind: str) -> None:
        super().__init__(f"{name}: {kind}")
        self.name = name
        self.kind = kind


class BrokenKeysError(Exception):
    """A row of this table refers to one the backup does not hold."""


class HalfReplacedError(Exception):
    """The old state did not come back: the marker stays, and a backup has to be restored."""


# aquarium:begin part database-servers
def _lost(error: BaseException) -> bool:
    return isinstance(error, DBAPIError) and error.connection_invalidated


# aquarium:end part database-servers
def server_of(connection: Connection) -> Server:
    """The database behind a connection."""
    match connection.dialect.name:
        # aquarium:begin part database-servers
        case "postgresql":
            return _Postgresql()
        case "mariadb" | "mysql":
            return _MysqlFamily()
        # aquarium:end part database-servers
        case _:
            return _SqliteFile()


def interrupted(connection: Connection) -> str | None:
    """The backup to restore when a replacement ended halfway; `None` for a whole database.

    A marker without a name is none: it ended before the first table was touched.
    """
    if capabilities_of(connection.dialect.name).transactional_ddl:  # all of it or nothing
        return None
    # aquarium:begin part database-servers
    if inspect(connection).has_table(MARKER):
        name = connection.exec_driver_sql(f"SELECT backup FROM {MARKER}").scalar()
        return None if name is None else str(name)
    # aquarium:end part database-servers
    return None


# aquarium:begin part database-servers
# PostgreSQL

# The settings the text of a value depends on, whatever the database's own are.
_FIXED_SETTINGS = (("TimeZone", "UTC"), ("DateStyle", "ISO, YMD"), ("extra_float_digits", "1"))
# The program's objects: those in its schema that no extension brought along.
_SCHEMA = "current_schema()::regnamespace"


def _own(catalog: str, oid: str) -> str:
    return (
        "NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = "
        f"'{catalog}'::regclass AND d.objid = {oid} AND d.deptype = 'e')"
    )


_OWN_TABLES = (
    f"FROM pg_class c WHERE c.relnamespace = {_SCHEMA} AND c.relkind IN ('r', 'p') "
    f"AND NOT c.relispartition AND {_own('pg_class', 'c.oid')}"
)
# The sequences that number a column, with the table; one without a table has none.
_SEQUENCES = (
    "SELECT t.relname, c.relname, c.oid::regclass::text FROM pg_class c "
    "LEFT JOIN pg_depend n ON n.classid = 'pg_class'::regclass AND n.objid = c.oid "
    "AND n.refclassid = 'pg_class'::regclass AND n.deptype IN ('a', 'i') "
    "LEFT JOIN pg_class t ON t.oid = n.refobjid "
    f"WHERE c.relnamespace = {_SCHEMA} AND c.relkind = 'S' AND {_own('pg_class', 'c.oid')} "
    "ORDER BY c.relname"
)
_FOREIGN_KEYS = (
    "SELECT k.conrelid::regclass::text, quote_ident(k.conname), pg_get_constraintdef(k.oid) "
    f"FROM pg_constraint k WHERE k.contype = 'f' AND k.connamespace = {_SCHEMA} "
    "AND k.conparentid = 0"
)
_TRIGGERED = (
    "SELECT DISTINCT g.tgrelid::regclass::text FROM pg_trigger g "
    "JOIN pg_class c ON c.oid = g.tgrelid "
    f"WHERE c.relnamespace = {_SCHEMA} AND NOT g.tgisinternal"
)
# Columns whose number only the database gives, which the rows of a backup bring along.
_ALWAYS_NUMBERED = (
    "SELECT a.attrelid::regclass::text, quote_ident(a.attname) FROM pg_attribute a "
    "JOIN pg_class c ON c.oid = a.attrelid "
    f"WHERE c.relnamespace = {_SCHEMA} AND c.relkind IN ('r', 'p') AND a.attidentity = 'a' "
    "AND NOT a.attisdropped"
)
# What a replacement removes first, in this order; CASCADE takes what depends on it along.
_RELATIONS = (
    "SELECT c.relkind, quote_ident(c.relname) FROM pg_class c WHERE c.relnamespace = "
    f"{_SCHEMA} AND c.relkind IN ('v', 'm', 'r', 'p', 'f', 'S') AND {_own('pg_class', 'c.oid')}"
)
_RELATION_KINDS = (
    ("v", "VIEW"),
    ("m", "MATERIALIZED VIEW"),
    ("r", "TABLE"),
    ("p", "TABLE"),
    ("f", "FOREIGN TABLE"),
    ("S", "SEQUENCE"),
)
_ROUTINES = (
    "SELECT p.prokind, p.oid::regprocedure::text FROM pg_proc p "
    f"WHERE p.pronamespace = {_SCHEMA} AND {_own('pg_proc', 'p.oid')}"
)
_ROUTINE_KINDS = {"a": "AGGREGATE", "p": "PROCEDURE"}  # otherwise FUNCTION
_MOST_VALUES = 65_535  # of one statement, PostgreSQL's limit
_TYPES = (
    "SELECT t.typtype, t.oid::regtype::text FROM pg_type t "
    f"WHERE t.typnamespace = {_SCHEMA} AND (t.typtype IN ('e', 'r', 'd') OR (t.typtype = 'c' "
    "AND EXISTS (SELECT 1 FROM pg_class c WHERE c.oid = t.typrelid AND c.relkind = 'c'))) "
    f"AND {_own('pg_type', 't.oid')}"
)


class _Postgresql:
    """One transaction holds everything, the changes of tables too."""

    def tables(self, connection: Connection) -> list[str]:
        found = connection.exec_driver_sql(f"SELECT c.relname {_OWN_TABLES} ORDER BY c.relname")
        return [name for name in found.scalars() if name != ALEMBIC_TABLE]

    def size(self, connection: Connection) -> int:
        size = f"SELECT coalesce(sum(pg_total_relation_size(c.oid)), 0) {_OWN_TABLES}"
        return int(connection.exec_driver_sql(size).scalar_one())

    @contextmanager
    def reading(self, connection: Connection) -> Iterator[None]:
        connection.execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True)
        with connection.begin():
            _fix_settings(connection)
            yield

    def counters(self, connection: Connection) -> dict[str, int]:
        last: dict[str, int] = {}
        for owner, name, sequence in connection.exec_driver_sql(_SEQUENCES).all():
            if owner is None or owner in last:
                # Only PostgreSQL has a sequence of its own; leaving it out would lose its number.
                raise UnportableError(name, "SEQUENCE")
            state = connection.exec_driver_sql(
                f"SELECT last_value, is_called FROM {_escaped(sequence)}"
            ).one()
            last[owner] = state[0] if state[1] else state[0] - 1
        return last

    def set_counters(self, connection: Connection, last: Mapping[str, int]) -> None:
        for owner, _name, sequence in connection.exec_driver_sql(_SEQUENCES).all():
            number = last.get(owner, 0)
            connection.exec_driver_sql(
                "SELECT setval(%s::regclass, %s, %s)", (sequence, max(number, 1), number > 0)
            )

    @contextmanager
    def replacing(self, connection: Connection, safety: str) -> Iterator[None]:  # noqa: ARG002 - the transaction needs no backup
        with connection.begin():
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            _fix_settings(connection)
            _clear_schema(connection)
            yield

    @contextmanager
    def loading(self, connection: Connection) -> Iterator[None]:
        keys = connection.exec_driver_sql(_FOREIGN_KEYS).all()
        triggered = connection.exec_driver_sql(_TRIGGERED).scalars().all()
        numbered = connection.exec_driver_sql(_ALWAYS_NUMBERED).all()
        for owner, name, _definition in keys:
            _run(connection, f"ALTER TABLE {owner} DROP CONSTRAINT {name}")
        for owner in triggered:
            _run(connection, f"ALTER TABLE {owner} DISABLE TRIGGER USER")
        for owner, name in numbered:
            _run(connection, f"ALTER TABLE {owner} ALTER {name} SET GENERATED BY DEFAULT")
        _run(connection, "SET CONSTRAINTS ALL DEFERRED")
        yield
        _run(connection, "SET CONSTRAINTS ALL IMMEDIATE")
        for owner, name in numbered:
            _run(connection, f"ALTER TABLE {owner} ALTER {name} SET GENERATED ALWAYS")
        for owner in triggered:
            _run(connection, f"ALTER TABLE {owner} ENABLE TRIGGER USER")
        for owner, name, definition in keys:  # PostgreSQL checks every row now
            _run(connection, f"ALTER TABLE {owner} ADD CONSTRAINT {name} {definition}")

    def settle(self, connection: Connection) -> None:
        """Nothing: the transaction goes on to its end."""

    def most_sent(self, connection: Connection) -> int | None:  # noqa: ARG002 - the others ask it
        return None

    def insert(self, connection: Connection, into: Table, rows: list[dict[str, Any]]) -> None:
        """Psycopg sends a row at a time otherwise, which takes several times as long."""
        dialect = connection.dialect
        columns = list(into.columns)
        written = [c.type.dialect_impl(dialect).bind_processor(dialect) for c in columns]
        names = ", ".join(_quoted(connection, c.name) for c in columns)
        head = f"INSERT INTO {_quoted(connection, into.name)} ({names}) VALUES "
        row = f"({', '.join(['%s'] * len(columns))})"
        most = _MOST_VALUES // len(columns)
        for start in range(0, len(rows), most):
            part = rows[start : start + most]
            values = tuple(
                given[c.key] if write is None else write(given[c.key])
                for given in part
                for c, write in zip(columns, written, strict=True)
            )
            connection.exec_driver_sql(_escaped(head) + ", ".join([row] * len(part)), values)


def _fix_settings(connection: Connection) -> None:
    for name, value in _FIXED_SETTINGS:
        connection.exec_driver_sql(f"SET LOCAL {name} = '{value}'")


def _clear_schema(connection: Connection) -> None:
    """Removes every object of the program's schema that no extension brought along."""
    relations = connection.exec_driver_sql(_RELATIONS).all()
    for kind, what in _RELATION_KINDS:
        for name in (name for found, name in relations if found == kind):
            _run(connection, f"DROP {what} IF EXISTS {name} CASCADE")
    for kind, signature in connection.exec_driver_sql(_ROUTINES).all():
        what = _ROUTINE_KINDS.get(kind, "FUNCTION")
        _run(connection, f"DROP {what} IF EXISTS {signature} CASCADE")
    for kind, name in connection.exec_driver_sql(_TYPES).all():
        what = "DOMAIN" if kind == "d" else "TYPE"
        _run(connection, f"DROP {what} IF EXISTS {name} CASCADE")


# aquarium:end part database-servers
# SQLite


class _SqliteFile:
    """One transaction holds everything; the file's one lock for writing keeps others out."""

    def tables(self, connection: Connection) -> list[str]:
        found = connection.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' "
            "ESCAPE '\\' ORDER BY name"
        )
        return [name for name in found.scalars() if name != ALEMBIC_TABLE]

    def size(self, connection: Connection) -> int:
        pages = connection.exec_driver_sql("PRAGMA page_count").scalar_one()
        return int(pages) * int(connection.exec_driver_sql("PRAGMA page_size").scalar_one())

    @contextmanager
    def reading(self, connection: Connection) -> Iterator[None]:
        with connection.begin():  # the first statement fixes the moment
            yield

    def counters(self, connection: Connection) -> dict[str, int]:
        return sqlite_counters(connection)

    def set_counters(self, connection: Connection, last: Mapping[str, int]) -> None:
        for name in sqlite_counters(connection):
            set_sqlite_counter(connection, name, last.get(name, 0))

    @contextmanager
    def replacing(self, connection: Connection, safety: str) -> Iterator[None]:  # noqa: ARG002 - the transaction needs no backup
        with connection.begin(), migration_lock(connection):
            for kind in ("trigger", "view", "table"):
                for name, _made in _sqlite_objects(connection, kind):
                    _run(connection, f"DROP {kind} {_quoted(connection, name)}")
            yield

    @contextmanager
    def loading(self, connection: Connection) -> Iterator[None]:
        triggers = _sqlite_objects(connection, "trigger")
        for name, _made in triggers:
            _run(connection, f"DROP TRIGGER {_quoted(connection, name)}")
        yield  # the foreign keys are not enforced under the lock of the migrations
        broken = connection.exec_driver_sql("PRAGMA foreign_key_check").first()
        if broken is not None:
            raise BrokenKeysError(str(broken[0]))
        for _name, made in triggers:
            connection.exec_driver_sql(made)

    def settle(self, connection: Connection) -> None:
        """Nothing: the transaction goes on to its end."""

    def most_sent(self, connection: Connection) -> int | None:  # noqa: ARG002 - the others ask it
        return None

    def insert(self, connection: Connection, into: Table, rows: list[dict[str, Any]]) -> None:
        connection.execute(into.insert(), rows)


def _sqlite_objects(connection: Connection, kind: str) -> list[tuple[str, str]]:
    found = connection.exec_driver_sql(
        "SELECT name, sql FROM sqlite_master WHERE type = ? AND name NOT LIKE 'sqlite\\_%' "
        "ESCAPE '\\'",
        (kind,),
    )
    return [(name, made) for name, made in found]


# aquarium:begin part database-servers
# MariaDB and MySQL

# A key or a check with its name, one line each in what SHOW CREATE TABLE gives.
_CONSTRAINT = re.compile(r"^  CONSTRAINT (`(?:[^`]|``)+`) (.+?),?$", re.MULTILINE)
# What else a database may hold, with the list of it and the column of SHOW CREATE that makes it.
_OTHERS = (
    ("TRIGGER", "SELECT trigger_name FROM information_schema.triggers WHERE trigger_schema", 2),
    ("VIEW", "SELECT table_name FROM information_schema.views WHERE table_schema", 1),
    (
        "FUNCTION",
        "SELECT routine_name FROM information_schema.routines "
        "WHERE routine_type = 'FUNCTION' AND routine_schema",
        2,
    ),
    (
        "PROCEDURE",
        "SELECT routine_name FROM information_schema.routines "
        "WHERE routine_type = 'PROCEDURE' AND routine_schema",
        2,
    ),
)


@dataclass(frozen=True, slots=True)
class _Other:
    """A trigger, view or routine, with the statement that makes it again."""

    kind: str
    name: str
    made: str


@dataclass(slots=True)
class _Aside:
    """The old state while the new one is built, and what puts it back.

    Everything is noted before it is changed: whether it was changed, the database tells.

    Attributes:
        safety: The backup made before, which the marker names.
        session: The connection's session on the server, which holds the lock.
        names: Each old table's name, by the one it has meanwhile.
        constraints: The keys and checks of each table by their names; MySQL has a name only once
            in a database, so they are taken off.
        others: The triggers, views and routines.
    """

    safety: str
    session: int
    names: dict[str, str] = field(default_factory=dict)
    constraints: dict[str, dict[str, str]] = field(default_factory=dict)
    others: list[_Other] = field(default_factory=list)


class _MysqlFamily:
    """No transaction holds a change of a table: the old tables stand aside meanwhile."""

    def tables(self, connection: Connection) -> list[str]:
        return [
            name
            for name in _every_table(connection)
            if name not in {ALEMBIC_TABLE, MARKER} and not name.startswith(ASIDE)
        ]

    def size(self, connection: Connection) -> int:
        _fresh_statistics(connection)
        size = connection.exec_driver_sql(
            "SELECT coalesce(sum(data_length + index_length), 0) FROM information_schema.tables "
            "WHERE table_schema = database()"
        ).scalar_one()
        return int(size)

    @contextmanager
    def reading(self, connection: Connection) -> Iterator[None]:
        connection.execution_options(isolation_level="REPEATABLE READ")
        with connection.begin():
            _fresh_statistics(connection)
            _run(connection, "START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            yield

    def counters(self, connection: Connection) -> dict[str, int]:
        _fresh_statistics(connection)
        found = connection.exec_driver_sql(
            "SELECT t.table_name, coalesce(t.auto_increment, 1) - 1 "
            "FROM information_schema.tables t JOIN information_schema.columns c "
            "ON c.table_schema = t.table_schema AND c.table_name = t.table_name "
            "AND c.extra LIKE '%%auto_increment%%' WHERE t.table_schema = database()"
        )
        return {name: int(last) for name, last in found if not name.startswith(ASIDE)}

    def set_counters(self, connection: Connection, last: Mapping[str, int]) -> None:
        for name in self.counters(connection):
            number = int(last.get(name, 0)) + 1
            _run(connection, f"ALTER TABLE {_quoted(connection, name)} AUTO_INCREMENT = {number}")

    @contextmanager
    def replacing(self, connection: Connection, safety: str) -> Iterator[None]:
        with migration_lock(connection):
            earlier = interrupted(connection)
            aside = _Aside(safety if earlier is None else earlier, session_of(connection))
            try:
                if earlier is None:
                    _drop_old(connection)
                    _mark(connection, safety)
                    _put_aside(connection, aside)
                else:  # what an earlier restore left is worth nothing: nothing to put back
                    _remove_all(connection)
                connection.commit()
                yield
            except BaseException as error:
                if earlier is None:
                    _back(connection, aside, error)
                raise
            _finish(connection, aside, first=earlier is None)

    @contextmanager
    def loading(self, connection: Connection) -> Iterator[None]:
        triggers = _others(connection, _OTHERS[:1])
        _take_off(connection, triggers)
        with _keys_off(connection):
            yield
            connection.commit()
        _check_keys(connection)
        for trigger in triggers:
            _run(connection, trigger.made)

    def settle(self, connection: Connection) -> None:
        connection.commit()

    def most_sent(self, connection: Connection) -> int | None:
        return int(connection.exec_driver_sql("SELECT @@max_allowed_packet").scalar_one())

    def insert(self, connection: Connection, into: Table, rows: list[dict[str, Any]]) -> None:
        connection.execute(into.insert(), rows)


def _every_table(connection: Connection) -> list[str]:
    found = connection.exec_driver_sql(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = database() AND table_type = 'BASE TABLE' ORDER BY table_name"
    )
    return list(found.scalars())


def _fresh_statistics(connection: Connection) -> None:
    """MySQL tells the size and the counter of a table from a day ago otherwise."""
    if connection.dialect.name == "mysql":
        _run(connection, "SET SESSION information_schema_stats_expiry = 0")


def _drop_old(connection: Connection) -> None:
    """Removes the old tables a finished replacement left; there is no marker that wants them."""
    with _keys_off(connection):
        _drop_tables(connection, [t for t in _every_table(connection) if t.startswith(ASIDE)])
    connection.commit()


def _mark(connection: Connection, safety: str) -> None:
    """Names the backup made before; nothing is touched until it is in the database."""
    _run(connection, f"CREATE TABLE IF NOT EXISTS {MARKER} (backup VARCHAR(255) NOT NULL)")
    connection.exec_driver_sql(f"INSERT INTO {MARKER} VALUES (%s)", (safety,))
    connection.commit()


def _put_aside(connection: Connection, aside: _Aside) -> None:
    """Takes everything but the tables off and renames these, noting each step before it."""
    aside.others = _others(connection, _OTHERS)
    _take_off(connection, aside.others)
    tables = [name for name in _every_table(connection) if name != MARKER]
    for name in tables:
        found = _constraints(connection, name)
        if found:
            aside.constraints[name] = found
            drops = ", ".join(f"DROP CONSTRAINT {constraint}" for constraint in found)
            _run(connection, f"ALTER TABLE {_quoted(connection, name)} {drops}")
    aside.names = {f"{ASIDE}{number}": name for number, name in enumerate(tables)}
    if aside.names:
        renames = (f"{_quoted(connection, old)} TO {new}" for new, old in aside.names.items())
        _run(connection, f"RENAME TABLE {', '.join(renames)}")


def _finish(connection: Connection, aside: _Aside, *, first: bool) -> None:
    """Removes the marker, from where on the new state counts, then the old tables.

    Args:
        connection: The connection to the database.
        aside: The old state.
        first: No earlier replacement ended halfway: the old state can come back.

    Raises:
        HalfReplacedError: The server is gone: whether the marker is, nobody can tell.
    """
    try:
        _drop_tables(connection, [MARKER])
    except BaseException as error:
        try:
            _answering(connection, aside)
            removed = interrupted(connection) is None
        except DBAPIError:
            raise HalfReplacedError from error
        if not removed and first:
            _back(connection, aside, error)
        if not removed or not isinstance(error, DBAPIError):
            raise
    try:
        _forget(connection, aside)
    except DBAPIError:  # the next replacement removes them; until then they only take room
        logger.warning(Event.EXTERNAL_DB_OLD_TABLES, extra={"tables": len(aside.names)})


@retries.retry(on=_lost, attempts=3, timeout=BACK_SECONDS)
def _forget(connection: Connection, aside: _Aside) -> None:
    _answering(connection, aside)
    _drop_old(connection)


def _back(connection: Connection, aside: _Aside, error: BaseException) -> None:
    """Puts the old state back after `error`.

    Raises:
        HalfReplacedError: It did not come back; the marker stays.
    """
    try:
        _put_back(connection, aside)
    except DBAPIError:
        raise HalfReplacedError from error


@retries.retry(on=_lost, attempts=3, timeout=BACK_SECONDS)
def _put_back(connection: Connection, aside: _Aside) -> None:
    """Removes what was built and gives the old tables their names, keys and checks again.

    It goes by what the database holds, so that it may start again wherever it was stopped.
    """
    _answering(connection, aside)
    if interrupted(connection) is None:  # nothing was touched yet
        _drop_tables(connection, [MARKER])
        return
    there = _every_table(connection)
    with _keys_off(connection):
        if aside.names and aside.names.keys() <= {*there}:
            _take_off(connection, _others(connection, _OTHERS))
            stay = {*aside.names, MARKER}
            _drop_tables(connection, [name for name in there if name not in stay])
            renames = (f"{new} TO {_quoted(connection, old)}" for new, old in aside.names.items())
            _run(connection, f"RENAME TABLE {', '.join(renames)}")
        for name, noted in aside.constraints.items():
            has = _constraints(connection, name)
            adds = [f"ADD CONSTRAINT {key} {rest}" for key, rest in noted.items() if key not in has]
            if adds:
                _run(connection, f"ALTER TABLE {_quoted(connection, name)} {', '.join(adds)}")
    has_others = {(other.kind, other.name) for other in _others(connection, _OTHERS)}
    _make_again(connection, [o.made for o in aside.others if (o.kind, o.name) not in has_others])
    _drop_tables(connection, [MARKER])
    connection.commit()


@retries.retry(on=DBAPIError, attempts=20, timeout=BACK_SECONDS)
def _answering(connection: Connection, aside: _Aside) -> None:
    """Waits for the server and holds the lock again: the connection may be what failed."""
    connection.rollback()  # SQLAlchemy connects anew after a lost connection
    aside.session = hold_again(connection, aside.session)


def _remove_all(connection: Connection) -> None:
    _take_off(connection, _others(connection, _OTHERS))
    with _keys_off(connection):
        _drop_tables(connection, [t for t in _every_table(connection) if t != MARKER])


def _drop_tables(connection: Connection, names: list[str]) -> None:
    if names:
        listed = ", ".join(_quoted(connection, name) for name in names)
        _run(connection, f"DROP TABLE IF EXISTS {listed}")


def _constraints(connection: Connection, name: str) -> dict[str, str]:
    """The keys to other tables and the checks of a table: what follows each one's name."""
    quoted = _escaped(_quoted(connection, name))
    made = connection.exec_driver_sql(f"SHOW CREATE TABLE {quoted}").one()[1]
    return dict(_CONSTRAINT.findall(made))


def _others(connection: Connection, kinds: tuple[tuple[str, str, int], ...]) -> list[_Other]:
    """The objects of these kinds, each with the statement that makes it again."""
    found: list[_Other] = []
    for kind, query, position in kinds:
        for name in connection.exec_driver_sql(f"{query} = database()").scalars().all():
            quoted = _escaped(_quoted(connection, name))
            made = connection.exec_driver_sql(f"SHOW CREATE {kind} {quoted}").one()[position]
            found.append(_Other(kind, name, str(made)))
    return found


def _take_off(connection: Connection, others: list[_Other]) -> None:
    for other in others:
        _run(connection, f"DROP {other.kind} IF EXISTS {_quoted(connection, other.name)}")


def _make_again(connection: Connection, statements: list[str]) -> None:
    """Makes the objects again; one that needs another, as a view on a view, comes after it."""
    waiting, failed = deque(statements), 0
    while waiting:
        statement = waiting.popleft()
        try:
            _run(connection, statement)
            failed = 0
        except DBAPIError as error:
            if _lost(error):  # no other one would be answered either
                raise
            waiting.append(statement)
            failed += 1
            if failed == len(waiting):  # every one that is left was refused in a row
                raise


@contextmanager
def _keys_off(connection: Connection) -> Iterator[None]:
    """The session does not enforce foreign keys while the block runs."""
    _run(connection, "SET SESSION foreign_key_checks = 0")
    try:
        yield
    finally:
        if not connection.invalidated:  # a lost connection had the setting with it
            with suppress(DBAPIError):
                _run(connection, "SET SESSION foreign_key_checks = 1")


def _check_keys(connection: Connection) -> None:
    """Looks for a row whose foreign key refers to nothing: MariaDB and MySQL never look back."""
    for (_schema, name), keys in inspect(connection).get_multi_foreign_keys().items():
        for key in keys:
            child = table(name, *map(column, key["constrained_columns"])).alias("child")
            parent = table(key["referred_table"], *map(column, key["referred_columns"]))
            pairs = list(zip(child.columns, parent.columns, strict=True))
            found = and_(*(there == here for here, there in pairs))
            orphan = (
                select(literal(1))
                .select_from(child)
                .where(*(here.is_not(None) for here, _ in pairs))
                .where(~exists().select_from(parent).where(found).correlate(child))
                .limit(1)
            )
            if connection.execute(orphan).first() is not None:
                raise BrokenKeysError(name)


# aquarium:end part database-servers
def _quoted(connection: Connection, name: str) -> str:
    """A name as the database quotes it, whatever characters it holds."""
    quote = connection.dialect.identifier_preparer.initial_quote
    return f"{quote}{name.replace(quote, quote * 2)}{quote}"


def _escaped(text: str) -> str:
    """Text for a statement: the driver reads every `%` in it as the start of a placeholder."""
    return text.replace("%", "%%")


def _run(connection: Connection, statement: str) -> None:
    connection.exec_driver_sql(
        statement if connection.dialect.name == "sqlite" else _escaped(statement)
    ).close()
