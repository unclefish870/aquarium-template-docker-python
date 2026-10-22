"""`dir file` and `type file` against the fake store (example module)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.kernel.errors import PathNotAllowedError
from app.modules.example import FileEntry, FileMissingError, ListFiles, ShowFile
from fakes.files import InMemoryFileStore

MOMENT = datetime(2026, 10, 22, tzinfo=UTC)
FOLDER = FileEntry(Path("/data/inbox"), 0, MOMENT, folder=True)
SMALL = FileEntry(Path("/data/inbox/small.txt"), 5, MOMENT, folder=False)
LARGE = FileEntry(Path("/data/inbox/large.txt"), 500, MOMENT, folder=False)


@pytest.fixture
def store() -> InMemoryFileStore:
    return InMemoryFileStore([Path("/data")], [FOLDER, SMALL, LARGE])


def test_list_files_returns_the_folder_in_order(store: InMemoryFileStore) -> None:
    files = ListFiles(store)(Path("/data/inbox"), sort="size", reverse=False, limit=None)
    assert files.folder == Path("/data/inbox")
    assert files.entries == (LARGE, SMALL)


def test_list_files_applies_reverse_and_limit(store: InMemoryFileStore) -> None:
    files = ListFiles(store)(Path("/data/inbox"), sort="size", reverse=True, limit=1)
    assert files.entries == (SMALL,)


def test_list_files_rejects_an_unknown_sort_order(store: InMemoryFileStore) -> None:
    with pytest.raises(ValueError, match="colour"):
        ListFiles(store)(Path("/data/inbox"), sort="colour", reverse=False, limit=None)


def test_list_files_of_a_file_fails(store: InMemoryFileStore) -> None:
    with pytest.raises(FileMissingError):
        ListFiles(store)(Path("/data/inbox/small.txt"), sort="name", reverse=False, limit=None)


def test_show_file_returns_the_entry(store: InMemoryFileStore) -> None:
    assert ShowFile(store)(Path("/data/inbox/small.txt")) == SMALL


def test_show_file_outside_the_roots_is_not_allowed(store: InMemoryFileStore) -> None:
    with pytest.raises(PathNotAllowedError):
        ShowFile(store)(Path("/etc/passwd"))
