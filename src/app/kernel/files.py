"""The port to the working files of the program: the data volume and the external paths (DAT-01).

An area is a folder the program reads and writes through the file gateway, never directly: `data`,
the data volume `/data` the program owns (with its markers, set up at the start), and one area for
each entry of `external_paths`, a folder of the user the program works in (no marker, read-only
when configured so, never cleaned up). A module receives an area, or the part of one below a
folder (`below`), and speaks only in paths relative to it: never absolute, never with `..`.

What every area guarantees, whatever lies below it: a write is atomic (the old or the new content,
never a part, also after a power loss), a symbolic link is never followed, new files and folders
get the permissions of CTR-13, a new name is valid on every common file system, and a large write
leaves the area's reserve free. What differs from one storage to another, an area tells in its
`capabilities`. The contract tests in `tests/contract/test_file_area_contract.py` hold every
implementation to all of this.
"""

from collections.abc import Generator, Iterable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated, BinaryIO, NewType, Protocol

from app.kernel.errors import DomainError, NotFoundError
from app.kernel.json_value import GROWS

type FilePath = str | PurePosixPath

# A file an external program can open: only the file gateway makes one (`ToolFiles`), so that a
# wrapper, whose methods take nothing else, never gets the path of a file on a remote area (SEC-02).
LocalFile = NewType("LocalFile", Path)


class Reach(StrEnum):
    """How the program reaches an area's storage."""

    LOCAL = "local"
    """A file system of this machine."""
    SHARE = "share"
    """A share mounted into the container, such as SMB or NFS: slower, its errors may pass."""
    REMOTE = "remote"
    """A server reached through a connection, over WebDAV or SFTP: slower still, it may be away."""


@dataclass(frozen=True, slots=True)
class StorageCapabilities:
    """What an area's storage can do; the guarantees of the port hold wherever the files lie.

    Attributes:
        reach: How the program reaches the files.
        folders: Folders exist of their own: an empty one is kept and listed.
        atomic_rename: `move` replaces a file in one step; nobody sees it missing meanwhile.
        server_side_copy: `copy` happens where the files lie, without the bytes passing through
            the program.
        range_reads: `read` with `start` skips what lies before, without reading it.
        free_space: The area tells its free space, so that a large write leaves the reserve;
            without it `free_bytes` is 0 and the reserve is not checked. A remote area learns only
            from the answer whether its server does.
        set_times: A write and a copy can give the file its modification time (`modified`,
            `keep_times`); without it the file gets the time of the write.
    """

    reach: Annotated[Reach, GROWS]  # a later version may reach storage in further ways (UI-18)
    folders: bool
    atomic_rename: bool
    server_side_copy: bool
    range_reads: bool
    free_space: bool
    set_times: bool


@dataclass(frozen=True, slots=True)
class FileInfo:
    """A file or folder of an area.

    Attributes:
        path: The path relative to the area.
        size: Size in bytes; 0 for folders.
        modified: Time of the last change, with time zone.
        folder: Whether it is a folder.
        inode: Its number on its file system, which a replaced file changes; 0 where unknown.
    """

    path: PurePosixPath
    size: int
    modified: datetime
    folder: bool
    inode: int = 0


@dataclass(frozen=True, slots=True)
class Written:
    """What a write produced.

    Attributes:
        size: The bytes written.
        sha256: The SHA-256 of the content, hexadecimal, computed while writing.
    """

    size: int
    sha256: str


class FileMissingError(NotFoundError):
    """Nothing exists at the path, or a folder was expected and it is a file."""


class FileExistsAlreadyError(DomainError):
    """A file that must be new exists already."""


class FileArea(Protocol):
    """Files below one area, reached only through relative paths (DAT-01, SEC-03).

    Every method raises `PathNotAllowedError` for a path that is absolute, empty or contains `..`,
    and `AdapterError` with `file_unreadable` or `file_unwritable` when the file system refuses or
    the area cannot be reached; its `path` is the entry as the caller named it, or a folder above.
    Whether an entry exists is told by `info` and its `FileMissingError`; a module that looks for
    names filters `children` or `files_below`.
    """

    @property
    def name(self) -> str:
        """The area's name, such as `data` or `external:photos`."""
        ...

    @property
    def writable(self) -> bool:
        """Whether the program may write here; false for a read-only external path."""
        ...

    @property
    def capabilities(self) -> StorageCapabilities:
        """What the area's storage can do."""
        ...

    def below(self, folder: FilePath) -> FileArea:
        """The part of the area below a folder, for the module that owns it.

        Its paths are relative to that folder and never leave it.
        """
        ...

    def info(self, path: FilePath) -> FileInfo:
        """Describes one file or folder, `.` the area itself; a symbolic link is described itself.

        Raises:
            FileMissingError: Nothing exists at the path.
        """
        ...

    def children(self, folder: FilePath = ".") -> list[FileInfo]:
        """The files and folders directly inside a folder, in no particular order, links left out.

        Raises:
            FileMissingError: The folder does not exist or is a file.
        """
        ...

    def files_below(self, folder: FilePath = ".") -> Generator[FileInfo]:
        """Every file below a folder, sorted by path and one at a time (DAT-08), links left out.

        A caller that stops before the end closes the generator, so that nothing stays open.

        Raises:
            FileMissingError: The folder does not exist or is a file.
        """
        ...

    def read(
        self, path: FilePath, *, start: int = 0, end: int | None = None
    ) -> AbstractContextManager[BinaryIO]:
        """Opens a file for reading, positioned at `start`; reads stop at `end` (exclusive).

        Raises:
            FileMissingError: The file does not exist, is a folder or a symbolic link.
        """
        ...

    def write(
        self,
        path: FilePath,
        content: bytes | Iterable[bytes],
        *,
        new_only: bool = False,
        size: int = 0,
        modified: datetime | None = None,
    ) -> Written:
        """Writes a file atomically, from bytes or piece by piece; missing folders are created.

        Args:
            path: The file.
            content: The content, or its pieces.
            new_only: Never replace an existing file, not even one created meanwhile.
            size: The expected size, for the check of the free space; 0 when unknown.
            modified: The modification time the file gets; now when missing.

        Raises:
            PathNotAllowedError: The area is read-only, or the name is not valid for a new file.
            FileExistsAlreadyError: `new_only` and the file exists.
            AdapterError: `data_volume_full`, a large write does not fit beside the reserve.
        """
        ...

    def copy(
        self,
        source: FilePath,
        target: FilePath,
        *,
        new_only: bool = False,
        keep_times: bool = False,
    ) -> Written:
        """Copies a file atomically within the area, as an independent copy.

        `keep_times` gives the copy the source's modification time.

        Raises:
            FileMissingError: The source does not exist or is no regular file.
            FileExistsAlreadyError: `new_only` and the target exists.
        """
        ...

    def move(self, source: FilePath, target: FilePath) -> None:
        """Renames a file or folder within the area; an existing target file is replaced.

        Raises:
            FileMissingError: The source does not exist.
        """
        ...

    def delete(self, path: FilePath) -> None:
        """Removes a file; a missing one is fine, a link is removed itself."""
        ...

    def delete_tree(self, path: FilePath) -> None:
        """Removes a folder with everything in it; a missing one is fine.

        Raises:
            PathNotAllowedError: The area is not the program's own (an external path is never
                cleaned up).
        """
        ...

    def make_folder(self, path: FilePath) -> None:
        """Creates a folder and the folders above it; an existing one is fine."""
        ...

    def free_bytes(self) -> int:
        """The bytes still free in the area for the program's user."""
        ...

    def healthy(self) -> bool:
        """Whether the area can be reached now; for the status and `/health`; never raises."""
        ...


@dataclass(slots=True)
class ToolResultFile:
    """Where a tool writes its result, and what became of it.

    Attributes:
        path: The local path the tool writes to; nothing is there yet.
        written: What the area got; `None` until the `with` ended.
    """

    path: LocalFile
    written: Written | None = field(default=None)


class ToolFiles(Protocol):
    """Files of the areas for external programs, which open only local paths (SEC-02).

    The caller of a wrapper uses it the same way for every area: a file of a remote area is copied
    to a private place and removed after the `with`, also after an error or a timeout.
    """

    def source(self, area: FileArea, path: FilePath) -> AbstractContextManager[LocalFile]:
        """A file of an area as a local path, only to read and only inside the `with`.

        Raises:
            FileMissingError: The file does not exist, is a folder or a symbolic link.
            AdapterError: `scratch_full`, no place has room for the copy.
        """
        ...

    def result(
        self, area: FileArea, path: FilePath, *, size: int, new_only: bool = False
    ) -> AbstractContextManager[ToolResultFile]:
        """A local path a tool writes to; its file enters the area when the `with` ends well.

        Args:
            area: The area the result belongs to.
            path: The file there; an existing one is replaced in one step.
            size: About how large the result gets at most, for the choice of the place.
            new_only: Never replace an existing file.

        Raises:
            PathNotAllowedError: The area is read-only, or the name is not valid for a new file.
            FileExistsAlreadyError: `new_only` and the file exists.
            AdapterError: `scratch_full`, no place has room for `size`; `tool_result_missing`, the
                tool left no regular file; `data_volume_full`, it does not fit into the area.
        """
        ...
