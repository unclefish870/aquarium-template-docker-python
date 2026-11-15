"""The cache every process of the container shares (DAT-18): a SQLite file in memory, under `/tmp`.

Django's cache `default`. The web workers, the worker process and the CLI in the same container
see the same entries: the sessions (`cached_db`, platform/sessions.py) and the counts of the API
calls (UI-18). `/tmp` is a `tmpfs` with a size limit (compose.yaml), so the file lives in memory;
nothing is synced to a disk (`synchronous=OFF`), and every start of the container begins with an
empty one.

Adding and counting are atomic over every process: `add` and `incr` are each one statement
(`INSERT … ON CONFLICT … RETURNING`). A value is kept as a number when it is an `int`, so that
`incr` counts in SQLite itself; anything else as JSON, never pickled: a file can be replaced
(SEC-04). So only values JSON can hold are cached, such as Django's sessions.

The file never grows beyond `MAX_BYTES` (`max_page_count`): when it is full, the entries that
expire first make room. A missing entry is never an error: a cache that cannot be read or written
answers as an empty one, and logs the error once per process.
"""

import json
import logging
import os
import random
import sqlite3
import threading
import time
import weakref
from pathlib import Path
from typing import Any

from django.core.cache.backends.base import DEFAULT_TIMEOUT, BaseCache

from app.kernel.events import Event
from app.platform.database import shared_file
from app.platform.files import parse_json

logger = logging.getLogger(__name__)

# The size of the file, unless OPTIONS gives `MAX_BYTES`.
MAX_BYTES = 32 * 1024 * 1024
# How long a writer waits for another one; the cache is never worth a longer wait.
_TIMEOUT_SECONDS = 5.0
# One write in so many first removes the expired entries.
_CULL_EVERY = 100
_FULL = "full"
# The processes that logged a failure already: once is enough.
_REPORTED: set[int] = set()
# Connections a forked child inherited (`_close`).
_INHERITED: list[sqlite3.Connection] = []


class SharedCache(BaseCache):
    """Django's cache backend for the shared SQLite file.

    Args:
        location: The file.
        params: Django's parameters; `OPTIONS` may give `MAX_BYTES`.
    """

    def __init__(self, location: str, params: dict[str, Any]) -> None:
        super().__init__(params)
        self.path = Path(location)
        self._max_bytes = int(params.get("OPTIONS", {}).get("MAX_BYTES", MAX_BYTES))
        self._local = threading.local()

    def validate_key(self, key: str) -> None:
        """Takes any key: SQLite stores it as a parameter, memcached's rules do not apply.

        Keys hold names users chose, such as a role's; Django would warn about each.
        """

    def get(self, key: str, default: Any = None, version: int | None = None) -> Any:
        """The value, or `default` when there is none or it expired."""
        name = self.make_and_validate_key(key, version)
        row = self._run(
            "SELECT value FROM cache WHERE key = ? AND (expires IS NULL OR expires > ?)",
            (name, time.time()),
        )
        return default if row is None else _decoded(row[0])

    def set(
        self, key: str, value: Any, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None
    ) -> None:
        """Stores the value, replacing one there is."""
        name = self.make_and_validate_key(key, version)
        self._write(
            "INSERT INTO cache (key, value, expires) VALUES (?, ?, ?) ON CONFLICT (key) DO UPDATE"
            " SET value = excluded.value, expires = excluded.expires RETURNING 1",
            (name, _encoded(value), self.get_backend_timeout(timeout)),
        )

    def add(
        self, key: str, value: Any, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None
    ) -> bool:
        """Stores the value only when there is none; whether it did, in one statement."""
        name = self.make_and_validate_key(key, version)
        row = self._write(
            "INSERT INTO cache (key, value, expires) VALUES (?, ?, ?) ON CONFLICT (key) DO UPDATE"
            " SET value = excluded.value, expires = excluded.expires"
            " WHERE cache.expires IS NOT NULL AND cache.expires <= ? RETURNING 1",
            (name, _encoded(value), self.get_backend_timeout(timeout), time.time()),
        )
        return row is not None

    def incr(self, key: str, delta: int = 1, version: int | None = None) -> int:
        """Adds to a number in one statement and returns the sum.

        Raises:
            ValueError: There is no such number, as Django's backends say.
        """
        name = self.make_and_validate_key(key, version)
        row = self._write(
            "UPDATE cache SET value = value + ? WHERE key = ? AND typeof(value) = 'integer'"
            " AND (expires IS NULL OR expires > ?) RETURNING value",
            (delta, name, time.time()),
        )
        if row is None:
            raise ValueError(f"Key '{key}' not found.")
        return int(row[0])

    def touch(self, key: str, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None) -> bool:
        """Gives the entry a new expiry; whether there was one."""
        name = self.make_and_validate_key(key, version)
        row = self._write(
            "UPDATE cache SET expires = ? WHERE key = ? AND (expires IS NULL OR expires > ?)"
            " RETURNING 1",
            (self.get_backend_timeout(timeout), name, time.time()),
        )
        return row is not None

    def delete(self, key: str, version: int | None = None) -> bool:
        """Removes the entry; whether there was one."""
        name = self.make_and_validate_key(key, version)
        return self._write("DELETE FROM cache WHERE key = ? RETURNING 1", (name,)) is not None

    def has_key(self, key: str, version: int | None = None) -> bool:
        """Whether there is an entry that has not expired."""
        name = self.make_and_validate_key(key, version)
        row = self._run(
            "SELECT 1 FROM cache WHERE key = ? AND (expires IS NULL OR expires > ?)",
            (name, time.time()),
        )
        return row is not None

    def clear(self) -> None:
        """Removes every entry."""
        self._write("DELETE FROM cache", ())

    def close(self, **_kwargs: Any) -> None:
        """Django closes caches after each request; the connection stays for the thread.

        It closes when its thread ends or the cache object goes (`_Held`).
        """

    def _write(self, sql: str, parameters: tuple[object, ...]) -> tuple[Any, ...] | None:
        if random.random() < 1 / _CULL_EVERY:  # noqa: S311 - not for security
            self._run("DELETE FROM cache WHERE expires <= ?", (time.time(),))
        row = self._run(sql, parameters)
        if row is _FULL:
            self._make_room()
            row = self._run(sql, parameters)
        return None if row is _FULL else row

    def _make_room(self) -> None:
        """Removes the expired entries and half of the rest, those that expire first."""
        self._run("DELETE FROM cache WHERE expires <= ?", (time.time(),))
        self._run(
            "DELETE FROM cache WHERE key IN (SELECT key FROM cache ORDER BY expires IS NULL,"
            " expires LIMIT (SELECT count(*) / 2 + 1 FROM cache))",
            (),
        )

    def _run(self, sql: str, parameters: tuple[object, ...]) -> Any:
        """The first row of the statement, `None` without one; `_FULL` when the file is full."""
        try:
            connection = self._connection()
            rows = connection.execute(sql, parameters).fetchall()
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_FULL:
                return _FULL
            self._failed(error)
            return None
        except sqlite3.Error as error:
            self._failed(error)
            return None
        return rows[0] if rows else None

    def _connection(self) -> sqlite3.Connection:
        """This thread's connection; a new one in a forked process or when the file was removed."""
        held: _Held | None = getattr(self._local, "held", None)
        if held is not None:
            if held.pid == os.getpid() and self.path.exists():
                return held.connection
            self._local.held = None
            held.release()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        shared_file(self.path)  # any user ID of group 0 writes it (CTR-13)
        # Only this thread uses it; another one may close it, once its own thread has ended.
        connection = sqlite3.connect(
            self.path, timeout=_TIMEOUT_SECONDS, isolation_level=None, check_same_thread=False
        )
        try:
            page = int(connection.execute("PRAGMA page_size").fetchone()[0])
            for pragma in (
                "PRAGMA journal_mode = WAL",
                "PRAGMA synchronous = OFF",
                f"PRAGMA max_page_count = {max(self._max_bytes // page, 16)}",
                "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value ANY NOT NULL,"
                " expires REAL) WITHOUT ROWID",
                "CREATE INDEX IF NOT EXISTS cache_expires ON cache (expires)",
            ):
                connection.execute(pragma)
        except BaseException:
            connection.close()
            raise
        self._local.held = _Held(connection)
        return connection

    def _failed(self, error: sqlite3.Error) -> None:
        if os.getpid() not in _REPORTED:
            _REPORTED.add(os.getpid())
            logger.warning(Event.CACHE_FAILED, extra={"file": str(self.path), "detail": str(error)})


class _Held:
    """One thread's connection, closed when the thread ends or the cache object goes.

    Both drop the thread's local values, and with them this object; `release` closes it earlier.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.pid = os.getpid()
        self.release = weakref.finalize(self, _close, connection, self.pid)


def _close(connection: sqlite3.Connection, pid: int) -> None:
    """Closes the connection in the process that opened it.

    A forked child neither uses nor closes what it inherited: SQLite forbids it, and closing could
    remove the parent's write-ahead log. Kept, so that it is never collected either.
    """
    if os.getpid() == pid:
        connection.close()
    else:
        _INHERITED.append(connection)


def _encoded(value: object) -> object:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _decoded(stored: object) -> object:
    if isinstance(stored, str):
        return parse_json(stored)
    return stored


def remove(path: Path) -> None:
    """Removes the file, for a fresh start: before the first process of the container uses it."""
    for file in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        file.unlink(missing_ok=True)
