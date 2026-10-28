"""Use case `dir file`: list a folder."""

from pathlib import Path

from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.domain.file_entry import FileList, SortKey, arrange


class ListFiles:
    """Lists the files and folders inside a folder.

    Args:
        store: Read access to the files.
    """

    def __init__(self, store: FileStore) -> None:
        self._store = store

    def __call__(
        self,
        path: Path,
        *,
        sort: str,
        reverse: bool,
        limit: int | None,
        after: str | None = None,
    ) -> FileList:
        """Returns the folder's entries in the requested order, one page of them.

        Args:
            path: The folder.
            sort: A `SortKey` value.
            reverse: Turn the order around.
            limit: Keep only the first entries; `None` keeps all.
            after: The cursor of the page before.

        Raises:
            PathNotAllowedError: The folder lies outside the allowed roots.
            FileMissingError: The folder does not exist or is a file.
            InvocationError: The cursor is not valid.
        """
        entries, following = arrange(
            self._store.children(path), SortKey(sort), reverse=reverse, limit=limit, after=after
        )
        return FileList(path, entries, following)
