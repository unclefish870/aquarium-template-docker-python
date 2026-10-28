"""SQLite for the program's own data (DAT-03, DAT-04), building block `program-db`.

Each database is one file. Its schema comes from numbered SQL migrations, `0001_jobs.sql` and so on,
and its version is `PRAGMA user_version`. Numbers may have gaps, for example after a building block
was removed; a migration whose number is not above the version is never applied again.

Every connection is short-lived and used by one thread; there is exactly one writer at a time
(DAT-11), which `BEGIN IMMEDIATE` makes wait instead of fail. SQLite at its best (DAT-14): WAL,
`synchronous=FULL`, foreign keys, `STRICT` tables, `PRAGMA optimize` when a connection closes and a
checkpoint at intervals and at shutdown.
"""

import logging
import os
import re
import sqlite3
import stat
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import AdapterError, ConfigError, UnsupportedVersionError
from app.kernel.events import Event
from app.platform import locks
from app.platform.files import write_csv
from app.platform.meter import Meter, labels

logger = logging.getLogger(__name__)

_MIGRATION = re.compile(r"(\d{4})_[a-z0-9_]+\.sql")
# The first statement of a migration that builds a table anew (`Database._migration`).
# How long a checkpoint waits for readers, while new writers wait for it (`checkpoint`).
CHECKPOINT_WAIT_SECONDS = 1.0
_REBUILD = re.compile(r"PRAGMA\s+foreign_keys\s*=\s*OFF\s*;?", re.IGNORECASE)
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
        folder: For example data/migrations/program.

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
        waits: Counts how long each write transaction waited for the write lock, for `/metrics`
            (LOG-13); `None` counts nothing.
    """

    def __init__(  # noqa: PLR0913 - one per part of the database
        self,
        path: Path,
        migrations: Path,
        locks: Path,
        *,
        reference: Path | None = None,
        wal: bool = True,
        waits: Meter | None = None,
    ) -> None:
        self.path = path
        self._migrations = migrations
        self._locks = locks
        self._reference = reference
        self._wal = wal
        self._waits = waits
        self._shared = False

    @property
    def migration_lock(self) -> Path:
        """The lock file migrations, and loads of shipped information, hold (DAT-15)."""
        return self._locks / f"{self.path.name}.migrate.lock"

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
            if self._wal and not self._shared:  # once per process; a read-only one is never made
                shared_file(self.path)
                self._shared = True
            # A URI, so that the reference database can be attached read-only.
            connection = sqlite3.connect(
                self.path.as_uri(), uri=True, autocommit=True, timeout=_BUSY_TIMEOUT_MS / 1000
            )
            try:
                connection.execute("PRAGMA foreign_keys = ON")
                if self._wal:
                    connection.execute("PRAGMA journal_mode = WAL")
                    # Little is written; safety before speed (DAT-14).
                    connection.execute("PRAGMA synchronous = FULL")
                if self._reference is not None:
                    uri = self._reference.as_uri() + "?mode=ro"
                    connection.execute("ATTACH DATABASE ? AS reference", (uri,))
                yield connection
                if not connection.in_transaction:
                    # SQLite's advice for short-lived connections; `main` only, the reference
                    # database is read-only.
                    connection.execute("PRAGMA main.optimize")
            finally:
                connection.close()

    @contextmanager
    def transaction(self, *, measured: bool = True) -> Iterator[sqlite3.Connection]:
        """Opens a connection with a write transaction, committed when the block ends normally.

        Args:
            measured: Count the wait for the write lock (LOG-13); off for writing the counts.

        Returns:
            A context with the connection; on an error everything is rolled back.

        Raises:
            DatabaseError: SQLite fails while the block runs.
        """
        with self.connect() as connection:
            started = time.monotonic()
            connection.execute("BEGIN IMMEDIATE")
            if measured and self._waits is not None:
                ms = (time.monotonic() - started) * 1000
                self._waits.add("sqlite_wait", labels(database=self.path.stem), ms)
            try:
                yield connection
            except BaseException:
                # Some errors, a full disk for example, end the transaction already.
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")

    def checkpoint(self) -> None:
        """Copies the write-ahead log into the database and empties it (DAT-14)."""
        if self._wal:
            with self._translated():
                checkpoint(self.path)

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
        with locks.held(self.migration_lock):
            pending = self.pending()
            if pending and before is not None and self.version() > 0:
                before()
            for migration in pending:
                self._apply(migration)
            return pending

    def _apply(self, migration: Migration) -> None:
        script = migration.path.read_text(encoding="utf-8")
        statements = list(_statements(script))
        rebuild = bool(statements and _REBUILD.fullmatch(_without_comments(statements[0])))
        try:
            with self._migration(rebuild=rebuild) as connection:
                for statement in statements[1:] if rebuild else statements:
                    connection.execute(statement)
                if rebuild and connection.execute("PRAGMA foreign_key_check").fetchone():
                    raise sqlite3.IntegrityError(f"{migration.path.name} breaks a foreign key")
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

    @contextmanager
    def _migration(self, *, rebuild: bool) -> Iterator[sqlite3.Connection]:
        """The transaction of one migration; for a rebuild without foreign keys (DAT-04).

        SQLite changes a table's constraints only by building it anew: a migration that starts
        with `PRAGMA foreign_keys = OFF;` creates the new table, copies the rows, drops the old one
        and renames the new one, so that no `ON DELETE CASCADE` empties the tables that refer to
        it. The keys are checked before the commit.
        """
        if not rebuild:
            with self.transaction() as connection:
                yield connection
            return
        with self.connect() as connection:
            connection.execute("PRAGMA foreign_keys = OFF")  # only outside a transaction
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")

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


def shared_file(path: Path) -> None:
    """Lets every user ID of group 0 write a database, before SQLite opens it (CTR-13, SEC-10).

    SQLite creates a new database with 0644 under the umask, so 0640: another user ID of group 0
    could read it but not write, and the write-ahead log and the shared memory next to it get the
    same mode. A new file is created empty with 0660 instead, which SQLite takes as an empty
    database; files of this user from an older version get 0660. Also for Django's database.
    """
    try:
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o660)
    except FileExistsError:
        pass
    except OSError:
        return  # a read-only volume: SQLite reports it in its own words
    else:
        os.close(descriptor)
        return
    for file in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        try:
            info = file.stat()
            if info.st_uid == os.geteuid() and info.st_mode & 0o060 != 0o060:  # noqa: PLR2004
                file.chmod(stat.S_IMODE(info.st_mode) | 0o060)
        except OSError:
            continue


def checkpoint(path: Path) -> None:
    """Copies the write-ahead log of a database into it and empties the log (DAT-14).

    The worker process calls it at intervals, `serve` once more at shutdown, so that the log never
    grows without bound and a copy of the file alone is complete. Also for Django's database,
    which has no `Database` of its own. A database that does not exist yet is left alone.

    Emptying the log waits for the readers of the moment, a `dump` for example, and new writers
    wait with it; so it waits a second at most and otherwise tries again at the next interval.

    Raises:
        sqlite3.Error: SQLite fails.
    """
    if not path.exists():
        return
    with closing(sqlite3.connect(path, timeout=CHECKPOINT_WAIT_SECONDS)) as connection:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")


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


def _without_comments(text: str) -> str:
    return " ".join(
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("--")
    )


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
