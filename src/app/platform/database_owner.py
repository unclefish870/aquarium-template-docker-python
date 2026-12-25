"""One container at a time on the databases of a config volume (DAT-11, CTR-13).

The processes of a database share the database engine's files in `/dev/shm`
(platform/database_engine.py), and each container has a `/dev/shm` of its own. Two containers on the
same `/config` would each keep their own sidecars of the same database: neither sees the other's
commits, and the last one to close folds its log over the other's. `serve`'s instance lock keeps a
second `serve` away, but not a command in a second container, with or without `serve` in the first.

So every process that works with the databases holds a shared lock on `locks/databases.users`
for as long as it lives, and the first one of its container writes the container's mark into
`locks/databases.owner`. The mark lies in `/dev/shm` (`MARK`), made once per container: the
processes that share it share the sidecars, also containers with a shared `/dev/shm`. A process
of another mark finds the users' lock held and is refused, until every user of the first
container ended. A lock of the kernel ends with its process, also after `docker kill`, so no mark
outlives its container's processes. `locks/` is never backed up or restored.
"""

import contextlib
import os
import secrets
import threading
from pathlib import Path

from app.kernel.errors import BlockedError
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.database_engine import SIDECARS

USERS = "databases.users"
OWNER = "databases.owner"
# Held while a process reads the users' lock and writes the owner, so that two never cross.
CLAIMING = "databases.owner.lock"
MARK = "container.id"

_lock = threading.Lock()
# The users' locks this process holds, by the folder of the locks; they stay until it ends.
_held: dict[Path, contextlib.ExitStack] = {}


def mark(folder: Path = SIDECARS) -> str:
    """The mark of this container: made by the first process that asks, read by the others.

    The folder is the database engine's, which the caller has checked already
    (`database_engine.load`).
    """
    found = read_mark(folder)
    if found is not None:
        return found
    temporary = folder / f".{MARK}.{os.getpid()}"
    temporary.write_text(secrets.token_hex(16), encoding="utf-8")  # not /config: /dev/shm
    try:
        # Never replaces a mark another process made meanwhile.
        os.link(temporary, folder / MARK)  # not /config: /dev/shm
    except FileExistsError:
        pass
    finally:
        temporary.unlink()  # not /config: /dev/shm
    return str(read_mark(folder))


def read_mark(folder: Path = SIDECARS) -> str | None:
    """The mark of this container, `None` while no process of it has made one."""
    try:
        return (folder / MARK).read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None


def claim(lock_folder: Path, folder: Path = SIDECARS) -> None:
    """Holds the databases of the volume for this container, as one of their users, for good.

    Args:
        lock_folder: The volume's lock folder (`AppPaths.locks`).
        folder: Where the mark lies, the database engine's sidecars.

    Raises:
        BlockedError: `database_other_container`, processes of another container work with the
            databases.
        AdapterError: A lock file cannot be created or locked.
    """
    with _lock:
        if lock_folder in _held:
            return
        mine = mark(folder)
        with locks.held(lock_folder / CLAIMING):
            used = locks.is_held(lock_folder / USERS)
            if used and _owner(lock_folder) != mine:
                raise BlockedError("database_other_container", folder=str(lock_folder.parent))
            if not used:
                _write_owner(lock_folder, mine)
            stack = contextlib.ExitStack()
            stack.enter_context(locks.held(lock_folder / USERS, shared=True))
            _held[lock_folder] = stack


def foreign(lock_folder: Path, folder: Path = SIDECARS) -> bool:
    """Whether processes of another container work with the databases, without taking anything.

    Raises:
        AdapterError: A lock file cannot be read.
    """
    if not locks.is_held(lock_folder / USERS):
        return False
    return _owner(lock_folder) != read_mark(folder)


def release_all() -> None:
    """Gives up every claim of this process; for the tests, which claim many volumes."""
    with _lock:
        for stack in _held.values():
            stack.close()
        _held.clear()


def _owner(lock_folder: Path) -> str | None:
    try:
        return (lock_folder / OWNER).read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None


def _write_owner(lock_folder: Path, mine: str) -> None:
    ConfigFiles(lock_folder).write(OWNER, mine.encode())
