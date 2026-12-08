"""Django's backend of the rack cache: Django's whole API, waiting on locks, failing loudly."""

import asyncio
import math
import random
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import warnings
from pathlib import Path

import diskcache.core
import pytest

from app.kernel.events import Event
from app.platform import cache_backend, cache_shards, cache_store, locks, memory_share
from app.platform.cache_backend import COMPUTED, LOCK_FILE, RackCache, counted
from app.platform.cache_store import SHARDS, WAIT_SECONDS, CacheError
from app.platform.memory_regulator import RACK
from app.platform.meter import Meter


def _cache(folder: Path, meter: Meter | None = None) -> RackCache:
    return RackCache(str(folder), {"TIMEOUT": None, "OPTIONS": {"meter": meter}})


class _ForwardClock:
    """The wall clock for diskcache, never stepping back.

    diskcache culls the oldest `store_time` first; a host that resets its clock (WSL, NTP)
    could make a later write look older than the first one.
    """

    def __init__(self) -> None:
        self.last = 0.0

    def time(self) -> float:
        self.last = max(time.time(), self.last + 1e-6)
        return self.last

    @staticmethod
    def sleep(seconds: float) -> None:
        time.sleep(seconds)


@pytest.fixture
def forward_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(diskcache.core, "time", _ForwardClock())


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


@pytest.mark.usefixtures("forward_clock")
def test_counts_are_never_dropped_to_make_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Their limits stay exact: only their time ends a count, never a full cache."""
    monkeypatch.setattr(memory_share, "limit", lambda _kind: 128 * 1024 * SHARDS)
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


@pytest.mark.usefixtures("forward_clock")
def test_the_cache_takes_the_memory_regulators_budget_and_culls_at_once(tmp_path: Path) -> None:
    """CTR-16: a smaller budget frees the tmpfs at once; the counts are never culled."""
    folder = tmp_path / "cache"
    cache = _cache(folder)
    for number in range(20):
        cache.add(f"count:calls:{number}", 0, 60)
        cache.incr(f"count:calls:{number}")
    for number in range(600):
        cache.set(f"entry-{number}", "x" * 2000)
    share = cache_backend.SHARE
    hits, misses = share.hits()
    assert cache.get("entry-599") == "x" * 2000
    assert cache.get("nothing") is None
    assert share.hits() == (hits + 1, misses + 1)
    assert (share.current_bytes(), share.units()) == (0, 0)  # the watcher measures the tmpfs
    shards = cache_shards.shards_of(folder)
    volume = sum(shard.volume() for shard in shards.entries)
    before = memory_share.limit(RACK)
    try:
        share.set_limit(SHARDS * 64 * 1024)
        assert {shard.size_limit for shard in shards.entries} == {64 * 1024}
        culled = sum(shard.volume() for shard in shards.entries)
        assert culled < volume
        assert all(shard.volume() <= 64 * 1024 for shard in shards.entries)
        assert cache.get("entry-0") is None
        assert [cache.get(f"count:calls:{n}") for n in range(20)] == [1] * 20
        assert {shard.size_limit for shard in shards.counts} != {64 * 1024}
    finally:
        share.set_limit(before)


def test_a_count_needs_a_key_of_the_counts() -> None:
    with pytest.raises(ValueError, match="count:"):
        counted("calls:anna", 60)


def test_a_value_is_built_once_and_kept_apart_from_set(tmp_path: Path) -> None:
    cache = _cache(tmp_path / "cache")
    built: list[int] = []

    def build() -> tuple[int, str]:
        built.append(1)
        return (len(built), "a")

    assert cache.get_or_compute("value", build) == [1, "a"]  # as JSON gives it back
    assert cache.get_or_compute("value", build) == [1, "a"]
    assert built == [1]
    assert cache.get("value") is None  # `set` and `get` never meet what it keeps
    cache.set("value", "plain")
    assert cache.get_or_compute("value", build) == [1, "a"]
    with pytest.raises(TypeError):
        cache.get_or_compute("other", lambda: {1, 2})


def test_many_threads_build_one_value_once(tmp_path: Path) -> None:
    cache = _cache(tmp_path / "cache")
    calls: list[int] = []
    started = threading.Barrier(16)
    results: list[object] = []

    def build() -> str:
        calls.append(1)
        time.sleep(0.3)
        return "built"

    def look() -> None:
        started.wait()
        results.append(cache.get_or_compute("value", build))

    threads = [threading.Thread(target=look) for _ in range(16)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert (len(calls), results) == (1, ["built"] * 16)


def test_a_waiting_process_builds_the_value_itself_after_its_wait(tmp_path: Path) -> None:
    cache = _cache(tmp_path / "cache")
    held = locks.key_held(tmp_path / "cache" / LOCK_FILE, cache.make_key(COMPUTED + "value"))
    with held as other:  # another process builds it and hangs
        assert other
        begun = time.monotonic()
        assert cache.get_or_compute("value", lambda: "own", wait=0.2) == "own"
        assert 0.2 <= time.monotonic() - begun < 2
    assert cache.get_or_compute("value", lambda: "again") == "own"


def test_a_value_near_its_end_is_built_anew_by_one_while_the_others_take_the_old(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = _cache(tmp_path / "cache")
    assert cache.get_or_compute("value", lambda: "old", 60) == "old"
    monkeypatch.setattr(cache_backend, "_due", lambda *_: True)  # every draw says: build anew
    held = locks.key_held(tmp_path / "cache" / LOCK_FILE, cache.make_key(COMPUTED + "value"))
    with held as other:  # another process builds it anew right now
        assert other
        assert cache.get_or_compute("value", lambda: "never", 60) == "old"
    assert cache.get_or_compute("value", lambda: "new", 60) == "new"
    monkeypatch.setattr(cache_backend, "_due", lambda *_: False)
    assert cache.get_or_compute("value", lambda: "never", 60) == "new"


def test_the_draw_builds_anew_the_nearer_the_end_and_the_longer_the_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """XFetch: anew when `took · beta · -ln(u)` reaches the seconds left."""
    now = 1000.0
    monkeypatch.setattr(time, "time", lambda: now)
    monkeypatch.setattr(random, "random", lambda: 1 - math.exp(-1))  # -ln(u) = 1
    due = cache_backend._due
    assert not due(1.0, now + 2, 1.0)  # 1 s of building, 2 s left
    assert due(1.0, now + 1, 1.0)
    assert due(3.0, now + 2, 1.0)  # a longer build starts earlier
    assert due(1.0, now + 2, 2.0)  # so does a larger beta
    assert due(0.0, now, 1.0)  # at its end
    assert not due(100.0, None, 1.0)  # a value without a time never
    monkeypatch.setattr(random, "random", lambda: 0.0)  # -ln(1) = 0: never early
    assert not due(100.0, now + 0.001, 1.0)


# One process that wants the value; it prints what it got and how often it built it.
_COMPUTE = """
import sys, time
from pathlib import Path
from app.platform.cache_backend import RackCache
cache = RackCache(sys.argv[1], {"TIMEOUT": None})
def build():
    Path(sys.argv[2]).joinpath(str(time.monotonic_ns())).touch()
    time.sleep(float(sys.argv[3]))
    return {"built": True}
print(cache.get_or_compute("value", build, wait=60))
"""


def _computing(folder: Path, marks: Path, seconds: float) -> subprocess.Popen[str]:
    command = [sys.executable, "-c", _COMPUTE, str(folder), str(marks), str(seconds)]
    return subprocess.Popen(command, stdout=subprocess.PIPE, text=True)  # noqa: S603 - test code


def test_many_processes_build_one_value_once(tmp_path: Path) -> None:
    folder, marks = tmp_path / "cache", tmp_path / "marks"
    cache_store.check(folder)
    marks.mkdir()
    started = [_computing(folder, marks, 0.5) for _ in range(8)]
    outputs = [process.communicate(timeout=120)[0].strip() for process in started]
    assert [process.returncode for process in started] == [0] * 8
    assert outputs == ["{'built': True}"] * 8
    assert len(list(marks.iterdir())) == 1


def test_a_killed_builder_frees_its_lock_and_the_next_one_builds(tmp_path: Path) -> None:
    """The lock is the kernel's: `kill -9` of the process that builds frees it at once."""
    folder, marks = tmp_path / "cache", tmp_path / "marks"
    cache_store.check(folder)
    marks.mkdir()
    hanging = _computing(folder, marks, 600)
    deadline = time.monotonic() + 30
    while not any(marks.iterdir()):
        assert time.monotonic() < deadline
        time.sleep(0.01)
    waiting = _computing(folder, marks, 0)
    time.sleep(0.3)  # it waits for the lock
    assert waiting.poll() is None
    hanging.send_signal(signal.SIGKILL)
    hanging.communicate()
    begun = time.monotonic()
    output = waiting.communicate(timeout=30)[0].strip()
    assert (waiting.returncode, output) == (0, "{'built': True}")
    assert time.monotonic() - begun < 5  # not after its wait of 60 s
    assert len(list(marks.iterdir())) == 2
