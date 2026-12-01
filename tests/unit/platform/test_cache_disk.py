"""The rack cache never unpickles (SEC-04, CVE-2025-69872): JSON and raw numbers only."""

import math
import sqlite3
import stat
import time
from contextlib import closing
from pathlib import Path

import pytest
from diskcache.core import MODE_PICKLE, Disk

from app.kernel.events import Event
from app.platform.cache_backend import RackCache
from app.platform.cache_disk import SafeJSONDisk, UnsafeEntry


def _payload(marker: Path) -> bytes:
    """What an attacker would put into the cache's files: unpickling it creates the folder.

    Written by hand in pickle's first protocol: `os.mkdir(marker)`.
    """
    return f"cposix\nmkdir\n(V{marker}\ntR.".encode()


def test_the_payload_runs_where_diskcache_unpickles(tmp_path: Path) -> None:
    """So the tests below prove something: diskcache's own `Disk` runs it."""
    marker = tmp_path / "code-ran"
    Disk(str(tmp_path)).fetch(MODE_PICKLE, None, _payload(marker), False)
    assert marker.is_dir()


def _cache(folder: Path) -> RackCache:
    return RackCache(str(folder), {"TIMEOUT": None})


def _inject(cache: RackCache, key: str, *, raw: int, mode: int, value: object) -> None:
    """Writes a row as someone with access to the folder could, past the program."""
    name = cache.make_key(key)
    shard = cache._current().of(name, count=False)
    with closing(sqlite3.connect(Path(shard.directory) / "cache.db")) as connection, connection:
        now = time.time()
        connection.execute(
            "INSERT INTO Cache (key, raw, store_time, expire_time, access_time, access_count,"
            " tag, size, mode, filename, value) VALUES (?, ?, ?, NULL, ?, 0, NULL, 0, ?, NULL, ?)",
            (name, raw, now, now, mode, value),
        )


def test_a_pickled_value_is_refused_removed_and_never_run(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    cache = _cache(tmp_path / "cache")
    marker = tmp_path / "code-ran"
    _inject(cache, "session", raw=1, mode=4, value=_payload(marker))
    assert cache.get("session", "missing") == "missing"
    assert not marker.exists()
    assert not cache.has_key("session")  # removed
    refused = [r for r in events.records if r.msg is Event.CACHE_ENTRY_REFUSED]
    assert [r.detail for r in refused] == ["mode 4, bytes"]  # type: ignore[attr-defined]  # a field the log event adds


def test_a_pickled_key_is_never_read(tmp_path: Path) -> None:
    """diskcache looks keys up by their raw form; a pickled one is only ever met by `get`."""
    cache = _cache(tmp_path / "cache")
    marker = tmp_path / "code-ran"
    _inject(cache, "victim", raw=0, mode=1, value=b"1")
    shard = Path(cache._current().of(cache.make_key("victim"), count=False).directory)
    with closing(sqlite3.connect(shard / "cache.db")) as connection, connection:
        connection.execute("UPDATE Cache SET key = ? WHERE raw = 0", (_payload(marker),))
    assert cache.get("victim") is None
    cache.set("victim", 2)
    assert cache.get("victim") == 2
    cache.clear()
    assert not marker.exists()
    with pytest.raises(UnsafeEntry, match="pickled key"):
        SafeJSONDisk(str(tmp_path)).get(_payload(marker), False)
    assert not marker.exists()


@pytest.mark.parametrize(
    ("mode", "value", "detail"),
    [(3, None, "mode 3, NoneType"), (1, b"\x80not json", "no JSON"), (1, "text", "mode 1, str")],
)
def test_rows_the_program_never_writes_are_refused(
    tmp_path: Path, events: pytest.LogCaptureFixture, mode: int, value: object, detail: str
) -> None:
    cache = _cache(tmp_path / "cache")
    _inject(cache, "entry", raw=1, mode=mode, value=value)
    assert cache.get("entry", "missing") == "missing"
    refused = [r for r in events.records if r.msg is Event.CACHE_ENTRY_REFUSED]
    assert [r.detail for r in refused] == [detail]  # type: ignore[attr-defined]  # a field the log event adds


def test_values_are_json_or_raw_numbers(tmp_path: Path) -> None:
    cache = _cache(tmp_path / "cache")
    values = {
        "text": "ä \x1f",
        "number": 3,
        "fraction": 0.5,
        "large": 2**70,  # beyond SQLite's integers: as JSON
        "on": True,
        "nothing": None,
        "nested": {"theme": "dark", "count": [1, 2], "on": False},
    }
    for key, value in values.items():
        cache.set(key, value)
    assert {key: cache.get(key, "missing") for key in values} == values
    assert type(cache.get("on")) is bool
    cache.set("pair", (1, 2))
    assert cache.get("pair") == [1, 2]  # JSON has no tuple
    with pytest.raises(TypeError):
        cache.set("kinds", {"a", "b"})
    with pytest.raises(ValueError, match="JSON"):
        cache.set("nan", math.nan)
    with pytest.raises(TypeError, match="str, bytes or int"):
        SafeJSONDisk(str(tmp_path)).put(1.5)


def test_a_large_value_is_a_json_file_the_group_can_write(tmp_path: Path) -> None:
    cache = _cache(tmp_path / "cache")
    value = {"rows": ["x" * 100] * 400}  # above 32 KiB
    cache.set("large", value)
    assert cache.get("large") == value
    files = list((tmp_path / "cache").rglob("*.val"))
    assert len(files) == 1
    assert files[0].read_bytes().startswith(b'{"rows":')
    assert stat.S_IMODE(files[0].stat().st_mode) == 0o660
    assert {stat.S_IMODE(p.stat().st_mode) for p in (files[0].parent, files[0].parent.parent)} == {
        0o770
    }
    assert cache.delete("large")
    assert not list((tmp_path / "cache").rglob("*.val"))


def test_incr_adds_in_sqlite_to_a_raw_number(tmp_path: Path) -> None:
    """diskcache adds to the stored value itself, which must be a raw number."""
    cache = _cache(tmp_path / "cache")
    cache.set("calls", 7)
    assert cache.incr("calls", 3) == 10
    cache.set("text", "a")
    with pytest.raises(TypeError):
        cache.incr("text")
