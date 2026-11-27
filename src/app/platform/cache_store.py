"""The folder of the cache every process of the container shares (DAT-18), without diskcache.

diskcache keeps the entries in SQLite files, spread over `SHARDS` shards in one folder, each with
a writer of its own; SQLite's locks are file locks, which the kernel frees when a process dies,
so `kill -9` leaves nothing locked. The shards are platform/cache_shards.py, Django's backend is
platform/cache_backend.py. This module holds what every process checks at its start, also those
that never load Django, such as `serve` itself and `health`: importing diskcache loads Django.

The program works with this cache or not at all. Every process checks before its first database
(`check`): a tmpfs in the container, a plain folder with the rights 0770 of a user or group the
process belongs to, and that every shard opens as a database whose write lock it gets. A process
with Django probes further (platform/cache_shards.py: write, count, read, remove on every shard).
If anything fails, the process refuses to start with the reason.

The folder has the rights of `/config` (CTR-13): every user ID of the program's group reads and
writes it, no other; shard folders 0770, files 0660. `serve` empties it at its start (`empty`).
"""

import contextlib
import os
import shutil
import sqlite3
from pathlib import Path

from app.kernel.errors import AdapterError, ConfigError
from app.kernel.paths import CACHE_MOUNT
from app.platform import group_folder
from app.platform.volumes import MOUNTS, file_system

# Writers of one shard wait for each other; more shards, fewer waits (`cache_waits` in /metrics
# counts them).
SHARDS = 16
# How long SQLite waits for a lock before diskcache tries again.
WAIT_SECONDS = 0.1
# The counts, such as those of the API calls, have shards of their own that never drop an entry
# to make room: only its time ends it. Their keys start with `COUNT`.
COUNT = "count:"
COUNT_SHARDS = 4
# The tmpfs the container gives the cache at least; smaller, the program refuses to start,
# instead of running full later. compose.yaml gives it a third of the host's memory, as a ceiling:
# what the entries hold is the memory regulator's budget, at most half the tmpfs
# (platform/memory_regulator.py).
TMPFS_BYTES = 64 * 1024 * 1024
FILE_MODE = 0o660
# diskcache's name of each shard's database.
DATABASE = "cache.db"
# How long the check at the start waits for a shard's write lock.
_CHECK_SECONDS = 5.0
# How often each folder was emptied in this process; the open shards of an older count are gone.
_EMPTIED: dict[Path, int] = {}


class CacheError(AdapterError):
    """The rack cache cannot be read or written: the request or command fails (DAT-18)."""


def check(folder: Path, mounts: Path = MOUNTS) -> None:
    """Refuses to start without a usable rack cache, in every process (DAT-18, CTR-13).

    Creates the folder when it is missing, as the first process of a container does.

    Args:
        folder: The cache's folder.
        mounts: The mount table, for the tmpfs.

    Raises:
        ConfigError: The folder is not on a tmpfs of at least `TMPFS_BYTES`, is no plain folder
            with the rights 0770, belongs to another user and group, or a shard does not open or
            lock.
    """
    check_folder(folder, mounts)
    shards = [*folder.glob(f"[0-9][0-9][0-9]/{DATABASE}"), *folder.glob(f"counts/*/{DATABASE}")]
    for shard in sorted(shards):
        try:
            connection = sqlite3.connect(shard, timeout=_CHECK_SECONDS, isolation_level=None)
            try:
                (version,) = connection.execute("PRAGMA user_version").fetchone()
                connection.execute("BEGIN")
                connection.execute(f"PRAGMA user_version = {int(version)}")  # the write lock
                connection.execute("ROLLBACK")
            finally:
                connection.close()
        except sqlite3.Error as error:
            raise ConfigError("cache_unusable", folder=str(folder), detail=str(error)) from error


def tmpfs_bytes(folder: Path) -> int | None:
    """The size of the file system the folder is on: the tmpfs's ceiling; `None` when unknown."""
    try:
        space = os.statvfs(folder)
    except OSError:
        return None
    return space.f_blocks * space.f_frsize


def entries(folder: Path) -> int | None:
    """How many entries the shards of the entries hold now, without the counts' shards.

    diskcache keeps the number in each shard's table `Settings` (`count`); read without a lock
    of the shards' writers. `None` while no shard exists, or when one cannot be read.
    """
    shards = sorted(path for path in folder.glob(f"*/{DATABASE}") if path.parent.name.isdigit())
    if not shards:
        return None
    found = 0
    for shard in shards:
        try:
            with contextlib.closing(sqlite3.connect(f"{shard.as_uri()}?mode=ro", uri=True)) as db:
                row = db.execute("SELECT value FROM Settings WHERE key = 'count'").fetchone()
        except sqlite3.Error:
            return None
        found += int(row[0]) if row else 0
    return found


def check_folder(folder: Path, mounts: Path = MOUNTS) -> None:
    """Checks the tmpfs and the folder's rights, and makes the folder when it is missing.

    Raises:
        ConfigError: As `check`, the shards left out.
    """
    _check_mount(folder, mounts)
    _check_folder(folder)


def empty(folder: Path, mounts: Path = MOUNTS) -> None:
    """Empties the folder at the start of `serve`, before its workers.

    The shards of this process that were open are opened anew at their next use.

    Raises:
        ConfigError: As `check_folder`, or an entry cannot be removed.
    """
    check_folder(folder, mounts)
    _EMPTIED[folder] = _EMPTIED.get(folder, 0) + 1
    try:
        for entry in folder.iterdir():
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
    except OSError as error:
        raise ConfigError("cache_unusable", folder=str(folder), detail=str(error)) from error


def emptied(folder: Path) -> int:
    """How often `empty` emptied the folder in this process."""
    return _EMPTIED.get(folder, 0)


def _check_mount(folder: Path, mounts: Path) -> None:
    if not folder.is_relative_to(CACHE_MOUNT):
        return  # outside the container: the dev container's and the tests' folders
    if file_system(CACHE_MOUNT, mounts) != "tmpfs":
        raise ConfigError("cache_not_tmpfs", folder=str(CACHE_MOUNT))
    space = os.statvfs(CACHE_MOUNT)
    size = space.f_blocks * space.f_frsize
    if size < TMPFS_BYTES:
        raise ConfigError(
            "cache_tmpfs_too_small",
            folder=str(CACHE_MOUNT),
            size=f"{size // 1024 // 1024} MiB",
            needed=f"{TMPFS_BYTES // 1024 // 1024} MiB",
        )


def _check_folder(folder: Path) -> None:
    match group_folder.problem(folder):
        case None:
            return
        case "unusable", details:
            raise ConfigError("cache_unusable", folder=str(folder), detail=details["detail"])
        case "foreign", details:
            raise ConfigError(
                "cache_folder_foreign",
                folder=str(folder),
                user=details["user"],
                owner=details["owner"],
            )
        case _, details:
            raise ConfigError("cache_folder_unsafe", folder=str(folder), mode=details["mode"])
