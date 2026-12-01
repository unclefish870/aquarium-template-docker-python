"""The process's own cache: JSON copies, bounded in bytes, built once for every thread (DAT-18)."""

import threading
import time
from decimal import Decimal
from itertools import count

# Any (QUA-02): values as the cache returns them.
from typing import Any

import pytest

from app.platform import cache_blade, memory_share
from app.platform.cache_blade import BladeCache, decode, encode
from app.platform.memory_regulator import BLADE

_NAMES = count()
_LIMIT = 16 * 1024 * 1024


def _cache(limit: int = _LIMIT, timeout: float | None = None) -> BladeCache:
    """A cache of its own name: the backends of every thread with one name share the entries."""
    return BladeCache(f"test-{next(_NAMES)}", {"TIMEOUT": timeout, "OPTIONS": {"MAX_BYTES": limit}})


def test_django_s_api() -> None:
    cache = _cache()
    assert cache.get("nothing", "default") == "default"
    cache.set("value", {"a": [1, 2]})
    assert cache.get("value") == {"a": [1, 2]}
    assert not cache.add("value", "other")
    assert cache.add("new", 1)
    assert (cache.incr("new"), cache.incr("new", 4), cache.decr("new", 2)) == (2, 6, 4)
    with pytest.raises(ValueError, match="not found"):
        cache.incr("nothing")
    assert cache.touch("new", 60)
    assert not cache.touch("nothing", 60)
    assert cache.set_many({"a": 1, "b": [2]}) == []
    assert cache.get_many(["a", "b", "c"]) == {"a": 1, "b": [2]}
    cache.delete_many(["a", "b"])
    assert not cache.has_key("a")
    assert cache.delete("new")
    assert not cache.delete("new")
    cache.set("versioned", "one", version=1)
    cache.set("versioned", "two", version=2)
    assert (cache.get("versioned", version=1), cache.get("versioned", version=2)) == ("one", "two")
    cache.clear()
    assert cache.get("value") is None
    assert cache.used == 0


def test_every_look_returns_a_copy_and_a_tuple_comes_back_as_a_list() -> None:
    cache = _cache()
    cache.set("value", {"list": [1, 2], "tuple": (3, 4)})
    first = cache.get("value")
    first["list"].append(99)
    assert cache.get("value") == {"list": [1, 2], "tuple": [3, 4]}
    assert cache.get("value") is not cache.get("value")
    cache.set("body", b"\x00raw bytes")
    assert cache.get("body") == b"\x00raw bytes"  # bytes as they are, not JSON


@pytest.mark.parametrize("value", [{1, 2}, object(), Decimal("1.5"), {(1, 2): "tuple key"}])
def test_a_value_json_cannot_hold_is_refused_and_nothing_is_pickled(value: object) -> None:
    cache = _cache()
    with pytest.raises(TypeError):
        cache.set("value", value)
    with pytest.raises(TypeError):
        cache.get_or_compute("built", lambda: value)
    assert cache.get("value") is None
    assert cache.get("built") is None
    assert cache.used == 0


def test_kept_bytes_are_json_or_bytes_never_pickle() -> None:
    assert encode({"a": 1}) == b'J{"a":1}'
    assert encode(b"\x80\x04") == b"B\x80\x04"  # a pickle's first bytes stay mere bytes
    assert decode(b"B\x80\x04") == b"\x80\x04"
    assert cache_blade.copy((1, "a")) == [1, "a"]


def test_the_limit_counts_bytes_and_the_least_recently_used_goes_first() -> None:
    cache = _cache(limit=1000)
    for number in range(4):
        cache.set(f"key-{number}", "x" * 200)  # about 210 bytes each with its key
    assert cache.get("key-0") is not None  # used: key-1 is now the oldest
    cache.set("key-4", "x" * 200)
    assert cache.get("key-1") is None
    assert all(cache.get(f"key-{n}") is not None for n in (0, 2, 3, 4))
    assert cache.used <= cache.limit == 1000
    single = len(encode("x" * 200)) + len(cache.make_key("key-0"))
    assert cache.used == 4 * single


def test_a_value_larger_than_the_cache_is_not_kept_and_removes_the_old_one() -> None:
    cache = _cache(limit=500)
    cache.set("value", "small")
    cache.set("value", "x" * 600)
    assert cache.get("value") is None
    assert cache.get_or_compute("large", lambda: "y" * 600) == "y" * 600
    assert cache.get("large") is None
    assert cache.used == 0


def test_a_value_ends_with_its_time() -> None:
    cache = _cache()
    cache.set("short", 1, 0.05)
    cache.set("never", 2, None)
    cache.set("gone", 3, 0)  # Django's 0: not kept at all
    assert (cache.get("short"), cache.get("never"), cache.get("gone")) == (1, 2, None)
    time.sleep(0.1)
    assert (cache.get("short"), cache.get("never")) == (None, 2)
    assert cache.add("short", 4)


def test_the_backends_of_every_thread_share_the_entries() -> None:
    """Django makes a backend per thread; the entries belong to the cache's name."""
    name = f"shared-{next(_NAMES)}"
    first = BladeCache(name, {"TIMEOUT": None})
    second = BladeCache(name, {"TIMEOUT": None})
    first.set("value", 1)
    assert second.get("value") == 1


def test_many_threads_build_one_value_once() -> None:
    cache = _cache()
    calls: list[int] = []
    started = threading.Barrier(32)
    results: list[Any] = []

    def build() -> list[int]:
        calls.append(1)
        time.sleep(0.2)  # long enough that every thread arrives while it builds
        return [1, 2]

    def look() -> None:
        started.wait()
        results.append(cache.get_or_compute("value", build))

    threads = [threading.Thread(target=look) for _ in range(32)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(calls) == 1
    assert results == [[1, 2]] * 32
    assert len({id(result) for result in results}) == 32  # each its own copy


def test_a_build_that_takes_too_long_is_built_by_the_waiting_thread_as_well() -> None:
    cache = _cache()
    release = threading.Event()
    building = threading.Event()

    def slow() -> str:
        building.set()
        release.wait(10)
        return "slow"

    thread = threading.Thread(target=lambda: cache.get_or_compute("value", slow))
    thread.start()
    building.wait(5)
    begun = time.monotonic()
    assert cache.get_or_compute("value", lambda: "own", wait=0.1) == "own"
    assert 0.1 <= time.monotonic() - begun < 2
    release.set()
    thread.join()
    assert cache.get("value") == "slow"  # the last one built


def test_a_failed_build_lets_the_next_thread_build() -> None:
    cache = _cache()
    building = threading.Event()
    fail = threading.Event()

    def failing() -> str:
        building.set()
        fail.wait(10)
        raise RuntimeError

    errors: list[BaseException] = []

    def first() -> None:
        try:
            cache.get_or_compute("value", failing)
        except RuntimeError as error:
            errors.append(error)

    thread = threading.Thread(target=first)
    thread.start()
    building.wait(5)
    waiting: list[Any] = []
    second = threading.Thread(target=lambda: waiting.append(cache.get_or_compute("value", int)))
    second.start()
    time.sleep(0.05)  # the second waits for the first
    fail.set()
    thread.join()
    second.join()
    assert len(errors) == 1
    assert waiting == [0]
    assert cache.get("value") == 0


def test_the_blade_cache_is_sized_by_the_memory_regulator() -> None:
    """CTR-16: without `MAX_BYTES` it starts with the budget and takes each new one at once."""
    share = cache_blade.SHARE
    location = f"test-{next(_NAMES)}"
    regulated = BladeCache(location, {"TIMEOUT": None})
    assert regulated.limit == memory_share.limit(BLADE)
    hits, misses = share.hits()
    for number in range(20):
        regulated.set(f"entry-{number}", "x" * 1000)
    assert regulated.get("entry-19") is not None
    assert regulated.get("nothing") is None
    assert share.hits() == (hits + 1, misses + 1)
    assert share.units() == 1
    assert share.current_bytes() >= regulated.used
    before = regulated.limit
    try:
        share.set_limit(5000)
        assert regulated.limit == 5000
        assert regulated.used <= 5000
        assert regulated.get("entry-19") is not None  # the least recently used went
        assert regulated.get("entry-0") is None
        # Another thread's backend shares the resized entries; it does not start them anew.
        assert BladeCache(location, {"TIMEOUT": None}).get("entry-19") is not None
    finally:
        share.set_limit(before)
    given = _cache(4096)
    share.set_limit(1024)
    assert given.limit == 4096  # a cache whose settings give a size keeps it
    share.set_limit(before)
