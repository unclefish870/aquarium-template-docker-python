"""The rack cache's folder: each process checks it at its start; with it or not at all."""

import gc
import os
import signal
import sqlite3
import stat
import subprocess
import sys
import threading
import time
from contextlib import closing
from pathlib import Path

# Any (QUA-02): a stand-in that passes on any arguments.
from typing import Any

import pytest

from app.kernel.errors import ConfigError
from app.kernel.paths import CACHE_MOUNT
from app.platform import cache_shards, cache_store
from app.platform.cache_backend import RackCache


def _mounts(tmp_path: Path, kind: str) -> Path:
    mounts = tmp_path / "mounts"
    mounts.write_text(f"overlay / overlay rw 0 0\n{kind} {CACHE_MOUNT} {kind} rw 0 0\n")
    return mounts


def test_the_first_process_makes_the_folder_as_config_is_shared(tmp_path: Path) -> None:
    folder = tmp_path / "cache"
    cache_store.check(folder)
    assert stat.S_IMODE(folder.stat().st_mode) == 0o770
    cache_shards.probe(folder)  # a process with Django
    shards = sorted(p for p in folder.iterdir() if p.name != "counts")
    assert [p.name for p in shards] == [f"{n:03d}" for n in range(cache_store.SHARDS)]
    assert {stat.S_IMODE(p.stat().st_mode) for p in shards} == {0o770}
    assert {stat.S_IMODE((p / "cache.db").stat().st_mode) for p in shards} == {0o660}
    counts = sorted((folder / "counts").iterdir())
    assert [p.name for p in counts] == [f"{n:03d}" for n in range(cache_store.COUNT_SHARDS)]
    assert {stat.S_IMODE(p.stat().st_mode) for p in [folder / "counts", *counts]} == {0o770}
    cache_store.check(folder)  # the next process finds it as it is


def _tmpfs_of(monkeypatch: pytest.MonkeyPatch, megabytes: int) -> None:
    space = os.statvfs_result((4096, 4096, megabytes * 256, 0, 0, 0, 0, 0, 0, 255))
    monkeypatch.setattr(os, "statvfs", lambda _path: space)


def test_in_the_container_the_cache_needs_its_tmpfs_of_64_mib(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ConfigError) as refused:
        cache_store.check(CACHE_MOUNT / "cache", _mounts(tmp_path, "ext4"))
    assert (refused.value.message_key, refused.value.params) == (
        "cache_not_tmpfs",
        {"folder": str(CACHE_MOUNT)},
    )
    _tmpfs_of(monkeypatch, 16)
    with pytest.raises(ConfigError) as refused:
        cache_store.check(CACHE_MOUNT / "cache", _mounts(tmp_path, "tmpfs"))
    assert (refused.value.message_key, refused.value.params) == (
        "cache_tmpfs_too_small",
        {"folder": str(CACHE_MOUNT), "size": "16 MiB", "needed": "64 MiB"},
    )
    _tmpfs_of(monkeypatch, 64)
    cache_store._check_mount(CACHE_MOUNT / "cache", _mounts(tmp_path, "tmpfs"))


def test_a_user_outside_the_owner_and_group_gets_no_function(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "cache"
    cache_store.check(folder)
    info = folder.stat()
    monkeypatch.setattr(os, "geteuid", lambda: info.st_uid + 1)
    monkeypatch.setattr(os, "getegid", lambda: info.st_gid + 1)
    monkeypatch.setattr(os, "getgroups", lambda: [info.st_gid + 1])
    with pytest.raises(ConfigError) as refused:
        cache_store.check(folder)
    assert refused.value.message_key == "cache_folder_foreign"
    assert refused.value.params["owner"] == f"{info.st_uid}:{info.st_gid}"


def test_another_user_of_the_group_works_with_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "cache"
    cache_store.check(folder)
    info = folder.stat()
    monkeypatch.setattr(os, "geteuid", lambda: info.st_uid + 1)
    monkeypatch.setattr(os, "getegid", lambda: info.st_gid + 1)
    monkeypatch.setattr(os, "getgroups", lambda: [info.st_gid])
    cache_store.check(folder)


def test_a_link_or_wider_rights_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "linked").symlink_to(tmp_path / "elsewhere")
    with pytest.raises(ConfigError, match="cache_folder_unsafe"):
        cache_store.check(tmp_path / "linked")
    folder = tmp_path / "cache"
    folder.mkdir(mode=0o777)
    folder.chmod(0o777)
    cache_store.check(folder)  # its own: set right
    assert stat.S_IMODE(folder.stat().st_mode) == 0o770
    folder.chmod(0o777)
    info = folder.stat()
    monkeypatch.setattr(os, "geteuid", lambda: info.st_uid + 1)
    monkeypatch.setattr(os, "getgroups", lambda: [info.st_gid])
    with pytest.raises(ConfigError) as refused:
        cache_store.check(folder)  # another's: never changed, refused
    assert refused.value.params == {"folder": str(folder), "mode": "0777"}


def test_a_shard_that_does_not_open_stops_the_start(tmp_path: Path) -> None:
    folder = tmp_path / "cache"
    (folder / "007").mkdir(parents=True)
    (folder / "007" / "cache.db").write_bytes(b"not a database" * 100)
    folder.chmod(0o770)
    with pytest.raises(ConfigError) as refused:
        cache_store.check(folder)
    assert refused.value.message_key == "cache_unusable"


def test_serve_empties_it_and_every_cache_object_opens_the_new_files(tmp_path: Path) -> None:
    folder = tmp_path / "cache"
    cache = RackCache(str(folder), {"TIMEOUT": None})
    cache.set("text", "a")
    (folder / "left-over").write_text("x")
    cache_store.empty(folder)
    assert list(folder.iterdir()) == []
    assert cache.get("text") is None
    cache.set("text", "b")
    assert RackCache(str(folder), {"TIMEOUT": None}).get("text") == "b"


def test_a_connection_closes_when_its_thread_ends_or_its_shards_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The test keeps each connection, so that only the cache itself can have closed it."""
    folder = tmp_path / "cache"
    cache_store.check(folder)
    gc.collect()  # the probe's shards are gone
    opened: list[sqlite3.Connection] = []
    connect = sqlite3.connect

    def recorded(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        opened.append(connect(*args, **kwargs))
        return opened[-1]

    monkeypatch.setattr(sqlite3, "connect", recorded)
    cache = RackCache(str(folder), {"TIMEOUT": None})
    in_thread = len(opened)
    thread = threading.Thread(target=cache.set, args=("text", "a"))
    thread.start()
    thread.join()
    gc.collect()
    cache.set("text", "b")
    used_by_thread = opened[in_thread : in_thread + 1]
    assert used_by_thread
    for closed in used_by_thread:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            closed.execute("SELECT 1")
    del cache
    gc.collect()
    for closed in opened:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            closed.execute("SELECT 1")


# A process of its own forks, so that no thread of another test in the same pytest worker is alive
# while it does: Python warns of a fork beside other threads, and the warning is an error here.
_FORK = """
import gc, os, sys
from app.platform.cache_backend import RackCache
cache = RackCache(sys.argv[1], {"TIMEOUT": None})
cache.set("text", "a")
shard = cache._current().of(cache.make_key("text"), count=False)
inherited = shard._con
child = os.fork()
if child == 0:
    try:
        cache.set("text", "child")
        del cache, shard
        gc.collect()
        os._exit(0)
    except BaseException:
        os._exit(1)
_, status = os.waitpid(child, 0)
assert os.waitstatus_to_exitcode(status) == 0, "the child failed"
assert inherited.execute("SELECT 1").fetchone() == (1,), "closed in the parent"
assert cache.get("text") == "child"
"""


@pytest.mark.texts
def test_a_forked_child_never_closes_what_it_inherited(tmp_path: Path) -> None:
    command = [
        sys.executable,
        "-W",
        "error::DeprecationWarning",
        "-c",
        _FORK,
        str(tmp_path / "cache"),
    ]
    run = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603 - this test's own code
    assert run.returncode == 0, run.stderr


# One process that counts: each adds the key if it is missing, then counts it up.
_COUNT = """
import sys
from app.platform.cache_backend import RackCache
cache = RackCache(sys.argv[1], {"TIMEOUT": None})
won = cache.add("first", sys.argv[3])
for _ in range(int(sys.argv[2])):
    cache.add("calls", 0)
    cache.incr("calls")
print("won" if won else "lost")
"""


@pytest.mark.texts
def test_every_process_counts_into_the_same_number(tmp_path: Path) -> None:
    folder = tmp_path / "cache"
    cache_store.check(folder)
    started = [
        subprocess.Popen(  # noqa: S603 - this test's own code
            [sys.executable, "-c", _COUNT, str(folder), "200", str(number)],
            stdout=subprocess.PIPE,
            text=True,
        )
        for number in range(6)
    ]
    outputs = [process.communicate(timeout=120)[0].strip() for process in started]
    assert [process.returncode for process in started] == [0] * 6
    assert sorted(outputs) == ["lost"] * 5 + ["won"]
    cache = RackCache(str(folder), {"TIMEOUT": None})
    assert cache.get("calls") == 1200
    assert cache.get("first") == str(outputs.index("won"))


_WRITE = """
import sys
from app.platform.cache_backend import RackCache
cache = RackCache(sys.argv[1], {"TIMEOUT": None})
cache.add("calls", 0)
number = 0
while True:
    number += 1
    cache.set(f"value-{number % 500}", {"n": number, "text": "x" * 200})
    cache.incr("calls")
"""


@pytest.mark.heavy
def test_kill_9_under_load_leaves_nothing_locked_or_broken(tmp_path: Path) -> None:
    """SQLite's locks are the kernel's: a killed writer holds none, every shard stays whole."""
    folder = tmp_path / "cache"
    cache_store.check(folder)
    command = [sys.executable, "-c", _WRITE, str(folder)]
    writers = [subprocess.Popen(command) for _ in range(6)]  # noqa: S603 - this test's own code
    killed = 0
    try:
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            time.sleep(0.2)
            victim = writers[killed % len(writers)]
            victim.send_signal(signal.SIGKILL)
            victim.wait()
            writers[killed % len(writers)] = subprocess.Popen(command)  # noqa: S603 - a fixed command line of the test
            killed += 1
    finally:
        for writer in writers:
            writer.kill()
            writer.wait()
    cache = RackCache(str(folder), {"TIMEOUT": None})
    begun = time.monotonic()
    cache.incr("calls")
    cache.set("after", 1)
    assert time.monotonic() - begun < 1  # nothing left locked
    for shard in sorted(folder.iterdir()):
        with closing(sqlite3.connect(shard / "cache.db")) as connection:
            assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert killed >= 10


def test_a_shard_another_process_holds_locked_too_long_stops_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "cache"
    cache_shards.probe(folder)
    monkeypatch.setattr(cache_store, "_CHECK_SECONDS", 0.1)
    with closing(
        sqlite3.connect(folder / "003" / cache_store.DATABASE, isolation_level=None)
    ) as held:
        held.execute("BEGIN IMMEDIATE")
        with pytest.raises(ConfigError, match="cache_unusable"):
            cache_store.check(folder)


def test_the_name_of_a_shard_s_database_is_diskcache_s() -> None:
    from diskcache.core import DBNAME  # noqa: PLC0415 - diskcache loads Django

    assert cache_store.DATABASE == DBNAME
