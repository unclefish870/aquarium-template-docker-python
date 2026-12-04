"""DAT-08: large intermediate data in a temporary SQLite database, in the first place with room."""

import contextlib
import os
import shutil
import sqlite3
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from app.kernel.errors import ConfigError
from app.kernel.paths import AppPaths
from app.kernel.scratch import ScratchDatabases, ScratchFullError
from app.platform import scratch
from app.platform.scratch import (
    KEEP_BYTES,
    KEEP_SHARE,
    TMP_KEEP_SHARE,
    Place,
    ScratchPlaces,
    places,
    remove_unheld,
    room,
)

GIB = 1024**3
MIB = 1024**2
# A line no disk lies below: the place refuses every write that makes a file larger.
NO_ROOM = 1.0
# A sort of about 4 MB, which spills into sort files once the cache is small.
SORT = (
    "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 20000)"
    " SELECT randomblob(200) AS b FROM n ORDER BY b"
)

# Rows of about 1 KiB each, `count` of them, with the value `value` (SQL of the row number `i`).
ROWS = (
    "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < {count})"
    " INSERT INTO t SELECT {value} FROM n"
)

Usage = Callable[[Path], tuple[int, int, int]]


def _paths(tmp_path: Path) -> AppPaths:
    return AppPaths(tmp_path, tmp_path / "config", tmp_path / "data", tmp_path / "secrets")


def _places(tmp_path: Path) -> tuple[Place, ...]:
    """The three places below tmp_path, without a line: the test's own disk decides nothing."""
    chosen = places(_paths(tmp_path), tmp_path / "tmp")
    return tuple(replace(place, keep_bytes=0, keep_share=0.0) for place in chosen)


def _usage(free: dict[str, int], total: int = 100 * GIB) -> Usage:
    """A fake of disk_usage: the free bytes of the place the path names."""

    def usage(path: Path) -> tuple[int, int, int]:
        name = next(part for part in reversed(path.parts) if part in free)
        return total, total - free[name], free[name]

    return usage


ROOMY = _usage({"tmp": 100 * MIB, "config": 50 * GIB, "data": 50 * GIB})


def _rows(database: sqlite3.Connection) -> None:
    database.execute("CREATE TABLE item (key TEXT)")
    database.executemany("INSERT INTO item VALUES (?)", [(str(n),) for n in range(1000)])


def _nothing(_database: sqlite3.Connection) -> None:
    """Fills nothing: the database stays without a page."""


def _full_elsewhere(_database: sqlite3.Connection) -> None:
    """Writes past the end of another database, as a full disk under it would refuse it."""
    with closing(sqlite3.connect(":memory:")) as other:
        other.execute("PRAGMA max_page_count = 1")
        other.execute("CREATE TABLE t (x)")


def _sort_files() -> set[str]:
    """This process's open temporary files of SQLite, which it deletes as it opens them."""
    found = set()
    for fd in Path("/proc/self/fd").iterdir():
        with contextlib.suppress(OSError):  # an fd that closed meanwhile
            target = str(fd.readlink())
            if "/etilqs_" in target:
                found.add(target.removesuffix(" (deleted)"))
    return found


def _filled_up(monkeypatch: pytest.MonkeyPatch, *folders: Path) -> None:
    """The disks of these places fill up after the choice: their VFS refuses every growing write."""
    real = scratch.vfs

    def vfs(place: Place) -> str:
        return real(replace(place, keep_share=NO_ROOM) if place.folder in folders else place)

    monkeypatch.setattr(scratch, "vfs", vfs)


@pytest.fixture
def shm() -> Iterator[Path]:
    """A folder in /dev/shm, a tmpfs of the dev container that only its own processes fill.

    The tests of the line need a disk whose free space changes only with what they write; they are
    marked `serial`, so no other test of the container writes there meanwhile.
    """
    folder = Path(tempfile.mkdtemp(prefix="scratch-line-", dir="/dev/shm"))
    yield folder
    shutil.rmtree(folder)


def _lined(folder: Path, above: int) -> str:
    """The VFS of a place in `folder` whose line lies `above` bytes below the free space now."""
    disk = os.statvfs(folder)
    line = disk.f_bavail * disk.f_frsize - above
    return scratch.vfs(Place(folder, keep_bytes=line, keep_share=0.0))


def _connected(path: Path, name: str) -> sqlite3.Connection:
    """The database `path` through the VFS `name`, set as the platform sets its databases."""
    database = sqlite3.connect(f"{path.as_uri()}?vfs={name}", uri=True, isolation_level=None)
    for pragma in ("journal_mode = OFF", "synchronous = OFF", f"cache_size = -{scratch.CACHE_KIB}"):
        database.execute(f"PRAGMA {pragma}")
    return database


def _left_over(folder: Path, name: str, age: float) -> Path:
    """The database and lock file a process left `age` seconds ago; returns the lock file."""
    folder.mkdir(parents=True, exist_ok=True)
    folder.joinpath(f"{name}.sqlite").write_bytes(b"x")
    lock = folder / f"{name}.lock"
    lock.write_bytes(b"")
    then = time.time() - age
    os.utime(lock, (then, then))
    return lock


def test_the_first_place_with_room_takes_the_database_and_it_is_gone_after(tmp_path: Path) -> None:
    chosen = _places(tmp_path)
    sort_folder = os.environ.get("SQLITE_TMPDIR")
    databases: ScratchDatabases = ScratchPlaces(chosen, ROOMY)
    with databases.filled(MIB, _rows) as database:
        assert database.execute("SELECT count(*) FROM item").fetchone() == (1000,)
        (file,) = chosen[0].folder.glob("*.sqlite")
        settings = [
            database.execute(f"PRAGMA {name}").fetchone()[0]
            for name in ("journal_mode", "synchronous", "locking_mode", "temp_store")
        ]
        assert settings == ["off", 0, "exclusive", 1]
    assert not file.exists()
    assert list(chosen[0].folder.iterdir()) == []
    assert os.environ.get("SQLITE_TMPDIR") == sort_folder  # the process keeps its own


def test_each_place_keeps_its_line_free(tmp_path: Path) -> None:
    tmp, config, data = places(_paths(tmp_path), tmp_path / "tmp")
    assert (tmp.keep_bytes, tmp.keep_share, tmp.alone) == (0, TMP_KEEP_SHARE, False)
    assert (config.keep_bytes, config.keep_share, config.alone) == (KEEP_BYTES, KEEP_SHARE, False)
    assert (data.keep_bytes, data.keep_share, data.alone) == (KEEP_BYTES, KEEP_SHARE, True)
    # /tmp of 128 MiB keeps 96 MiB free: a quarter for the databases, less when others use it.
    assert room(tmp, _usage({"tmp": 128 * MIB}, total=128 * MIB)) == 32 * MIB
    assert room(tmp, _usage({"tmp": 100 * MIB}, total=128 * MIB)) == 4 * MIB
    assert room(config, _usage({"config": 15 * GIB})) == 5 * GIB  # 10 % of 100 GiB stays free
    assert room(data, _usage({"data": 2 * GIB}, total=5 * GIB)) == 2 * GIB - KEEP_BYTES
    assert room(data, _usage({"data": GIB // 2}, total=5 * GIB)) == 0


def test_a_volume_that_cannot_be_read_has_no_room(tmp_path: Path) -> None:
    def unreadable(_path: Path) -> tuple[int, int, int]:
        raise PermissionError(13, "Permission denied")

    assert room(Place(tmp_path / "gone" / "data" / ".work")) == 0  # its volume went away
    assert room(_places(tmp_path)[1], unreadable) == 0


def test_a_large_estimate_goes_to_the_next_place_and_none_with_room_ends_before(
    tmp_path: Path,
) -> None:
    chosen = _places(tmp_path)
    usage = _usage({"tmp": 100 * MIB, "config": GIB, "data": 30 * GIB})
    with ScratchPlaces(chosen, usage).filled(5 * GIB, _rows):
        assert list(chosen[2].folder.glob("*.sqlite"))
    with (
        pytest.raises(ScratchFullError) as full,
        ScratchPlaces(chosen, usage).filled(50 * GIB, _rows),
    ):
        pass
    assert full.value.message_key == "scratch_full"
    assert full.value.params == {"needed": "53.7 GB", "free": "32.2 GB"}


def test_a_database_whose_place_runs_full_is_filled_once_more_in_the_next_place_with_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp, config, data = chosen = _places(tmp_path)
    usage = _usage({"tmp": 100 * MIB, "config": 0, "data": 50 * GIB})
    _filled_up(monkeypatch, tmp.folder)
    with ScratchPlaces(chosen, usage).filled(MIB, _rows) as database:
        assert database.execute("SELECT count(*) FROM item").fetchone() == (1000,)
        assert list(data.folder.glob("*.sqlite"))  # /config has no room for it
    assert list(tmp.folder.glob("*.sqlite")) == []
    _filled_up(monkeypatch, tmp.folder, data.folder)
    with (
        pytest.raises(ScratchFullError) as full,
        ScratchPlaces(chosen, usage).filled(MIB, _rows),
    ):
        pass
    assert full.value.message_key == "scratch_ran_full"
    assert full.value.params == {"folder": str(data.folder), "room": "53.7 GB", "free": "53.7 GB"}
    assert isinstance(full.value.__cause__, sqlite3.OperationalError)
    assert list(config.folder.glob("*.sqlite")) == []


def test_its_place_running_full_while_the_with_reads_it_ends_the_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(scratch, "CACHE_KIB", 64)
    tmp = _places(tmp_path)[0]
    _filled_up(monkeypatch, tmp.folder)
    with (
        pytest.raises(ScratchFullError) as full,
        ScratchPlaces((tmp,), ROOMY).filled(MIB, _nothing) as database,
    ):
        database.execute(SORT).fetchall()  # its sort files reach the line
    assert full.value.message_key == "scratch_ran_full"
    assert full.value.params == {"folder": str(tmp.folder), "room": "104.9 MB", "free": "104.9 MB"}
    assert list(tmp.folder.glob("*.sqlite")) == []


def test_a_disk_full_under_another_database_stays_its_own_error(tmp_path: Path) -> None:
    chosen = _places(tmp_path)
    tries: list[sqlite3.Connection] = []

    def fill(database: sqlite3.Connection) -> None:
        tries.append(database)
        _full_elsewhere(database)

    with (
        pytest.raises(sqlite3.OperationalError, match="full"),
        ScratchPlaces(chosen, ROOMY).filled(MIB, fill),
    ):
        pass
    assert len(tries) == 1  # no second place: its own place did not run full
    with (
        pytest.raises(sqlite3.OperationalError, match="full"),
        ScratchPlaces(chosen, ROOMY).filled(MIB, _rows) as database,
    ):
        _full_elsewhere(database)


def test_sort_files_lie_beside_their_database_in_two_places_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(scratch, "CACHE_KIB", 64)
    tmp, config, _data = _places(tmp_path)
    before = _sort_files()
    with (
        ScratchPlaces((tmp,), ROOMY).filled(MIB, _nothing) as first,
        ScratchPlaces((config,), ROOMY).filled(MIB, _nothing) as second,
    ):
        sorting = [database.execute(SORT) for database in (first, second)]
        for cursor in sorting:
            cursor.fetchone()  # sorted; its files stay open until the last row
        assert {Path(file).parent for file in _sort_files() - before} == {tmp.folder, config.folder}
        for cursor in sorting:
            assert len(cursor.fetchall()) == 20000 - 1
    assert _sort_files() - before == set()


def test_a_place_has_one_vfs_in_a_process_and_counts_its_full_writes(tmp_path: Path) -> None:
    tmp, config, _data = _places(tmp_path)
    assert scratch.vfs(tmp) == scratch.vfs(tmp) != scratch.vfs(config)
    assert scratch.vfs(replace(tmp, keep_share=0.5)) != scratch.vfs(tmp)  # another line
    strict = scratch.vfs(replace(tmp, keep_share=NO_ROOM))
    assert scratch.full_writes(strict) == 0
    tmp.folder.mkdir(parents=True)  # the VFS measures the disk of its folder
    uri = f"{(tmp.folder / 'probe.sqlite').as_uri()}?vfs={strict}"
    with (
        closing(sqlite3.connect(uri, uri=True)) as database,
        pytest.raises(sqlite3.OperationalError, match="full"),
    ):
        database.execute("CREATE TABLE t (x)")
    assert scratch.full_writes(strict) == 1
    assert scratch.full_writes(scratch.vfs(tmp)) == 0
    with pytest.raises(sqlite3.OperationalError, match="no VFS of scratch_vfs"):
        scratch.full_writes("unix")


@pytest.mark.serial
def test_a_growing_file_stops_at_the_line_of_its_place(shm: Path) -> None:
    """DAT-08: the write that would pass the line ends with SQLITE_FULL, and the VFS counts it."""
    above = 15 * MIB + MIB // 2  # not a whole MiB: a file measures again after each MiB it grows
    name = _lined(shm, above)
    before = scratch.full_writes(name)
    path = shm / "grows.sqlite"
    with closing(_connected(path, name)) as database:
        database.execute("CREATE TABLE t (x)")
        with pytest.raises(sqlite3.OperationalError) as full:
            database.execute(ROWS.format(count=60_000, value="randomblob(1000)"))  # about 60 MiB
    assert full.value.sqlite_errorcode == sqlite3.SQLITE_FULL
    assert scratch.full_writes(name) > before
    taken = path.stat().st_blocks * 512  # a page SQLite skipped takes no space
    assert above - MIB < taken <= above


@pytest.mark.serial
def test_a_growing_file_measures_again_what_others_left_free(shm: Path) -> None:
    """DAT-08: when another process fills the place, a growing database stops within a MiB, also
    when SQLite announced more growth before (its pages waiting in the cache)."""
    name = _lined(shm, 64 * MIB)
    path = shm / "grows.sqlite"
    written: list[int] = []

    def beside(row: int) -> int:
        """At 12 MiB of rows, 8 of them in the cache, another file takes 62 MiB of the 64."""
        if row == 12_000:
            with (shm / "other").open("wb") as other:
                os.posix_fallocate(other.fileno(), 0, 62 * MIB)
            written.append(path.stat().st_size)
        return 0

    with closing(_connected(path, name)) as database:
        database.create_function("beside", 1, beside)
        database.execute("CREATE TABLE t (x)")
        with pytest.raises(sqlite3.OperationalError) as full:
            database.execute(ROWS.format(count=30_000, value="randomblob(1000 + beside(i))"))
    assert full.value.sqlite_errorcode == sqlite3.SQLITE_FULL
    assert written[0] > 2 * MIB  # the database had grown before
    assert path.stat().st_size <= written[0] + MIB


@pytest.mark.serial
def test_a_file_that_shrank_measures_its_growth_again(shm: Path) -> None:
    """DAT-08: what a file was allowed before it shrank does not let it grow again unmeasured."""
    name = _lined(shm, 64 * MIB)
    path = shm / "shrinks.sqlite"
    with closing(_connected(path, name)) as database:
        database.execute("CREATE TABLE t (x)")
        database.execute(ROWS.format(count=8_000, value="randomblob(1000)"))
        database.execute("DELETE FROM t")
        database.execute("VACUUM")  # truncates the file
        shrunk = path.stat().st_size
        with (shm / "other").open("wb") as other:
            os.posix_fallocate(other.fileno(), 0, 64 * MIB)  # another process takes the room
        with pytest.raises(sqlite3.OperationalError) as full:
            database.execute(ROWS.format(count=4_000, value="randomblob(1000)"))
    assert full.value.sqlite_errorcode == sqlite3.SQLITE_FULL
    assert shrunk < MIB
    assert path.stat().st_size == shrunk


def _sorted(path: Path, name: str) -> int:
    """The rows of `path` sorted through the VFS `name`, with a cache so small the sort spills."""
    uri = f"{path.as_uri()}?vfs={name}&mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as reader:
        reader.execute("PRAGMA cache_size = -256")  # sort files of about 1 MiB each
        return len(reader.execute("SELECT x FROM t ORDER BY x").fetchall())


@pytest.mark.serial
def test_sort_files_finish_with_room_above_the_line_and_stop_at_it(shm: Path) -> None:
    """DAT-08: a sort read through a place with room finishes; past the line its sort files end
    with SQLITE_FULL, counted, and none stays open."""
    path = shm / "rows.sqlite"
    with closing(_connected(path, scratch.vfs(Place(shm, keep_bytes=0, keep_share=0.0)))) as rows:
        rows.execute("CREATE TABLE t (x)")
        rows.execute(ROWS.format(count=13_000, value="randomblob(1000)"))  # about 13 MiB
    before = _sort_files()
    roomy = _lined(shm, 64 * MIB)
    counted = scratch.full_writes(roomy)
    assert _sorted(path, roomy) == 13_000
    assert scratch.full_writes(roomy) == counted
    strict = _lined(shm, 2 * MIB)
    counted = scratch.full_writes(strict)
    with pytest.raises(sqlite3.OperationalError) as full:
        _sorted(path, strict)
    assert full.value.sqlite_errorcode == sqlite3.SQLITE_FULL
    assert scratch.full_writes(strict) > counted
    assert _sort_files() - before == set()


@pytest.mark.parametrize(
    ("arguments", "refusal"),
    [
        (("relative", 0, 0.0), "the folder is no absolute path"),
        ((1, 0, 0.0), "the folder is no text"),
        (("/x\x00y", 0, 0.0), "the folder is no absolute path"),
        (("/" + "a" * 1000, 0, 0.0), "the folder is too long"),
        (("/x", -1, 0.0), "keep_bytes is no whole number"),
        (("/x", 1.5, 0.0), "keep_bytes is no whole number"),
        (("/x", 0, 1.5), "keep_share is no number from 0 to 1"),
        (("/x", 0, "half"), "keep_share is no number from 0 to 1"),
    ],
)
def test_the_extension_refuses_a_place_it_cannot_serve(
    arguments: tuple[object, object, object], refusal: str
) -> None:
    with closing(sqlite3.connect(":memory:")) as loader:
        loader.enable_load_extension(True)
        loader.load_extension(str(scratch.EXTENSION))
        with pytest.raises(sqlite3.OperationalError, match=refusal):
            loader.execute("SELECT scratch_vfs(?, ?, ?)", arguments).fetchone()


def test_a_missing_or_damaged_extension_stops_the_start(tmp_path: Path) -> None:
    scratch.check()
    extension = tmp_path / "scratchvfs.so"
    with pytest.raises(ConfigError) as refused:
        scratch.check(extension)
    assert refused.value.message_key == "scratch_extension_missing"
    assert refused.value.params == {"file": str(extension)}
    extension.write_bytes(b"not a shared library")
    with pytest.raises(ConfigError) as refused:
        scratch.check(extension)
    assert refused.value.message_key == "scratch_extension_not_loaded"
    assert refused.value.params["file"] == str(extension)


def test_the_upkeep_removes_what_an_ended_process_left_and_nothing_in_use(tmp_path: Path) -> None:
    chosen = _places(tmp_path)
    old = _left_over(chosen[1].folder, "7-ab", age=3600)
    young = _left_over(chosen[1].folder, "8-cd", age=5)  # its process may lock it in a moment
    with ScratchPlaces(chosen, ROOMY).filled(MIB, _rows):
        (in_use,) = chosen[0].folder.glob("*.lock")
        os.utime(in_use, (0, 0))
        assert remove_unheld(chosen) == 1
        assert list(chosen[0].folder.glob("*.sqlite"))  # held by its process, kept
    assert not old.exists()
    assert not old.with_suffix(".sqlite").exists()
    assert young.exists()
    assert young.with_suffix(".sqlite").exists()


def test_the_upkeep_skips_a_lock_that_vanishes_and_a_place_it_cannot_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chosen = _places(tmp_path)
    left = _left_over(chosen[1].folder, "7-ab", age=3600)
    vanished = chosen[1].folder / "9-ef.lock"  # its process removed it after the listing
    listed = Path.glob

    def glob(self: Path, pattern: str) -> Iterator[Path]:
        if self == chosen[0].folder:
            raise PermissionError(13, "Permission denied")
        found = list(listed(self, pattern))
        return iter([vanished, *found] if self == chosen[1].folder else found)

    monkeypatch.setattr(Path, "glob", glob)
    assert remove_unheld(chosen) == 1
    assert not left.exists()
