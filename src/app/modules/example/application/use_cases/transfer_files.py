"""Use cases of the purpose `files`: upload a file to the data volume, download one from it.

They show how a module offers uploads and downloads (module `transfer`): bootstrap.py registers
them as a purpose, and the module never speaks HTTP itself.
"""

import os
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.kernel.errors import PathNotAllowedError
from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.domain.file_entry import FileEntry, FileMissingError, SavedFile


@dataclass(frozen=True, slots=True)
class FileToSend:
    """A file of the folder, to download.

    Attributes:
        entry: The file.
        read: Opens it positioned at a byte.
    """

    entry: FileEntry
    read: Callable[[int], AbstractContextManager[BinaryIO]]


class SaveFile:
    """Saves an uploaded file under its own name in one folder; an existing one stays.

    Args:
        store: Access to the files.
        folder: Where uploads go, such as `/data/files`.
    """

    def __init__(self, store: FileStore, folder: Path) -> None:
        self._store = store
        self._folder = folder

    def __call__(self, name: str, content: BinaryIO, size: int) -> SavedFile:
        """Writes the file and returns it, with the SHA-256 computed while writing.

        Raises:
            PathNotAllowedError: The name is no plain file name, or not valid for a new file.
            FileExistsAlreadyError: A file of that name exists already.
        """
        if name in {"", ".", ".."} or "/" in name:
            raise PathNotAllowedError("path_not_allowed", path=name)
        return self._store.save(self._folder / name, content, size)


class OpenFile:
    """Finds a file below one folder, to download it.

    Args:
        store: Access to the files.
        folder: The folder whose files may be downloaded, such as `/data/files`.
    """

    def __init__(self, store: FileStore, folder: Path) -> None:
        self._store = store
        self._folder = folder

    def __call__(self, relative: str) -> FileToSend:
        """Returns the file.

        Args:
            relative: Its path below the folder, such as `2026/a.jpg`.

        Raises:
            PathNotAllowedError: The path leaves the folder.
            FileMissingError: There is no file at the path, or it is a folder.
        """
        path = Path(os.path.normpath(self._folder / relative))
        if not relative or not path.is_relative_to(self._folder) or path == self._folder:
            raise PathNotAllowedError("path_not_allowed", path=relative)
        entry = self._store.entry(path)
        if entry.folder:
            raise FileMissingError("file_missing", path=str(path))
        return FileToSend(entry, lambda start: self._store.reading(path, start))
