"""The shards of the cache every process of the container shares (DAT-18): diskcache's files.

Each shard is diskcache's `Cache` with the program's `Disk` (platform/cache_disk.py, never
pickle) and settings; a key's shard is the same in every process. Importing diskcache loads Django,
so only processes with Django import this module; the check of every process is
platform/cache_store.py.
"""

import os
import sqlite3
import stat
import threading
import weakref
from pathlib import Path

from diskcache.core import DEFAULT_SETTINGS, Cache, Timeout

from app.kernel.errors import ConfigError
from app.platform import group_folder
from app.platform.cache_disk import SafeJSONDisk, UnsafeEntry
from app.platform.cache_store import (
    COUNT_SHARDS,
    DATABASE,
    FILE_MODE,
    SHARDS,
    SIZE_LIMIT,
    WAIT_SECONDS,
    check_folder,
    emptied,
)
from app.platform.database import shared_file
from app.platform.volumes import MOUNTS

_SETTINGS: dict[str, object] = {
    "size_limit": SIZE_LIMIT // SHARDS,
    # Removes the oldest writes first; reading writes nothing ("least-recently-used" would).
    "eviction_policy": "least-recently-stored",
    # Nothing to sync: the tmpfs is empty after every start anyway.
    "sqlite_synchronous": 0,
    # Keeps each shard's write-ahead log near 400 KiB.
    "sqlite_wal_autocheckpoint": 100,
    "statistics": 0,
    "tag_index": 0,
}
# The counts: never dropped to make room, only when their time ends.
_COUNT_SETTINGS = {**_SETTINGS, "eviction_policy": "none"}
_PRAGMAS = sorted(
    {key for key in DEFAULT_SETTINGS if key.startswith("sqlite_")}
    | {key for key in _SETTINGS if key.startswith("sqlite_")}
)
# Connections a forked child inherited (`_close`).
_INHERITED: list[sqlite3.Connection] = []


def probe(folder: Path, mounts: Path = MOUNTS) -> None:
    """Writes, counts, reads and removes an entry on every shard, at the start of a process.

    Raises:
        ConfigError: As `cache_store.check`, or a shard fails the probe.
    """
    key = f"probe:{os.getpid()}:{threading.get_ident()}"
    try:
        for shard in shards_of(folder, mounts).every:
            shard.set(key, 1, 60, retry=True)
            if shard.incr(key, 1, None, retry=True) != 2 or shard.get(key, retry=True) != 2:  # noqa: PLR2004 - one and one
                raise ConfigError("cache_unusable", folder=str(folder), detail="the probe differs")
            shard.delete(key, retry=True)
    except (sqlite3.Error, OSError, Timeout, UnsafeEntry) as error:
        raise ConfigError("cache_unusable", folder=str(folder), detail=str(error)) from error


class _Shard(Cache):  # type: ignore[misc]  # diskcache brings no types
    """One shard: diskcache's `Cache`, whose connections a forked child never closes.

    diskcache closes a connection it finds in a new process; SQLite forbids using or closing one
    a child inherited, and closing could remove the parent's write-ahead log. Here each thread's
    connection closes when the thread ends or the shard goes, and only in its own process.
    """

    @property
    def _con(self) -> sqlite3.Connection:
        held: _Held | None = getattr(self._local, "held", None)
        if held is not None and held.pid == os.getpid():
            return held.connection
        # Only this thread uses it; another one may close it, once its own thread has ended.
        connection = sqlite3.connect(
            Path(self._directory) / DATABASE,
            timeout=self._timeout,
            isolation_level=None,
            check_same_thread=False,
        )
        self._local.held = _Held(connection)
        for key in _PRAGMAS:  # per connection; the settings of this program, not the file's
            value = getattr(self, key, None)
            if value is not None:
                self.reset(key, value, update=False)
        return connection

    def close(self) -> None:
        held: _Held | None = getattr(self._local, "held", None)
        self._local.held = None
        if held is not None:
            held.release()


class Shards:
    """The shards of one folder in one process, shared by its threads.

    `entries` for everything the cache may drop to make room, `counts` for the counts.
    """

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.emptied = emptied(folder)
        self.entries = tuple(
            _shard(folder / f"{number:03d}", _SETTINGS) for number in range(SHARDS)
        )
        counts = folder / "counts"
        group_folder.make(counts)
        self.counts = tuple(
            _shard(counts / f"{number:03d}", _COUNT_SETTINGS) for number in range(COUNT_SHARDS)
        )
        self.every = self.entries + self.counts
        self._hash = self.entries[0].disk.hash

    def of(self, name: str, *, count: bool) -> _Shard:
        """The shard that holds the entry, the same in every process.

        Args:
            name: The entry's name as stored.
            count: The entry is a count (`COUNT`), in the shards that never drop one.
        """
        shards = self.counts if count else self.entries
        number: int = self._hash(name) % len(shards)
        return shards[number]

    @property
    def gone(self) -> bool:
        """Whether `serve` emptied the folder since these opened: its files are new."""
        return emptied(self.folder) != self.emptied


# The open shards per process and folder, as long as a cache object uses them.
_OPEN: weakref.WeakValueDictionary[tuple[int, Path], Shards] = weakref.WeakValueDictionary()
_OPENING = threading.Lock()


def shards_of(folder: Path, mounts: Path = MOUNTS) -> Shards:
    """The open shards of the folder in this process; opened, after the checks, when none are.

    Raises:
        ConfigError: As `cache_store.check_folder`.
    """
    with _OPENING:
        found = _OPEN.get((os.getpid(), folder))
        if found is None or found.gone:
            check_folder(folder, mounts)
            found = _OPEN[os.getpid(), folder] = Shards(folder)
        return found


def _shard(path: Path, settings: dict[str, object]) -> _Shard:
    """Opens a shard whose folder and files every user ID of the group writes (CTR-13)."""
    group_folder.make(path)
    database = path / DATABASE
    shared_file(database)  # SQLite gives its -wal and -shm the same rights
    info = database.stat()
    if info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) != FILE_MODE:
        database.chmod(FILE_MODE)  # the umask took bits away
    return _Shard(str(path), timeout=WAIT_SECONDS, disk=SafeJSONDisk, **settings)


class _Held:
    """One thread's connection, closed when the thread ends or the shard goes.

    Both drop the thread's local values, and with them this object; `release` closes it earlier.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.pid = os.getpid()
        self.release = weakref.finalize(self, _close, connection, self.pid)


def _close(connection: sqlite3.Connection, pid: int) -> None:
    """Closes the connection in the process that opened it; a forked child keeps it unused."""
    if os.getpid() == pid:
        connection.close()
    else:
        _INHERITED.append(connection)
