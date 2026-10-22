"""The file store on the local file system, limited to the allowed roots (SEC-03)."""

import os
import stat
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from app.kernel.errors import AdapterError
from app.kernel.paths import AppPaths
from app.modules.example.domain.file_entry import FileEntry, FileMissingError
from app.platform.files import write_atomic


class LocalFileStore:
    """Reads files below the allowed roots of the program, and writes checksum files.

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

    def files_below(self, folder: Path) -> Iterator[Path]:
        """Returns every file below a folder, sorted, without following symbolic links.

        Raises:
            PathNotAllowedError: The folder lies outside the allowed roots.
            FileMissingError: The folder does not exist or is a file.
            AdapterError: A folder cannot be read.
        """
        resolved = self._paths.resolve_allowed(folder)
        if not resolved.is_dir():
            raise FileMissingError("folder_missing", path=str(folder))
        for root, folders, files in os.walk(resolved, onerror=_unreadable):
            folders.sort()
            for name in sorted(files):
                path = Path(root, name)
                if not path.is_symlink():
                    yield path

    def read_text(self, path: Path) -> str | None:
        """Returns a text file's content, `None` if it does not exist.

        Raises:
            PathNotAllowedError: The path lies outside the allowed roots.
            AdapterError: The file cannot be read.
        """
        resolved = self._paths.resolve_allowed(path)
        try:
            return resolved.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return None
        except OSError as error:
            raise AdapterError("file_unreadable", path=str(path)) from error

    def write_text(self, path: Path, text: str) -> None:
        """Writes a text file atomically.

        Raises:
            PathNotAllowedError: The path lies outside the writable roots.
            AdapterError: The file cannot be written.
        """
        resolved = self._paths.resolve_allowed(path, writable=True)
        try:
            write_atomic(resolved, text.encode("utf-8"))
        except OSError as error:
            raise AdapterError("file_unwritable", path=str(path)) from error


def _unreadable(error: OSError) -> None:
    raise AdapterError("file_unreadable", path=str(error.filename)) from error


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
