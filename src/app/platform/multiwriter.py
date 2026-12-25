"""sqlite-multiwriter: several processes and threads write one SQLite database (DAT-11).

The image builds the loadable extension from its source archive with Aquarium's patch
(docs/build.md, "Self-provided packages"; Dockerfile stage `native`) and installs it as
`/opt/aquarium/lib/multiwriter.so`. A process loads it once, through a connection of its own:
SQLite keeps it loaded for good, and its VFS `multiwriter` serves every later connection that names
it. The extension was tested with exactly one SQLite version, so every start checks the pair
against [sqlite_multiwriter] in config/build/targets.toml and refuses to start on any difference,
or when the extension is missing or does not load. There is no fallback to plain SQLite and no
setting to skip the check.

The processes of a database share files of multiwriter in memory (its sidecars). Without a
setting it puts them straight into `/dev/shm`, whose sticky bit lets no process open a file of
another user with `O_CREAT` (`fs.protected_regular`), which multiwriter always does: a command of
another user ID of the group could not open a database `serve` holds open. So every process
gives them the folder `SIDECARS` of its own, with the rights of `/config`
(platform/group_folder.py), before the extension serves any connection.

Every process that has a database open holds a shared lock on its sidecar `mwlock`; the last one
to close takes it exclusively, folds the log into the file and removes the sidecars. A restore
switches the files only while it holds that lock itself (`exclusive`): then no process, no other
thread of its own either, has the database open.

A connection opens the file first and takes that lock after it. So whoever opens a database holds
a lock of Aquarium's own around both (`opening`), and `exclusive` holds it too: a process that
opens the database during the switch waits before it opens the file, then starts on the new one
and on fresh sidecars (BAK-04, DAT-11). The first process to open a file holds this lock alone.
"""

import contextlib
import fcntl
import os
import sqlite3
import stat
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

from app.kernel.errors import AdapterError, ConfigError
from app.platform import group_folder
from app.platform.files import read_toml

EXTENSION = Path("/opt/aquarium/lib/multiwriter.so")
# Where multiwriter keeps the files its processes map together (its variable MW_SIDECAR_DIR).
SIDECARS = Path("/dev/shm/aquarium")  # noqa: S108 - shared memory, a folder of the group

# The sidecars multiwriter keeps for each database, the lock of its header last.
_HEADER = "mwlock"
_SIDECAR_SUFFIXES = ("mwidx", "mwrow", "mwown", "mwlk", _HEADER)
# Aquarium's own lock beside them, held while a process opens the database (`opening`). Its file
# stays until the container ends: nobody locks one that is no longer in its place. Its size says
# whether a process opened the database now in place before: one byte, otherwise none.
_OPENING = "opening"
# Every user ID of the group takes the locks (CTR-13).
_LOCK_MODE = 0o660
# The hash in the sidecars' names: FNV-1a's prime, and the start value as the extension has it,
# one digit shorter than FNV's own (14695981039346656037), so the names differ from plain FNV-1a.
_HASH_START = 1469598103934665603
_HASH_PRIME = 1099511628211
# How often `exclusive` tries again for the lock while a process still closes the database.
_LOOK_SECONDS = 0.05

_lock = threading.Lock()
# The version of every extension this process has loaded, by its path.
_loaded: dict[Path, str] = {}
# Why this process opens no database any more, once `forbid` said so.
_forbidden: list[str] = []


class ForbiddenError(RuntimeError):
    """A process opened a database after it said it never would again: a mistake in the program."""


def forbid(reason: str) -> None:
    """From now on every database this process opens through multiwriter raises `ForbiddenError`.

    `serve` (PID 1) says so once it started: the watcher cannot end it, so it must hold no
    database open when the watcher ends every process that does (CTR-15).
    """
    with _lock:
        _forbidden[:] = [reason]


def allow_again() -> None:
    """Takes `forbid` back; for the tests, which run `serve` in their own process."""
    with _lock:
        _forbidden.clear()


def load(extension: Path = EXTENSION) -> str:
    """Loads the extension into this process, once; later calls only return its version.

    Returns:
        The version the extension reports, for example `0.7.0+patched.1`.

    Raises:
        ConfigError: The file is missing, or SQLite cannot load it, or the folder of its sidecars
            cannot be used by this process.
        ForbiddenError: This process said it opens no database any more (`forbid`).
    """
    with _lock:
        if _forbidden:
            raise ForbiddenError(f"this process opens no database: {_forbidden[0]}")
        if extension in _loaded:
            return _loaded[extension]
        _check_sidecars(SIDECARS)
        os.environ["MW_SIDECAR_DIR"] = str(SIDECARS)  # read at each open, inherited by children
        if not extension.is_file():
            raise ConfigError("multiwriter_missing", file=str(extension))
        connection = sqlite3.connect(":memory:")
        try:
            connection.enable_load_extension(True)
            connection.load_extension(str(extension))
            connection.enable_load_extension(False)
            version = str(connection.execute("SELECT mw_version()").fetchone()[0])
        except sqlite3.Error as error:
            detail = str(error)
            file = str(extension)
            raise ConfigError("multiwriter_not_loaded", file=file, detail=detail) from error
        finally:
            connection.close()
        _loaded[extension] = version
        return version


def tested_pair(targets: Path) -> tuple[str, str]:
    """The extension version and the SQLite version it was tested with, from targets.toml."""
    section = read_toml(targets)["sqlite_multiwriter"]
    return str(section["version"]), str(section["sqlite"])


def check(targets: Path, extension: Path = EXTENSION) -> None:
    """Loads the extension and refuses to start unless it and SQLite are the tested pair.

    Raises:
        ConfigError: SQLite or the extension has another version than targets.toml names, or the
            extension is missing or does not load.
    """
    version, sqlite = tested_pair(targets)
    if sqlite3.sqlite_version != sqlite:
        raise ConfigError(
            "multiwriter_sqlite_version", found=sqlite3.sqlite_version, expected=sqlite
        )
    found = load(extension)
    if found != version:
        raise ConfigError("multiwriter_version", file=str(extension), found=found, expected=version)


def _check_sidecars(folder: Path) -> None:
    """Makes the folder for multiwriter's sidecars, or refuses one this process cannot use.

    Raises:
        ConfigError: The folder cannot be made, is no plain folder with the rights 0770, or
            belongs to another user and group.
    """
    match group_folder.problem(folder):
        case None:
            return
        case "unusable", details:
            raise ConfigError(
                "multiwriter_folder_unusable", folder=str(folder), detail=details["detail"]
            )
        case "foreign", details:
            raise ConfigError(
                "multiwriter_folder_foreign",
                folder=str(folder),
                user=details["user"],
                owner=details["owner"],
            )
        case _, details:
            raise ConfigError("multiwriter_folder_unsafe", folder=str(folder), mode=details["mode"])


def sidecar(database: Path, suffix: str, folder: Path = SIDECARS) -> Path:
    """The path of one of multiwriter's sidecars of a database, as the extension names it.

    The name carries a 64-bit FNV-1a hash of the database's full path (`mw_sidecar_path` in the
    extension's source), with the extension's own start value `_HASH_START`; SQLite resolves
    symbolic links in that path.
    """
    digest = _HASH_START
    for byte in os.path.realpath(database).encode():
        digest = ((digest ^ byte) * _HASH_PRIME) & 0xFFFFFFFFFFFFFFFF
    return folder / f"mw-{digest:016x}-{suffix}"


def made(database: Path) -> bool:
    """Whether the database is there; an empty file is one a process is making just now."""
    with contextlib.suppress(OSError):
        return database.stat().st_size > 0
    return False


@contextlib.contextmanager
def opening(database: Path, folder: Path = SIDECARS) -> Iterator[None]:
    """Keeps the database's file in its place while the block opens it (BAK-04, DAT-11).

    Every connection through multiwriter is opened in such a block. It waits while `exclusive`
    holds the database closed: a connection that had opened the file before a switch and got
    multiwriter's lock after it would go on with the old file, and its first commit would spoil
    the new one.

    A file nobody opened yet, a new or a restored one, is opened by one process alone:
    multiwriter switches it to WAL then, and SQLite refuses that to a second process as locked,
    whatever its timeout.

    Args:
        database: The database file, also one that is not there yet.
        folder: The folder of the sidecars, which `load` has made.

    Raises:
        sqlite3.OperationalError: The lock cannot be taken, and so the database not opened.
    """
    path = sidecar(database, _OPENING, folder)
    with contextlib.ExitStack() as held:
        try:
            lock = _lock_file(path, held)
            fcntl.flock(lock, fcntl.LOCK_SH)
            first = not made(database) or os.fstat(lock).st_size == 0
            if first:
                fcntl.flock(lock, fcntl.LOCK_EX)
        except OSError as error:
            raise sqlite3.OperationalError(f"unable to open {path}: {error.strerror}") from error
        yield
        if first:
            os.ftruncate(lock, 1)


@contextlib.contextmanager
def exclusive(
    databases: Sequence[Path],
    *,
    wait: float,
    folder: Path = SIDECARS,
    again: Callable[[], object] = lambda: None,
) -> Iterator[None]:
    """Holds every database closed for all processes while the block runs (BAK-04).

    Takes each database's `mwlock` exclusively, as multiwriter's last process does when it closes,
    and the lock of those that open it (`opening`). A process that opens a database meanwhile
    waits; when the block ends, the sidecars are removed while the locks are still held, so that
    it starts on new ones, those of the file now in place. The caller closes its own connections
    first: one left open, in any thread, holds the lock.

    All the locks are taken at once, and between two tries none is held: a process that still
    works with one of the databases may need another connection, to any of them, to come to its
    end. So processes that open them again and again can use up `wait`; the maintenance mode keeps
    them away.

    Args:
        databases: The database files.
        wait: How long to wait for processes that are still closing.
        folder: The folder of the sidecars.
        again: Runs before each further try, such as closing this process's connections once
            their transactions ended.

    Raises:
        ConfigError: The folder of the sidecars cannot be made or used by this process.
        AdapterError: A database is still open after `wait` (`database_in_use`), or a lock cannot
            be taken (`lock_failed`).
    """
    _check_sidecars(folder)
    # In one order for every caller: of two at the same time, one gets the first lock and goes on.
    ordered = sorted(databases, key=os.path.realpath)
    deadline = time.monotonic() + wait
    with contextlib.ExitStack() as held:
        while (used := _lock_all(ordered, folder, held)) is not None:
            held.close()
            if time.monotonic() >= deadline:
                raise AdapterError("database_in_use", file=str(used))
            time.sleep(_LOOK_SECONDS)
            again()
        try:
            yield
        finally:
            _begin_anew(ordered, folder)


def _begin_anew(databases: Sequence[Path], folder: Path) -> None:
    """Removes the sidecars, and the note that a process opened the file in place before."""
    for database in databases:
        for suffix in _SIDECAR_SUFFIXES:
            sidecar(database, suffix, folder).unlink(missing_ok=True)
        os.truncate(sidecar(database, _OPENING, folder), 0)


def _lock_all(
    databases: Sequence[Path], folder: Path, held: contextlib.ExitStack[bool | None]
) -> Path | None:
    """Locks the databases until `held` ends, up to the first one a process opens or has open.

    Returns:
        That database, `None` when every one is locked.
    """
    for database in databases:
        for suffix in (_OPENING, _HEADER):
            if not _lock_alone(sidecar(database, suffix, folder), held):
                return database
    return None


def _lock_alone(path: Path, held: contextlib.ExitStack[bool | None]) -> bool:
    """Whether the lock file now in its place is locked exclusively, until `held` ends."""
    try:
        lock = _lock_file(path, held)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # The last process to close removes multiwriter's file while it holds the lock: one locked
        # after that is no longer the one in its place; an opener would make a new one beside it.
        return _same_file(lock, path)
    except BlockingIOError:
        return False
    except OSError as error:
        raise AdapterError("lock_failed", file=str(path), detail=error.strerror) from error


def _lock_file(path: Path, held: contextlib.ExitStack[bool | None]) -> int:
    """Opens a lock file until `held` ends; a missing one is made, with the group's rights."""
    lock = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, _LOCK_MODE)
    held.callback(os.close, lock)
    info = os.fstat(lock)
    if info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) != _LOCK_MODE:
        os.fchmod(lock, _LOCK_MODE)  # the umask took bits away
    return lock


def _same_file(fd: int, path: Path) -> bool:
    try:
        found = path.stat(follow_symlinks=False)
    except FileNotFoundError:
        return False
    held = os.fstat(fd)
    return (held.st_dev, held.st_ino) == (found.st_dev, found.st_ino)
