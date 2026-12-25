"""Room for large intermediate data: temporary databases and files in three places (DAT-08).

The places, in this order: `/tmp`, a tmpfs of 128 MiB in memory that keeps three quarters of it
free, so that its databases take at most 32 MiB together; `/config/work/`; `/data/.work/`, where
the volume keeps 1 GiB or 10% of its disk free, the larger. What a place keeps free is its line.
A database goes to the first place with room above the line for the estimate of the use case, and
no file of the place grows past the line, whatever other processes write there meanwhile: a file
measures the free space again after each MiB it grows, so files that grow at the same time may pass
it by a MiB each. A database that runs full while it is filled is dropped and filled once more in
the next place with room. If no place has room, the work ends before it starts, with the space it
needs and the most a place has (`scratch_full`); if it runs full in the last place with room for it
(at most two are tried), or while the use case reads it, it ends with the room the place had and
the most a place has now (`scratch_ran_full`).

The line, and the folder of SQLite's own sort files and temporary tables, come from Aquarium's
SQLite extension scratchvfs (src/native/scratchvfs.c, built into the image as
`/opt/aquarium/lib/scratchvfs.so`): a VFS for each place keeps those files beside the database,
never in the `/tmp` of the process, and counts the writes it refused, so that only a database of
the place running full becomes `scratch_ran_full`. Every process loads the extension at its start
and refuses to start without it (`check`), as with the database engine.

The database is set for speed, since it lives only as long as the work: no journal,
`synchronous=OFF`, an exclusive lock and a small fixed cache. On `/data`, which may be a share, one
process at a time uses the place. Each database is held by its process through a lock file beside
it; the worker's upkeep removes the databases no process holds any more (`remove_unheld`), and a
backup holds none of them.

The local copies a tool gets of remote files lie in a folder of the same places (`held_folder`,
SEC-02), held and cleaned up in the same way; the file gateway keeps them above the line.
"""

import contextlib
import fcntl
import os
import secrets
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import ConfigError
from app.kernel.paths import AppPaths
from app.kernel.scratch import ScratchFullError
from app.platform.sizes import size_text

EXTENSION = Path("/opt/aquarium/lib/scratchvfs.so")
# The folder on the volumes; on /data it sits beside backups/ and the data folders.
TMP = Path("/tmp")  # noqa: S108 - the tmpfs of the container, 128 MiB in memory
CONFIG_FOLDER = "work"
DATA_FOLDER = ".work"
# /tmp lies in memory: it keeps three quarters of its size free.
TMP_KEEP_SHARE = 0.75
# What /config and /data keep free: the larger of both.
KEEP_BYTES = 1024**3
KEEP_SHARE = 0.10
# SQLite's page cache of one database, in KiB (a negative cache_size).
CACHE_KIB = 8192
_LOCK = ".lock"
_DATABASE = ".sqlite"
_FILES = ".files"
_SHARED = ".place.lock"
# A lock file this young may belong to a database whose process has not locked it yet.
_YOUNG_SECONDS = 60

_lock = threading.Lock()
# The name of the VFS of every place this process registered, by its folder and line.
_vfs_names: dict[tuple[str, int, float], str] = {}


@dataclass(frozen=True, slots=True)
class Place:
    """One place for temporary databases.

    Attributes:
        folder: Where the databases lie, an absolute path.
        keep_bytes: The bytes its file system keeps free at least.
        keep_share: The share of its file system's size it keeps free at least; the larger of
            both is the place's line.
        alone: Whether one process at a time uses it (a share may lock badly).
    """

    folder: Path
    keep_bytes: int = KEEP_BYTES
    keep_share: float = KEEP_SHARE
    alone: bool = False


def places(paths: AppPaths, tmp: Path = TMP) -> tuple[Place, ...]:
    """The three places, in the order they are tried."""
    return (
        Place(tmp / "aquarium-work", keep_bytes=0, keep_share=TMP_KEEP_SHARE),
        Place(paths.config / CONFIG_FOLDER),
        Place(paths.data / DATA_FOLDER, alone=True),
    )


def room(place: Place, usage: Callable[[Path], tuple[int, int, int]] = shutil.disk_usage) -> int:
    """The bytes a database may take in this place now; 0 when its volume cannot be read."""
    try:
        probe = place.folder if place.folder.exists() else place.folder.parent
        total, _used, free = usage(probe)
    except OSError:  # the volume is gone or unreadable: no room there
        return 0
    return max(0, free - max(place.keep_bytes, int(total * place.keep_share)))


def check(extension: Path = EXTENSION) -> None:
    """Loads the extension scratchvfs; without it the program does not start.

    Raises:
        ConfigError: The file is missing, or SQLite cannot load it.
    """
    _loaded(extension).close()


def vfs(place: Place) -> str:
    """The name of the place's VFS, which the extension registers once per process.

    Raises:
        ConfigError: The extension is missing, or SQLite cannot load it.
    """
    key = (str(place.folder), place.keep_bytes, place.keep_share)
    with _lock:
        if key not in _vfs_names:
            with closing(_loaded(EXTENSION)) as loader:
                name = loader.execute("SELECT scratch_vfs(?, ?, ?)", key).fetchone()[0]
            _vfs_names[key] = str(name)
        return _vfs_names[key]


def full_writes(name: str) -> int:
    """The writes to files of the VFS `name` that ended with "database or disk is full" so far."""
    with closing(_loaded(EXTENSION)) as loader:
        return int(loader.execute("SELECT scratch_full_writes(?)", (name,)).fetchone()[0])


def _loaded(extension: Path) -> sqlite3.Connection:
    """A connection in memory that loaded the extension; SQLite keeps it loaded for good."""
    if not extension.is_file():
        raise ConfigError("scratch_extension_missing", file=str(extension))
    connection = sqlite3.connect(":memory:")
    try:
        connection.enable_load_extension(True)
        connection.load_extension(str(extension))
        connection.enable_load_extension(False)
    except sqlite3.Error as error:
        connection.close()
        detail = str(error)
        file = str(extension)
        raise ConfigError("scratch_extension_not_loaded", file=file, detail=detail) from error
    return connection


class ScratchPlaces:
    """`ScratchDatabases` in the places of `places`.

    Args:
        chosen: The places, in the order they are tried.
        usage: The disk's total, used and free bytes for the choice of the place; tests pass
            their own. The line itself is always measured on the real disk.
    """

    def __init__(
        self,
        chosen: Sequence[Place],
        usage: Callable[[Path], tuple[int, int, int]] = shutil.disk_usage,
    ) -> None:
        self._places = tuple(chosen)
        self._usage = usage

    @contextlib.contextmanager
    def filled(
        self, estimate: int, fill: Callable[[sqlite3.Connection], None]
    ) -> Iterator[sqlite3.Connection]:
        """A temporary database filled by `fill`, in the first place with room for `estimate`.

        Raises:
            ScratchFullError: No place has room for the estimate (`scratch_full`), or the database
                ran full in the last place with room for it (at most two are tried) or while the
                `with` reads it (`scratch_ran_full`).
        """
        rooms = [(place, room(place, self._usage)) for place in self._places]
        with_room = [(place, free) for place, free in rooms if free >= estimate]
        ran_full: tuple[Place, int, sqlite3.OperationalError] | None = None
        for place, free in with_room[:2]:  # once more in the next place with room, no further
            name = vfs(place)
            before = full_writes(name)
            with _database(place, name) as database:
                try:
                    fill(database)
                except sqlite3.OperationalError as error:
                    ran_full = place, free, _of_the_place(error, name, before)
                    continue  # dropped; once more in the next place
                try:
                    yield database
                except sqlite3.OperationalError as error:
                    ran_full = place, free, _of_the_place(error, name, before)
                    break  # dropped; the work ends
                return
        most = size_text(max(room(place, self._usage) for place in self._places))
        if ran_full is None:
            raise ScratchFullError("scratch_full", needed=size_text(estimate), free=most)
        place, free, cause = ran_full
        folder = str(place.folder)
        raise ScratchFullError(
            "scratch_ran_full", folder=folder, room=size_text(free), free=most
        ) from cause


def _of_the_place(
    error: sqlite3.OperationalError, name: str, before: int
) -> sqlite3.OperationalError:
    """The error when its place ran full, the VFS `name` refused a write since `before`.

    The count is the VFS's in this process: while the process fills several databases of the place
    at once, a refusal of another one counts too, and a full disk under a database elsewhere at
    that moment becomes the place's.

    Raises:
        sqlite3.OperationalError: The error itself otherwise; a disk that is full elsewhere,
            under another database of the use case, stays its own error.
    """
    full = getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL
    if full and full_writes(name) > before:
        return error
    raise error


@contextlib.contextmanager
def _database(place: Place, name: str) -> Iterator[sqlite3.Connection]:
    """A new database in the place, through its VFS `name`, held by its lock file for the `with`.

    It is removed after the `with`, and so are its sort files, which SQLite deletes as it opens
    them.
    """
    place.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with contextlib.ExitStack() as stack:
        if place.alone:
            stack.enter_context(_held(place.folder / _SHARED, wait=True))
        path = place.folder / f"{os.getpid()}-{secrets.token_hex(6)}{_DATABASE}"
        stack.enter_context(_held(path.with_suffix(_LOCK), wait=False))
        stack.callback(path.unlink, missing_ok=True)
        database = sqlite3.connect(f"{path.as_uri()}?vfs={name}", uri=True, isolation_level=None)
        stack.callback(database.close)
        for pragma in (
            "journal_mode = OFF",
            "synchronous = OFF",
            "locking_mode = EXCLUSIVE",
            f"cache_size = -{CACHE_KIB}",
            "temp_store = FILE",
        ):
            database.execute(f"PRAGMA {pragma}")
        yield database


@contextlib.contextmanager
def held_folder(place: Place) -> Iterator[Path]:
    """A new folder in the place, open only to the program's user, removed after the `with`.

    It is held by its lock file like a database, so that the upkeep removes the one of a killed
    process. Several processes may have one in the same place, also in `/data/.work`: each writes
    only into its own.
    """
    place.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = place.folder / f"{os.getpid()}-{secrets.token_hex(6)}{_FILES}"
    with _held(path.with_suffix(_LOCK), wait=False):
        path.mkdir(mode=0o700)
        try:
            yield path
        finally:
            shutil.rmtree(path, ignore_errors=True)  # what stays, the upkeep tries again


@contextlib.contextmanager
def _held(lock: Path, *, wait: bool) -> Iterator[None]:
    """Holds an exclusive lock on the file for the `with`.

    Without waiting for the lock, it removes the file afterward.
    """
    fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        if not wait:
            lock.unlink(missing_ok=True)
        os.close(fd)


def remove_unheld(chosen: Sequence[Place]) -> int:
    """Removes the databases and folders whose process ended without removing them; how many.

    A place that cannot be read is skipped, and so is a lock file that is gone or younger than a
    minute; the next upkeep looks again.
    """
    removed = 0
    for place in chosen:
        try:
            # The folders first: each has its lock file before it is made and until it is gone.
            folders = list(place.folder.glob(f"*{_FILES}"))
            locks = [lock for lock in place.folder.glob(f"*{_LOCK}") if lock.name != _SHARED]
        except OSError:  # the volume is gone or unreadable
            continue
        for lock in locks:
            if not _unheld(lock):
                continue
            try:
                lock.with_suffix(_DATABASE).unlink(missing_ok=True)
                shutil.rmtree(lock.with_suffix(_FILES), ignore_errors=True)
                lock.unlink(missing_ok=True)
            except OSError:  # the volume turned read-only or went away
                continue
            removed += 1
        for folder in folders:  # those a removal left behind without their lock file
            if folder.exists() and not folder.with_suffix(_LOCK).exists():
                shutil.rmtree(folder, ignore_errors=True)
                removed += not folder.exists()
    return removed


def _unheld(lock: Path) -> bool:
    """Whether the lock file is left over: old enough, and no process holds it."""
    try:
        if time.time() - lock.lstat().st_mtime < _YOUNG_SECONDS:
            return False  # its process may lock it in a moment
        fd = os.open(lock, os.O_RDWR | os.O_NOFOLLOW)
    except OSError:  # gone meanwhile: its process ended and removed it
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:  # its process still works with it, or the lock cannot be tested here
        return False
    finally:
        os.close(fd)
    return True
