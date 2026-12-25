"""SQLite for what the ORM does not do (DAT-03, DAT-11, DAT-14), building block `program-db`.

Django's ORM keeps the program's data (platform/django_setup.py); its migrations make the schema.
This module stays for raw SQL without Django: `serve`'s own events (it loads no Django) and
the seeds of the reference database, which `scripts/reference.py dump` writes from its tables.
Each connection here is short-lived and used by one thread.

Every database the program writes is opened through sqlite-multiwriter
(platform/database_engine.py): several processes and threads write it at the same time, each on a
snapshot of its own, and a commit that lost against another one on the same page fails with
`SQLITE_BUSY_SNAPSHOT`. The whole transaction is then run again (`attempts`), after a short random
wait that grows with each try, until it commits or `RETRY_SECONDS` have passed; then
`DatabaseBusyError`. multiwriter folds its own log into the file, so there is no checkpoint; when
the last connection closes, an ordinary SQLite file remains.
"""

import logging
import os
import random
import sqlite3
import stat
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from types import TracebackType

from app.kernel.errors import AdapterError
from app.platform import database_engine
from app.platform.config_files import ConfigFiles
from app.platform.files import write_csv
from app.platform.meter import Meter, labels, measured

logger = logging.getLogger(__name__)

# How long a connection waits for a lock of SQLite, such as a schema change, before it fails.
_BUSY_TIMEOUT_MS = 30_000
# How long a transaction that lost a conflict is run again before it gives up (DAT-11).
RETRY_SECONDS = 5.0
# The wait before the next try grows by this much with each try, up to `_WAIT_STEPS` of them.
_WAIT_STEP_SECONDS = 0.0002
_WAIT_STEPS = 8
# SQLite's primary result code for a busy database; `SQLITE_BUSY_SNAPSHOT` is 517, also 5 below.
_SQLITE_BUSY = 5
# SQLite's primary result codes that refuse one record, not the database (`of_the_record`):
# too big, a constraint, a type mismatch, a parameter out of range.
_OF_THE_RECORD = frozenset({18, 19, 20, 25})
# How many errors back `is_busy` looks for SQLite's own.
_CHAIN = 8
# The files multiwriter keeps next to a database while it is open: its log and its segments.
_SIDECARS = "-mw*"


class DatabaseError(AdapterError):
    """SQLite failed: a damaged file, a full disk, a locked database (ARC-09)."""


class DatabaseBusyError(DatabaseError):
    """A transaction lost against other writers again and again until `RETRY_SECONDS` passed."""


def is_busy(error: BaseException) -> bool:
    """Whether an error, or one it was raised from, is SQLite's `SQLITE_BUSY` of any kind.

    A transaction that failed so changed nothing and may be run again whole.
    """
    seen: BaseException | None = error
    for _ in range(_CHAIN):
        if seen is None:
            break
        code = getattr(seen, "sqlite_errorcode", None)
        if isinstance(seen, sqlite3.Error) and isinstance(code, int):
            return code & 0xFF == _SQLITE_BUSY
        # Django's errors name SQLite's as their cause; its sessions raise one while handling it.
        seen = seen.__cause__ or seen.__context__
    return False


def of_the_record(error: BaseException) -> bool:
    """Whether the database refused only this record, not every write.

    A constraint it breaks, a value too large or of the wrong type: the same record is refused
    every time, while the next one goes in. A busy, locked, read-only, full or damaged database
    refuses every record alike, and the same record goes in once it takes writes again. Whoever
    keeps refused records to write them again keeps only these, so that one bad record never
    stops the ones behind it.
    """
    seen: BaseException | None = error
    for _ in range(_CHAIN):
        if seen is None:
            break
        code = getattr(seen, "sqlite_errorcode", None)
        if isinstance(seen, sqlite3.Error) and isinstance(code, int):
            return code & 0xFF in _OF_THE_RECORD
        if isinstance(seen, sqlite3.IntegrityError | sqlite3.DataError):
            return True
        seen = seen.__cause__ or seen.__context__
    return False


class Attempt[T]:
    """One try of a transaction: a context around it that keeps a conflict instead of raising it.

    Args:
        opened: Starts the transaction; its context commits at the end of the block.
        again: Whether a conflict may be kept for another try; `False` inside a transaction
            that is already open, whose own outermost try runs everything again.
    """

    def __init__(self, opened: Callable[[], AbstractContextManager[T]], *, again: bool) -> None:
        self._opened = opened
        self._again = again
        self._context: AbstractContextManager[T] | None = None
        self.conflict: BaseException | None = None

    @property
    def committed(self) -> bool:
        """Whether the try committed; read after its `with`, never return inside it.

        A `return` (or `break`, `yield`) inside the `with` ends the block normally: the commit runs
        in `__exit__`, and a commit that lost is kept as `conflict`, which Python cannot turn into
        an error of the `return`. The caller would get the value of a rolled-back try, and the loop
        would never run again. A structural test keeps every such block free of them.
        """
        return self.conflict is None

    def __enter__(self) -> T:
        """Starts the transaction."""
        self._context = self._opened()
        return self._context.__enter__()

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        """Commits, or rolls back; a conflict is kept for the next try."""
        if self._context is None:  # pragma: no cover - `with` entered it
            return False
        try:
            suppressed = bool(self._context.__exit__(kind, error, traceback))
        except Exception as raised:  # the commit itself lost
            if self._again and is_busy(raised):
                self.conflict = raised
                return True
            raise
        if error is not None and not suppressed and self._again and is_busy(error):
            self.conflict = error
            return True
        return suppressed


def attempts[T](  # noqa: PLR0913 - one per part a caller decides
    opened: Callable[[], AbstractContextManager[T]],
    file: Path,
    *,
    again: bool = True,
    retried: Callable[[float], None] | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Iterator[Attempt[T]]:
    """The tries of one transaction, until one commits (DAT-11).

    Used as `for attempt in attempts(...): with attempt as connection: ...`; the body of the
    `with` is the whole transaction and runs again after a conflict. What it does besides the
    database, such as writing a file or sending a mail, belongs after the loop, or it would
    happen once per try.

    Args:
        opened: Starts the transaction; its context commits at the end of the block.
        file: The database, named in `DatabaseBusyError`.
        again: Whether a conflict is tried again here; `False` inside an open transaction.
        retried: Told the milliseconds each lost try cost, for `/metrics` (LOG-13).
        clock: The clock of the limit.
        sleep: Waits between two tries.

    Raises:
        DatabaseBusyError: The transaction lost for `RETRY_SECONDS`.
    """
    started = clock()
    tries = 0
    while True:
        begun = clock()
        attempt = Attempt(opened, again=again)
        yield attempt
        if attempt.conflict is None:
            return
        tries += 1
        if retried is not None:
            retried((clock() - begun) * 1000)
        if clock() - started >= RETRY_SECONDS:
            raise DatabaseBusyError(
                "database_busy", file=str(file), tries=tries
            ) from attempt.conflict
        sleep(random.random() * min(tries, _WAIT_STEPS) * _WAIT_STEP_SECONDS)  # noqa: S311 - a random wait, no secret


def run_again[T](
    statement: Callable[[], T],
    file: Path,
    *,
    retried: Callable[[float], None] | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Runs one statement outside a transaction until it commits (DAT-11).

    Outside a transaction a statement is a transaction of its own: one that lost changed
    nothing and is run again whole, as `attempts` does with a transaction.

    Raises:
        DatabaseBusyError: The statement lost for `RETRY_SECONDS`.
    """
    for attempt in attempts(_nothing, file, retried=retried, clock=clock, sleep=sleep):
        with attempt:
            result = statement()
        if attempt.committed:
            return result
    raise AssertionError  # pragma: no cover - `attempts` ends in a return or an error


@contextmanager
def _nothing() -> Iterator[None]:
    yield


def uri(path: Path, *, created: bool) -> str:
    """The URI that opens a database through sqlite-multiwriter, for several processes (DAT-11).

    Args:
        path: The database file.
        created: The file was opened before; it is never created anew (`mode=rw`): a restore
            switches the files, and an empty database beside the restored one would spoil it.
    """
    return path.as_uri() + "?vfs=multiwriter&mw_mp=1" + ("&mode=rw" if created else "")


def reading(path: Path, *, timeout: float = _BUSY_TIMEOUT_MS / 1000) -> sqlite3.Connection:
    """A connection to read a database the program writes, through multiwriter (DAT-11).

    While any process has the database open, commits may still be in multiwriter's log next to
    the file; plain SQLite would read an older state. The file is never created (`mode=rw`):
    callers check that it exists. Close it after use.

    Raises:
        sqlite3.Error: SQLite cannot open it.
        ConfigError: The extension is missing or does not load.
    """
    database_engine.load()
    with database_engine.opening(path):
        return sqlite3.connect(uri(path, created=True), uri=True, timeout=timeout)


def read_only_uri(path: Path) -> str:
    """The URI of a database the program only reads, plain SQLite: the reference database."""
    return path.as_uri() + "?mode=ro&immutable=1"


def check_sidecars(path: Path) -> None:
    """Refuses to create a database next to multiwriter's files of an earlier one.

    multiwriter keeps commits in `<db>-mw*` until it folds them into the file; for a missing file
    those belong to a database that is gone, and a new file with them would be spoilt.

    Raises:
        DatabaseError: The file is missing and such files are there.
    """
    if path.exists():
        return
    stray = sorted(found.name for found in path.parent.glob(path.name + _SIDECARS))
    if stray:
        raise DatabaseError("database_stray_files", file=str(path), files=", ".join(stray))


class Database:
    """One SQLite database file, for raw SQL without Django.

    Args:
        path: The database file.
        locks: The folder of lock files; migrations of processes sharing the volume run one at a
            time (`migration_lock`).
        reference: The reference database, attached read-only as `reference` (DAT-03).
        plain: Plain SQLite, read-only and without multiwriter, for a database the program only
            reads, such as the reference database; otherwise through multiwriter.
        waits: Counts the write transactions, their time to commit and their lost tries, for
            `/metrics` (LOG-13); `None` counts nothing.
    """

    def __init__(
        self,
        path: Path,
        locks: Path,
        *,
        reference: Path | None = None,
        plain: bool = False,
        waits: Meter | None = None,
    ) -> None:
        self.path = path
        self._locks = locks
        self._reference = reference
        self._plain = plain
        self._waits = waits
        self._shared = False
        self._opened = False

    @property
    def migration_lock(self) -> Path:
        """The lock file migrations, and loads of shipped information, hold (DAT-15)."""
        return self._locks / f"{self.path.name}.migrate.lock"

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Opens a connection in autocommit mode; use `transactions` to change data.

        Returns:
            A context with the connection, closed afterward.

        Raises:
            DatabaseError: SQLite fails while the block runs, or the extension does not load.
        """
        with self._translated():
            connection = self._open()
            try:
                connection.execute("PRAGMA foreign_keys = ON")
                if not self._plain:
                    connection.execute("PRAGMA journal_mode = WAL")
                    # Every commit on disk when it returns (DAT-14).
                    connection.execute("PRAGMA synchronous = FULL")
                if self._reference is not None:
                    attached = read_only_uri(self._reference)
                    connection.execute("ATTACH DATABASE ? AS reference", (attached,))
                yield connection
            finally:
                connection.close()

    def _open(self) -> sqlite3.Connection:
        timeout = _BUSY_TIMEOUT_MS / 1000
        if self._plain:
            plain = read_only_uri(self.path)
            return sqlite3.connect(plain, uri=True, autocommit=True, timeout=timeout)
        database_engine.load()
        with database_engine.opening(self.path):
            if not self._opened:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                check_sidecars(self.path)
            if not self._shared:  # once per process
                shared_file(self.path)
                self._shared = True
            name = uri(self.path, created=self._opened)
            connection = sqlite3.connect(name, uri=True, autocommit=True, timeout=timeout)
        self._opened = True
        return connection

    def transactions(self, *, measured: bool = True) -> Iterator[Attempt[sqlite3.Connection]]:
        """The tries of one write transaction, until one commits (`attempts`).

        Used as `for attempt in database.transactions(): with attempt as connection: ...`; on
        an error that is no conflict everything is rolled back and the error raised.

        Args:
            measured: Count the transaction for `/metrics` (LOG-13); off for writing the counts.

        Raises:
            DatabaseError: SQLite fails while the block runs.
            DatabaseBusyError: The transaction lost for `RETRY_SECONDS`.
        """
        counted = measured and self._waits is not None
        yield from attempts(
            lambda: self._transaction(counted=counted),
            self.path,
            retried=self._retried if counted else None,
        )

    @contextmanager
    def _transaction(self, *, counted: bool) -> Iterator[sqlite3.Connection]:
        with self.connect() as connection:
            # Deferred: multiwriter has no lock for one writer; a conflict shows at the commit.
            begun = time.monotonic()
            connection.execute("BEGIN")
            try:
                yield connection
            except BaseException:
                # Some errors, a full disk for example, end the transaction already.
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
            try:
                connection.execute("COMMIT")
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
            if counted:
                self._count("sqlite_commit", (time.monotonic() - begun) * 1000)

    def _retried(self, ms: float) -> None:
        self._count("sqlite_retry", ms)

    def _count(self, name: str, ms: float) -> None:
        if self._waits is not None and measured():
            self._waits.add(name, labels(database=self.path.stem), ms)

    def optimize(self) -> None:
        """Brings SQLite's statistics up to date (`PRAGMA optimize`, DAT-14).

        The warm connections of Django never do it themselves; the worker process calls it at
        intervals. A database that does not exist yet is left alone.

        Raises:
            DatabaseError: SQLite fails, also after running it again for `RETRY_SECONDS`.
        """
        if self._plain or not self.path.exists():
            return
        with self.connect() as connection:
            # `main` only: the attached reference database is read-only.
            run_again(lambda: connection.execute("PRAGMA main.optimize"), self.path)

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
            return int(connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0])  # noqa: S608 - names quoted by `_identifier`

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
    could read it but not write, and the files next to it get the same mode (multiwriter makes
    its own, also those in `/dev/shm/aquarium`, with the mode of the database). A new file is
    created empty with 0660 instead, which SQLite takes as an empty database; files of this user
    from an older version get 0660. Also for Django's database.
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
    for file in (path, *path.parent.glob(path.name + "-*")):
        try:
            info = file.stat()
            if info.st_uid == os.geteuid() and info.st_mode & 0o060 != 0o060:  # noqa: PLR2004 - the group's read and write bits
                file.chmod(stat.S_IMODE(info.st_mode) | 0o060)
        except OSError:
            continue


def _identifier(name: str) -> str:
    """Quotes a table or schema name; names never come from user input, quoting keeps SQL valid."""
    return '"' + name.replace('"', '""') + '"'


def dump_tables(
    database: Database,
    targets: Sequence[tuple[str, ConfigFiles]],
    leave_out: frozenset[str] = frozenset(),
) -> dict[tuple[str, str], int]:
    """Writes every table as `<table>.csv`, sorted by primary key (DAT-09, FMT-08).

    All tables are read in one read transaction, so that they show the same moment, also while
    a job writes.

    Args:
        database: The database.
        targets: Per schema, `main` or the attached `reference`, the writer of the folder its
            files go to; files of the same name are replaced.
        leave_out: Tables not written, such as Django's record of its migrations.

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
                if t not in leave_out
            ]
            for schema, folder, table in pairs:
                counts[schema, table] = _dump_table(connection, schema, table, folder)
        finally:
            connection.execute("ROLLBACK")
    return counts


def _dump_table(
    connection: sqlite3.Connection, schema: str, table: str, folder: ConfigFiles
) -> int:
    """Writes one table as `<table>.csv` into the folder; returns its number of rows."""
    cursor = _sorted_rows(connection, table, schema)
    header = [str(column[0]) for column in cursor.description]
    with folder.writing(f"{table}.csv") as file:
        return write_csv(file, header, cursor)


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
    return connection.execute(f"SELECT * FROM {name} ORDER BY {order}")  # noqa: S608 - names quoted by `_identifier`
