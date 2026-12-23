"""The file gateway on a file server: one area below a folder of a server (DAT-01, UI-20).

A remote area is an entry of `external_paths` that names a
connection of the kind `webdav` or `sftp`: the program sees it below the entry's `path` like a
mounted folder, and nothing is ever created at that path in the container. The server is reached
through an fsspec backend of its protocol (`webdav.py`, `sftp.py`); this module holds what every
remote area guarantees, whatever the protocol:

- A write is atomic: the content goes into a part file next to the target (`.<name>.<8 hex>.part`,
  the name `LocalArea` uses), which is then renamed into place in one step of the server; a write
  that must be new renames without replacing, so that two writers never both win. On an error the
  part file is removed; one that a killed write left behind goes after a day (`remove_parts`).
- A symbolic link is never followed: the backends leave links out of every listing and describe a
  link itself (SFTP `lstat`; WebDAV has none), and every folder on the way to an entry is looked up
  first where the server has links, since it would follow one there by itself (`_unlinked`). A
  server that hides a link and still lets a folder be made in its place, as rclone's SFTP server
  does, cannot be told apart: a write below it lands behind the link.
- New names are checked for every file system (`names.py`); existing ones are read as they are.
- A large write leaves the reserve free where the server tells its free space
  (`StorageCapabilities.free_space`).
- The connection's values are read at each use, so that a changed address or secret applies at
  once; the backend is built again only when they changed.

Whether the area can be reached is asked at most every half minute, like a connection on the status
page: a server that is away makes the area unhealthy, never the program (UI-20).
"""

import hashlib
import io
import posixpath
import threading
import time
from collections.abc import Buffer, Callable, Collection, Generator, Hashable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Protocol

from app.kernel.errors import AdapterError, AppError, PathNotAllowedError
from app.kernel.files import (
    FileExistsAlreadyError,
    FileInfo,
    FileMissingError,
    FilePath,
    Reach,
    StorageCapabilities,
    Written,
)
from app.kernel.paths import AppPaths
from app.kernel.settings import ExternalPath
from app.platform import safe_walk
from app.platform.gateways.file_gateway.area import (
    LARGE,
    MEGABYTE,
    copy_between,
    is_part,
    part_name,
)
from app.platform.gateways.file_gateway.names import new_name
from app.platform.sizes import size_text

# How long the answer to "can the area be reached" is kept (UI-20: at most every half minute).
HEALTH_KEPT = 30.0


@dataclass(frozen=True, slots=True)
class RemoteEntry:
    """A file or folder on the server, as a backend describes it.

    Attributes:
        name: Its name in its folder.
        folder: Whether it is a folder.
        size: Size in bytes; 0 for folders.
        modified: Time of the last change, with time zone.
    """

    name: str
    folder: bool
    size: int
    modified: datetime


class RemoteStore(Protocol):
    """What a protocol must do for a remote area; every path is one of the server, `/`-separated.

    A missing entry raises `FileNotFoundError` (a file where a folder was expected
    `NotADirectoryError`), an existing target of a rename that must not replace
    `FileExistsError`; any other failure an `OSError` or the backend's own error, which the area
    turns into `AdapterError`.
    """

    @property
    def links(self) -> bool:
        """Whether the server may have symbolic links, which it follows on the way to an entry."""
        ...

    def entries(self, folder: str) -> list[RemoteEntry]:
        """The files and folders directly inside a folder, links left out."""
        ...

    def entry(self, path: str) -> RemoteEntry | None:
        """One file or folder; `None` for a link itself or anything else."""
        ...

    def open(self, path: str, start: int) -> BinaryIO:
        """A regular file opened for reading at `start`."""
        ...

    def upload(self, path: str, pieces: Iterable[bytes], size: int | None) -> None:
        """Writes a file, replacing one of that name (only ever a part file).

        `size` is the exact number of bytes, or `None` when it is not known before the end.
        """
        ...

    def rename(self, source: str, target: str, *, replace: bool) -> None:
        """Renames in one step of the server; without `replace` an existing target stays."""
        ...

    def make_folder(self, path: str) -> None:
        """Creates one folder; its parent exists."""
        ...

    def remove(self, path: str) -> None:
        """Removes one file."""
        ...

    def free_bytes(self) -> int | None:
        """The bytes still free for the program's user; only for a protocol with `free_space`.

        `None` where this server does not tell them.
        """
        ...

    def set_modified(self, path: str, when: datetime) -> None:
        """Sets the modification time of a file; only for a protocol with `set_times`."""
        ...


class Backend[Values: Hashable]:
    """The store of an area for the connection's values now, built again when they change.

    A task handed to a worker process of the pool is pickled (`jobs.executor` as `process`); the
    backend takes the values of that moment along, or the refusal of a connection that is not set
    up, and the worker process builds a store of its own.

    Args:
        values: The connection's values now; read at each use.
        build: Builds the store for those values; a function of a module, for the pickling.
    """

    def __init__(
        self, values: Callable[[], Values], build: Callable[[Values], RemoteStore]
    ) -> None:
        self._values = values
        self._build = build
        self._lock = threading.Lock()
        self._key: Values | None = None
        self._store: RemoteStore | None = None

    def __call__(self) -> RemoteStore:
        """The store for the connection's values now."""
        key = self._values()
        with self._lock:
            if self._store is None or key != self._key:
                self._store = self._build(key)
                self._key = key
            return self._store

    def __getstate__(self) -> dict[str, Any]:
        """What a worker process gets: the values of this moment, never the store or the lock."""
        try:
            fixed = _Fixed(self._values())
        except AppError as error:
            fixed = _Fixed(refusal=(type(error), error.message_key, error.params))
        return {"values": fixed, "build": self._build}

    def __setstate__(self, state: dict[str, Any]) -> None:
        """Rebuilt in a worker process, with the values it was handed."""
        self.__init__(state["values"], state["build"])  # type: ignore[misc]  # a new one of its own


@dataclass(frozen=True, slots=True)
class _Fixed[Values: Hashable]:
    """The connection's values as a worker process got them, or why there were none."""

    values: Values | None = field(default=None, repr=False)
    refusal: tuple[type[AppError], str, dict[str, object]] | None = None

    def __call__(self) -> Values:
        if self.refusal is not None:
            kind, key, params = self.refusal
            raise kind(key, **params)
        return self.values  # type: ignore[return-value]  # set without a refusal


# For an entry of `external_paths` by its name: what its protocol can do, and its store. The wiring
# knows the connections; the file gateway only reaches the store through it.
type StoreOf = Callable[[str, ExternalPath], tuple[StorageCapabilities, Callable[[], RemoteStore]]]


def remote_areas(paths: AppPaths, *, reserve_mb: int, store_of: StoreOf) -> dict[Path, RemoteArea]:
    """The external paths that name a connection, as remote areas by the folder each lies in.

    Args:
        paths: The program paths, with the external paths of the settings.
        reserve_mb: The megabytes a large write leaves free (`data.reserve_mb`).
        store_of: What the protocol of an entry can do, and its store.

    Raises:
        AppError: `store_of` refuses an entry (its connection is no file server).
    """
    found: dict[Path, RemoteArea] = {}
    for name, external in paths.external.items():
        if not external.connection:
            continue
        capabilities, backend = store_of(name, external)
        found[external.path] = RemoteArea(
            f"external:{name}",
            backend,
            capabilities,
            writable=not external.read_only,
            reserve=reserve_mb * MEGABYTE,
        )
    return found


class RemoteArea:
    """An area below a folder of a server reached through a connection (WebDAV or SFTP).

    Args:
        name: The area's name, such as `external:scans`.
        backend: The store for the connection's values now.
        capabilities: What the protocol can do (`webdav.CAPABILITIES`, `sftp.CAPABILITIES`).
        writable: The program may write here.
        reserve: The free bytes a large write must leave, where the server tells them.
        clock: A clock that never goes back, for the half minute between two health checks.
    """

    def __init__(  # noqa: PLR0913 - an area and how it reaches its server
        self,
        name: str,
        backend: Callable[[], RemoteStore],
        capabilities: StorageCapabilities,
        *,
        writable: bool,
        reserve: int = 0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._name = name
        self._backend = backend
        self._capabilities = capabilities
        self._writable = writable
        self._reserve = reserve
        self._clock = clock
        self._prefix: tuple[str, ...] = ()
        self._health: list[tuple[float, bool]] = []
        self._tells_space = [True]  # until this server does not; one answer for every part

    @property
    def name(self) -> str:
        """The area's name."""
        return self._name

    @property
    def writable(self) -> bool:
        """Whether the program may write here."""
        return self._writable

    @property
    def capabilities(self) -> StorageCapabilities:
        """What the protocol can do; a copy always passes through the program.

        `free_space` ends once the server was asked and did not tell it.
        """
        told = self._capabilities.free_space and self._tells_space[0]
        return replace(self._capabilities, free_space=told)

    def below(self, folder: FilePath) -> RemoteArea:
        """The part of the area below a folder; its paths never leave it."""
        area = RemoteArea(
            self._name,
            self._backend,
            self._capabilities,
            writable=self._writable,
            reserve=self._reserve,
            clock=self._clock,
        )
        area._prefix = (*self._prefix, *safe_walk.parts(folder))
        area._tells_space = self._tells_space
        return area

    def info(self, path: FilePath) -> FileInfo:
        """Describes one file or folder, `.` the area itself."""
        if str(path) and str(PurePosixPath(path)) == ".":
            with self._failing(path, "file_unreadable"):
                store = self._backend()
                try:
                    self._unlinked(store, self._prefix[:-1])
                    found = store.entry(self._server(self._prefix))
                except FileNotFoundError:
                    found = None
            if found is None or not found.folder:
                raise FileMissingError("folder_missing", path=str(path))
            return _info(PurePosixPath(), found)
        steps = self._steps(path)
        with self._failing(path, "file_unreadable"):
            store = self._backend()
            self._unlinked(store, steps[:-1])
            found = store.entry(self._server(steps))
        if found is None:
            raise FileMissingError("file_missing", path=str(path))
        return _info(PurePosixPath(path), found)

    def children(self, folder: FilePath = ".") -> list[FileInfo]:
        """The files and folders directly inside a folder, links left out."""
        base = PurePosixPath(folder)
        steps = self._steps(folder, root=True)
        entries = self._entries(folder, steps, first=True)
        return [_info(base / item.name, item) for item in entries]

    def files_below(self, folder: FilePath = ".") -> Generator[FileInfo]:
        """Every file below a folder, sorted by path, one at a time, links left out (DAT-08)."""
        steps = self._steps(folder, root=True)
        yield from self._walk(PurePosixPath(folder), steps, folder, first=True)

    @contextmanager
    def read(self, path: FilePath, *, start: int = 0, end: int | None = None) -> Iterator[BinaryIO]:
        """Opens a regular file for reading, never through a link, from `start` to `end`."""
        steps = self._steps(path)
        with self._failing(path, "file_unreadable"):
            store = self._backend()
            self._unlinked(store, steps[:-1])
            found = store.entry(self._server(steps))
            if found is None or found.folder:
                raise FileMissingError("file_missing", path=str(path))
            opened = store.open(self._server(steps), start)
        with opened:  # an error of the caller's own inside the block passes unchanged
            limit = None if end is None else max(end - start, 0)
            with io.BufferedReader(_Window(opened, limit, str(path))) as reader:
                yield reader

    def write(
        self,
        path: FilePath,
        content: bytes | Iterable[bytes],
        *,
        new_only: bool = False,
        size: int = 0,
        modified: datetime | None = None,
    ) -> Written:
        """Writes a file atomically through a part file; missing folders are created."""
        self._require_writable(path)
        pieces = [content] if isinstance(content, bytes) else content
        if isinstance(content, bytes):
            size = len(content)
        *folders, name = self._steps(path)
        exact = size if isinstance(content, bytes) else None  # a stream's is only expected
        counted = _Counted(pieces)
        try:
            with self._failing(path, "file_unwritable"):
                store = self._backend()
                if size >= LARGE:
                    self._ensure_space(store, size)
                self._make_folders(store, folders)
                target = self._server((*folders, self._new_or_existing(store, folders, name)))
                _put(store, target, counted, exact, new_only=new_only, path=path)
                if modified is not None and self._capabilities.set_times:
                    store.set_modified(target, modified)
        except Exception:
            if counted.error is not None:  # the caller's own, whatever the backend made of it
                raise counted.error from None
            raise
        return Written(size=counted.total, sha256=counted.digest.hexdigest())

    def copy(
        self,
        source: FilePath,
        target: FilePath,
        *,
        new_only: bool = False,
        keep_times: bool = False,
    ) -> Written:
        """Copies a regular file within the area as an independent, atomic copy."""
        return copy_between(self, source, self, target, new_only=new_only, keep_times=keep_times)

    def move(self, source: FilePath, target: FilePath) -> None:
        """Renames a file or folder within the area; an existing target file is replaced."""
        self._require_writable(target)
        source_steps = self._steps(source)
        *target_folders, target_name = self._steps(target)
        with self._failing(source, "file_unwritable"):
            store = self._backend()
            self._unlinked(store, source_steps[:-1])
            if store.entry(self._server(source_steps)) is None:
                raise FileMissingError("file_missing", path=str(source))
            self._make_folders(store, target_folders)
            target_name = self._new_or_existing(store, target_folders, target_name)
            store.rename(
                self._server(source_steps),
                self._server((*target_folders, target_name)),
                replace=True,
            )

    def delete(self, path: FilePath) -> None:
        """Removes a file; a missing one is fine."""
        self._require_writable(path)
        steps = self._steps(path)
        with self._failing(path, "file_unwritable"):
            store = self._backend()
            try:
                self._unlinked(store, steps[:-1])
                found = store.entry(self._server(steps))
                if found is None:
                    return
                if found.folder:
                    raise AdapterError("file_unwritable", path=str(path))
                store.remove(self._server(steps))
            except FileNotFoundError:
                return

    def delete_tree(self, path: FilePath) -> None:
        """Never: a remote area is the user's, and the program cleans up only its own."""
        raise PathNotAllowedError("path_not_allowed", path=str(path))

    def make_folder(self, path: FilePath) -> None:
        """Creates a folder and the folders above it, with checked names."""
        self._require_writable(path)
        with self._failing(path, "file_unwritable"):
            self._make_folders(self._backend(), self._steps(path))

    def free_bytes(self) -> int:
        """The bytes still free on the server; 0 where it does not tell them."""
        with self._failing(".", "file_unreadable"):
            return self._free(self._backend()) or 0

    def ensure_space(self, size: int) -> None:
        """Refuses a write of `size` bytes that would eat into the reserve, where it is known.

        Raises:
            AdapterError: `data_volume_full`, with the area and the sizes needed and free.
        """
        with self._failing(".", "file_unreadable"):
            self._ensure_space(self._backend(), size)

    def remove_parts(self, before: float, *, skip: Collection[object] = ()) -> int:
        """Removes the part files that killed writes left behind in the area (DAT-17).

        Only files with the gateway's own part name, last changed before `before`; nothing else
        is touched, and a read-only area is left alone. A folder or a file the server refuses is
        passed over, and a server that is away is tried again in the next round.

        Returns:
            How many files were removed.
        """
        del skip  # another area never lies inside a remote one
        if not self._writable:
            return 0
        try:
            store = self._backend()
            self._unlinked(store, self._prefix)
        except Exception:  # every failure of a server is "away", as is a folder behind a link
            return 0
        removed, waiting = 0, [self._prefix]
        while waiting:
            steps = waiting.pop()
            try:
                entries = store.entries(self._server(steps))
            except Exception:
                if _looked_up(store, self._server(self._prefix)) is None:
                    break  # away now
                continue
            waiting += [(*steps, item.name) for item in entries if item.folder]
            for item in entries:
                if not item.folder and _is_old_part(item, before):
                    removed += _forget(store, self._server((*steps, item.name)))
        return removed

    def healthy(self) -> bool:
        """Whether the area's folder is there on the server; asked at most every half minute.

        It is only looked up, never listed: it may hold very many entries. A part whose folder does
        not exist yet is healthy while the area is: its first write creates it.
        """
        now = self._clock()
        if self._health and now - self._health[0][0] < HEALTH_KEPT:
            return self._health[0][1]
        try:
            store = self._backend()
            found = store.entry(self._server(self._prefix))
            if found is None and self._prefix:
                found = store.entry(self._server(()))
            result = found is not None and found.folder
        except Exception:  # every failure of a server is "not reachable"
            result = False
        self._health[:] = [(now, result)]
        return result

    def _free(self, store: RemoteStore) -> int | None:
        """The bytes free on the server; `None` where the protocol or this server has no answer."""
        if not self._capabilities.free_space:
            return None
        free = store.free_bytes()
        self._tells_space[0] = free is not None
        return free

    def _ensure_space(self, store: RemoteStore, size: int) -> None:
        free = self._free(store)
        if free is not None and free - size < self._reserve:
            raise AdapterError(
                "data_volume_full",
                folder=self._name,
                needed=size_text(size + self._reserve),
                free=size_text(free),
            )

    def _make_folders(self, store: RemoteStore, steps: Iterable[str]) -> None:
        """Creates the folders on the way that are missing, with checked names."""
        done: list[str] = []
        for step in steps:
            found = _looked_up(store, self._server((*done, step)))
            name = step if found is not None else new_name(step)
            if found is None:
                _make_folder(store, self._server((*done, name)))
            elif not found.folder:
                shown = (*done, step)[len(self._prefix) :]
                raise AdapterError("file_unwritable", path="/".join(shown) or ".")
            done.append(name)

    def _new_or_existing(self, store: RemoteStore, folders: Iterable[str], name: str) -> str:
        """A target's name: an existing entry's as it is, a new one checked for every system."""
        found = _looked_up(store, self._server((*folders, name)))
        return name if found is not None else new_name(name)

    def _unlinked(self, store: RemoteStore, folders: tuple[str, ...]) -> None:
        """Checks that the folders on the way are folders, not links the server would follow.

        SFTP cannot open a path without following links, so a folder someone on the server swaps
        for a link between this check and the access is not noticed.

        Raises:
            FileNotFoundError: One of them is missing, a link or no folder.
        """
        if not store.links:
            return
        for depth in range(1, len(folders) + 1):
            path = self._server(folders[:depth])
            found = store.entry(path)
            if found is None or not found.folder:
                raise FileNotFoundError(path)

    def _entries(
        self, folder: FilePath, steps: tuple[str, ...], *, first: bool
    ) -> list[RemoteEntry]:
        """A folder's entries; `first` for one the caller named, not one a listing just showed."""
        with self._failing(folder, "file_unreadable"):
            try:
                store = self._backend()
                if first:
                    self._unlinked(store, steps)
                return store.entries(self._server(steps))
            except (FileNotFoundError, NotADirectoryError) as error:
                raise FileMissingError("folder_missing", path=str(folder)) from error

    def _walk(
        self, base: PurePosixPath, steps: tuple[str, ...], shown: FilePath, *, first: bool
    ) -> Iterator[FileInfo]:
        entries = self._entries(shown, steps, first=first)
        for item in sorted(entries, key=lambda entry: entry.name):
            if item.folder:  # an error names the folder the caller asked for
                yield from self._walk(base / item.name, (*steps, item.name), shown, first=False)
            else:
                yield _info(base / item.name, item)

    def _steps(self, path: FilePath, *, root: bool = False) -> tuple[str, ...]:
        """The steps from the area's folder to an entry; `.` is the area itself when `root`."""
        if root and str(PurePosixPath(path)) == ".":
            return self._prefix
        return (*self._prefix, *safe_walk.parts(path))

    @staticmethod
    def _server(steps: Iterable[str]) -> str:
        """A path relative to the area's folder on the server, `.` for the folder itself."""
        return posixpath.join(".", *steps)

    @contextmanager
    def _failing(self, path: FilePath, key: str) -> Iterator[None]:
        """Turns an error of the server into the port's errors.

        A missing entry becomes `FileMissingError`, any other `AdapterError` with `key`; the port's
        own errors pass unchanged.
        """
        try:
            yield
        except AppError:
            raise
        except (FileNotFoundError, NotADirectoryError) as error:
            raise FileMissingError("file_missing", path=str(path)) from error
        except Exception as error:
            raise AdapterError(key, path=str(path)) from error

    def _require_writable(self, path: FilePath) -> None:
        if not self._writable:
            raise PathNotAllowedError("path_not_allowed", path=str(path))


class _Window(io.RawIOBase):
    """A remote file read up to a limit; an error while reading names `path`."""

    def __init__(self, file: BinaryIO, limit: int | None, path: str) -> None:
        self._file = file
        self._left = limit
        self._path = path

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Buffer) -> int:
        view = memoryview(buffer).cast("B")
        if self._left is not None:
            view = view[: self._left]
        if not len(view):
            return 0
        try:
            piece = self._file.read(len(view))
        except AppError:  # such as a transfer only a job may make
            raise
        except Exception as error:
            raise AdapterError("file_unreadable", path=self._path) from error
        count = len(piece)
        view[:count] = piece
        if self._left is not None:
            self._left -= count
        return count


def remote_capabilities(
    *, range_reads: bool, free_space: bool, set_times: bool
) -> StorageCapabilities:
    """What a remote protocol can do; folders and an atomic rename are what every one must."""
    return StorageCapabilities(
        reach=Reach.REMOTE,
        folders=True,
        atomic_rename=True,
        server_side_copy=False,
        range_reads=range_reads,
        free_space=free_space,
        set_times=set_times,
    )


class _Counted:
    """The caller's pieces, counted and hashed as they pass; an error of the caller's is kept."""

    def __init__(self, pieces: Iterable[bytes]) -> None:
        self._pieces = pieces
        self.digest = hashlib.sha256()
        self.total = 0
        self.error: Exception | None = None

    def __iter__(self) -> Iterator[bytes]:
        iterator = iter(self._pieces)
        while True:
            try:
                piece = next(iterator)
            except StopIteration:
                return
            except Exception as error:
                self.error = error
                raise
            self.digest.update(piece)
            self.total += len(piece)
            yield piece


def _put(  # noqa: PLR0913 - one write and how it must end
    store: RemoteStore,
    target: str,
    pieces: Iterable[bytes],
    size: int | None,
    *,
    new_only: bool,
    path: FilePath,
) -> None:
    """Uploads into a part file beside the target and renames it into place in one step."""
    folder, name = posixpath.split(target)
    part = posixpath.join(folder, part_name(name))
    try:
        store.upload(part, pieces, size)
        store.rename(part, target, replace=not new_only)
    except FileExistsError as error:
        _forget(store, part)
        raise FileExistsAlreadyError("file_exists", path=str(path)) from error
    except BaseException:
        _forget(store, part)
        raise


def _looked_up(store: RemoteStore, path: str) -> RemoteEntry | None:
    """An entry, or `None` where the server cannot even look its name up (too long for it).

    The name is then a new one, which `new_name` refuses or the next step's error names.
    """
    try:
        return store.entry(path)
    except Exception:  # every failure of a lookup: the step that follows tells what went wrong
        return None


def _is_old_part(item: RemoteEntry, before: float) -> bool:
    return is_part(item.name) and item.modified.timestamp() < before


def _make_folder(store: RemoteStore, path: str) -> None:
    """Creates a folder that was missing; one that another writer created meanwhile is fine.

    Some servers say "exists" when they may not create it (rclone over WebDAV), so it is looked up.
    """
    try:
        store.make_folder(path)
    except FileExistsError:
        if _looked_up(store, path) is None:
            raise


def _forget(store: RemoteStore, part: str) -> bool:
    """Removes a part file if the server lets it; one that stays is for the next clean-up."""
    try:
        store.remove(part)
    except Exception:  # gone meanwhile, refused, or the server is away
        return False
    return True


def _info(path: PurePosixPath, entry: RemoteEntry) -> FileInfo:
    return FileInfo(
        path=path,
        size=0 if entry.folder else entry.size,
        modified=entry.modified,
        folder=entry.folder,
    )
