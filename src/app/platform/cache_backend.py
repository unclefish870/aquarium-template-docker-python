"""Django's backend of the cache every process of the container shares (DAT-18).

Django's cache `default`: the web workers, the worker process, every command and `mcp` keep the
sessions (`cached_db`, platform/sessions.py) and the counts of the API calls (UI-18) and of the
MCP registrations here. The shards are platform/cache_shards.py; the check at every start and the
emptying at the start of `serve` platform/cache_store.py.

The program works with this cache or not at all, also while it runs:

- a locked shard is waited for, reading and writing alike (`retry=True`), so a busy cache is
  slow, never empty, and no write is dropped (diskcache's `FanoutCache` would drop it); a wait of
  at least `WAIT_SECONDS` is counted for `/metrics` (`cache_wait`);
- any other failure fails the request or the command (`CacheError`), never a silent miss;
- a row the program never wrote is refused, removed and logged, and the value is built anew from
  the database, as after any miss.
"""

import logging
import sqlite3
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from diskcache.core import Timeout
from diskcache.djangocache import DjangoCache
from django.core.cache.backends.base import DEFAULT_TIMEOUT, BaseCache

from app.kernel.events import Event
from app.platform.cache_disk import UnsafeEntry
from app.platform.cache_shards import Shards, shards_of
from app.platform.cache_store import COUNT, WAIT_SECONDS, CacheError
from app.platform.meter import Meter, labels

logger = logging.getLogger(__name__)

# SQLite's codes for a lock another connection holds.
_BUSY = {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}
# How often a count is tried again when its entry went between `add` and `incr`.
_COUNT_TRIES = 3


class SharedCache(DjangoCache):  # type: ignore[misc]  # diskcache brings no types
    """Django's backend for the shared cache: diskcache's, waiting and failing as above.

    diskcache's `cache`, `deque`, `index`, `memoize`, `read` and `pop` are not offered: they
    could bring another `Disk` or file handles.

    Args:
        location: The folder.
        params: Django's parameters; `OPTIONS` may give the `meter` that counts the waits.
    """

    def __init__(self, location: str, params: dict[str, Any]) -> None:
        BaseCache.__init__(self, params)  # diskcache's own would open its FanoutCache
        self.folder = Path(location)
        self._meter: Meter | None = params.get("OPTIONS", {}).get("meter")
        self._cache = self._run("open", lambda: shards_of(self.folder))

    def get(self, key: str, default: Any = None, version: int | None = None) -> Any:
        """The value, or `default` when there is none or it expired."""
        name = self.make_key(key, version=version)
        shard = self._current().of(name, count=key.startswith(COUNT))
        try:
            return self._run("get", lambda: shard.get(name, default, retry=True))
        except UnsafeEntry as refused:
            self._run("delete", lambda: shard.delete(name, retry=True))
            logger.warning(
                Event.CACHE_ENTRY_REFUSED, extra={"file": str(self.folder), "detail": str(refused)}
            )
            return default

    def set(
        self, key: str, value: Any, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None
    ) -> None:
        """Stores the value, replacing one there is."""
        name = self.make_key(key, version=version)
        expire = self.get_backend_timeout(timeout)
        shard = self._current().of(name, count=key.startswith(COUNT))
        self._run("set", lambda: shard.set(name, value, expire, retry=True))

    def add(
        self, key: str, value: Any, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None
    ) -> bool:
        """Stores the value only when there is none; whether it did, atomic over every process."""
        name = self.make_key(key, version=version)
        expire = self.get_backend_timeout(timeout)
        shard = self._current().of(name, count=key.startswith(COUNT))
        return bool(self._run("add", lambda: shard.add(name, value, expire, retry=True)))

    def touch(self, key: str, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None) -> bool:
        """Gives the entry a new expiry; whether there was one."""
        name = self.make_key(key, version=version)
        expire = self.get_backend_timeout(timeout)
        shard = self._current().of(name, count=key.startswith(COUNT))
        return bool(self._run("touch", lambda: shard.touch(name, expire, retry=True)))

    def delete(self, key: str, version: int | None = None) -> bool:
        """Removes the entry; whether there was one."""
        name = self.make_key(key, version=version)
        shard = self._current().of(name, count=key.startswith(COUNT))
        return bool(self._run("delete", lambda: shard.delete(name, retry=True)))

    def incr(self, key: str, delta: int = 1, version: int | None = None) -> int:
        """Adds to a number and returns the sum, atomic over every process.

        Raises:
            ValueError: There is no such entry, as Django's backends say.
        """
        name = self.make_key(key, version=version)
        shard = self._current().of(name, count=key.startswith(COUNT))
        try:
            return int(self._run("incr", lambda: shard.incr(name, delta, None, retry=True)))
        except KeyError:
            raise ValueError(f"Key '{key}' not found.") from None

    def decr(self, key: str, delta: int = 1, version: int | None = None) -> int:
        """Takes from a number and returns the rest, atomic over every process.

        Raises:
            ValueError: There is no such entry.
        """
        return self.incr(key, -delta, version)

    def has_key(self, key: str, version: int | None = None) -> bool:
        """Whether there is an entry that has not expired."""
        name = self.make_key(key, version=version)
        shard = self._current().of(name, count=key.startswith(COUNT))
        return bool(self._run("has_key", lambda: name in shard))

    def clear(self) -> None:
        """Removes every entry."""
        for shard in self._current().every:
            self._run("clear", partial(shard.clear, retry=True))

    def close(self, **_kwargs: Any) -> None:
        """Django closes caches after each request; the connections stay for the thread.

        They close when their thread ends or the shards go (`_Held`).
        """

    def _current(self) -> Shards:
        """The open shards; those of the files `empty` removed are opened anew."""
        if self._cache.gone:
            self._cache = self._run("open", lambda: shards_of(self.folder))
        return self._cache

    def _run[T](self, operation: str, call: Callable[[], T]) -> T:
        """The call's result; waits while a shard is locked, fails on anything else.

        Raises:
            CacheError: SQLite or the file system failed.
        """
        begun = time.monotonic()
        while True:
            try:
                result = call()
            except sqlite3.OperationalError as error:
                if getattr(error, "sqlite_errorcode", 0) & 0xFF in _BUSY:
                    continue  # another process writes: wait, as `retry=True` does
                raise self._failed(error) from error
            except (sqlite3.Error, OSError, Timeout) as error:
                raise self._failed(error) from error
            break
        waited = time.monotonic() - begun
        # Opening sets the shards up, which takes its time without waiting on anyone.
        if operation != "open" and waited >= WAIT_SECONDS and self._meter is not None:
            self._meter.add("cache_wait", labels(operation=operation), waited * 1000)
        return result

    def _failed(self, error: Exception) -> CacheError:
        detail = str(error) or type(error).__name__
        logger.error(Event.CACHE_FAILED, extra={"file": str(self.folder), "detail": detail})
        return CacheError("cache_failed", folder=str(self.folder), detail=detail)


def counted(key: str, seconds: int, first: Callable[[], int] = lambda: 0) -> int:
    """Counts one up in the shared cache and returns the sum, atomic over every process.

    Args:
        key: The count's name, starting with `COUNT`: in the shards that never drop an entry.
        seconds: How long a new count is kept.
        first: What a count the cache does not hold yet starts from, such as a saved one.

    Returns:
        The sum with this one.

    Raises:
        CacheError: The cache failed, or the count went again and again before it was counted.
    """
    from django.core.cache import caches  # noqa: PLC0415 - Django is set up

    if not key.startswith(COUNT):
        raise ValueError(f"a count's key starts with {COUNT!r}: {key}")
    cache = caches["default"]
    for _ in range(_COUNT_TRIES):
        if cache.add(key, 0, seconds) and (start := first()):
            cache.incr(key, start)
        try:
            return int(cache.incr(key))
        except ValueError:  # it expired or made room between `add` and `incr`: once more
            continue
    folder = str(getattr(cache, "folder", "default"))
    raise CacheError("cache_failed", folder=folder, detail=f"{key} could not be counted")
