"""Django's backend of Halo 2, the rack cache, which every process of the container shares (DAT-18).

Django's cache `default`: the web workers, the worker process, every command and `mcp` keep the
sessions (`cached_db`, platform/sessions.py) and the counts of the API calls (UI-18) and of the
MCP registrations here. The shards are platform/cache_shards.py; the check at every start and the
emptying at the start of `serve` platform/cache_store.py.

The program works with this cache or not at all, also while it runs:

- a locked shard is waited for, reading and writing alike (`retry=True`), so a busy cache is
  slow, never empty, and no write is dropped (diskcache's `FanoutCache` would drop it); a wait of
  at least `WAIT_SECONDS` is counted for `/metrics` (`cache_wait`);
- any other failure fails the request or the command (`CacheError`), never a silent miss;
- a row the program never wrote is refused, removed, logged and counted (`cache_refused`), and the
  value is built anew from the database, as after any miss.

`get_or_compute` builds a value every process wants once (single flight): one lock per key
(platform/locks.py, `key_held`, in the cache's folder), which the kernel frees when its holder
dies, also after `kill -9`; after the lock it looks again; a process that waits longer than
`COMPUTE_WAIT_SECONDS` builds the value itself. A value with a time is built anew shortly before
it ends, by the first process whose draw says so, while the others still take the old one:
the rule of Vattani, Chierichetti and Lowenstein (2015, "Optimal Probabilistic Cache Stampede
Prevention"), built anew the longer the value took to build and the nearer its end is.

The cache is one participant of the memory regulator, kind `rack` (`RackShare`): each process
counts its hits and misses and gives its open shards each new budget (`cache_shards.resize`); what
the cache holds the watcher measures on the tmpfs itself.
"""

import json
import logging
import math
import random
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from functools import partial
from pathlib import Path

# Any (QUA-02): Django's cache interface takes and returns any value.
from typing import Any

from diskcache.core import Timeout
from diskcache.djangocache import DjangoCache
from django.core.cache.backends.base import DEFAULT_TIMEOUT, BaseCache

from app.kernel.events import Event
from app.platform import cache_shards, locks, memory_share
from app.platform.cache_disk import UnsafeEntry
from app.platform.cache_shards import Shards, shards_of
from app.platform.cache_store import COUNT, WAIT_SECONDS, CacheError
from app.platform.files import parse_json
from app.platform.memory_regulator import RACK
from app.platform.meter import Meter, labels

logger = logging.getLogger(__name__)

# SQLite's codes for a lock another connection holds.
_BUSY = {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}
# How often a count is tried again when its entry went between `add` and `incr`.
_COUNT_TRIES = 3
# How long a process waits for another that builds the same value before it builds it itself.
COMPUTE_WAIT_SECONDS = 5.0
# How early a value is built anew before it ends: 1 is the paper's optimum, more is earlier.
EARLY_BETA = 1.0
# What `get_or_compute` keeps starts with this, so that it never meets an entry `set` wrote.
COMPUTED = "computed:"
# The file of the single flight's locks, in the cache's folder.
LOCK_FILE = "compute.lock"
# The first and the longest pause between two looks while another process builds.
_PAUSES = (0.002, 0.05)
_MISSING = object()


class RackShare(memory_share.Participant):
    """The rack cache as one participant of the memory regulator, kind `rack`.

    It counts this process's hits and misses; what the cache holds, over every process, the
    watcher measures on the tmpfs, so a process reports none.
    """

    def __init__(self) -> None:
        super().__init__(RACK)
        self._lock = threading.Lock()
        self._counts = [0, 0]

    def counted(self, *, hit: bool) -> None:
        """Counts one look into the cache."""
        with self._lock:
            self._counts[0 if hit else 1] += 1

    def current_bytes(self) -> int:
        """None here: the watcher measures the tmpfs."""
        return 0

    def units(self) -> int:
        """None here: one cache for the whole container."""
        return 0

    def hits(self) -> tuple[int, int]:
        """This process's hits and misses."""
        with self._lock:
            return self._counts[0], self._counts[1]

    def set_limit(self, limit: int) -> None:
        """The open shards of this process take the new limit; a smaller one culls at once."""
        cache_shards.resize(limit)

    def shrink(self) -> None:
        """Nothing: diskcache drops entries above the limit on every write."""


SHARE = memory_share.join(RackShare())


class RackCache(DjangoCache):  # type: ignore[misc]  # diskcache brings no types
    """Django's backend for the rack cache: diskcache's, waiting and failing as above.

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
        memory_share.look()
        shard = self._current().of(name, count=key.startswith(COUNT))
        try:
            found = self._run("get", lambda: shard.get(name, _MISSING, retry=True))
        except UnsafeEntry as refused:
            self._run("delete", lambda: shard.delete(name, retry=True))
            logger.warning(
                Event.CACHE_ENTRY_REFUSED, extra={"file": str(self.folder), "detail": str(refused)}
            )
            if self._meter is not None:
                self._meter.add("cache_refused", labels(operation="get"), 0.0)
            SHARE.counted(hit=False)
            return default
        SHARE.counted(hit=found is not _MISSING)
        return default if found is _MISSING else found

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

    def get_or_compute(  # noqa: PLR0913 - Django's arguments, the wait and the rule's factor
        self,
        key: str,
        compute: Callable[[], object],
        timeout: Any = DEFAULT_TIMEOUT,
        version: int | None = None,
        *,
        wait: float = COMPUTE_WAIT_SECONDS,
        beta: float = EARLY_BETA,
    ) -> Any:
        """The value, built by `compute` once for every process when there is none (single flight).

        Args:
            key: Names the value; only `get_or_compute` reads and writes it.
            compute: Builds the value, in a form JSON holds.
            timeout: Seconds until the value ends; `None` keeps it until the cache needs room.
            version: Django's version of the key.
            wait: The longest wait for another process that builds the same value.
            beta: How early a value with a time is built anew (`EARLY_BETA`).

        Returns:
            The value, as JSON gives it back: a tuple built comes back as a list.

        Raises:
            CacheError: The cache failed.
            AdapterError: The lock file failed.
            TypeError: JSON cannot hold the value `compute` returned.
        """
        build = _Build(COMPUTED + key, compute, timeout, version)
        kept = self.get(build.name, version=version)
        if kept is None:
            return self._first(build, wait)
        value, took, ends = kept
        if not _due(took, ends, beta):
            return value
        with self._key_held(build) as mine:
            again = self.get(build.name, version=version) if mine else None
            if not mine or (again is not None and again[2] != ends):
                return value if again is None else again[0]  # another builds or built it
            return self._compute(build)

    def _first(self, build: _Build, wait: float) -> Any:  # Any (QUA-02): JSON
        """A value the cache does not hold: built by whoever gets its lock, the others wait."""
        deadline = time.monotonic() + wait
        pause, longest = _PAUSES
        while True:
            with self._key_held(build) as mine:
                kept = self.get(build.name, version=build.version) if mine else None
                if mine:
                    return self._compute(build) if kept is None else kept[0]
            if time.monotonic() >= deadline:
                return self._compute(build)  # it takes too long: build it here as well
            time.sleep(pause)
            pause = min(pause * 2, longest)
            kept = self.get(build.name, version=build.version)
            if kept is not None:
                return kept[0]

    def _compute(self, build: _Build) -> Any:  # Any (QUA-02): whatever JSON holds
        """Builds the value and keeps it with how long it took and when it ends (wall clock)."""
        begun = time.monotonic()
        value = build.compute()
        took = time.monotonic() - begun
        seconds = self.get_backend_timeout(build.timeout)
        ends = None if seconds is None else time.time() + seconds
        self.set(build.name, [value, took, ends], build.timeout, build.version)
        return parse_json(json.dumps(value, allow_nan=False))  # as a look in the cache gives it

    def _key_held(self, build: _Build) -> AbstractContextManager[bool]:
        """The lock of one value being built (`locks.key_held`)."""
        name = self.make_key(build.name, version=build.version)
        return locks.key_held(self.folder / LOCK_FILE, name)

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


@dataclass(frozen=True, slots=True)
class _Build:
    """A value `get_or_compute` builds: its entry, how to build it, Django's time and version."""

    name: str
    compute: Callable[[], object]
    timeout: Any
    version: int | None


def _due(took: float, ends: float | None, beta: float) -> bool:
    """Whether a value is to be built anew before it ends (Vattani et al. 2015, "XFetch").

    A value that took `took` seconds to build is built anew when `took · beta · -ln(u)`, with
    `u` drawn evenly from (0, 1], reaches the seconds it has left: rarely while its end is far,
    surely once it is near, the earlier the longer it takes.
    """
    if ends is None:
        return False
    draw = 1.0 - random.random()  # noqa: S311 - a draw for timing, not for security
    return -took * beta * math.log(draw) >= ends - time.time()


def counted(key: str, seconds: int, first: Callable[[], int] = lambda: 0) -> int:
    """Counts one up in the rack cache and returns the sum, atomic over every process.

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
