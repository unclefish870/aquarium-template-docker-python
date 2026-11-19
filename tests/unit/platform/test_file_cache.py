"""The file cache in /config/cache (DAT-18): JSON files, never pickled, never an error."""

import os
from pathlib import Path

import pytest

from app.platform import file_cache
from app.platform.config_files import ConfigFiles
from app.platform.file_cache import FileCache


def test_a_value_comes_back_until_it_is_removed(tmp_path: Path) -> None:
    cache = FileCache(ConfigFiles(tmp_path).below("cache"), 1)
    assert cache.get("a") is None
    cache.set("a", {"sound": True, "files": [1, 2]})
    assert cache.get("a") == {"sound": True, "files": [1, 2]}
    assert FileCache(ConfigFiles(tmp_path).below("cache"), 1).get("a") == {
        "sound": True,
        "files": [1, 2],
    }  # restart
    cache.delete("a")
    assert cache.get("a") is None


def test_a_damaged_or_misplaced_entry_is_no_hit(tmp_path: Path) -> None:
    cache = FileCache(ConfigFiles(tmp_path).below("cache"), 1)
    cache.set("a", 1)
    cache.set("b", 2)
    (entry_a,) = [p for p in (tmp_path / "cache").rglob("*.json") if '"a"' in p.read_text()]
    (entry_b,) = [p for p in (tmp_path / "cache").rglob("*.json") if '"b"' in p.read_text()]
    entry_b.write_text(entry_a.read_text())  # the entry of another key under b's name
    assert cache.get("b") is None
    entry_a.write_bytes(b"\\x80 not json")
    assert cache.get("a") is None


def test_an_unwritable_folder_is_no_error(tmp_path: Path) -> None:
    blocked = tmp_path / "cache"
    blocked.write_text("a file where the folder belongs")
    cache = FileCache(ConfigFiles(tmp_path).below("cache"), 1)
    cache.set("a", 1)
    assert cache.get("a") is None


def test_the_clean_up_keeps_the_limit_and_removes_the_oldest_first(tmp_path: Path) -> None:
    cache = FileCache(ConfigFiles(tmp_path).below("cache"), 1)
    for number in range(6):
        cache.set(f"entry-{number}", "x" * 300_000)
        entry = next(
            p for p in (tmp_path / "cache").rglob("*.json") if f"entry-{number}" in p.read_text()
        )
        os.utime(entry, (1000 + number, 1000 + number))
    assert cache.prune() == 3
    assert [cache.get(f"entry-{n}") is not None for n in range(6)] == [False] * 3 + [True] * 3
    total = sum(p.stat().st_size for p in (tmp_path / "cache").rglob("*.json"))
    assert total <= 1024 * 1024


def test_the_file_cache_gives_way_to_the_rest_of_the_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It keeps a tenth of the file system free: no new value, and the clean-up lowers its limit."""
    cache = FileCache(ConfigFiles(tmp_path).below("cache"), 100)
    for number in range(4):
        cache.set(f"entry-{number}", "x" * 300_000)
    held = sum(p.stat().st_size for p in (tmp_path / "cache").rglob("*.json"))
    disk = 10 * 1024 * 1024
    monkeypatch.setattr(file_cache, "_disk", lambda _folder: (disk, disk // 10 + 1000))
    cache.set("new", "x" * 300_000)
    assert cache.get("new") is None  # less than a tenth would be left
    monkeypatch.setattr(file_cache, "_disk", lambda _folder: (disk, disk // 10 - 650_000))
    assert cache.prune() == 3  # 650 kB more had to go: three of the four
    left = sum(p.stat().st_size for p in (tmp_path / "cache").rglob("*.json"))
    assert left <= held - 650_000
