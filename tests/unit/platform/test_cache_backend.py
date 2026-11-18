"""Django's backend of the shared cache: Django's whole API, waiting on locks, failing loudly."""

import asyncio
import sqlite3
import threading
import time
import warnings
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.platform import cache_shards
from app.platform.cache_backend import SharedCache, counted
from app.platform.cache_store import WAIT_SECONDS, CacheError
from app.platform.meter import Meter


def _cache(folder: Path, meter: Meter | None = None) -> SharedCache:
    return SharedCache(str(folder), {"TIMEOUT": None, "OPTIONS": {"meter": meter}})


def test_django_s_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = _cache(tmp_path / "cache")
    assert cache.get_or_set("built", lambda: {"a": 1}) == {"a": 1}
    assert cache.get_or_set("built", lambda: {"a": 2}) == {"a": 1}
    assert cache.add("calls", 0, 60)
    assert not cache.add("calls", 5, 60)  # there is one already
    assert (cache.incr("calls"), cache.incr("calls", 4), cache.decr("calls", 2)) == (1, 5, 3)
    with pytest.raises(ValueError, match="not found"):
        cache.incr("nothing")
    assert cache.touch("calls", 120)
    assert not cache.touch("nothing", 120)
    assert cache.set_many({"a": 1, "b": [2]}) == []
    assert cache.get_many(["a", "b", "c"]) == {"a": 1, "b": [2]}
    cache.delete_many(["a", "b"])
    assert not cache.has_key("a")
    cache.set("versioned", "one", version=1)
    cache.set("versioned", "two", version=2)
    assert (cache.get("versioned", version=1), cache.get("versioned", version=2)) == ("one", "two")
    cache.set("gone", "x", 0)  # a timeout of 0 never keeps it
    assert cache.get("gone") is None
    cache.set("soon", "x", 60)
    later = time.time() + 61
    monkeypatch.setattr("diskcache.core.time.time", lambda: later)
    assert cache.get("soon") is None
    assert cache.get("calls") == 3  # `touch` gave it 120 seconds
    monkeypatch.undo()
    assert cache.delete("versioned", version=1)
    assert not cache.delete("versioned", version=1)
    cache.clear()
    assert cache.get("built") is None


def test_any_key_is_taken_without_a_warning(tmp_path: Path) -> None:
    cache = _cache(tmp_path / "cache")
    key = "role:" + "ä \x1f" * 100  # a name a user chose: spaces, control characters, long
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        cache.set(key, 1)
        assert cache.get(key) == 1


def test_the_asynchronous_api(tmp_path: Path) -> None:
    cache = _cache(tmp_path / "cache")

    async def used() -> tuple[object, ...]:
        await cache.aset("text", "a")
        await cache.aadd("calls", 1)
        return (
            await cache.aget("text"),
            await cache.aincr("calls"),
            await cache.ahas_key("text"),
            await cache.adelete("text"),
            await cache.aget("text", "missing"),
        )

    assert asyncio.run(used()) == ("a", 2, True, True, "missing")


def test_a_locked_shard_is_waited_for_and_the_wait_counted(tmp_path: Path) -> None:
    """Nothing is dropped and nothing missed while another process writes the shard."""
    meter = Meter()
    cache = _cache(tmp_path / "cache", meter)
    name = cache.make_key("text")
    shard = cache._current().of(name, count=False)
    holder = sqlite3.connect(
        Path(shard.directory) / "cache.db", isolation_level=None, check_same_thread=False
    )
    holder.execute("BEGIN IMMEDIATE")  # another process writes this shard
    release = threading.Timer(3 * WAIT_SECONDS, lambda: holder.execute("COMMIT"))
    release.start()
    try:
        cache.set("text", "a")
    finally:
        release.join()
        holder.close()
    assert cache.get("text") == "a"
    waited = {series: tally for series, tally in meter.take().items() if series[0] == "cache_wait"}
    assert list(waited) == [("cache_wait", 'operation="set"')]
    assert waited["cache_wait", 'operation="set"'].max_ms >= 2 * WAIT_SECONDS * 1000


def test_any_other_failure_fails_loudly_never_as_a_miss(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, events: pytest.LogCaptureFixture
) -> None:
    cache = _cache(tmp_path / "cache")
    cache.set("text", "a")

    def broken(*_args: object, **_kwargs: object) -> None:
        raise sqlite3.DatabaseError("database disk image is malformed")

    for method in ("get", "set", "add", "incr", "delete", "touch", "__contains__", "clear"):
        monkeypatch.setattr(f"app.platform.cache_shards._Shard.{method}", broken)
    for call in (
        lambda: cache.get("text"),
        lambda: cache.set("text", "b"),
        lambda: cache.add("other", 1),
        lambda: cache.incr("text"),
        lambda: cache.delete("text"),
        lambda: cache.touch("text"),
        lambda: cache.has_key("text"),
        cache.clear,
    ):
        with pytest.raises(CacheError) as failed:
            call()
        assert failed.value.message_key == "cache_failed"
    failed_events = [r for r in events.records if r.msg is Event.CACHE_FAILED]
    assert len(failed_events) == 8


def test_close_keeps_the_connections_and_diskcache_s_other_tools_are_not_offered(
    tmp_path: Path,
) -> None:
    cache = _cache(tmp_path / "cache")
    cache.set("text", "a")
    cache.close()  # Django closes the caches after each request
    assert cache.get("text") == "a"
    for tool in ("cache", "deque", "index"):
        with pytest.raises(AttributeError):
            getattr(cache, tool)("name")


def test_counts_are_never_dropped_to_make_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Their limits stay exact: only their time ends a count, never a full cache."""
    monkeypatch.setitem(cache_shards._SETTINGS, "size_limit", 128 * 1024)
    monkeypatch.setitem(cache_shards._COUNT_SETTINGS, "size_limit", 16 * 1024)  # full at once
    cache = _cache(tmp_path / "cache")
    for number in range(50):
        cache.add(f"count:calls:{number}", 0, 60)
        cache.incr(f"count:calls:{number}")
    for number in range(2000):
        cache.set(f"entry-{number}", "x" * 2000)
    assert cache.get("entry-0") is None  # the oldest made room
    assert cache.get("entry-1999") == "x" * 2000
    assert [cache.get(f"count:calls:{number}") for number in range(50)] == [1] * 50


def test_a_count_needs_a_key_of_the_counts() -> None:
    with pytest.raises(ValueError, match="count:"):
        counted("calls:anna", 60)
