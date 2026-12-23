"""Files and folders as the example module lists them, and the rules for their order."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from app.kernel.errors import NotFoundError
from app.kernel.paging import Key, behind, cut, position


class SortKey(StrEnum):
    """The sort orders of `dir` (CLI-04)."""

    NAME = "name"
    DATE = "date"
    SIZE = "size"


@dataclass(frozen=True, slots=True)
class FileEntry:
    """A file or folder.

    Attributes:
        path: The absolute path.
        size: Size in bytes; 0 for folders.
        modified: Time of the last change, with time zone.
        folder: Whether it is a folder.
    """

    path: Path
    size: int
    modified: datetime
    folder: bool


@dataclass(frozen=True, slots=True)
class SavedFile:
    """A file just written, with the checksum the writing produced.

    Attributes:
        entry: The file.
        sha256: The SHA-256 of its content, hexadecimal, computed while it was written; nothing
            reads the file again for it.
    """

    entry: FileEntry
    sha256: str


@dataclass(frozen=True, slots=True)
class FileArchived:
    """The result of `archive file`.

    Attributes:
        path: Where the file was.
        archived: Where it is in the archive; in a dry run, where it would be.
        size: Its size in bytes.
        changed: It was moved; false in a dry run.
    """

    path: Path
    archived: Path
    size: int
    changed: bool = False


@dataclass(frozen=True, slots=True)
class FileList:
    """The entries of a folder, in the requested order.

    Attributes:
        folder: The folder.
        entries: The entries of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    folder: Path
    entries: tuple[FileEntry, ...]
    next: str | None = None


class FileMissingError(NotFoundError):
    """The file or folder does not exist."""


def arrange(
    entries: Iterable[FileEntry],
    sort: SortKey,
    *,
    reverse: bool,
    limit: int | None,
    after: str | None = None,
) -> tuple[tuple[FileEntry, ...], str | None]:
    """Sorts entries and returns one page of them.

    Names sort case-insensitively, then by exact name. Date and size sort with the newest and the
    largest first, equal ones by name, so that the order is complete and a cursor finds its
    place; `reverse` turns each order around.

    Args:
        entries: The entries of the folder.
        sort: The order.
        reverse: Turn the order around.
        limit: At most this many; `None` keeps all.
        after: The cursor of the page before.

    Returns:
        The page and the cursor of the next page, `None` on the last.

    Raises:
        InvocationError: The cursor is not valid for this order.
    """
    key = _KEYS[sort]
    start = position(after, *_KINDS[sort])
    ordered = sorted(entries, key=key, reverse=reverse)
    return cut(behind(ordered, key, start, descending=reverse), limit, key)


def _by_name(entry: FileEntry) -> Key:
    return (entry.path.name.casefold(), entry.path.name)


def _by_date(entry: FileEntry) -> Key:
    return (-entry.modified.timestamp(), *_by_name(entry))  # newest first


def _by_size(entry: FileEntry) -> Key:
    return (-entry.size, *_by_name(entry))  # largest first


_KEYS = {SortKey.NAME: _by_name, SortKey.DATE: _by_date, SortKey.SIZE: _by_size}
_KINDS: dict[SortKey, tuple[type, ...]] = {
    SortKey.NAME: (str, str),
    SortKey.DATE: (float, str, str),
    SortKey.SIZE: (int, str, str),
}
