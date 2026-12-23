"""Port to the file system the example module reads and, for checksum files, writes."""

from collections.abc import Iterator
from contextlib import AbstractContextManager
from pathlib import Path
from typing import BinaryIO, Protocol

from app.kernel.files import LocalFile
from app.modules.example.domain.file_entry import FileEntry, SavedFile


class FileStore(Protocol):
    """Access to files below the allowed roots (SEC-03)."""

    def entry(self, path: Path) -> FileEntry:
        """Returns one file or folder.

        Raises:
            PathNotAllowedError: The path lies outside the allowed roots.
            FileMissingError: Nothing exists at the path.
        """
        ...

    def children(self, folder: Path) -> list[FileEntry]:
        """Returns the files and folders directly inside a folder, in no particular order.

        Raises:
            PathNotAllowedError: The folder lies outside the allowed roots.
            FileMissingError: The folder does not exist or is a file.
        """
        ...

    def files_below(self, folder: Path) -> Iterator[Path]:
        """Returns every file below a folder, sorted by path and one at a time (DAT-08).

        Symbolic links are left out, so that the walk never leaves the allowed roots.

        Raises:
            PathNotAllowedError: The folder lies outside the allowed roots.
            FileMissingError: The folder does not exist or is a file.
        """
        ...

    def read_text(self, path: Path) -> str | None:
        """Returns a text file's content, `None` if it does not exist; invalid bytes are replaced.

        Raises:
            PathNotAllowedError: The path lies outside the allowed roots.
        """
        ...

    def write_text(self, path: Path, text: str) -> None:
        """Writes a text file atomically (FMT-07).

        Raises:
            PathNotAllowedError: The path lies outside the writable roots.
        """
        ...

    def save(self, path: Path, content: BinaryIO, size: int) -> SavedFile:
        """Writes a new file atomically from a stream; an existing file is never replaced.

        Returns:
            The file, with the SHA-256 computed while writing.

        Raises:
            PathNotAllowedError: The path lies outside the writable roots, or the name is not
                valid for a new file.
            FileExistsAlreadyError: A file exists at the path.
        """
        ...

    def move(self, path: Path, to: Path) -> None:
        """Moves a file within its area; an existing file is never replaced.

        Raises:
            PathNotAllowedError: A path lies outside the writable roots, or in another area.
            FileMissingError: The file does not exist or is a folder.
            FileExistsAlreadyError: A file exists at the new path.
        """
        ...

    def reading(self, path: Path, start: int) -> AbstractContextManager[BinaryIO]:
        """Opens a file for reading, positioned at `start`.

        Raises:
            PathNotAllowedError: The path lies outside the allowed roots.
            FileMissingError: It does not exist or is a folder.
        """
        ...

    def for_tool(self, path: Path) -> AbstractContextManager[LocalFile]:
        """A file as an external program can open it, only to read, for the `with` (SEC-02).

        Raises:
            PathNotAllowedError: The path lies outside the allowed roots.
            FileMissingError: It does not exist or is a folder.
            AdapterError: No place has room for the local copy of a remote file.
        """
        ...
