"""Use cases of the purpose `files`: upload a file to the data volume, download one from it.

They show how a module offers uploads and downloads (module `transfer`): bootstrap.py registers
them as a purpose, and the module never speaks HTTP itself.
"""

import os
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from app.kernel.errors import PathNotAllowedError
from app.kernel.files import FileExistsAlreadyError
from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.application.ports.fingerprint_store import FingerprintStore
from app.modules.example.domain.file_check import FileFingerprint, sha256_of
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
    """Saves an uploaded file under its own name in one folder, and records its SHA-256.

    An existing file stays: it is never replaced (BAK-08). The same bytes again under the same
    name are an import that already happened, and change nothing.

    Args:
        store: Access to the files.
        folder: Where uploads go, such as `/data/files`.
        fingerprints: Where the SHA-256 of every file that came in is recorded.
        now: The clock, UTC.
    """

    def __init__(
        self,
        store: FileStore,
        folder: Path,
        fingerprints: FingerprintStore,
        now: Callable[[], datetime],
    ) -> None:
        self._store = store
        self._folder = folder
        self._fingerprints = fingerprints
        self._now = now

    def __call__(self, name: str, content: BinaryIO, size: int) -> SavedFile:
        """Writes the file and returns it, with the SHA-256 computed while writing.

        Raises:
            PathNotAllowedError: The name is no plain file name, or not valid for a new file.
            FileExistsAlreadyError: A file of that name exists with other content.
        """
        if name in {"", ".", ".."} or "/" in name:
            raise PathNotAllowedError("path_not_allowed", path=name)
        path = self._folder / name
        try:
            saved = self._store.save(path, content, size)
        except FileExistsAlreadyError as error:
            return self._again(path, content, error)
        self._record(saved)
        return saved

    def _again(self, path: Path, content: BinaryIO, exists: FileExistsAlreadyError) -> SavedFile:
        """The upload of a file that exists: the same bytes are done already, others refused."""
        entry = self._store.entry(path)
        if entry.folder:
            raise exists
        content.seek(0)
        sent = sha256_of(content)
        with self._store.reading(path, 0) as source:
            if sha256_of(source) != sent:
                raise exists
        saved = SavedFile(entry, sent)
        if self._fingerprints.get(str(saved.entry.path)) is None:
            self._record(saved)  # the first import ended before it was recorded
        return saved

    def _record(self, saved: SavedFile) -> None:
        entry = saved.entry
        fingerprint = FileFingerprint(str(entry.path), saved.sha256, entry.size, self._now())
        self._fingerprints.put(fingerprint)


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
