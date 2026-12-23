"""The file gateway on the local file system: one area below a folder (DAT-01, DAT-05, CTR-13).

The work is split between three packages and a few lines of our own:

- fsspec lists folders (`LocalFileSystem.ls`).
- boltons writes (`fileutils.AtomicSaver`): a part file in the same folder, opened with
  `O_EXCL | O_NOFOLLOW`, synced, given the permissions, then renamed into place, or linked when the
  file must be new, so that two writers never both win; on an error the part file is removed.
- pathvalidate checks new names (`names.py`).
- Our own: every folder on the way is opened without following links (`safe_walk`), and the
  packages get the path through that open folder (`/proc/self/fd/<fd>/<name>`), so that a folder
  swapped for a link meanwhile is never followed; a file is opened for reading with `O_NOFOLLOW`
  relative to its folder; the folder is synced after each change; the free space is checked
  before a large write; a passing error of a network share is tried again (stamina); a part file
  that a killed write left behind is removed once it is a day old (`remove_parts`, DAT-17).

fsspec and boltons are imported on first use, so that a command that touches no working file does
not wait for them.
"""

import errno
import functools
import hashlib
import io
import os
import re
import secrets
import shutil
import stat
from collections.abc import Buffer, Callable, Collection, Generator, Iterable, Iterator
from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import IO, BinaryIO

from app.kernel.errors import AdapterError, PathNotAllowedError
from app.kernel.files import (
    FileArea,
    FileExistsAlreadyError,
    FileInfo,
    FileMissingError,
    FilePath,
    Reach,
    StorageCapabilities,
    Written,
)
from app.platform import retries, safe_walk, volumes
from app.platform.gateways.file_gateway.names import new_name
from app.platform.sizes import size_text

FILE_MODE = 0o660
MEGABYTE = 1024 * 1024
# A write of at least this size checks the free space first.
LARGE = MEGABYTE
_CHUNK = MEGABYTE
_READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
# Errors of a network share that may pass; tried again a few times. Any other error is final.
_PASSING = frozenset({errno.EIO, errno.ESTALE, errno.ETIMEDOUT, errno.EAGAIN, errno.EINTR})


def _passing(error: BaseException) -> bool:
    return isinstance(error, OSError) and error.errno in _PASSING


_retry = retries.retry(on=_passing, attempts=4, timeout=30.0)


@contextmanager
def _lasting(path: FilePath, key: str) -> Iterator[None]:
    """Turns an error of the file system into the port's `AdapterError` with `key`.

    A passing error arrives here once it stayed through the tries; a missing entry is already the
    port's `FileMissingError`.
    """
    try:
        yield
    except OSError as error:
        raise AdapterError(key, path=str(path)) from error


def _retried[**P, R](key: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Tries a method again after a passing error; any that stays is an `AdapterError`."""

    def wrap(method: Callable[P, R]) -> Callable[P, R]:
        retried = _retry(method)

        @functools.wraps(method)
        def call(*args: P.args, **kwargs: P.kwargs) -> R:
            path = args[1] if len(args) > 1 else kwargs.get("path", kwargs.get("folder", "."))
            with _lasting(str(path), key):
                return retried(*args, **kwargs)

        return call

    return wrap


# The part file of a write: hidden, next to its target, with eight random hexadecimal digits.
_PART = re.compile(r"\..+\.[0-9a-f]{8}\.part")
# No write takes this long; a younger part file may belong to one that still runs.
PART_SECONDS = 24 * 3600.0


def part_name(name: str) -> str:
    """The name of the part file a write of `name` fills before it is renamed into place."""
    return f".{name}.{secrets.token_hex(4)}.part"


def is_part(name: str) -> bool:
    """Whether a file name is one of the file gateway's own part files."""
    return _PART.fullmatch(name) is not None


class LocalArea:
    """An area below a folder of the local file system, such as `/data` or an external path.

    Args:
        name: The area's name, such as `data` or `external:photos`.
        root: The folder.
        own: The program owns the area (the data volume): it may clean up folders there.
        writable: The program may write here.
        reserve: The free bytes a large write must leave.
    """

    def __init__(
        self, name: str, root: Path, *, own: bool, writable: bool, reserve: int = 0
    ) -> None:
        self._name = name
        self._root = root
        self._own = own
        self._writable = writable
        self._reserve = reserve
        self._prefix: tuple[str, ...] = ()
        self._capabilities: StorageCapabilities | None = None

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
        """A local folder or a mounted share, by the file system that holds the area's folder.

        A copy passes through the program (`copy_between`); everything else is the file system's.
        Read from the mount table once, at the first question.
        """
        if self._capabilities is None:
            share = volumes.is_share(volumes.file_system(self._root))
            self._capabilities = StorageCapabilities(
                reach=Reach.SHARE if share else Reach.LOCAL,
                folders=True,
                atomic_rename=True,
                server_side_copy=False,
                range_reads=True,
                free_space=True,
                set_times=True,
            )
        return self._capabilities

    def below(self, folder: FilePath) -> LocalArea:
        """The part of the area below a folder; its paths never leave it."""
        area = LocalArea(
            self._name, self._root, own=self._own, writable=self._writable, reserve=self._reserve
        )
        area._prefix = (*self._prefix, *safe_walk.parts(folder))
        area._capabilities = self._capabilities
        return area

    @_retried("file_unreadable")
    def info(self, path: FilePath) -> FileInfo:
        """Describes one file or folder, `.` the area itself; a link is described itself."""
        if str(path) and str(PurePosixPath(path)) == ".":
            with self._missing(path, folder=True), self._folder(list(self._prefix)) as fd:
                return _info(PurePosixPath(), os.fstat(fd))
        *folders, name = self._steps(path)
        with self._missing(path), self._folder(folders) as parent:
            status = os.stat(name, dir_fd=parent, follow_symlinks=False)
        return _info(PurePosixPath(path), status)

    @_retried("file_unreadable")
    def children(self, folder: FilePath = ".") -> list[FileInfo]:
        """The files and folders directly inside a folder, links left out."""
        base = PurePosixPath(folder)
        with self._missing(folder, folder=True), self._folder(self._steps(folder, root=True)) as fd:
            return [_listed(base, entry) for entry in _ls(fd) if not entry.get("islink")]

    def files_below(self, folder: FilePath = ".") -> Generator[FileInfo]:
        """Every file below a folder, sorted by path, one at a time, links left out (DAT-08)."""
        base = PurePosixPath(folder)
        with (
            _lasting(folder, "file_unreadable"),
            self._missing(folder, folder=True),
            self._folder(self._steps(folder, root=True)) as fd,
        ):
            yield from _walk(fd, base)

    @contextmanager
    def read(self, path: FilePath, *, start: int = 0, end: int | None = None) -> Iterator[BinaryIO]:
        """Opens a regular file for reading, never through a link, from `start` to `end`."""
        *folders, name = self._steps(path)
        with _lasting(path, "file_unreadable"):
            with self._missing(path), self._folder(folders) as parent:
                fd = _open_file(name, parent)
            file = os.fdopen(fd, "rb")
        with file:  # an error of the caller's own inside the block passes unchanged
            with _lasting(path, "file_unreadable"):
                file.seek(start)
            window = _Window(file, None if end is None else max(end - start, 0), str(path))
            with io.BufferedReader(window, _CHUNK) as reader:
                yield reader

    def local_path(self, path: FilePath) -> Path:
        """The file's own path, for an external program (`tool_files.py`); never through a link.

        Raises:
            FileMissingError: The file does not exist, is a folder or a symbolic link.
        """
        with self.read(path):
            return self._root.joinpath(*self._steps(path))

    def write(
        self,
        path: FilePath,
        content: bytes | Iterable[bytes],
        *,
        new_only: bool = False,
        size: int = 0,
        modified: datetime | None = None,
    ) -> Written:
        """Writes a file atomically; missing folders are created with checked names."""
        self._require_writable(path)
        pieces = [content] if isinstance(content, bytes) else content
        if isinstance(content, bytes):
            size = len(content)
        if size >= LARGE:
            self.ensure_space(size)
        *folders, name = self._steps(path)
        with _lasting(path, "file_unwritable"), self._folder(folders, create=True) as parent:
            return _save(parent, name, pieces, new_only=new_only, path=path, modified=modified)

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

    @_retried("file_unwritable")
    def move(self, source: FilePath, target: FilePath) -> None:
        """Renames a file or folder within the area; an existing target file is replaced."""
        self._require_writable(target)
        *source_folders, source_name = self._steps(source)
        *target_folders, target_name = self._steps(target)
        with (
            self._missing(source),
            self._folder(source_folders) as old,
            self._folder(target_folders, create=True) as new,
        ):
            if not _exists(target_name, new):
                target_name = new_name(target_name)
            os.rename(source_name, target_name, src_dir_fd=old, dst_dir_fd=new)
            os.fsync(new)
            if old != new:
                os.fsync(old)

    @_retried("file_unwritable")
    def delete(self, path: FilePath) -> None:
        """Removes a file; a missing one is fine, a link is removed itself."""
        self._require_writable(path)
        *folders, name = self._steps(path)
        try:
            with self._folder(folders) as parent:
                os.unlink(name, dir_fd=parent)
                os.fsync(parent)
        except FileNotFoundError, NotADirectoryError:
            return

    def delete_tree(self, path: FilePath) -> None:
        """Removes a folder with everything in it; only in the program's own area."""
        if not self._own:
            raise PathNotAllowedError("path_not_allowed", path=str(path))
        self._require_writable(path)
        *folders, name = self._steps(path)
        try:
            with (
                _lasting(path, "file_unwritable"),
                self._missing(path),
                self._folder(folders) as parent,
            ):
                _remove(name, parent)
        except FileMissingError:
            return

    def make_folder(self, path: FilePath) -> None:
        """Creates a folder and the folders above it, with checked names."""
        self._require_writable(path)
        with _lasting(path, "file_unwritable"), self._folder(self._steps(path), create=True):
            pass

    def free_bytes(self) -> int:
        """The bytes still free in the area for the program's user."""
        with _lasting(".", "file_unreadable"):
            info = os.statvfs(self._root)
        return info.f_bavail * info.f_frsize

    def ensure_space(self, size: int) -> None:
        """Refuses a write of `size` bytes that would eat into the reserve.

        Raises:
            AdapterError: `data_volume_full`, with the folder and the sizes needed and free.
        """
        free = self.free_bytes()
        if free - size < self._reserve:
            raise AdapterError(
                "data_volume_full",
                folder=str(self._root),
                needed=size_text(size + self._reserve),
                free=size_text(free),
            )

    def remove_parts(self, before: float, *, skip: Collection[Path] = ()) -> int:
        """Removes the part files that killed writes left behind in the area (DAT-17).

        A write that is killed, loses its power or its share leaves its part file next to the
        target. Only these go: regular files with the gateway's own part name, last changed before
        `before`. Nothing else in the area is touched, no link is followed, and a read-only area
        is left alone.

        Args:
            before: The time in seconds since the epoch; a part file changed later stays.
            skip: Folders not to enter: the other areas, one of which may lie inside this one.

        Returns:
            How many files were removed; 0 while the area cannot be reached.
        """
        if not self._writable:
            return 0
        try:
            with safe_walk.folder(self._root, [], create=False) as fd:
                return _remove_parts(fd, self._root, before, frozenset(skip))
        except OSError:
            return 0  # away now: the next round tries again

    def healthy(self) -> bool:
        """Whether the area's folder can be opened now.

        A part whose folder does not exist yet is healthy while the area is: its first write
        creates it.
        """
        for steps in (list(self._prefix), []):
            try:
                with self._folder(steps):
                    return True
            except FileNotFoundError:
                if not steps:
                    return False
            except OSError, AdapterError:
                return False
        return False

    def _steps(self, path: FilePath, *, root: bool = False) -> list[str]:
        """The steps from the area's folder to an entry; `.` is the area itself when `root`."""
        if root and str(PurePosixPath(path)) == ".":
            return list(self._prefix)
        return [*self._prefix, *safe_walk.parts(path)]

    @contextmanager
    def _folder(self, steps: list[str], *, create: bool = False) -> Iterator[int]:
        """Opens a folder of the area; an error while opening it names that folder.

        A missing folder and a passing error stay as they are, for the caller's `FileMissingError`
        and the tries again; what fails inside the block is the caller's to name.
        """
        with ExitStack() as stack:
            try:
                fd = stack.enter_context(
                    safe_walk.folder(
                        self._root, steps, create=create, name=new_name if create else None
                    )
                )
            except OSError as error:
                shown = "/".join(steps[len(self._prefix) :]) or "."
                if create and isinstance(error, NotADirectoryError):  # a file or link on the way
                    raise AdapterError("file_unwritable", path=shown) from error
                if isinstance(error, (FileNotFoundError, NotADirectoryError)) or _passing(error):
                    raise
                key = "file_unwritable" if create else "file_unreadable"
                raise AdapterError(key, path=shown) from error
            yield fd

    @contextmanager
    def _missing(self, path: FilePath, *, folder: bool = False) -> Iterator[None]:
        try:
            yield
        except (FileNotFoundError, NotADirectoryError) as error:
            key = "folder_missing" if folder else "file_missing"
            raise FileMissingError(key, path=str(path)) from error

    def _require_writable(self, path: FilePath) -> None:
        if not self._writable:
            raise PathNotAllowedError("path_not_allowed", path=str(path))


class _Window(io.RawIOBase):
    """A file read up to a limit; `None` reads to its end. An error while reading names `path`."""

    def __init__(self, file: io.BufferedReader, limit: int | None, path: str) -> None:
        self._file = file
        self._left = limit
        self._path = path

    def readable(self) -> bool:
        return True

    def fileno(self) -> int:
        return self._file.fileno()

    def readinto(self, buffer: Buffer) -> int:
        view = memoryview(buffer).cast("B")
        if self._left is not None:
            view = view[: self._left]
        with _lasting(self._path, "file_unreadable"):  # also a share that fails meanwhile
            count = self._file.readinto(view)
        if self._left is not None:
            self._left -= count
        return count


def _open_file(name: str, parent: int) -> int:
    """Opens a regular file in an open folder; a link or folder counts as missing."""
    try:
        fd = os.open(name, _READ, dir_fd=parent)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise FileNotFoundError(errno.ENOENT, "a link, never followed", name) from error
        raise
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise FileNotFoundError(errno.ENOENT, "no regular file", name)
    return fd


def copy_between(  # noqa: PLR0913 - two places and how to copy
    source: FileArea,
    source_path: FilePath,
    target: FileArea,
    target_path: FilePath,
    *,
    new_only: bool = False,
    keep_times: bool = False,
) -> Written:
    """Copies a regular file from one area to another (or the same), atomically, piece by piece.

    Args:
        source: The area to read from.
        source_path: The file there.
        target: The area to write to.
        target_path: The copy there.
        new_only: Never replace an existing file.
        keep_times: The copy gets the modification time of the source.
    """
    info = source.info(source_path)
    with source.read(source_path) as original:
        return target.write(
            target_path,
            chunks(original),
            new_only=new_only,
            size=info.size,
            modified=info.modified if keep_times else None,
        )


def _save(  # noqa: PLR0913 - one write in an open folder
    parent: int,
    name: str,
    pieces: Iterable[bytes],
    *,
    new_only: bool,
    path: FilePath,
    modified: datetime | None,
) -> Written:
    """Writes through boltons' atomic saver in an open folder, then syncs the folder."""
    from boltons.fileutils import AtomicSaver  # type: ignore[import-untyped]  # noqa: PLC0415 - first use

    if not _exists(name, parent):
        name = new_name(name)
    digest = hashlib.sha256()
    total = 0
    saver = AtomicSaver(
        safe_walk.fd_path(parent, name),
        overwrite=not new_only,
        file_perms=FILE_MODE,
        part_file=part_name(name),
        text_mode=False,
    )
    try:
        with saver as file:
            for piece in pieces:
                file.write(piece)
                digest.update(piece)
                total += len(piece)
    except FileExistsError as error:
        raise FileExistsAlreadyError("file_exists", path=str(path)) from error
    except OSError as error:
        if error.errno == errno.EEXIST:
            raise FileExistsAlreadyError("file_exists", path=str(path)) from error
        raise AdapterError("file_unwritable", path=str(path)) from error
    if modified is not None:
        moment = int(modified.timestamp() * 1_000_000_000)
        os.utime(name, ns=(moment, moment), dir_fd=parent, follow_symlinks=False)
    os.fsync(parent)
    return Written(size=total, sha256=digest.hexdigest())


def _remove_parts(root_fd: int, root: Path, before: float, skip: frozenset[Path]) -> int:
    """Walks an open folder without following a link and removes the old part files below it."""
    removed = 0
    for folder, folders, names, fd in os.fwalk(".", dir_fd=root_fd):
        here = root / folder
        folders[:] = [name for name in folders if here / name not in skip]
        removed += sum(_remove_part(name, fd, before) for name in names if is_part(name))
    return removed


def _remove_part(name: str, folder: int, before: float) -> bool:
    """Removes a regular file of an open folder if it was last changed before `before`."""
    try:
        status = os.stat(name, dir_fd=folder, follow_symlinks=False)
        if not stat.S_ISREG(status.st_mode) or status.st_mtime >= before:
            return False
        os.unlink(name, dir_fd=folder)
    except OSError:
        return False  # gone meanwhile, or not ours to remove
    return True


def _remove(name: str, parent: int) -> None:
    """Removes a file or a folder with everything in it from an open folder, then syncs it."""
    status = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if stat.S_ISDIR(status.st_mode):
        shutil.rmtree(name, dir_fd=parent)  # links inside removed, never followed
    else:
        os.unlink(name, dir_fd=parent)
    os.fsync(parent)


def _exists(name: str, parent: int) -> bool:
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return False
    except OSError as error:
        if error.errno == errno.ENAMETOOLONG:  # cannot exist; the check of new names says why
            return False
        raise
    return True


def chunks(file: IO[bytes] | BinaryIO) -> Iterator[bytes]:
    """What is left of an open file, piece by piece."""
    while piece := file.read(_CHUNK):
        yield piece


def _ls(fd: int) -> list[dict[str, object]]:
    from fsspec.implementations.local import (  # type: ignore[import-untyped]  # noqa: PLC0415 - first use
        LocalFileSystem,
    )

    return LocalFileSystem().ls(safe_walk.fd_path(fd, ""), detail=True)  # type: ignore[no-any-return]  # fsspec ships no types


def _walk(fd: int, base: PurePosixPath) -> Iterator[FileInfo]:
    """The files below an open folder, sorted, each subfolder opened without following links."""
    entries = sorted((e for e in _ls(fd) if not e.get("islink")), key=_entry_name)
    for entry in entries:
        name = _entry_name(entry)
        if entry["type"] == "directory":
            with safe_walk.folder(Path(safe_walk.fd_path(fd, "")), [name], create=False) as child:
                yield from _walk(child, base / name)
        else:
            yield _listed(base, entry)


def _entry_name(entry: dict[str, object]) -> str:
    return str(entry["name"]).rstrip("/").rsplit("/", 1)[-1]


def _listed(base: PurePosixPath, entry: dict[str, object]) -> FileInfo:
    folder = entry["type"] == "directory"
    mtime = entry.get("mtime")
    return FileInfo(
        path=base / _entry_name(entry),
        size=0 if folder else int(entry["size"]),  # type: ignore[call-overload]  # fsspec's entries are untyped; the key holds a number
        modified=datetime.fromtimestamp(float(mtime)).astimezone(),  # type: ignore[arg-type]  # fsspec's entries are untyped; the key holds a number
        folder=folder,
        inode=int(entry.get("ino", 0)),  # type: ignore[call-overload]  # fsspec's entries are untyped; the key holds a number
    )


def _info(path: PurePosixPath, status: os.stat_result) -> FileInfo:
    folder = stat.S_ISDIR(status.st_mode)
    return FileInfo(
        path=path,
        size=0 if folder else status.st_size,
        modified=datetime.fromtimestamp(status.st_mtime).astimezone(),
        folder=folder,
        inode=status.st_ino,
    )
