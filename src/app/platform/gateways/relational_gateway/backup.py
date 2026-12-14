"""The backup of the program's own external database (BAK-02, DAT-13): export and restore.

The same on all four databases, and a backup of one restores into any other, so that it is also
the way from one database to another. Every value has a form of no database (portable.py); what the
databases do differently while all of it is read or replaced is in replacing.py. The export is one
folder, `external/` in the archive:

- `<table>.jsonl` per table: the first line `{"columns": [...], "types": [...]}` with the kind of
  every column, then one JSON array per row. Generated columns are left out: they are computed
  again.
- `database.json`: the dialect it came from, for a person who reads it, the revisions the database
  recorded and the last number each table with a counter gave, read after the tables, so that none
  is behind the rows it numbered.

The export reads every table from the same moment, ordered by its primary key. Columns, kinds and
keys come from the database, never from the models: before an update the tables are older.

The restore replaces the database: it removes every object of the program's, migrates to the
export's revisions, empties the tables (a revision may have added rows), loads them in batches,
sets every counter as it was and migrates to this version's revisions. The caller's block runs
before the end: whatever fails there takes all of it back. The database belongs to the program
alone; anything else in it goes as well.

Every name and kind is checked against the tables the revisions built before a statement uses it,
so that a backup another key signed cannot bring its own SQL along. Not covered: tables without a
primary key are read in the order the database returns. A column whose type only one database has
is refused by its name (`external_backup_type`), and a value no other database holds by the name of
its column (`external_backup_value`).
"""

import json
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from app.kernel.errors import AppError, ConfigError, RefusedError, UnsupportedVersionError
from app.platform.files import parse_json
from app.platform.gateways.relational_gateway.connection import ExternalDatabase, refusal
from app.platform.gateways.relational_gateway.migration import (
    INTERRUPTED,
    VERSIONS,
    require_whole,
    unknown_revisions,
    upgrade_on,
)

if TYPE_CHECKING:
    from sqlalchemy import Connection, Table

    from app.platform.gateways.relational_gateway.portable import Column
    from app.platform.gateways.relational_gateway.replacing import Server

# The form of the export; an archive without one is from before the form of no database.
FORMAT = 1
TABLE_SUFFIX = ".jsonl"
DATABASE = "database.json"
# The most rows and bytes a batch sends at once; a row larger than that goes alone.
BATCH_ROWS = 1000
BATCH_BYTES = 4 << 20
_ROWS_PER_FETCH = 200
_STATEMENT_BYTES = 4096  # what a statement holds beside the values of one row
_ESCAPED = "\\'\"\0\n\r\x1a"  # signs PyMySQL sends as two
_MB = 1 << 20
_LAST = 2**63 - 1  # the highest number a counter gives


@dataclass(frozen=True, slots=True)
class Exported:
    """What an export wrote into its folder.

    Attributes:
        revisions: The revisions the database recorded.
        files: The names of the files, the tables first.
        format: The form of the export.
    """

    revisions: tuple[str, ...]
    files: tuple[str, ...]
    format: int = FORMAT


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

    def interrupted(self) -> str | None:
        """The backup with its state from before a restore that ended halfway; `None` when whole.

        Raises:
            ExternalDatabaseUnavailableError: It cannot be reached.
        """
        if self._database.capabilities.transactional_ddl:
            return None
        from app.platform.gateways.relational_gateway import replacing  # noqa: PLC0415 - SQLAlchemy

        with self._failing("external_backup_failed"), self._database.connection() as connection:
            return replacing.interrupted(connection)

    def size(self) -> int:
        """The size of its tables with their indexes, as the database counts it.

        Raises:
            ExternalDatabaseUnavailableError: It cannot be reached.
            RefusedError: `external_db_interrupted`, an earlier restore ended halfway.
        """
        with self._failing("external_backup_failed"), self._database.connection() as connection:
            require_whole(connection, self.shown)
            return _server(connection).size(connection)

    def export(self, folder: Path) -> Exported:
        """Writes every table, the counters and the revisions into an empty folder.

        Raises:
            ExternalDatabaseUnavailableError: It cannot be reached.
            ConfigError: A table has a name no file can have.
            RefusedError: `external_backup_type`, a column has a type of one database only;
                `external_backup_value`, a value no other database holds;
                `external_db_interrupted`, an earlier restore ended halfway.
            AdapterError: `external_backup_failed`, the database refused a statement.
        """
        with self._failing("external_backup_failed"), self._database.connection() as connection:
            server = _server(connection)
            require_whole(connection, self.shown)
            connection.rollback()  # the reading transaction of the check
            with server.reading(connection):
                revisions = _revisions(connection)
                tables = server.tables(connection)
                for name in tables:
                    self._export_table(connection, name, folder / _file_name(name))
                counters = server.counters(connection)
        document = {
            "dialect": connection.dialect.name,
            "revisions": list(revisions),
            "counters": {name: last for name, last in counters.items() if last > 0},
        }
        text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False)
        (folder / DATABASE).write_text(text + "\n", encoding="utf-8")
        return Exported(revisions, (*map(_file_name, tables), DATABASE))

    def check(self, revisions: Sequence[str], form: int) -> None:
        """Refuses an export this version cannot read, without connecting.

        Args:
            revisions: The revisions it was made at.
            form: Its form, 0 for one from before forms had a number.

        Raises:
            UnsupportedVersionError: `external_backup_format` for another form,
                `database_too_new` for revisions this version does not know (exit code 6).
        """
        if form != FORMAT:
            raise UnsupportedVersionError("external_backup_format", database=self.shown)
        unknown = unknown_revisions(revisions, self._versions)
        if unknown:
            raise UnsupportedVersionError(
                "database_too_new", file=self.shown, migrations=", ".join(unknown)
            )

    @contextmanager
    def restore(
        self, folder: Path, revisions: Sequence[str], tables: Sequence[str], *, safety: str
    ) -> Iterator[None]:
        """Replaces the database with an export; kept when the block ends without an error.

        Args:
            folder: The export's files.
            revisions: The revisions it was made at.
            tables: The tables it holds.
            safety: The backup of the state before, which the database names when a restore ends
                halfway and the old state does not come back.

        Raises:
            ExternalDatabaseUnavailableError: It cannot be reached.
            UnsupportedVersionError: The export comes from a newer version.
            RefusedError: `external_backup_mismatch`, the export does not fit its revisions;
                `external_restore_row`, a row is larger than the server takes;
                `external_db_interrupted`, the old state did not come back.
            AdapterError: `external_restore_failed`, the database refused it.
        """
        self.check(revisions, FORMAT)
        with self._failing("external_restore_failed"), self._database.connection() as connection:
            server = _server(connection)
            with self._half(safety), server.replacing(connection, safety):
                for revision in revisions:
                    upgrade_on(connection, revision, self._versions)
                found = server.tables(connection)
                self._expect("tables", found, sorted(tables))
                server.settle(connection)
                self._load_all(connection, server, found, folder)
                self._set_counters(connection, server, folder / DATABASE)
                server.settle(connection)
                upgrade_on(connection, "heads", self._versions)
                server.settle(connection)
                yield

    def _export_table(self, connection: Connection, name: str, path: Path) -> None:
        """Writes the first line with columns and kinds, then a line per row."""
        from sqlalchemy import inspect, select  # noqa: PLC0415 - only with a database

        from app.platform.gateways.relational_gateway import portable  # noqa: PLC0415

        columns = self._columns(connection, name)
        table = _table(name, columns)
        keys = inspect(connection).get_pk_constraint(name)["constrained_columns"]
        order = [column for column in table.columns if column.name in keys]
        order.sort(key=lambda column: keys.index(column.name))
        head = {"columns": [c.name for c in columns], "types": [c.kind for c in columns]}
        line = portable.write_row(columns)
        with path.open("x", encoding="utf-8", newline="\n") as out:
            out.write(json.dumps(head, ensure_ascii=False) + "\n")
            rows = connection.execute(
                select(*table.columns).order_by(*order),
                execution_options={"stream_results": True, "yield_per": _ROWS_PER_FETCH},
            )
            try:
                for row in rows:
                    out.write(line(row))
                    out.write("\n")
            except portable.ValueWithoutKindError as error:
                raise RefusedError(
                    "external_backup_value", database=self.shown, table=name, column=error.column
                ) from error
            finally:
                rows.close()  # PostgreSQL's cursor on the server stays open after a stop otherwise

    def _columns(self, connection: Connection, name: str) -> list[Column]:
        """The columns of a table with their kinds, without the generated ones.

        Raises:
            RefusedError: `external_backup_type`, a type only this database has.
        """
        from sqlalchemy import inspect  # noqa: PLC0415 - only with a database

        from app.platform.gateways.relational_gateway import portable  # noqa: PLC0415

        columns: list[Column] = []
        for found in inspect(connection).get_columns(name):
            if found.get("computed") is not None:
                continue
            column = portable.column_of(found["name"], found["type"], connection.dialect.name)
            if column is None:
                raise self._unportable(f"{name}.{found['name']}", str(found["type"]))
            columns.append(column)
        return columns

    def _load_all(
        self, connection: Connection, server: Server, names: Iterable[str], folder: Path
    ) -> None:
        with server.loading(connection):
            for name in names:
                self._load(connection, server, name, folder / _file_name(name))

    def _load(self, connection: Connection, server: Server, name: str, path: Path) -> None:
        """Replaces the rows of one table, batch by batch, each value through its column's type."""
        from sqlalchemy import delete  # noqa: PLC0415 - only with a database

        from app.platform.gateways.relational_gateway import portable  # noqa: PLC0415

        expected = {column.name: column for column in self._columns(connection, name)}
        most = server.most_sent(connection)
        with path.open("rb") as source:
            names = self._head(source.readline(), name, expected)
            table = _table(name, [expected[column] for column in names])
            keys = [column.key for column in table.columns]
            read = portable.read_row([expected[column] for column in names])
            connection.execute(delete(table))
            batch: list[dict[str, object]] = []
            size = 0
            for number, line in enumerate(source, start=2):
                try:
                    values = read(line)
                    batch.append(dict(zip(keys, values, strict=True)))
                except ValueError, TypeError, ArithmeticError:
                    # without the cause, which may quote the value (LOG-11)
                    raise self._mismatch(f"{name}: line {number}") from None
                if most is not None and 2 * len(line) + _STATEMENT_BYTES > most:
                    self._require_room(name, values, most)
                size += len(line)
                if len(batch) >= BATCH_ROWS or size >= BATCH_BYTES:
                    _insert(connection, server, table, batch)
                    batch, size = [], 0
            if batch:
                _insert(connection, server, table, batch)

    def _head(self, line: bytes, name: str, expected: dict[str, Column]) -> list[str]:
        """The columns of the first line; only names the database itself gave pass."""
        try:
            head = parse_json(line.decode("utf-8"))
            columns, kinds = head["columns"], head["types"]
        except (ValueError, TypeError, KeyError) as error:
            raise self._mismatch(f"{name}: first line") from error
        if not _texts(columns) or not _texts(kinds) or len(columns) != len(kinds):
            raise self._mismatch(f"{name}: first line")
        if len(set(columns)) != len(columns):
            raise self._mismatch(f"{name}: columns")
        found = dict(zip(columns, kinds, strict=True))
        self._expect(name, found, {column.name: column.kind for column in expected.values()})
        return list(columns)

    def _require_room(self, name: str, values: list[object], most: int) -> None:
        """Refuses a row the server would end the connection for, as if it could not be reached."""
        if sum(map(_sent, values)) + _STATEMENT_BYTES > most:
            raise RefusedError(
                "external_restore_row", database=self.shown, table=name, limit=most // _MB
            )

    def _set_counters(self, connection: Connection, server: Server, path: Path) -> None:
        """Sets every counter as it was, so that no number is given twice."""
        try:
            counters = parse_json(path.read_text(encoding="utf-8"))["counters"]
            valid = all(type(last) is int and 0 < last <= _LAST for last in counters.values())
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            raise self._mismatch(DATABASE) from error
        if not valid or not counters.keys() <= server.counters(connection).keys():
            raise self._mismatch(f"{DATABASE}: counters")
        server.set_counters(connection, counters)

    def _expect(self, what: str, found: object, expected: object) -> None:
        if found != expected:
            raise self._mismatch(what)

    def _mismatch(self, detail: str) -> RefusedError:
        return RefusedError("external_backup_mismatch", database=self.shown, detail=detail)

    def _unportable(self, column: str, kind: str) -> RefusedError:
        return RefusedError("external_backup_type", database=self.shown, column=column, type=kind)

    @contextmanager
    def _half(self, safety: str) -> Iterator[None]:
        """Names the backup to restore when neither the new state nor the old one is whole."""
        from app.platform.gateways.relational_gateway import replacing  # noqa: PLC0415 - SQLAlchemy

        try:
            yield
        except replacing.HalfReplacedError as error:
            cause = error.__cause__
            # What the server said may quote a value (LOG-11); the program's own errors do not.
            raise RefusedError(INTERRUPTED, database=self.shown, backup=safety) from (
                cause if isinstance(cause, AppError) else None
            )

    @contextmanager
    def _failing(self, key: str) -> Iterator[None]:
        """Turns what the database refuses into an error that names only its kind.

        A message of the server may quote a value; the log never gets it (LOG-11).
        """
        from sqlalchemy.exc import DBAPIError  # noqa: PLC0415 - only with a database

        from app.platform.gateways.relational_gateway import replacing  # noqa: PLC0415

        try:
            yield
        except replacing.UnportableError as error:
            raise self._unportable(error.name, error.kind) from error
        except replacing.BrokenKeysError as error:
            raise self._mismatch(f"{error}: foreign keys") from error
        except DBAPIError as error:
            # without the cause: its traceback would quote the server's message after all
            if error.connection_invalidated:
                raise self._database.unavailable() from None
            raise refusal(error, key, database=self.shown) from None


def _server(connection: Connection) -> Server:
    from app.platform.gateways.relational_gateway import replacing  # noqa: PLC0415 - SQLAlchemy

    return replacing.server_of(connection)


def _revisions(connection: Connection) -> tuple[str, ...]:
    from alembic.runtime.migration import MigrationContext  # noqa: PLC0415 - only with a database

    return tuple(sorted(MigrationContext.configure(connection).get_current_heads()))


def _table(name: str, columns: Sequence[Column]) -> Table:
    """The table for a statement; its columns go by number, whatever signs their names hold."""
    import sqlalchemy as sa  # noqa: PLC0415 - only with a database

    return sa.Table(
        name,
        sa.MetaData(),
        *(sa.Column(c.name, c.type, key=f"c{number}") for number, c in enumerate(columns)),
        implicit_returning=False,
    )


def _insert(
    connection: Connection, server: Server, table: Table, batch: list[dict[str, object]]
) -> None:
    server.insert(connection, table, batch)
    server.settle(connection)


def _sent(value: object) -> int:
    """The bytes a value takes in a statement of PyMySQL, which sends bytes as hexadecimal."""
    match value:
        case bytes():
            return 2 * len(value)
        case str():
            return len(value.encode()) + sum(map(value.count, _ESCAPED))
        case dict() | list():
            return _sent(json.dumps(value))
        case _:
            return 64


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
