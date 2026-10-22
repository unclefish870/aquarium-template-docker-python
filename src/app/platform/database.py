"""SQLite for the program's own data (DAT-03, DAT-04), building block `user-db`.

Each database is one file. Its schema comes from numbered SQL migrations, `0001_jobs.sql` and so on,
and its version is `PRAGMA user_version`. Numbers may have gaps, for example after a building block
was removed; a migration whose number is not above the version is never applied again.

Every connection is short-lived and used by one thread; there is exactly one writer at a time
(DAT-11), which `BEGIN IMMEDIATE` makes wait instead of fail.
"""

import logging
import re
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import AdapterError, ConfigError, UnsupportedVersionError
from app.kernel.events import Event
from app.platform import locks
from app.platform.files import write_csv

logger = logging.getLogger(__name__)

_MIGRATION = re.compile(r"(\d{4})_[a-z0-9_]+\.sql")
# How long a connection waits for another writer before it gives up (DAT-11).
_BUSY_TIMEOUT_MS = 30_000


class DatabaseError(AdapterError):
    """SQLite failed: a damaged file, a full disk, a locked database (ARC-09)."""


@dataclass(frozen=True, slots=True)
class Migration:
    """One numbered SQL file.

    Attributes:
        version: Its number; the database has this `user_version` after it.
        path: The file.
    """

    version: int
    path: Path


def read_migrations(folder: Path) -> tuple[Migration, ...]:
    """Returns the migrations of one database in order; a missing folder means none.

    Args:
        folder: For example data/migrations/user.

    Returns:
        The migrations, lowest number first.

    Raises:
        ConfigError: A file is not named `NNNN_name.sql`, or two share a number.
    """
    if not folder.is_dir():
        return ()
    found: dict[int, Migration] = {}
    for path in sorted(folder.iterdir()):
        match = _MIGRATION.fullmatch(path.name)
        if match is None:
            raise ConfigError("config_invalid", file=str(path), detail="not named NNNN_name.sql")
        version = int(match[1])
        if version == 0 or version in found:
            raise ConfigError("config_invalid", file=str(path), detail=f"number {version} taken")
        found[version] = Migration(version, path)
    return tuple(found[version] for version in sorted(found))


class Database:
    """One SQLite database file with its migrations.

    Args:
        path: The database file.
        migrations: The folder of its migrations.
        locks: The folder of lock files; migrations of processes sharing the volume run one at a
            time.
        reference: The reference database, attached read-only as `reference` (DAT-03).
        wal: Write-ahead logging, so that readers never wait for the writer. Off for a database
            that is opened read-only, which WAL would need write access for.
    """

    def __init__(
        self,
        path: Path,
        migrations: Path,
        locks: Path,
        *,
        reference: Path | None = None,
        wal: bool = True,
    ) -> None:
        self.path = path
        self._migrations = migrations
        self._locks = locks
        self._reference = reference
        self._wal = wal

    @property
    def attached(self) -> bool:
        """Whether the reference database is attached as `reference`."""
        return self._reference is not None

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Opens a connection in autocommit mode; use `transaction` to change data.

        Returns:
            A context with the connection, closed afterwards.

        Raises:
            DatabaseError: SQLite fails while the block runs.
        """
        with self._translated():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # A URI, so that the reference database can be attached read-only.
            connection = sqlite3.connect(
                self.path.as_uri(), uri=True, autocommit=True, timeout=_BUSY_TIMEOUT_MS / 1000
            )
            try:
                connection.execute("PRAGMA foreign_keys = ON")
                if self._wal:
                    connection.execute("PRAGMA journal_mode = WAL")
                    connection.execute("PRAGMA synchronous = NORMAL")
                if self._reference is not None:
                    uri = self._reference.as_uri() + "?mode=ro"
                    connection.execute("ATTACH DATABASE ? AS reference", (uri,))
                yield connection
            finally:
                connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Opens a connection with a write transaction, committed when the block ends normally.

        Returns:
            A context with the connection; on an error everything is rolled back.

        Raises:
            DatabaseError: SQLite fails while the block runs.
        """
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except BaseException:
                # Some errors, a full disk for example, end the transaction already.
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")

    def version(self) -> int:
        """Returns the schema version; 0 for a database that does not exist yet."""
        if not self.path.exists():
            return 0
        with self.connect() as connection:
            return int(connection.execute("PRAGMA user_version").fetchone()[0])

    def latest(self) -> int:
        """Returns the version this program's migrations lead to."""
        migrations = read_migrations(self._migrations)
        return migrations[-1].version if migrations else 0

    def pending(self) -> tuple[Migration, ...]:
        """Returns the migrations not applied yet.

        Raises:
            UnsupportedVersionError: The database comes from a newer program version (DAT-04).
        """
        version, migrations = self.version(), read_migrations(self._migrations)
        latest = migrations[-1].version if migrations else 0
        if version > latest:
            raise UnsupportedVersionError(
                "database_too_new", file=str(self.path), version=version, supported=latest
            )
        return tuple(m for m in migrations if m.version > version)

    def migrate(self, before: Callable[[], object] | None = None) -> tuple[Migration, ...]:
        """Applies the pending migrations, each in its own transaction (DAT-04).

        Args:
            before: Called once before the first migration of a database that already holds
                data, for the backup that makes the migration reversible.

        Returns:
            The migrations applied.

        Raises:
            UnsupportedVersionError: The database comes from a newer program version.
            DatabaseError: A migration fails; it is rolled back and the later ones are not applied.
        """
        with locks.held(self._locks / f"{self.path.name}.migrate.lock"):
            pending = self.pending()
            if pending and before is not None and self.version() > 0:
                before()
            for migration in pending:
                self._apply(migration)
            return pending

    def _apply(self, migration: Migration) -> None:
        script = migration.path.read_text(encoding="utf-8")
        try:
            with self.transaction() as connection:
                for statement in _statements(script):
                    connection.execute(statement)
                connection.execute(f"PRAGMA user_version = {migration.version:d}")
        except DatabaseError as error:
            raise DatabaseError(
                "migration_failed",
                file=str(migration.path),
                detail=error.params.get("detail", ""),
            ) from error
        logger.info(
            Event.MIGRATION_APPLIED,
            extra={"database": self.path.name, "version": migration.version},
        )

    def tables(self, schema: str = "main") -> tuple[str, ...]:
        """Returns the names of the tables of the database or of the attached reference database.

        Args:
            schema: `main`, or `reference` for the attached one.

        Returns:
            The table names in alphabetical order, SQLite's own tables left out.
        """
        with self.connect() as connection:
            return _tables(connection, schema)

    def rows(self, table: str, schema: str = "main") -> Iterator[tuple[object, ...]]:
        """Returns a table as rows, the column names first, sorted by its primary key (DAT-06).

        Args:
            table: The table, one of `tables(schema)`.
            schema: `main` or `reference`.

        Returns:
            The rows as they are read, so that a large table is streamed (DAT-08).
        """
        with self.connect() as connection:
            cursor = _sorted_rows(connection, table, schema)
            yield tuple(column[0] for column in cursor.description)
            yield from cursor

    def count(self, table: str, schema: str = "main") -> int:
        """Returns the number of rows of a table.

        Args:
            table: The table, one of `tables(schema)`.
            schema: `main` or `reference`.
        """
        name = f"{_identifier(schema)}.{_identifier(table)}"
        with self.connect() as connection:
            return int(connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0])  # noqa: S608

    @contextmanager
    def _translated(self) -> Iterator[None]:
        try:
            yield
        except sqlite3.Error as error:
            raise DatabaseError(
                "database_failed", file=str(self.path), detail=str(error)
            ) from error


def _statements(script: str) -> Iterator[str]:
    """Splits a migration into its statements, so that each runs inside the one transaction.

    `executescript` would commit on its own; `sqlite3.complete_statement` finds where a statement
    ends, also with semicolons inside strings or triggers.
    """
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            if statement.strip():
                yield statement
            statement = ""
    if statement.strip() and not _only_comments(statement):
        yield statement


def _only_comments(text: str) -> bool:
    return all(not line.strip() or line.strip().startswith("--") for line in text.splitlines())


def _identifier(name: str) -> str:
    """Quotes a table or schema name; names never come from user input, quoting keeps SQL valid."""
    return '"' + name.replace('"', '""') + '"'


def dump_tables(
    database: Database, targets: Sequence[tuple[str, Path]]
) -> dict[tuple[str, str], int]:
    """Writes every table as `<table>.csv`, sorted by primary key (DAT-06, FMT-08).

    All tables are read in one read transaction, so that they show the same moment, also while
    a job writes.

    Args:
        database: The database.
        targets: Per schema, `main` or the attached `reference`, the folder its files go to;
            files of the same name are replaced.

    Returns:
        The number of rows per schema and table.
    """
    counts = {}
    with database.connect() as connection:
        connection.execute("BEGIN")
        try:
            pairs = [
                (schema, folder, t)
                for schema, folder in targets
                for t in _tables(connection, schema)
            ]
            for schema, folder, table in pairs:
                cursor = _sorted_rows(connection, table, schema)
                header = [str(column[0]) for column in cursor.description]
                counts[schema, table] = write_csv(folder / f"{table}.csv", header, cursor)
        finally:
            connection.execute("ROLLBACK")
    return counts


def _tables(connection: sqlite3.Connection, schema: str) -> tuple[str, ...]:
    query = (
        f"SELECT name FROM {_identifier(schema)}.sqlite_schema "  # noqa: S608 - checked name
        "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )
    return tuple(row[0] for row in connection.execute(query))


def _sorted_rows(connection: sqlite3.Connection, table: str, schema: str) -> sqlite3.Cursor:
    """The rows of a table, sorted by its primary key, or by rowid without one."""
    info = connection.execute(
        f"PRAGMA {_identifier(schema)}.table_info({_identifier(table)})"
    ).fetchall()
    keys = [row[1] for row in sorted(info, key=lambda row: row[5]) if row[5] > 0]
    order = ", ".join(_identifier(key) for key in keys) or "rowid"
    name = f"{_identifier(schema)}.{_identifier(table)}"
    return connection.execute(f"SELECT * FROM {name} ORDER BY {order}")  # noqa: S608
