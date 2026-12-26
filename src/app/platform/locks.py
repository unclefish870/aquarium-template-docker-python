"""Lock files on the config volume: who runs a job, migrates, restores (DAT-04, DAT-10, BAK-04).

Open file description locks (`F_OFD_SETLK`): the operating system releases a lock when its
process ends, also after `docker kill` or a crash, so a lock never outlives its holder. Containers
that share the volume on one machine see each other's locks. `is_held` asks without taking the
lock, so asking never gets in the way of a process that wants it.

`DATA` is the lock of the data as a whole: every running job holds it shared, a restore holds it
exclusively, so that neither starts while the other runs.

# aquarium:begin part rack-cache
`key_held` locks one byte of a file per key instead of the whole file: the rack cache's
single flight (platform/cache_backend.py) holds one lock per value being built, all in one file,
so no file is made per key.

# aquarium:end part rack-cache
The lock files are the one thing on `/config` the volume's writer does not create
(platform/config_files.py): a lock needs the open file itself, and the file holds nothing.
"""

import errno
import fcntl
import hashlib  # aquarium:part rack-cache
import os
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.kernel.errors import AdapterError

DATA = "data.lock"
# A lock file holds no content; it is created where missing, never through a symbolic link.
_OPEN = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
# struct flock on Linux: type, whence, start, length, pid (with the padding of 64-bit systems).
_FLOCK = "hh4xqqi4x"
# The OFD commands by number: the x86-64 build of python-build-standalone is built against kernel
# headers older than 3.15 and lacks them in fcntl. The numbers are the same on every Linux
# architecture (asm-generic/fcntl.h).
OFD_GETLK, OFD_SETLK, OFD_SETLKW = 36, 37, 38


@contextmanager
def held(path: Path, *, wait: bool = True, shared: bool = False) -> Iterator[bool]:
    """Holds a lock on a file while the block runs.

    Args:
        path: The lock file; it and its folder are created when missing.
        wait: Wait until the lock is free; otherwise give up at once.
        shared: A shared lock, which others may hold at the same time, instead of an exclusive one.

    Returns:
        A context that tells whether the lock is held; without `wait`, `False` means another
        process holds it.

    Raises:
        AdapterError: The lock file cannot be created or locked.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, _OPEN, 0o660)
    except OSError as error:
        raise AdapterError("lock_failed", file=str(path), detail=error.strerror) from error
    kind = fcntl.F_RDLCK if shared else fcntl.F_WRLCK
    try:
        try:
            command = OFD_SETLKW if wait else OFD_SETLK
            fcntl.fcntl(fd, command, struct.pack(_FLOCK, kind, os.SEEK_SET, 0, 0, 0))
        except OSError as error:
            if error.errno not in {errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES}:
                raise AdapterError("lock_failed", file=str(path), detail=error.strerror) from error
            yield False
            return
        yield True
    finally:
        os.close(fd)


# aquarium:begin part rack-cache
@contextmanager
def key_held(path: Path, key: str) -> Iterator[bool]:
    """Tries once, without waiting, to hold the lock of one key while the block runs.

    The lock is one byte of the file, at an offset from the key's SHA-256; two keys meet only
    when 56 bits of their digests do. Each call opens the file anew: an OFD lock belongs to the
    open file, so two threads of one process exclude each other as two processes do.

    Args:
        path: The lock file; it and its folder are created when missing.
        key: Names what the lock guards.

    Returns:
        A context that tells whether this call holds the lock; `False` means another holds it.

    Raises:
        AdapterError: The lock file cannot be created or locked.
    """
    offset = int.from_bytes(hashlib.sha256(key.encode()).digest()[:7])
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, _OPEN, 0o660)
    except OSError as error:
        raise AdapterError("lock_failed", file=str(path), detail=error.strerror) from error
    try:
        try:
            lock = struct.pack(_FLOCK, fcntl.F_WRLCK, os.SEEK_SET, offset, 1, 0)
            fcntl.fcntl(fd, OFD_SETLK, lock)
        except OSError as error:
            if error.errno not in {errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES}:
                raise AdapterError("lock_failed", file=str(path), detail=error.strerror) from error
            yield False
            return
        yield True
    finally:
        os.close(fd)


# aquarium:end part rack-cache
def take(path: Path, *, wait: bool = False) -> int | None:
    """Takes an exclusive lock and returns its file descriptor; closing it releases the lock.

    For a lock that outlives a block: the descriptor is handed to a child process, which holds
    the lock until it ends, and the caller closes its own copy (DAT-10); or the caller keeps it
    across several steps, as an update does from its start to its end (DAT-04).

    Args:
        path: The lock file; it and its folder are created when missing.
        wait: Wait until the lock is free; otherwise give up at once.

    Returns:
        The descriptor, `None` if another process holds the lock and `wait` is off.

    Raises:
        AdapterError: The lock file cannot be created or locked.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, _OPEN, 0o660)
    except OSError as error:
        raise AdapterError("lock_failed", file=str(path), detail=error.strerror) from error
    try:
        command = OFD_SETLKW if wait else OFD_SETLK
        fcntl.fcntl(fd, command, struct.pack(_FLOCK, fcntl.F_WRLCK, os.SEEK_SET, 0, 0, 0))
    except OSError as error:
        os.close(fd)
        if error.errno not in {errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES}:
            raise AdapterError("lock_failed", file=str(path), detail=error.strerror) from error
        return None
    return fd


def is_held(path: Path) -> bool:
    """Tells whether any process holds a lock on a file, without taking it.

    Args:
        path: The lock file.

    Returns:
        Whether it is locked; a missing file is not.
    """
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return False
    except OSError as error:
        raise AdapterError("lock_failed", file=str(path), detail=error.strerror) from error
    try:
        probe = struct.pack(_FLOCK, fcntl.F_WRLCK, os.SEEK_SET, 0, 0, 0)
        answer = fcntl.fcntl(fd, OFD_GETLK, probe)
        return bool(struct.unpack(_FLOCK, answer)[0] != fcntl.F_UNLCK)
    finally:
        os.close(fd)
