"""The fake and the real file store behave the same (QUA-09, example module)."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.kernel.errors import PathNotAllowedError
from app.kernel.paths import AppPaths
from app.modules.example import FileEntry, FileMissingError, FileStore
from app.modules.example.adapters.local_files import LocalFileStore
from fakes.files import InMemoryFileStore

MOMENT = datetime(2026, 10, 22, 9, 30, tzinfo=UTC)


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> tuple[FileStore, Path]:
    """A store with /storage/inbox/{a.txt (3 bytes), sub/} and a file outside the roots."""
    storage = tmp_path / "storage"
    entries = [
        FileEntry(storage, 0, MOMENT, folder=True),
        FileEntry(storage / "inbox", 0, MOMENT, folder=True),
        FileEntry(storage / "inbox" / "a.txt", 3, MOMENT, folder=False),
        FileEntry(storage / "inbox" / "sub", 0, MOMENT, folder=True),
    ]
    if request.param == "fake":
        return InMemoryFileStore([storage, tmp_path / "backups"], entries), storage
    (storage / "inbox" / "sub").mkdir(parents=True)
    (tmp_path / "backups").mkdir()
    (storage / "inbox" / "a.txt").write_bytes(b"abc")
    (tmp_path / "outside.txt").write_bytes(b"x")
    for entry in entries:
        os.utime(entry.path, (MOMENT.timestamp(), MOMENT.timestamp()))
    paths = AppPaths(
        Path("/app"), tmp_path / "data", tmp_path / "backups", tmp_path / "secrets",
        storage=storage,
    )  # fmt: skip
    return LocalFileStore(paths), storage


def test_an_entry_describes_the_file(store: tuple[FileStore, Path]) -> None:
    files, storage = store
    entry = files.entry(storage / "inbox" / "a.txt")
    assert (entry.path, entry.size, entry.modified, entry.folder) == (
        storage / "inbox" / "a.txt",
        3,
        MOMENT,
        False,
    )


def test_a_folder_has_size_zero(store: tuple[FileStore, Path]) -> None:
    files, storage = store
    entry = files.entry(storage / "inbox" / "sub")
    assert (entry.size, entry.folder) == (0, True)


def test_children_are_the_direct_entries(store: tuple[FileStore, Path]) -> None:
    files, storage = store
    children = files.children(storage / "inbox")
    assert sorted(child.path.name for child in children) == ["a.txt", "sub"]


def test_an_empty_folder_has_no_children(store: tuple[FileStore, Path]) -> None:
    files, storage = store
    assert files.children(storage / "inbox" / "sub") == []


def test_a_path_with_dot_dot_inside_the_roots_is_resolved(store: tuple[FileStore, Path]) -> None:
    files, storage = store
    entry = files.entry(storage / "inbox" / "sub" / ".." / "a.txt")
    assert (entry.path, entry.size) == (storage / "inbox" / "a.txt", 3)


@pytest.mark.parametrize("name", ["missing.txt", "missing/deeper"])
def test_a_missing_entry_is_reported(store: tuple[FileStore, Path], name: str) -> None:
    files, storage = store
    with pytest.raises(FileMissingError) as raised:
        files.entry(storage / "inbox" / name)
    assert raised.value.params == {"path": str(storage / "inbox" / name)}


@pytest.mark.parametrize("name", ["missing", "a.txt"])
def test_children_of_no_folder_are_reported(store: tuple[FileStore, Path], name: str) -> None:
    files, storage = store
    with pytest.raises(FileMissingError) as raised:
        files.children(storage / "inbox" / name)
    assert raised.value.message_key == "folder_missing"


@pytest.mark.parametrize(
    "path", ["{tmp}/outside.txt", "{storage}/../outside.txt", "relative.txt", "/etc"]
)
def test_paths_outside_the_roots_are_not_allowed(store: tuple[FileStore, Path], path: str) -> None:
    files, storage = store
    target = Path(path.format(tmp=storage.parent, storage=storage))
    with pytest.raises(PathNotAllowedError):
        files.entry(target)
    with pytest.raises(PathNotAllowedError):
        files.children(target)
    with pytest.raises(PathNotAllowedError):
        list(files.files_below(target))
    with pytest.raises(PathNotAllowedError):
        files.write_text(target, "x")


def test_files_below_are_every_file_in_order(store: tuple[FileStore, Path]) -> None:
    files, storage = store
    files.write_text(storage / "inbox" / "sub" / "b.txt", "b")
    assert list(files.files_below(storage / "inbox")) == [
        storage / "inbox" / "a.txt",
        storage / "inbox" / "sub" / "b.txt",
    ]
    with pytest.raises(FileMissingError):
        list(files.files_below(storage / "inbox" / "a.txt"))


def test_a_written_text_reads_back(store: tuple[FileStore, Path]) -> None:
    files, storage = store
    target = storage / "inbox" / "a.txt.sha256"
    assert files.read_text(target) is None
    files.write_text(target, "Grüße\n")
    assert files.read_text(target) == "Grüße\n"
    files.write_text(target, "neu\n")
    assert files.read_text(target) == "neu\n"
