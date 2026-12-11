"""Django's backend of Halo 1, the blade cache: each process has its own (DAT-18, SEC-04).

Django's cache `blade` (platform/versions.py): what every request needs, kept per process, which
its threads share and no other process reads. cachetools' `TLRUCache` holds it, bounded in bytes:
the least recently used entry goes first, an entry with a time goes when it ends.

Every value is kept as bytes: JSON written by `files.encode_json`, or bytes as they are (such as
a finished response body). So every look returns a copy that the caller may change, the size of an
entry is exact, and nothing is ever pickled, not even inside the process: a tuple comes back as a
list, a model instance must be turned into a row first (`model_row`), and a value JSON cannot
hold is refused with `TypeError`.

cachetools is not thread-safe: one lock per cache guards it. `get_or_compute` builds a missing
value once while the other threads that want the same key wait for it, as cachetools' own
`cached(condition=…)` does, but for at most `WAIT_SECONDS`; after that a waiting thread builds it
itself, so a hanging build never stops the others.

Django makes a backend per thread; the entries, the lock and the keys being built belong to the
cache's `LOCATION`, so all threads share them, as with Django's LocMemCache.

Its size is the memory regulator's (platform/memory_regulator.py, kind `blade`): it starts with the
kind's start and takes each new budget while it runs, dropping the least recently used entries at
once when the budget is smaller (`BladeShare`); a cache whose `OPTIONS` give `MAX_BYTES` keeps
that size.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

# Any (QUA-02): Django's cache interface takes and returns any value.
from typing import Any

from cachetools import TLRUCache
from django.core.cache.backends.base import DEFAULT_TIMEOUT, BaseCache
from django.db.models import Model
from django.utils.encoding import is_protected_type

from app.platform import memory_share
from app.platform.files import decode_json, encode_json
from app.platform.memory_regulator import BLADE

# How long a thread waits for another that builds the same value before it builds it itself.
WAIT_SECONDS = 5.0
# The first byte of a kept value: JSON, or bytes as they are.
_JSON, _BYTES = b"J", b"B"
_NEVER = float("inf")
_MISSING = object()


@dataclass(slots=True, frozen=True)
class _Entry:
    """A kept value: its bytes, when it ends on the monotonic clock, and what it takes."""

    data: bytes
    expires: float
    size: int


class _Entries(TLRUCache[str, _Entry]):
    """cachetools' `TLRUCache`, whose size can change while it holds entries."""

    def resize(self, maxsize: int) -> None:
        """Takes a new size; the least recently used entries go until the rest fits."""
        self._Cache__maxsize = maxsize  # cachetools keeps it private, without a setter
        self.expire()
        while self.currsize > maxsize:
            self.popitem()


@dataclass(slots=True)
class _Store:
    """The entries of one cache, shared by the backends of every thread.

    Attributes:
        given: The size its settings give, `None` for the regulator's.
    """

    entries: _Entries
    given: int | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)
    building: set[str] = field(default_factory=set)
    built: threading.Condition = field(init=False)
    hits: int = 0
    misses: int = 0

    def __post_init__(self) -> None:
        self.built = threading.Condition(self.lock)


_STORES: dict[str, _Store] = {}
_STORES_LOCK = threading.Lock()


def _expires(_key: str, entry: _Entry, _now: float) -> float:
    return entry.expires


def _size(entry: _Entry) -> int:
    return entry.size


def encode(value: object) -> bytes:
    """A value as it is kept: JSON, or bytes as they are.

    Raises:
        TypeError: JSON cannot hold the value, such as a set or a model instance.
    """
    if isinstance(value, bytes):
        return _BYTES + value
    return _JSON + encode_json(value)


def decode(data: bytes) -> Any:  # Any (QUA-02): whatever JSON holds
    """The value of kept bytes, a new copy each time."""
    if data[:1] == _BYTES:
        return data[1:]
    return decode_json(memoryview(data)[1:])


def copy(value: object) -> Any:  # Any (QUA-02): whatever JSON holds
    """The value as the cache returns it, for a value that is not kept (inside a transaction)."""
    return decode(encode(value))


class BladeShare(memory_share.Participant):
    """The process's own caches as one participant of the memory regulator, kind `blade`."""

    def __init__(self) -> None:
        super().__init__(BLADE)

    def current_bytes(self) -> int:
        """The bytes every regulated cache of the process holds."""
        total = 0
        for store in _regulated():
            with store.lock:
                total += int(store.entries.currsize)
        return total

    def units(self) -> int:
        """1 when the process has a regulated cache."""
        return 1 if _regulated() else 0

    def hits(self) -> tuple[int, int]:
        """Hits and misses of every regulated cache."""
        stores = _regulated()
        return sum(s.hits for s in stores), sum(s.misses for s in stores)

    def set_limit(self, limit: int) -> None:
        """Each regulated cache takes the new size, smaller at once."""
        for store in _regulated():
            with store.lock:
                store.entries.resize(limit)

    def shrink(self) -> None:
        """Drops what ended; the size already holds."""
        for store in _regulated():
            with store.lock:
                store.entries.expire()


def _regulated() -> list[_Store]:
    with _STORES_LOCK:
        return [store for store in _STORES.values() if store.given is None]


SHARE = memory_share.join(BladeShare())


class BladeCache(BaseCache):
    """Django's backend for the process's own cache: cachetools, JSON values, bounded in bytes.

    Args:
        location: Names the cache; the backends of every thread with this name share it.
        params: Django's parameters; `OPTIONS` may give `MAX_BYTES`, else the memory regulator
            sizes it.
    """

    def __init__(self, location: str, params: dict[str, Any]) -> None:
        super().__init__(params)
        given = params.get("OPTIONS", {}).get("MAX_BYTES")
        given = None if given is None else int(given)
        with _STORES_LOCK:
            store = _STORES.get(location)
            if store is None or store.given != given:
                limit = memory_share.limit(BLADE) if given is None else given
                store = _Store(_Entries(limit, _expires, time.monotonic, _size), given)
                _STORES[location] = store
        self._store = store

    @property
    def limit(self) -> int:
        """The bytes the entries may take together."""
        return int(self._store.entries.maxsize)

    @property
    def used(self) -> int:
        """The bytes the entries take now."""
        with self._store.lock:
            return int(self._store.entries.currsize)

    def get(self, key: str, default: Any = None, version: int | None = None) -> Any:
        """The value, a copy, or `default` when there is none or it ended."""
        name = self.make_and_validate_key(key, version=version)
        memory_share.look()
        store = self._store
        with store.lock:
            entry = store.entries.get(name)
            store.hits += entry is not None
            store.misses += entry is None
        return default if entry is None else decode(entry.data)

    def set(
        self, key: str, value: Any, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None
    ) -> None:
        """Keeps the value, replacing one there is; a value larger than the cache is not kept.

        Raises:
            TypeError: JSON cannot hold the value.
        """
        name = self.make_and_validate_key(key, version=version)
        entry = self._entry(name, encode(value), timeout)
        with self._store.lock:
            self._put(name, entry)

    def add(
        self, key: str, value: Any, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None
    ) -> bool:
        """Keeps the value only when there is none; whether it did."""
        name = self.make_and_validate_key(key, version=version)
        entry = self._entry(name, encode(value), timeout)
        with self._store.lock:
            if name in self._store.entries:
                return False
            return self._put(name, entry)

    def get_or_compute(
        self,
        key: str,
        compute: Callable[[], object],
        timeout: Any = DEFAULT_TIMEOUT,
        version: int | None = None,
        wait: float = WAIT_SECONDS,
    ) -> Any:  # Any (QUA-02): whatever JSON holds
        """The value, built by `compute` when there is none, once for all threads (single flight).

        A thread that finds another building the same key waits for its value, at most `wait`
        seconds; then it builds the value itself. A build that fails lets the next waiting thread
        build.

        Returns:
            The value, a copy, as `get` returns it: a tuple built comes back as a list.

        Raises:
            TypeError: JSON cannot hold the value `compute` returned.
        """
        name = self.make_and_validate_key(key, version=version)
        memory_share.look()
        store = self._store
        deadline: float | None = None
        mine = False
        with store.lock:
            store.hits += name in store.entries
            store.misses += name not in store.entries
            while (entry := store.entries.get(name)) is None:
                if name not in store.building:
                    store.building.add(name)
                    mine = True
                    break
                now = time.monotonic()
                deadline = now + wait if deadline is None else deadline
                if now >= deadline:
                    break  # the other one takes too long: build it here as well
                store.built.wait(deadline - now)
        if entry is not None:
            return decode(entry.data)
        try:
            data = encode(compute())
            entry = self._entry(name, data, timeout)
            with store.lock:
                self._put(name, entry)
        finally:
            if mine:
                with store.lock:
                    store.building.discard(name)
                    store.built.notify_all()
        return decode(data)

    def touch(self, key: str, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None) -> bool:
        """Gives the entry a new time; whether there was one."""
        name = self.make_and_validate_key(key, version=version)
        with self._store.lock:
            entry = self._store.entries.get(name)
            if entry is None:
                return False
            return self._put(name, self._entry(name, entry.data, timeout))

    def incr(self, key: str, delta: int = 1, version: int | None = None) -> int:
        """Adds to a number and returns the sum.

        Raises:
            ValueError: There is no such entry, as Django's backends say.
        """
        name = self.make_and_validate_key(key, version=version)
        with self._store.lock:
            entry = self._store.entries.get(name)
            if entry is None:
                raise ValueError(f"Key '{key}' not found.")
            value = decode(entry.data) + delta
            data = encode(value)
            self._put(name, _Entry(data, entry.expires, len(data) + len(name)))
        return int(value)

    def delete(self, key: str, version: int | None = None) -> bool:
        """Removes the entry; whether there was one."""
        name = self.make_and_validate_key(key, version=version)
        with self._store.lock:
            return self._store.entries.pop(name, None) is not None

    def has_key(self, key: str, version: int | None = None) -> bool:
        """Whether there is an entry that has not ended."""
        name = self.make_and_validate_key(key, version=version)
        with self._store.lock:
            return name in self._store.entries

    def clear(self) -> None:
        """Removes every entry."""
        with self._store.lock:
            self._store.entries.clear()

    def _entry(self, name: str, data: bytes, timeout: Any) -> _Entry:
        """An entry; its time on the monotonic clock (Django's own counts on the wall clock)."""
        seconds = self.default_timeout if timeout is DEFAULT_TIMEOUT else timeout
        expires = _NEVER if seconds is None else time.monotonic() + max(float(seconds), -1.0)
        return _Entry(data, expires, len(data) + len(name))

    def _put(self, name: str, entry: _Entry) -> bool:
        """Keeps an entry, under the lock; whether it fit (one that does not removes the old)."""
        try:
            self._store.entries[name] = entry
        except ValueError:  # larger than the whole cache
            self._store.entries.pop(name, None)
            return False
        return True


def model_row(instance: Model | None) -> dict[str, Any] | None:
    """A model instance as JSON can hold it: its database and the values of its columns.

    For a cache that keeps no objects; `model_from_row` makes the instance again, as a fresh
    read of the database would.
    """
    if instance is None:
        return None
    values: dict[str, Any] = {}
    for column in instance._meta.concrete_fields:
        value = column.value_from_object(instance)
        if isinstance(value, Decimal):
            value = str(value)
        elif value is not None and not is_protected_type(value):
            value = column.value_to_string(instance)
        values[column.attname] = value
    return {"db": instance._state.db, "values": values}


def model_from_row[M: Model](model: type[M], row: dict[str, Any] | None) -> M | None:
    """The instance of a row `model_row` made, as Django builds one it read from the database."""
    if row is None:
        return None
    columns = model._meta.concrete_fields
    values = row["values"]
    loaded = [column.to_python(values[column.attname]) for column in columns]
    return model.from_db(row["db"], [column.attname for column in columns], loaded)
