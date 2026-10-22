"""The file store on the local file system, limited to the allowed roots (SEC-03)."""

import stat
from datetime import datetime
from pathlib import Path

from app.kernel.errors import AdapterError
from app.kernel.paths import AppPaths
from app.modules.example.domain.file_entry import FileEntry, FileMissingError


class LocalFileStore:
    """Reads files below the allowed roots of the program.

    Args:
        paths: The program paths with their allowed roots.
    """

    def __init__(self, paths: AppPaths) -> None:
        self._paths = paths

    def entry(self, path: Path) -> FileEntry:
        """Returns one file or folder.

        Raises:
            PathNotAllowedError: The path lies outside the allowed roots.
            FileMissingError: Nothing exists at the path.
            AdapterError: The file system refused access.
        """
        return _describe(self._paths.resolve_allowed(path), path)

    def children(self, folder: Path) -> list[FileEntry]:
        """Returns the files and folders directly inside a folder.

        Raises:
            PathNotAllowedError: The folder lies outside the allowed roots.
            FileMissingError: The folder does not exist or is a file.
            AdapterError: The file system refused access.
        """
        resolved = self._paths.resolve_allowed(folder)
        if not resolved.is_dir():
            raise FileMissingError("folder_missing", path=str(folder))
        try:
            children = list(resolved.iterdir())
        except OSError as error:
            raise AdapterError("file_unreadable", path=str(folder)) from error
        return [_describe(child, child) for child in children]


def _describe(path: Path, shown: Path) -> FileEntry:
    # lstat: a symbolic link inside a folder is described itself, never the file it points to
    # outside the roots.
    try:
        status = path.lstat()
    except FileNotFoundError:
        raise FileMissingError("file_missing", path=str(shown)) from None
    except OSError as error:
        raise AdapterError("file_unreadable", path=str(shown)) from error
    folder = stat.S_ISDIR(status.st_mode)
    return FileEntry(
        path=path,
        size=0 if folder else status.st_size,
        modified=datetime.fromtimestamp(status.st_mtime).astimezone(),
        folder=folder,
    )
