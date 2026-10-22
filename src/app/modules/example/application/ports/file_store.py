"""Port to the file system the example module reads and, for checksum files, writes."""

from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

from app.modules.example.domain.file_entry import FileEntry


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
