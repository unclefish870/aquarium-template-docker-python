"""Django's SQLite backend with the program's rules (DAT-11, DAT-14, LOG-13).

- Every connection gets the program's pragmas: WAL, `synchronous=FULL`, foreign keys, a page cache
  of 2 MiB, a memory map of 256 MiB (its pages are shared by every process), temporary tables in
  memory.
- Every `atomic()` starts with `BEGIN IMMEDIATE`: one writer at a time, and the next one waits up
  to 30 seconds instead of failing.
- A connection stays open for its thread (`CONN_MAX_AGE=None`), so that SQLite's cache stays warm;
  each thread closes its own when it ends (kernel/threads.py).
- Identity guard: a restore replaces the database file. A connection remembers the device and
  inode of the file it opened; before it is used outside a transaction, and in
  `close_if_unusable_or_obsolete()`, a different file closes it, and the next use connects to the
  new one. So no thread writes into the replaced file. While the file is missing, for the moment
  of the switch, the connection stays; and a file this process opened once is never created anew
  (`mode=rw`): an empty database with a write-ahead log of its own beside the restored file would
  spoil it.
- The wait for the write lock is counted for `/metrics` as `sqlite_wait` (LOG-13), unless the
  block runs `unmeasured()`.

`OPTIONS` takes `waits`, the process's `Meter` (`None` counts nothing), and `read_only` for a
database the program only reads, such as the reference database: opened with `mode=ro`, without
the pragmas that write.
"""

import sqlite3
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from django.db.backends.sqlite3 import base

from app.platform.database import shared_file
from app.platform.meter import Meter, labels, measured

# The pragmas of a database the program reads only.
READING = (
    "PRAGMA cache_size = -2048",
    "PRAGMA mmap_size = 268435456",
    "PRAGMA temp_store = MEMORY",
)
PRAGMAS = (
    "PRAGMA journal_mode = WAL",
    # Little is written; safety before speed (DAT-14).
    "PRAGMA synchronous = FULL",
    *READING,
)
# How long a connection waits for another writer before it gives up (DAT-11).
BUSY_TIMEOUT_SECONDS = 30.0
# The database files this process has opened; they are never created anew.
_OPENED: set[str] = set()

type Identity = tuple[int, int] | None
"""Device and inode of a database file; `None` when it cannot be read."""


def forget(path: Path) -> None:
    """Lets this process create the file anew, for the migration after a restore (BAK-04).

    A backup made before the first start holds no database.
    """
    _OPENED.discard(str(path))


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


class DatabaseWrapper(base.DatabaseWrapper):
    """One thread's connection to one of the program's databases."""

    _waits: Meter | None = None
    _identity: Identity = None
    _read_only = False

    def get_connection_params(self) -> dict[str, Any]:
        """Django's parameters, with the program's timeout and `BEGIN IMMEDIATE`."""
        params: dict[str, Any] = super().get_connection_params()
        self._waits = params.pop("waits", None)
        self._read_only = bool(params.pop("read_only", False))
        params.setdefault("timeout", BUSY_TIMEOUT_SECONDS)
        self.transaction_mode = "IMMEDIATE"
        return params

    def get_new_connection(self, conn_params: dict[str, Any]) -> Any:
        """Opens the file with the program's pragmas and remembers which file it is."""
        path = Path(self.settings_dict["NAME"])
        if self._read_only:
            conn_params = {**conn_params, "database": f"{path.as_uri()}?mode=ro"}
        elif str(path) in _OPENED:
            conn_params = {**conn_params, "database": f"{path.as_uri()}?mode=rw"}
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            shared_file(path)  # any user ID of group 0 writes it (CTR-13)
        opened: list[sqlite3.Connection] = []
        try:
            connection = super().get_new_connection({**conn_params, "factory": _keeping(opened)})
            _OPENED.add(str(path))
            for pragma in READING if self._read_only else PRAGMAS:
                connection.execute(pragma)
        except BaseException:
            # Django's own pragmas fail on a file that is no database, and leave it open.
            for unfinished in opened:
                unfinished.close()
            raise
        self._identity = identity(path)
        return connection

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
        current = identity(Path(self.settings_dict["NAME"]))
        return current is not None and current != self._identity

    def _start_transaction_under_autocommit(self) -> None:
        """`BEGIN IMMEDIATE`, with the wait for the write lock counted (LOG-13)."""
        started = time.monotonic()
        super()._start_transaction_under_autocommit()  # type: ignore[misc]  # not in the stubs
        if self._waits is not None and measured():
            ms = (time.monotonic() - started) * 1000
            stem = Path(self.settings_dict["NAME"]).stem
            self._waits.add("sqlite_wait", labels(database=stem), ms)
