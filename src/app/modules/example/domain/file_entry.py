"""Files and folders as the example module lists them, and the rules for their order."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from app.kernel.errors import DomainError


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
class FileList:
    """The entries of a folder, in the requested order."""

    folder: Path
    entries: tuple[FileEntry, ...]


class FileMissingError(DomainError):
    """The file or folder does not exist."""


def arrange(
    entries: Iterable[FileEntry], sort: SortKey, *, reverse: bool, limit: int | None
) -> tuple[FileEntry, ...]:
    """Sorts entries and keeps the first `limit` of them.

    Names sort case-insensitively, then by exact name, so that the order is stable. Date and size
    sort with the newest and the largest first; `reverse` turns each order around.
    """
    if sort is SortKey.NAME:
        ordered = sorted(
            entries,
            key=lambda entry: (entry.path.name.casefold(), entry.path.name),
            reverse=reverse,
        )
    elif sort is SortKey.DATE:
        ordered = sorted(entries, key=lambda entry: entry.modified, reverse=not reverse)
    else:
        ordered = sorted(entries, key=lambda entry: entry.size, reverse=not reverse)
    return tuple(ordered[:limit])
