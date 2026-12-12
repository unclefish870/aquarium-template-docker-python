"""The backup of the program's own external database (BAK-02, DAT-13): export and restore.

Only on PostgreSQL. Every value travels in PostgreSQL's own text form, which the input function of
its type reads back exactly: `infinity`, the months of an `interval`, a JSON `null` beside SQL
`NULL`, a `json` text as it was written. The export is one folder, `external/` in the archive:

- `<table>.jsonl` per table: the first line `{"columns": [...], "types": [...]}` with the type of
  every column as `format_type` writes it, then one JSON array per row with every value as text,
  `null` for SQL `NULL`. The server builds each line. Generated columns are left out: they are
  computed again.
- `sequences.json`: `last_value` and `is_called` of every sequence, read after the tables, so that
  none is behind the rows it numbered.
- `alembic.json`: the revisions the database recorded.

The export reads in one transaction `REPEATABLE READ, READ ONLY`, so that every table comes from the
same moment, ordered by its primary key. The text of a value depends on settings of the session,
which the export and the restore fix with `SET LOCAL`, whatever the database's own are.

The restore replaces the database in one transaction: under the lock of the migrations it removes
every object of the program's schema (tables, views, sequences, functions, types; never those of
an extension), migrates to the export's revisions, empties the tables (a revision may have added
rows), loads them in the order of their foreign keys with `OVERRIDING SYSTEM VALUE`, in batches of
at most `BATCH_BYTES`, sets every sequence as it was and migrates to this version's revisions. The
caller's block runs before the commit: whatever fails there rolls all of it back. The database
belongs to the program alone; anything else in its schema goes as well.

Every name and type is checked against the database before a statement uses it, so that a backup
another key signed cannot bring its own SQL along. Not covered: tables without a primary key are
read in the order the database returns; a foreign key on its own table or a cycle of them needs
`DEFERRABLE`; types of extensions (PostGIS) and large objects.
"""

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import TYPE_CHECKING

from app.kernel.errors import ConfigError, RefusedError, UnsupportedVersionError
from app.platform.files import parse_json
from app.platform.gateways.relational_gateway.connection import ExternalDatabase, refusal
from app.platform.gateways.relational_gateway.dialects import LOCK_KEY, capabilities_of
from app.platform.gateways.relational_gateway.migration import (
    VERSIONS,
    unknown_revisions,
    upgrade_on,
)

if TYPE_CHECKING:
    from sqlalchemy import Connection

# The statements are built from fixed text and from names and types the database gave, each name
# quoted; a value never goes into one (see above).
# ruff: noqa: S608

TABLE_SUFFIX = ".jsonl"
SEQUENCES = "sequences.json"
REVISIONS = "alembic.json"
# The most a batch of rows sends at once; a row larger than that goes alone.
BATCH_BYTES = 16 << 20
_ROWS_PER_FETCH = 5000
# The settings the text of a value depends on, the same for the export and the restore.
FIXED_SETTINGS = (
    ("TimeZone", "UTC"),
    ("DateStyle", "ISO, YMD"),
    ("IntervalStyle", "postgres"),
    ("extra_float_digits", "1"),
    ("bytea_output", "hex"),
)
_ALEMBIC_TABLE = "alembic_version"

# The program's objects: those in its schema that no extension brought along.
_SCHEMA = "current_schema()::regnamespace"


def _own(catalog: str, oid: str) -> str:
    return (
        "NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = "
        f"'{catalog}'::regclass AND d.objid = {oid} AND d.deptype = 'e')"
    )


_TABLES = (
    "SELECT c.relname, c.oid FROM pg_class c WHERE c.relnamespace = "
    f"{_SCHEMA} AND c.relkind IN ('r', 'p') AND NOT c.relispartition "
    f"AND c.relname <> '{_ALEMBIC_TABLE}' AND {_own('pg_class', 'c.oid')} ORDER BY c.relname"
)
_SIZE = (
    "SELECT coalesce(sum(pg_total_relation_size(c.oid)), 0) FROM pg_class c WHERE c.relnamespace = "
    f"{_SCHEMA} AND c.relkind IN ('r', 'p') AND {_own('pg_class', 'c.oid')}"
)
_COLUMNS = (
    "SELECT a.attname, format_type(a.atttypid, a.atttypmod) FROM pg_attribute a "
    "WHERE a.attrelid = %s::oid AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = '' "
    "ORDER BY a.attnum"
)
_PRIMARY_KEY = (
    "SELECT a.attname FROM pg_index i JOIN pg_attribute a "
    "ON a.attrelid = i.indrelid AND a.attnum = ANY (i.indkey) "
    "WHERE i.indrelid = %s::oid AND i.indisprimary "
    "ORDER BY array_position(i.indkey::int2[], a.attnum)"
)
_SEQUENCES = (
    f"SELECT c.relname FROM pg_class c WHERE c.relnamespace = {_SCHEMA} AND c.relkind = 'S' "
    f"AND {_own('pg_class', 'c.oid')} ORDER BY c.relname"
)
# Foreign keys that bind the order of loading: a deferred one is checked at the commit.
_FOREIGN_KEYS = (
    "SELECT child.relname, parent.relname FROM pg_constraint k "
    "JOIN pg_class child ON child.oid = k.conrelid "
    "JOIN pg_class parent ON parent.oid = k.confrelid "
    f"WHERE k.contype = 'f' AND k.connamespace = {_SCHEMA} AND k.conparentid = 0 "
    "AND NOT k.condeferrable"
)
# What a restore removes first, in this order; CASCADE takes what depends on it along.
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
_TYPES = (
    "SELECT t.typtype, t.oid::regtype::text FROM pg_type t "
    f"WHERE t.typnamespace = {_SCHEMA} AND (t.typtype IN ('e', 'r', 'd') OR (t.typtype = 'c' "
    "AND EXISTS (SELECT 1 FROM pg_class c WHERE c.oid = t.typrelid AND c.relkind = 'c'))) "
    f"AND {_own('pg_type', 't.oid')}"
)


@dataclass(frozen=True, slots=True)
class Exported:
    """What an export wrote into its folder.

    Attributes:
        revisions: The revisions the database recorded.
        files: The names of the files, the tables first.
    """

    revisions: tuple[str, ...]
    files: tuple[str, ...]


class ExternalBackup:
    """Exports and restores the program's own external database.

    Args:
        database: The connection of this process.
        versions: The folder of the revisions; tests use their own.
    """

    def __init__(self, database: ExternalDatabase, versions: Path = VERSIONS) -> None:
        self._database = database
        self._versions = versions

    @property
    def present(self) -> bool:
        """Whether the program has an external database."""
        return self._database.configured

    @property
    def shown(self) -> str:
        """The database and where it is, for messages; never the user or the password."""
        return self._database.shown

    def size(self) -> int:
        """The size of its tables with their indexes, as the database counts it.

        Raises:
            ExternalDatabaseUnavailableError: It cannot be reached.
            ConfigError: It is no PostgreSQL database.
        """
        with self._failing("external_backup_failed"), self._database.connection() as connection:
            self._require_backup(connection)
            return int(connection.exec_driver_sql(_SIZE).scalar_one())

    def export(self, folder: Path) -> Exported:
        """Writes every table, the sequences and the revisions into an empty folder.

        Raises:
            ExternalDatabaseUnavailableError: It cannot be reached.
            ConfigError: It is no PostgreSQL database, or a table has a name no file can have.
            AdapterError: `external_backup_failed`, the database refused a statement.
        """
        with self._failing("external_backup_failed"), self._database.connection() as connection:
            self._require_backup(connection)
            connection.execution_options(
                isolation_level="REPEATABLE READ", postgresql_readonly=True
            )
            with connection.begin():
                _fix_settings(connection)
                revisions = _revisions(connection)
                tables = _tables(connection)
                for name, oid in tables.items():
                    _export_table(connection, name, oid, folder / _file_name(name))
                sequences = {
                    name: list(
                        connection.exec_driver_sql(
                            f"SELECT last_value, is_called FROM {_name(name)}"
                        ).one()
                    )
                    for name in _sequence_names(connection)
                }
        _write_json(folder / SEQUENCES, sequences)
        _write_json(folder / REVISIONS, {"revisions": list(revisions)})
        return Exported(revisions, (*map(_file_name, tables), SEQUENCES, REVISIONS))

    def check(self, revisions: Sequence[str]) -> None:
        """Refuses an export with revisions this version does not know, without connecting.

        Raises:
            UnsupportedVersionError: `database_too_new` (exit code 6).
        """
        unknown = unknown_revisions(revisions, self._versions)
        if unknown:
            raise UnsupportedVersionError(
                "database_too_new", file=self.shown, migrations=", ".join(unknown)
            )

    @contextmanager
    def restore(
        self, folder: Path, revisions: Sequence[str], tables: Sequence[str]
    ) -> Iterator[None]:
        """Replaces the database with an export; committed when the block ends without an error.

        Args:
            folder: The export's files.
            revisions: The revisions it was made at.
            tables: The tables it holds.

        Raises:
            ExternalDatabaseUnavailableError: It cannot be reached.
            UnsupportedVersionError: The export comes from a newer version.
            RefusedError: `external_backup_mismatch`, the export does not fit its revisions.
            AdapterError: `external_restore_failed`, the database refused it.
        """
        self.check(revisions)
        with self._failing("external_restore_failed"), self._database.connection() as connection:
            self._require_backup(connection)
            with connection.begin():
                connection.exec_driver_sql("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                _fix_settings(connection)
                _clear(connection)
                for revision in revisions:
                    upgrade_on(connection, revision, self._versions)
                found = _tables(connection)
                self._expect("tables", sorted(found), sorted(tables))
                if found:
                    names = ", ".join(map(_name, found))
                    connection.exec_driver_sql(f"TRUNCATE {names}")
                connection.exec_driver_sql("SET CONSTRAINTS ALL DEFERRED")
                for name in self._loading_order(connection, found):
                    self._load(connection, name, found[name], folder / _file_name(name))
                self._set_sequences(connection, folder / SEQUENCES)
                upgrade_on(connection, "heads", self._versions)
                # The deferred checks now, not at the commit, which follows the switch of /config.
                connection.exec_driver_sql("SET CONSTRAINTS ALL IMMEDIATE")
                yield

    def _load(self, connection: Connection, table: str, oid: int, path: Path) -> None:
        """Inserts the rows of one table in batches, each value through its type's input."""
        expected: dict[str, str] = dict(connection.exec_driver_sql(_COLUMNS, (oid,)).all())
        with path.open("rb") as source:
            try:
                head = parse_json(source.readline().decode("utf-8"))
                columns, types = head["columns"], head["types"]
            except (ValueError, TypeError, KeyError) as error:
                raise self._mismatch(f"{table}: first line") from error
            if not _texts(columns) or not _texts(types) or len(columns) != len(types):
                raise self._mismatch(f"{table}: first line")
            if len(set(columns)) != len(columns):
                raise self._mismatch(f"{table}: columns")
            # Only names and types the database itself gave go into the statement.
            self._expect(table, dict(zip(columns, types, strict=True)), expected)
            names = ", ".join(map(_name, columns))
            values = ", ".join(f"(r->>{i})::{_escaped(expected[c])}" for i, c in enumerate(columns))
            statement = (
                f"INSERT INTO {_name(table)} ({names}) OVERRIDING SYSTEM VALUE "
                f"SELECT {values} FROM jsonb_array_elements(%s::jsonb) AS r"
            )
            batch: list[bytes] = []
            size = 0
            for line in source:
                row = line.rstrip(b"\n")
                if batch and size + len(row) > BATCH_BYTES:
                    _insert(connection, statement, batch)
                    batch, size = [], 0
                batch.append(row)
                size += len(row) + 1
            if batch:
                _insert(connection, statement, batch)

    def _set_sequences(self, connection: Connection, path: Path) -> None:
        """Sets every sequence exactly as it was, so that no number is given twice."""
        states = parse_json(path.read_text(encoding="utf-8"))
        if not isinstance(states, dict):
            raise self._mismatch(SEQUENCES)
        self._expect("sequences", sorted(states), _sequence_names(connection))
        for name, state in sorted(states.items()):
            match state:
                case [int(last), bool(called)]:
                    connection.exec_driver_sql(
                        "SELECT setval(%s::regclass, %s, %s)", (_quoted(name), last, called)
                    )
                case _:
                    raise self._mismatch(f"{SEQUENCES}: {name}")

    def _loading_order(self, connection: Connection, tables: dict[str, int]) -> list[str]:
        """The tables with every table a foreign key refers to before it.

        Raises:
            RefusedError: `external_restore_failed`, foreign keys that are not deferrable form
                a cycle.
        """
        order: TopologicalSorter[str] = TopologicalSorter({name: () for name in sorted(tables)})
        for child, parent in connection.exec_driver_sql(_FOREIGN_KEYS):
            if child != parent and child in tables and parent in tables:
                order.add(child, parent)
        try:
            return list(order.static_order())
        except CycleError as error:
            raise RefusedError(
                "external_restore_failed", database=self.shown, detail="foreign keys in a cycle"
            ) from error

    def _expect(self, what: str, found: object, expected: object) -> None:
        if found != expected:
            raise self._mismatch(what)

    def _mismatch(self, detail: str) -> RefusedError:
        return RefusedError("external_backup_mismatch", database=self.shown, detail=detail)

    @staticmethod
    def _require_backup(connection: Connection) -> None:
        if not capabilities_of(connection.dialect.name).backup:
            raise ConfigError("external_backup_unsupported", dialect=connection.dialect.name)

    @contextmanager
    def _failing(self, key: str) -> Iterator[None]:
        """Turns what the database refuses into an error that names only its kind.

        A message of the server may quote a value; the log never gets it (LOG-11).
        """
        from sqlalchemy.exc import DBAPIError  # noqa: PLC0415 - only with a database

        try:
            yield
        except DBAPIError as error:
            if error.connection_invalidated:
                raise self._database.unavailable() from error
            # without the cause: its traceback would quote the server's message after all
            raise refusal(error, key, database=self.shown) from None


def _fix_settings(connection: Connection) -> None:
    for name, value in FIXED_SETTINGS:
        connection.exec_driver_sql(f"SET LOCAL {name} = '{value}'")


def _revisions(connection: Connection) -> tuple[str, ...]:
    from alembic.runtime.migration import MigrationContext  # noqa: PLC0415 - only with a database

    return tuple(sorted(MigrationContext.configure(connection).get_current_heads()))


def _tables(connection: Connection) -> dict[str, int]:
    """The program's tables by name, without Alembic's own and without partitions."""
    return dict(connection.exec_driver_sql(_TABLES).all())


def _sequence_names(connection: Connection) -> list[str]:
    return list(connection.exec_driver_sql(_SEQUENCES).scalars())


def _export_table(connection: Connection, table: str, oid: int, path: Path) -> None:
    """Writes the first line with columns and types, then a line per row as the server built it."""
    columns = connection.exec_driver_sql(_COLUMNS, (oid,)).all()
    keys = list(connection.exec_driver_sql(_PRIMARY_KEY, (oid,)).scalars())
    values = ", ".join(f"{_name(name)}::text" for name, _ in columns)
    order = f" ORDER BY {', '.join(map(_name, keys))}" if keys else ""
    # Only names the database gave, quoted.
    query = f"SELECT array_to_json(ARRAY[{values}])::text FROM {_name(table)}{order}"
    head = {"columns": [name for name, _ in columns], "types": [kind for _, kind in columns]}
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(head, ensure_ascii=False) + "\n")
        rows = connection.exec_driver_sql(
            query, execution_options={"stream_results": True, "yield_per": _ROWS_PER_FETCH}
        )
        for (line,) in rows:
            out.write(line)
            out.write("\n")


def _insert(connection: Connection, statement: str, batch: list[bytes]) -> None:
    rows = b"[" + b",".join(batch) + b"]"
    connection.exec_driver_sql(statement, (rows.decode("utf-8"),))


def _clear(connection: Connection) -> None:
    """Removes every object of the program's schema that no extension brought along."""
    relations = connection.exec_driver_sql(_RELATIONS).all()
    for kind, what in _RELATION_KINDS:
        for name in (name for found, name in relations if found == kind):
            connection.exec_driver_sql(f"DROP {what} IF EXISTS {_escaped(name)} CASCADE")
    for kind, signature in connection.exec_driver_sql(_ROUTINES).all():
        what = _ROUTINE_KINDS.get(kind, "FUNCTION")
        connection.exec_driver_sql(f"DROP {what} IF EXISTS {_escaped(signature)} CASCADE")
    for kind, name in connection.exec_driver_sql(_TYPES).all():
        what = "DOMAIN" if kind == "d" else "TYPE"
        connection.exec_driver_sql(f"DROP {what} IF EXISTS {_escaped(name)} CASCADE")


def _file_name(table: str) -> str:
    """The file of a table; a name that cannot be one is refused.

    Raises:
        ConfigError: `external_table_name`, the name holds a slash or starts with a dot.
    """
    if "/" in table or "\0" in table or table.startswith("."):
        raise ConfigError("external_table_name", table=table)
    return f"{table}{TABLE_SUFFIX}"


def _texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _quoted(name: str) -> str:
    """An identifier as PostgreSQL quotes it, whatever characters it holds; for a parameter."""
    return '"' + name.replace('"', '""') + '"'


def _name(identifier: str) -> str:
    """An identifier quoted for the text of a statement."""
    return _escaped(_quoted(identifier))


def _escaped(text: str) -> str:
    """Text for a statement: the driver reads every `%` in it as the start of a placeholder."""
    return text.replace("%", "%%")


def _write_json(path: Path, document: object) -> None:
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
