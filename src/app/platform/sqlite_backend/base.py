"""Django's SQLite backend with the program's rules (DAT-11, DAT-14, LOG-13).

- Every database the program writes is opened through sqlite-multiwriter
  (platform/multiwriter.py), so that the web workers, their threads, the jobs and the command line
  write it at the same time. The extension is loaded once per process, before the first
  connection.
- Every `atomic()` starts with a plain, deferred `BEGIN`: there is no lock for one writer. A
  transaction that loses against another commit fails with `SQLITE_BUSY_SNAPSHOT`; the outermost
  `atomic()` runs inside `app.platform.orm.retrying()`, which runs it again whole. A statement
  outside a transaction is a transaction of its own and is run again here
  (`database.run_again`).
- Every connection gets the program's pragmas: WAL, `synchronous=FULL`, foreign keys, a page
  cache sized against the container's memory (`page_cache_kib`), temporary tables in memory.
  There is no `auto_vacuum` (multiwriter cannot do it), no `page_size` (multiwriter ignores it on
  a new file) and no memory map (multiwriter reads the pages through its own store; `mmap_size`
  stays 0). The reference database, read through plain SQLite, has a memory map of 256 MiB, its
  pages shared by every process.
- No `AUTOINCREMENT`: every insert would write the same row of `sqlite_sequence`, and all
  writers would conflict on it. A key still grows with each insert, in the order of the commits;
  what removes old rows never removes the newest one, so that no ID comes back.
- A connection stays open for its thread (`CONN_MAX_AGE=None`), so that SQLite's cache stays warm;
  each thread closes its own when it ends (kernel/threads.py).
- Identity guard: a restore replaces the database file. A connection remembers the device and
  inode of the file it opened; before it is used outside a transaction, and in
  `close_if_unusable_or_obsolete()`, a different file closes it, and the next use connects to the
  new one. Before the switch, the restore closes the idle connection of every thread of its
  process (`release_everywhere`): multiwriter shares one state per file between all connections
  of a process, and the switch waits until no connection holds it. While the file is missing,
  for the moment of the switch, the connection stays; a file this process opened once is never
  created anew (`mode=rw`), and a new one is never made next to multiwriter's files of an
  earlier one (`database.check_sidecars`).
- Write transactions are counted for `/metrics` as `sqlite_commit` (from `BEGIN` to the commit)
  and `sqlite_retry` (each lost try, with what it cost), unless the block runs `unmeasured()`
  (LOG-13).

`OPTIONS` takes `waits`, the process's `Meter` (`None` counts nothing); `read_only` for a
database the program only reads, such as the reference database: plain SQLite, `mode=ro` and
`immutable=1`, without the pragmas that write; and `plain` for one a build writes alone, the new
reference database: plain SQLite without multiwriter.
"""

import sqlite3
import time
import weakref
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

from django.db.backends.sqlite3 import base

from app.platform import multiwriter
from app.platform.capacity import read_memory
from app.platform.database import (
    check_sidecars,
    read_only_uri,
    run_again,
    shared_file,
    uri,
)
from app.platform.meter import Meter, labels, measured

# The pragmas of every connection, after its page cache (`pragmas`).
EVERY = ("PRAGMA temp_store = MEMORY",)
# Of a database the program reads only, through plain SQLite.
READING = ("PRAGMA mmap_size = 268435456",)
# Of one the program writes, through multiwriter.
WRITING = (
    "PRAGMA journal_mode = WAL",
    # Every commit on disk when it returns (DAT-14).
    "PRAGMA synchronous = FULL",
)
# How long a connection waits for a lock of SQLite, such as a schema change, before it fails.
BUSY_TIMEOUT_SECONDS = 30.0
# The page cache of one connection: at most this much, at least `PAGE_CACHE_MIN_KIB` ...
PAGE_CACHE_MAX_KIB = 64 * 1024
PAGE_CACHE_MIN_KIB = 2 * 1024
# ... and together no more than this share of the container's memory, over every connection:
PAGE_CACHE_SHARE = 0.25
# two databases for each thread of every web worker (platform/capacity.py), twice: the thread's
# connections for changes beside Django's (platform/change_connections.py); and some for the jobs.
CONNECTIONS = 2 * 2 * 4 * 32 + 16
# The database files this process has opened; they are never created anew.
_OPENED: set[str] = set()
# Every connection wrapper of this process, in any thread, for `release_everywhere`.
_WRAPPERS: weakref.WeakSet[DatabaseWrapper] = weakref.WeakSet()
# The identity a released connection gets: no file has it, so the guard connects anew.
_RELEASED: tuple[int, int] = (-1, -1)

type Identity = tuple[int, int] | None
"""Device and inode of a database file; `None` when it cannot be read."""


def forget(path: Path) -> None:
    """Lets this process create the file anew, for the migration after a restore (BAK-04).

    A backup made before the first start holds no database.
    """
    _OPENED.discard(str(path))


def release_everywhere() -> int:
    """Closes the connection of every wrapper of this process outside a transaction (BAK-04).

    For the switch of a restore: the threads they belong to rest meanwhile (maintenance), and
    each connects anew at its next use, as its identity no longer fits any file. One inside a
    transaction is left alone; the switch tries again until it ended.

    Returns:
        How many connections stay open, those inside a transaction.
    """
    left = 0
    for wrapper in list(_WRAPPERS):
        raw = wrapper.connection
        if raw is None or wrapper.plain:
            continue
        if wrapper.in_atomic_block:
            left += 1
            continue
        wrapper._identity = _RELEASED
        raw.close()
    return left


def page_cache_kib(memory_limit: int | None, connections: int = CONNECTIONS) -> int:
    """The page cache of one connection in KiB, so that all of them fit the container (DAT-14).

    Args:
        memory_limit: The container's memory in bytes; `None` when it cannot be read.
        connections: How many connections the program may hold at once.
    """
    if memory_limit is None:
        return PAGE_CACHE_MIN_KIB
    share = int(memory_limit * PAGE_CACHE_SHARE / connections / 1024)
    return max(PAGE_CACHE_MIN_KIB, min(PAGE_CACHE_MAX_KIB, share))


@cache
def _page_cache_kib() -> int:
    """`page_cache_kib` of this container, read once per process."""
    memory = read_memory()
    return page_cache_kib(None if memory is None else memory.limit)


def pragmas(*, writing: bool) -> tuple[str, ...]:
    """The pragmas of a new connection; `writing` for a database the program writes."""
    cache_size = f"PRAGMA cache_size = -{_page_cache_kib()}"
    return (*WRITING, cache_size, *EVERY) if writing else (cache_size, *EVERY, *READING)


def _keeping(opened: list[sqlite3.Connection]) -> Callable[..., sqlite3.Connection]:
    """`sqlite3.connect`'s factory: the connection, also kept in `opened`, to close on an error."""

    def factory(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        connection = sqlite3.Connection(*args, **kwargs)
        opened.append(connection)
        return connection

    return factory


def identity(path: Path) -> Identity:
    """The device and inode of the file; `None` when it is missing."""
    try:
        info = path.stat()
    except OSError:
        return None
    return info.st_dev, info.st_ino


class Cursor(base.SQLiteCursorWrapper):
    """Django's cursor; a statement outside a transaction is run again after a conflict.

    Only `execute`: `executemany` commits row by row outside a transaction, so running it again
    would add the rows before the conflict twice. Django runs it inside `atomic()`.
    """

    wrapper: DatabaseWrapper

    def execute(self, query: str, params: Any = None) -> Any:
        """Runs the statement; alone, it is run again until it commits."""
        if self.connection.in_transaction or self.wrapper.plain:
            return super().execute(query, params)
        statement = super().execute
        return run_again(
            lambda: statement(query, params), self.wrapper.file, retried=self.wrapper.retried
        )


class DatabaseWrapper(base.DatabaseWrapper):
    """One thread's connection to one of the program's databases."""

    # No AUTOINCREMENT (module docstring).
    data_types_suffix: dict[str, str] = {}  # noqa: RUF012 - Django's own class attribute

    _waits: Meter | None = None
    _identity: Identity = None
    _read_only = False
    plain = False
    _begun: float | None = None

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _WRAPPERS.add(self)

    @property
    def file(self) -> Path:
        """The database file."""
        return Path(self.settings_dict["NAME"])

    def get_connection_params(self) -> dict[str, Any]:
        """Django's parameters, with the program's options and timeout."""
        params: dict[str, Any] = super().get_connection_params()
        self._waits = params.pop("waits", None)
        self._read_only = bool(params.pop("read_only", False))
        self.plain = self._read_only or bool(params.pop("plain", False))
        params.setdefault("timeout", BUSY_TIMEOUT_SECONDS)
        return params

    def get_new_connection(self, conn_params: dict[str, Any]) -> Any:
        """Opens the file with the program's pragmas and remembers which file it is."""
        path = self.file
        if self._read_only:
            conn_params = {**conn_params, "database": read_only_uri(path)}
        elif not self.plain:
            multiwriter.load()
            if str(path) not in _OPENED:
                path.parent.mkdir(parents=True, exist_ok=True)
                check_sidecars(path)
                shared_file(path)  # any user ID of group 0 writes it (CTR-13)
            conn_params = {**conn_params, "database": uri(path, created=str(path) in _OPENED)}
        opened: list[sqlite3.Connection] = []
        try:
            connection = super().get_new_connection({**conn_params, "factory": _keeping(opened)})
            if not self.plain:
                _OPENED.add(str(path))
            for pragma in pragmas(writing=not self.plain):
                connection.execute(pragma)
        except BaseException:
            # Django's own pragmas fail on a file that is no database, and leave it open.
            for unfinished in opened:
                unfinished.close()
            raise
        self._identity = identity(path)
        return connection

    def create_cursor(self, name: str | None = None) -> Any:  # noqa: ARG002 - Django's signature
        """Django's cursor, which runs a statement outside a transaction again (`Cursor`)."""
        cursor = self.connection.cursor(factory=Cursor)
        cursor.wrapper = self
        return cursor

    def ensure_connection(self) -> None:
        """Connects anew when the file was replaced since; never inside a transaction."""
        if self.connection is not None and not self.in_atomic_block and self._replaced():
            self.close()
        super().ensure_connection()

    def close_if_unusable_or_obsolete(self) -> None:
        """The identity guard between two units of work, and Django's own checks."""
        if self.connection is not None and not self.in_atomic_block and self._replaced():
            self.close()
            return
        super().close_if_unusable_or_obsolete()

    def _replaced(self) -> bool:
        """Whether another file is in place now; a missing one is not there yet."""
        current = identity(self.file)
        return current is not None and current != self._identity

    def _start_transaction_under_autocommit(self) -> None:
        """A deferred `BEGIN`; the time to the commit is counted (LOG-13)."""
        self._begun = time.monotonic() if measured() else None
        super()._start_transaction_under_autocommit()  # type: ignore[misc]  # not in the stubs

    def _commit(self) -> None:
        """Commits; a commit that went through is counted with its time since `BEGIN`."""
        super()._commit()  # type: ignore[misc]  # not in the stubs
        begun, self._begun = self._begun, None
        if begun is not None:
            self._count("sqlite_commit", (time.monotonic() - begun) * 1000)

    def _rollback(self) -> None:
        """Rolls back; nothing is counted."""
        self._begun = None
        super()._rollback()  # type: ignore[misc]  # not in the stubs

    def retried(self, ms: float) -> None:
        """Counts one lost try of a transaction or statement and what it cost (LOG-13)."""
        if measured():
            self._count("sqlite_retry", ms)

    def _count(self, name: str, ms: float) -> None:
        if self._waits is not None:
            self._waits.add(name, labels(database=self.file.stem), ms)
