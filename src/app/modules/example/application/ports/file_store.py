"""Port to the file system the example module reads."""

from pathlib import Path
from typing import Protocol

from app.modules.example.domain.file_entry import FileEntry


class FileStore(Protocol):
    """Read access to files below the allowed roots (SEC-03)."""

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
