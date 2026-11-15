"""The cache every process of the container shares, a SQLite file in `/tmp` (DAT-18)."""

import gc
import sqlite3
import subprocess
import sys
import threading
import time
import warnings
from pathlib import Path
from typing import Any

import pytest

from app.kernel.events import Event
from app.platform import shared_cache
from app.platform.shared_cache import SharedCache


def _cache(path: Path, **options: int) -> SharedCache:
    return SharedCache(str(path), {"TIMEOUT": None, "OPTIONS": options})


def test_it_keeps_any_value_until_it_expires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = _cache(tmp_path / "cache.sqlite")
    cache.set("text", "a", 60)
    cache.set("number", 3)
    cache.set("value", {"theme": "dark", "count": [1, 2], "on": True})
    assert cache.get("text") == "a"
    assert cache.get("number") == 3
    assert cache.get("value") == {"theme": "dark", "count": [1, 2], "on": True}
    assert cache.get("missing", "none") == "none"
    assert cache.has_key("text")
    later = time.time() + 61
    monkeypatch.setattr("app.platform.shared_cache.time.time", lambda: later)
    assert cache.get("text") is None  # expired
    assert cache.get("number") == 3  # never expires
    assert cache.delete("number")
    assert not cache.delete("number")


def test_any_key_is_taken_without_a_warning(tmp_path: Path) -> None:
    cache = _cache(tmp_path / "cache.sqlite")
    key = "role:" + "ä \x1f" * 100  # a name a user chose: spaces, control characters, long
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        cache.set(key, 1)
        assert cache.get(key) == 1


def test_add_and_incr_are_atomic(tmp_path: Path) -> None:
    cache = _cache(tmp_path / "cache.sqlite")
    assert cache.add("calls", 0, 60)
    assert not cache.add("calls", 5, 60)  # there is one already
    assert cache.incr("calls") == 1
    assert cache.incr("calls", 4) == 5
    with pytest.raises(ValueError, match="not found"):
        cache.incr("nothing")
    cache.set("text", "a")
    with pytest.raises(ValueError, match="not found"):
        cache.incr("text")  # only numbers count
    assert cache.touch("calls", 120)
    assert not cache.touch("nothing", 120)


# One process that counts: it adds the number if it is missing, then counts it up.
_COUNT = """
import sys
from app.platform.shared_cache import SharedCache
cache = SharedCache(sys.argv[1], {"TIMEOUT": None})
cache.add("calls", 0)
for _ in range(int(sys.argv[2])):
    cache.incr("calls")
"""


def test_every_process_counts_into_the_same_number(tmp_path: Path) -> None:
    """Four processes at once: no count is lost, as each `incr` is one statement."""
    path = tmp_path / "cache.sqlite"
    command = [sys.executable, "-c", _COUNT, str(path), "150"]
    started = [subprocess.Popen(command) for _ in range(4)]  # noqa: S603 - this test's own code
    assert [process.wait(60) for process in started] == [0, 0, 0, 0]
    assert _cache(path).get("calls") == 600


def test_a_full_file_makes_room_and_never_fails(tmp_path: Path) -> None:
    path = tmp_path / "cache.sqlite"
    cache = _cache(path, MAX_BYTES=128 * 1024)
    for number in range(200):
        cache.set(f"entry-{number}", "x" * 2000, 600 + number)
    assert cache.get("entry-199") == "x" * 2000  # the newest is there
    assert cache.get("entry-0") is None  # those that expire first made room
    assert path.stat().st_size <= 128 * 1024


def test_a_broken_file_answers_as_an_empty_cache(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "cache.sqlite"
    path.write_bytes(b"not a database" * 100)
    shared_cache._REPORTED.clear()
    cache = _cache(path)
    cache.set("text", "a")
    assert cache.get("text", "none") == "none"
    assert not cache.add("calls", 0)
    with pytest.raises(ValueError, match="not found"):
        cache.incr("calls")
    failed = [r for r in events.records if r.msg is Event.CACHE_FAILED]
    assert len(failed) == 1  # once per process


def test_a_connection_closes_when_its_thread_ends_or_its_file_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The test keeps each connection, so that only the cache itself can have closed it."""
    opened: list[sqlite3.Connection] = []
    connect = sqlite3.connect

    def recorded(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        opened.append(connect(*args, **kwargs))
        return opened[-1]

    monkeypatch.setattr(sqlite3, "connect", recorded)
    path = tmp_path / "cache.sqlite"
    cache = _cache(path)
    thread = threading.Thread(target=cache.set, args=("text", "a"))
    thread.start()
    thread.join()
    gc.collect()
    cache.set("text", "b")
    shared_cache.remove(path)
    assert cache.get("text") is None  # opened anew
    assert len(opened) == 3
    for closed in opened[:2]:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            closed.execute("SELECT 1")
    del cache
    gc.collect()
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        opened[2].execute("SELECT 1")


def test_a_removed_file_starts_empty(tmp_path: Path) -> None:
    path = tmp_path / "cache.sqlite"
    cache = _cache(path)
    cache.set("text", "a")
    shared_cache.remove(path)
    assert not path.exists()
    assert cache.get("text") is None  # opened anew, empty
    cache.set("text", "b")
    assert cache.get("text") == "b"
