"""Use case `type file`: show one file."""

from pathlib import Path

from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.domain.file_entry import FileEntry


class ShowFile:
    """Shows one file or folder.

    Args:
        store: Read access to the files.
    """

    def __init__(self, store: FileStore) -> None:
        self._store = store

    def __call__(self, path: Path) -> FileEntry:
        """Returns the file or folder.

        Raises:
            PathNotAllowedError: The path lies outside the allowed roots.
            FileMissingError: Nothing exists at the path.
        """
        return self._store.entry(path)
