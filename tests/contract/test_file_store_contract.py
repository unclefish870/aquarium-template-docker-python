"""The fake and the real file store behave the same (QUA-09, example module)."""

import hashlib
import io
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.kernel.errors import PathNotAllowedError
from app.kernel.files import FileExistsAlreadyError
from app.kernel.paths import AppPaths
from app.modules.example import FileEntry, FileMissingError, FileStore
from app.modules.example.adapters.area_files import AreaFileStore
from app.platform.gateways.file_gateway import StagedToolFiles, areas
from app.platform.scratch import places
from fakes.files import InMemoryFileStore

MOMENT = datetime(2026, 10, 22, 9, 30, tzinfo=UTC)


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> tuple[FileStore, Path]:
    """A store with /data/inbox/{a.txt (3 bytes), sub/} and a file outside the roots."""
    data = tmp_path / "data"
    entries = [
        FileEntry(data, 0, MOMENT, folder=True),
        FileEntry(data / "inbox", 0, MOMENT, folder=True),
        FileEntry(data / "inbox" / "a.txt", 3, MOMENT, folder=False),
        FileEntry(data / "inbox" / "sub", 0, MOMENT, folder=True),
    ]
    if request.param == "fake":
        return InMemoryFileStore([data], entries), data
    (data / "inbox" / "sub").mkdir(parents=True)
    (data / "inbox" / "a.txt").write_bytes(b"abc")
    (tmp_path / "outside.txt").write_bytes(b"x")
    for entry in entries:
        os.utime(entry.path, (MOMENT.timestamp(), MOMENT.timestamp()))
    paths = AppPaths(Path("/app"), tmp_path / "config", data, tmp_path / "secrets")
    return AreaFileStore(
        areas(paths, reserve_mb=1), paths.data, StagedToolFiles(places(paths))
    ), data


def test_an_entry_describes_the_file(store: tuple[FileStore, Path]) -> None:
    files, data = store
    entry = files.entry(data / "inbox" / "a.txt")
    assert (entry.path, entry.size, entry.modified, entry.folder) == (
        data / "inbox" / "a.txt",
        3,
        MOMENT,
        False,
    )


def test_a_folder_has_size_zero(store: tuple[FileStore, Path]) -> None:
    files, data = store
    entry = files.entry(data / "inbox" / "sub")
    assert (entry.size, entry.folder) == (0, True)


def test_children_are_the_direct_entries(store: tuple[FileStore, Path]) -> None:
    files, data = store
    children = files.children(data / "inbox")
    assert sorted(child.path.name for child in children) == ["a.txt", "sub"]


def test_an_empty_folder_has_no_children(store: tuple[FileStore, Path]) -> None:
    files, data = store
    assert files.children(data / "inbox" / "sub") == []


def test_a_path_with_dot_dot_inside_the_roots_is_resolved(store: tuple[FileStore, Path]) -> None:
    files, data = store
    entry = files.entry(data / "inbox" / "sub" / ".." / "a.txt")
    assert (entry.path, entry.size) == (data / "inbox" / "a.txt", 3)


@pytest.mark.parametrize("name", ["missing.txt", "missing/deeper"])
def test_a_missing_entry_is_reported(store: tuple[FileStore, Path], name: str) -> None:
    files, data = store
    with pytest.raises(FileMissingError) as raised:
        files.entry(data / "inbox" / name)
    assert raised.value.params == {"path": str(data / "inbox" / name)}


@pytest.mark.parametrize("name", ["missing", "a.txt"])
def test_children_of_no_folder_are_reported(store: tuple[FileStore, Path], name: str) -> None:
    files, data = store
    with pytest.raises(FileMissingError) as raised:
        files.children(data / "inbox" / name)
    assert raised.value.message_key == "folder_missing"


@pytest.mark.parametrize(
    "path", ["{tmp}/outside.txt", "{data}/../outside.txt", "relative.txt", "/etc"]
)
def test_paths_outside_the_roots_are_not_allowed(store: tuple[FileStore, Path], path: str) -> None:
    files, data = store
    target = Path(path.format(tmp=data.parent, data=data))
    with pytest.raises(PathNotAllowedError):
        files.entry(target)
    with pytest.raises(PathNotAllowedError):
        files.children(target)
    with pytest.raises(PathNotAllowedError):
        list(files.files_below(target))
    with pytest.raises(PathNotAllowedError):
        files.write_text(target, "x")


def test_files_below_are_every_file_in_order(store: tuple[FileStore, Path]) -> None:
    files, data = store
    files.write_text(data / "inbox" / "sub" / "b.txt", "b")
    assert list(files.files_below(data / "inbox")) == [
        data / "inbox" / "a.txt",
        data / "inbox" / "sub" / "b.txt",
    ]
    with pytest.raises(FileMissingError):
        list(files.files_below(data / "inbox" / "a.txt"))


def test_a_written_text_reads_back(store: tuple[FileStore, Path]) -> None:
    files, data = store
    target = data / "inbox" / "a.txt.sha256"
    assert files.read_text(target) is None
    files.write_text(target, "Grüße\n")
    assert files.read_text(target) == "Grüße\n"
    files.write_text(target, "neu\n")
    assert files.read_text(target) == "neu\n"


def test_a_saved_file_reads_back_from_any_byte(store: tuple[FileStore, Path]) -> None:
    files, data = store
    target = data / "inbox" / "upload.bin"
    saved = files.save(target, io.BytesIO(b"0123456789"), 10)
    assert (saved.entry.path, saved.entry.size, saved.entry.folder) == (target, 10, False)
    assert saved.sha256 == hashlib.sha256(b"0123456789").hexdigest()
    with files.reading(target, 4) as stream:
        assert stream.read() == b"456789"
    assert files.entry(target).size == 10


def test_save_never_replaces_a_file(store: tuple[FileStore, Path]) -> None:
    files, data = store
    with pytest.raises(FileExistsAlreadyError):
        files.save(data / "inbox" / "a.txt", io.BytesIO(b"new"), 3)
    with pytest.raises(PathNotAllowedError):
        files.save(data.parent / "outside.bin", io.BytesIO(b"x"), 1)


def test_only_files_open(store: tuple[FileStore, Path]) -> None:
    files, data = store
    with pytest.raises(FileMissingError), files.reading(data / "inbox" / "sub", 0):
        pass
    with pytest.raises(FileMissingError), files.reading(data / "inbox" / "missing", 0):
        pass
    with pytest.raises(PathNotAllowedError), files.reading(data.parent / "outside.txt", 0):
        pass


def test_a_tool_gets_a_file_as_a_local_path(store: tuple[FileStore, Path]) -> None:
    files, data = store
    with files.for_tool(data / "inbox" / "a.txt") as local:
        assert local == data / "inbox" / "a.txt"  # a local file as it lies there, no copy
    for missing in ("missing.txt", "sub"):
        with (
            pytest.raises(FileMissingError) as raised,
            files.for_tool(data / "inbox" / missing),
        ):
            pass
        assert raised.value.params == {"path": str(data / "inbox" / missing)}
    with pytest.raises(PathNotAllowedError), files.for_tool(Path("/etc/passwd")):
        pass


def test_a_file_moves_and_never_replaces_another(store: tuple[FileStore, Path]) -> None:
    files, data = store
    source, target = data / "inbox" / "upload.bin", data / "inbox" / "sub" / "moved.bin"
    files.save(source, io.BytesIO(b"abc"), 3)
    files.move(source, target)
    with files.reading(target, 0) as moved:
        assert moved.read() == b"abc"
    with pytest.raises(FileMissingError):
        files.entry(source)
    files.save(source, io.BytesIO(b"new"), 3)
    with pytest.raises(FileExistsAlreadyError):
        files.move(source, target)
    assert files.entry(source).size == 3  # nothing is lost
    with pytest.raises(FileMissingError):
        files.move(data / "inbox" / "none.bin", data / "inbox" / "other.bin")
    with pytest.raises(PathNotAllowedError):
        files.move(source, data.parent / "outside.bin")
