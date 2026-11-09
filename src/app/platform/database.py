"""SQLite for what the ORM does not do (DAT-03, DAT-06, DAT-14), building block `program-db`.

Django's ORM keeps the program's data (platform/django_setup.py); its migrations make the schema.
This module stays for Spezial-SQL without Django: `serve`'s own events (it loads no Django), the
checkpoint at its end, and the dumps, which read every table with the reference database attached
as `reference`. Each connection here is short-lived and used by one thread; a write transaction
starts with `BEGIN IMMEDIATE`, so that it waits for the one writer instead of failing (DAT-11).
"""

import logging
import os
import sqlite3
import stat
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from app.kernel.errors import AdapterError
from app.platform.config_files import ConfigFiles
from app.platform.files import write_csv
from app.platform.log import MASK
from app.platform.meter import Meter, labels

logger = logging.getLogger(__name__)

# How long a checkpoint waits for readers, while new writers wait for it (`checkpoint`).
CHECKPOINT_WAIT_SECONDS = 1.0
# How long a connection waits for another writer before it gives up (DAT-11).
_BUSY_TIMEOUT_MS = 30_000


class DatabaseError(AdapterError):
    """SQLite failed: a damaged file, a full disk, a locked database (ARC-09)."""


class Database:
    """One SQLite database file, for Spezial-SQL without Django.

    Args:
        path: The database file.
        locks: The folder of lock files; migrations of processes sharing the volume run one at a
            time (`migration_lock`).
        reference: The reference database, attached read-only as `reference` (DAT-03).
        wal: Write-ahead logging, so that readers never wait for the writer. Off for a database
            that is opened read-only, which WAL would need write access for.
        waits: Counts how long each write transaction waited for the write lock, for `/metrics`
            (LOG-13); `None` counts nothing.
    """

    def __init__(
        self,
        path: Path,
        locks: Path,
        *,
        reference: Path | None = None,
        wal: bool = True,
        waits: Meter | None = None,
    ) -> None:
        self.path = path
        self._locks = locks
        self._reference = reference
        self._wal = wal
        self._waits = waits
        self._shared = False
        self._opened = False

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
            # A URI, so that the reference database can be attached read-only. A file this object
            # opened once is never created anew: a restore switches the files, and an empty
            # database with a write-ahead log of its own beside the restored one would spoil it.
            uri = self.path.as_uri() + ("?mode=rw" if self._opened and self._wal else "")
            connection = sqlite3.connect(
                uri, uri=True, autocommit=True, timeout=_BUSY_TIMEOUT_MS / 1000
            )
            self._opened = True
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
    First SQLite's statistics are brought up to date (`PRAGMA optimize`), which the warm
    connections of Django never do themselves (DAT-14).

    Raises:
        sqlite3.Error: SQLite fails.
    """
    if not path.exists():
        return
    with closing(sqlite3.connect(path, timeout=CHECKPOINT_WAIT_SECONDS)) as connection:
        connection.execute("PRAGMA optimize")
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def _identifier(name: str) -> str:
    """Quotes a table or schema name; names never come from user input, quoting keeps SQL valid."""
    return '"' + name.replace('"', '""') + '"'


@dataclass(frozen=True, slots=True)
class Secrets:
    """What a dump never shows (DAT-06, SEC-05): whole tables, and columns written as `***`.

    Attributes:
        tables: Tables left out, such as the sessions.
        columns: Columns masked, by table, such as the accounts' password hashes.
    """

    tables: frozenset[str] = frozenset()
    columns: Mapping[str, frozenset[str]] = field(default_factory=dict)


def dump_tables(
    database: Database, targets: Sequence[tuple[str, ConfigFiles]], secrets: Secrets | None = None
) -> dict[tuple[str, str], int]:
    """Writes every table as `<table>.csv`, sorted by primary key (DAT-06, FMT-08).

    All tables are read in one read transaction, so that they show the same moment, also while
    a job writes.

    Args:
        database: The database.
        targets: Per schema, `main` or the attached `reference`, the writer of the folder its
            files go to; files of the same name are replaced.
        secrets: Tables left out and columns masked.

    Returns:
        The number of rows per schema and table.
    """
    secrets = secrets or Secrets()
    counts = {}
    with database.connect() as connection:
        connection.execute("BEGIN")
        try:
            pairs = [
                (schema, folder, t)
                for schema, folder in targets
                for t in _tables(connection, schema)
                if t not in secrets.tables
            ]
            for schema, folder, table in pairs:
                counts[schema, table] = _dump_table(connection, schema, table, folder, secrets)
        finally:
            connection.execute("ROLLBACK")
    return counts


def _dump_table(
    connection: sqlite3.Connection, schema: str, table: str, folder: ConfigFiles, secrets: Secrets
) -> int:
    """Writes one table as `<table>.csv` into the folder; returns its number of rows."""
    cursor = _sorted_rows(connection, table, schema)
    header = [str(column[0]) for column in cursor.description]
    rows = _masked(cursor, header, secrets.columns.get(table, frozenset()))
    with folder.writing(f"{table}.csv") as file:
        return write_csv(file, header, rows)


def _masked(
    rows: Iterable[Sequence[object]], header: Sequence[str], masked: frozenset[str]
) -> Iterable[Sequence[object]]:
    """The rows with the values of the masked columns written as `***`."""
    if not masked:
        return rows
    hidden = [name in masked for name in header]
    return ([MASK if hide else v for hide, v in zip(hidden, row, strict=True)] for row in rows)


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
