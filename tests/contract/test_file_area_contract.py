"""Every implementation of the file gateway's port behaves the same (DAT-01, QUA-09).

The contract of `app.kernel.files.FileArea`: reading and writing, `info`, the listings, copy, move
and delete, folders, empty and large files, Unicode names, ranges, streams that are always closed,
the errors when the file system refuses, and capabilities that hold. Each implementation enters
through the `storage` fixture with the few hooks the contract needs beyond the port: an area on the
same files read-only or with a reserve, a way to take the program's rights on an entry away, and
what the process holds open of the files.
Today these are the three forms of `LocalArea`, a remote area on a store that behaves like an SFTP
server, and the same area on a real WebDAV and a real SFTP server (`support/file_servers.py`, in the
image tests through tests/e2e/storage); a new implementation adds itself there and passes every
test.
"""

import hashlib
import os
import resource
import stat
import tempfile
import threading
import unicodedata
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pytest

import file_servers
from app.kernel.errors import AdapterError, PathNotAllowedError, ToolExecutionError
from app.kernel.files import (
    FileArea,
    FileExistsAlreadyError,
    FileMissingError,
    Reach,
    StorageCapabilities,
    ToolFiles,
    Written,
)
from app.platform.gateways.file_gateway import LocalArea, StagedToolFiles
from app.platform.gateways.file_gateway.remote import HEALTH_KEPT, RemoteArea, remote_capabilities
from app.platform.scratch import Place
from app.platform.tools import ToolRunner
from fakes.folder_store import FolderStore

MOMENT = datetime(2026, 11, 26, 9, 30, 15, tzinfo=UTC)
MEGABYTE = 1 << 20


@dataclass(frozen=True)
class Storage:
    """One storage behind the port, with the hooks the contract needs beyond the port.

    Attributes:
        make: An area on these files; `writable` and `reserve` as the configuration gives them.
        own: Whether the area is the program's own, which it may clean up.
        reach: How the files are reached, as the capabilities must tell.
        forbid: Takes the program's rights on an entry away for a block: all of them, or only
            writing (`writing=True`).
        held: What the process holds open of these files. Other threads of the process open and
            close descriptors of their own at any time, so the contract counts only these.
        folder: The area's folder on the disk, for what the port cannot make, such as a link.
        tells_refusals: Whether a refused right to read is told; a server may show such an entry
            as missing and such a folder as empty, and no area can know better.
        keeps_on_rename: Whether a rename that must not replace never does, also between two
            writers at the same moment.
        hides_links: Whether the server shows a link as missing and still lets a folder be made in
            its place, as rclone does; what is written there lands behind the link, and no area can
            know better.
    """

    make: Callable[..., FileArea]
    own: bool
    reach: Reach
    forbid: Callable[..., AbstractContextManager[None]]
    held: Callable[[], list[str]]
    folder: Path
    tells_refusals: bool = True
    keeps_on_rename: bool = True
    hides_links: bool = False


def _local(tmp_path: Path, form: str) -> Storage:
    volume = tmp_path / "volume"
    prefix = "modules/example" if form == "part" else ""
    folder = volume / prefix
    folder.mkdir(parents=True)
    own = form != "external"
    name = "external:photos" if form == "external" else "data"

    def make(*, writable: bool = True, reserve: int = 0) -> FileArea:
        area = LocalArea(name, volume, own=own, writable=writable, reserve=reserve)
        return area.below(prefix) if prefix else area

    @contextmanager
    def forbid(path: str, *, writing: bool = False) -> Iterator[None]:
        target = folder / path
        mode = stat.S_IMODE(target.stat().st_mode)
        target.chmod((0o500 if target.is_dir() else 0o400) if writing else 0)
        try:
            yield
        finally:
            target.chmod(mode)

    def held() -> list[str]:
        """The process's descriptors of the volume and of everything below it."""
        root = str(volume.resolve())
        targets = []
        for entry in Path("/proc/self/fd").iterdir():
            with suppress(OSError):  # closed while listed
                targets.append(str(entry.readlink()))
        return sorted(
            target for target in targets if target == root or target.startswith(f"{root}/")
        )

    return Storage(make, own, Reach.LOCAL, forbid, held, folder)


def _remote(tmp_path: Path) -> Storage:
    """A remote area on a folder, with the rights and descriptors of that folder."""
    local = _local(tmp_path, "external")
    store = FolderStore(tmp_path / "volume")
    capabilities = remote_capabilities(range_reads=True, free_space=True, set_times=True)
    now = [0.0]

    def clock() -> float:  # each health check asks the server again
        now[0] += HEALTH_KEPT
        return now[0]

    def make(*, writable: bool = True, reserve: int = 0) -> FileArea:
        return RemoteArea(
            "external:scans",
            lambda: store,
            capabilities,
            writable=writable,
            reserve=reserve,
            clock=clock,
        )

    return Storage(make, False, Reach.REMOTE, local.forbid, local.held, local.folder)


def _served(server: str) -> Storage:
    """A remote area in a new folder of a real server, which the tests see on the disk as well."""
    kind = file_servers.SERVERS[server]
    folder = Path(tempfile.mkdtemp(prefix="contract-", dir=file_servers.served()))
    local = _local(folder, "external")
    store = file_servers.WatchedStore(file_servers.store(server, f"{folder.name}/volume"))
    now = [0.0]

    def clock() -> float:  # each health check asks the server again
        now[0] += HEALTH_KEPT
        return now[0]

    def make(*, writable: bool = True, reserve: int = 0) -> FileArea:
        return RemoteArea(
            "external:scans",
            lambda: store,
            kind.capabilities,
            writable=writable,
            reserve=reserve,
            clock=clock,
        )

    return Storage(
        make,
        False,
        Reach.REMOTE,
        local.forbid,
        store.held,
        local.folder,
        tells_refusals=kind.tells_refusals,
        keeps_on_rename=kind.keeps_on_rename,
        hides_links=True,
    )


FORMS = {
    "local data volume": "data",
    "local part of an area": "part",
    "local external path": "external",
    "remote area": "remote",
} | {f"server: {name}": name for name in file_servers.SERVERS}


@pytest.fixture(params=list(FORMS.values()), ids=list(FORMS))
def storage(request: pytest.FixtureRequest, tmp_path: Path) -> Storage:
    if request.param == "remote":
        return _remote(tmp_path)
    if request.param in file_servers.SERVERS:
        return _served(request.param)
    return _local(tmp_path, request.param)


@pytest.fixture
def area(storage: Storage) -> FileArea:
    return storage.make()


def _read(area: FileArea, path: str, **window: int) -> bytes:
    with area.read(path, **window) as file:
        return file.read()


def _names(area: FileArea, folder: str = ".") -> list[str]:
    return sorted(str(entry.path) for entry in area.children(folder))


def _walked(area: FileArea, folder: str = ".") -> list[str]:
    return [str(entry.path) for entry in area.files_below(folder)]


# Reading and writing


def test_a_written_file_reads_back_with_its_size_and_checksum(area: FileArea) -> None:
    written = area.write("files/a.txt", b"content")
    assert (written.size, written.sha256) == (7, hashlib.sha256(b"content").hexdigest())
    assert _read(area, "files/a.txt") == b"content"
    assert _names(area) == ["files"]
    assert _names(area, "files") == ["files/a.txt"]  # nothing left beside it


def test_a_file_written_in_pieces_is_the_whole(area: FileArea) -> None:
    written = area.write("pieces.bin", iter([b"ab", b"cd", b"e"]))
    assert (written.size, written.sha256) == (5, hashlib.sha256(b"abcde").hexdigest())
    assert _read(area, "pieces.bin") == b"abcde"


def test_a_write_replaces_a_file(area: FileArea) -> None:
    area.write("a.txt", b"old content")
    area.write("a.txt", b"new")
    assert _read(area, "a.txt") == b"new"
    assert _names(area) == ["a.txt"]


def test_a_failed_write_leaves_the_old_content_and_nothing_beside_it(area: FileArea) -> None:
    area.write("a.txt", b"old")

    def pieces() -> Iterator[bytes]:
        yield b"half"
        raise RuntimeError

    with pytest.raises(RuntimeError):
        area.write("a.txt", pieces())
    with pytest.raises(RuntimeError):
        area.write("new.txt", pieces())
    assert _read(area, "a.txt") == b"old"
    assert _names(area) == ["a.txt"]


def test_a_new_only_write_never_replaces_a_file(area: FileArea) -> None:
    area.write("code", b"first", new_only=True)
    with pytest.raises(FileExistsAlreadyError):
        area.write("code", b"second", new_only=True)
    assert _read(area, "code") == b"first"
    assert _names(area) == ["code"]


def test_of_eight_new_only_writers_exactly_one_wins(storage: Storage, area: FileArea) -> None:
    results: list[str] = []
    start = threading.Barrier(8)

    def writer(number: int) -> None:
        start.wait()
        try:
            area.write("one", str(number).encode(), new_only=True)
            results.append("won")
        except FileExistsAlreadyError:
            results.append("lost")

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert _names(area) == ["one"]
    assert len(results) == 8
    if storage.keeps_on_rename:
        assert results.count("won") == 1


def test_a_write_creates_the_folders_on_its_way(area: FileArea) -> None:
    area.write("a/b/c.txt", b"x")
    assert area.info("a").folder
    assert area.info("a/b").folder
    assert _walked(area) == ["a/b/c.txt"]


def test_a_write_gives_the_file_the_modification_time_asked_for(area: FileArea) -> None:
    area.write("a.txt", b"x", modified=MOMENT)
    modified = area.info("a.txt").modified
    assert modified == MOMENT if area.capabilities.set_times else modified > MOMENT


# Empty and large files


def test_an_empty_file_is_a_file(area: FileArea) -> None:
    empty = hashlib.sha256(b"").hexdigest()
    assert area.write("empty", b"") == area.write("none", iter([])) == area.copy("empty", "copy")
    assert area.write("empty", b"").sha256 == empty
    for name in ("empty", "none", "copy"):
        info = area.info(name)
        assert (info.size, info.folder) == (0, False)
        assert _read(area, name) == b""
    assert _walked(area) == ["copy", "empty", "none"]


def test_a_large_file_is_streamed_with_flat_memory(area: FileArea) -> None:
    piece = b"x" * MEGABYTE
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    written = area.write("large.bin", (piece for _ in range(64)), size=64 * MEGABYTE)
    with area.read("large.bin") as file:
        total = sum(len(chunk) for chunk in iter(lambda: file.read(MEGABYTE), b""))
    grown = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before
    assert written.size == total == area.info("large.bin").size == 64 * MEGABYTE
    assert grown < 32 * 1024  # KiB: far less than the 64 MiB written and read


def test_a_large_write_leaves_the_reserve_free(storage: Storage) -> None:
    area = storage.make(reserve=1 << 62)
    area.write("small", b"x")  # below the size that is checked
    if not area.capabilities.free_space:  # nothing to check it against
        assert area.write("large", b"x" * MEGABYTE).size == MEGABYTE
        return
    with pytest.raises(AdapterError) as raised:
        area.write("large", b"x" * MEGABYTE)
    assert raised.value.message_key == "data_volume_full"
    assert str(raised.value.params["needed"]).endswith(" TB")  # sizes for people, never raw bytes
    with pytest.raises(AdapterError):
        area.write("pieces", iter([b"x"]), size=MEGABYTE)
    assert _names(area) == ["small"]


# Names and paths


def test_names_that_mean_something_in_an_address_are_only_names(area: FileArea) -> None:
    """Each is a file of its own, also beside the one its name would be as an address."""
    names = ["100%.txt", "50%2e.txt", "a b.txt", "a%20b.txt", "a+b.txt", "n#1.txt", "n", "q&a=b;c"]
    for name in names:
        area.write(f"in %41#/{name}", name.encode())
    assert _walked(area) == [f"in %41#/{name}" for name in sorted(names)]
    for name in names:
        assert _read(area, f"in %41#/{name}") == name.encode()
        assert area.info(f"in %41#/{name}").size == len(name)
        area.move(f"in %41#/{name}", f"out#%/{name}")
    area.delete("out#%/a%20b.txt")
    assert _walked(area) == [f"out#%/{name}" for name in sorted(names) if name != "a%20b.txt"]


@pytest.mark.parametrize("name", ["Grüße/日本語 ✓.txt", "🐟 fish.txt", "Ελληνικά/ñ.md"])
def test_a_unicode_name_is_written_listed_and_read(area: FileArea, name: str) -> None:
    area.write(name, name.encode())
    assert _read(area, name) == name.encode()
    assert _walked(area) == [name]
    assert area.info(name).path == PurePosixPath(name)


def test_a_new_name_is_stored_composed(area: FileArea) -> None:
    decomposed = unicodedata.normalize("NFD", "é.txt")
    area.write(decomposed, b"x")
    assert _names(area) == [unicodedata.normalize("NFC", "é.txt")]


@pytest.mark.parametrize("name", ["a:b.txt", "con", "line\nbreak", "x" * 256, "star*.txt"])
def test_a_new_name_must_work_on_every_file_system(area: FileArea, name: str) -> None:
    with pytest.raises(PathNotAllowedError):
        area.write(name, b"x")
    with pytest.raises(PathNotAllowedError):
        area.make_folder(f"{name}/sub")
    assert _names(area) == []


LEAVING = ["/etc/passwd", "../outside", "a/../../outside"]


@pytest.mark.parametrize("path", [*LEAVING, ""])
def test_a_path_that_leaves_the_area_is_refused_by_every_method(area: FileArea, path: str) -> None:
    area.write("a.txt", b"x")
    for call in (
        lambda: area.info(path),
        lambda: area.read(path).__enter__(),
        lambda: area.write(path, b"x"),
        lambda: area.copy("a.txt", path),
        lambda: area.copy(path, "b.txt"),
        lambda: area.move("a.txt", path),
        lambda: area.move(path, "b.txt"),
        lambda: area.delete(path),
        lambda: area.make_folder(path),
        lambda: area.below(path),
    ):
        with pytest.raises(PathNotAllowedError):
            call()
    assert _names(area) == ["a.txt"]


@pytest.mark.parametrize("path", LEAVING)
def test_a_listing_that_leaves_the_area_is_refused(area: FileArea, path: str) -> None:
    with pytest.raises(PathNotAllowedError):
        area.children(path)
    with pytest.raises(PathNotAllowedError):
        next(area.files_below(path))


def test_a_part_of_an_area_never_leaves_it(area: FileArea) -> None:
    area.write("backups/a.tar", b"x")
    area.write("files/b.txt", b"y")
    backups = area.below("backups")
    assert _names(backups) == ["a.tar"]
    assert backups.info("a.tar").path == PurePosixPath("a.tar")
    with pytest.raises(PathNotAllowedError):
        backups.info("../files/b.txt")
    backups.write("c.tar", b"z")
    assert _walked(area) == ["backups/a.tar", "backups/c.tar", "files/b.txt"]
    assert (backups.name, backups.writable) == (area.name, area.writable)


def test_a_part_of_an_area_describes_its_own_folder(area: FileArea) -> None:
    area.write("file.txt", b"x")
    for missing in ("later", "file.txt"):
        with pytest.raises(FileMissingError):
            area.below(missing).info(".")
    area.make_folder("later")
    assert area.below("later").info(".").folder
    assert area.below("later").healthy()


# Info and listings


def test_info_describes_a_file_a_folder_and_the_area(area: FileArea) -> None:
    area.write("f/a.txt", b"abc", modified=MOMENT)
    file, folder, itself = area.info("f/a.txt"), area.info("f"), area.info(".")
    assert (file.path, file.size, file.folder) == (PurePosixPath("f/a.txt"), 3, False)
    assert file.modified == MOMENT if area.capabilities.set_times else file.modified > MOMENT
    assert (folder.path, folder.size, folder.folder) == (PurePosixPath("f"), 0, True)
    assert (itself.size, itself.folder) == (0, True)
    assert file.modified.tzinfo is not None
    assert folder.modified.tzinfo is not None


@pytest.mark.parametrize("path", ["missing.txt", "missing/deeper.txt", "file.txt/inside"])
def test_info_of_nothing_is_missing(area: FileArea, path: str) -> None:
    area.write("file.txt", b"x")
    with pytest.raises(FileMissingError):
        area.info(path)


def test_children_are_the_direct_entries_and_files_below_every_file_sorted(
    area: FileArea,
) -> None:
    for path in ("b/2.txt", "a.txt", "b/c/3.txt", "b/1.txt"):
        area.write(path, b"x")
    area.make_folder("empty")
    children = {str(entry.path): entry.folder for entry in area.children()}
    assert children == {"a.txt": False, "b": True, "empty": True}
    assert _names(area, "b") == ["b/1.txt", "b/2.txt", "b/c"]
    assert _walked(area) == ["a.txt", "b/1.txt", "b/2.txt", "b/c/3.txt"]
    assert _walked(area, "b") == ["b/1.txt", "b/2.txt", "b/c/3.txt"]
    assert _names(area, "empty") == []
    assert _walked(area, "empty") == []


def test_listing_a_missing_folder_or_a_file_is_missing(area: FileArea) -> None:
    area.write("file.txt", b"x")
    for folder in ("missing", "file.txt"):
        with pytest.raises(FileMissingError):
            area.children(folder)
        with pytest.raises(FileMissingError):
            next(area.files_below(folder))


# Ranges


def test_reading_a_range(area: FileArea) -> None:
    area.write("a.bin", b"0123456789")
    assert _read(area, "a.bin", start=2, end=5) == b"234"
    assert _read(area, "a.bin", start=8, end=100) == b"89"
    assert _read(area, "a.bin", start=7) == b"789"
    assert _read(area, "a.bin", start=20) == b""
    assert _read(area, "a.bin", start=4, end=4) == b""
    assert _read(area, "a.bin", start=5, end=2) == b""


def test_reading_a_missing_file_or_a_folder_is_missing(area: FileArea) -> None:
    area.make_folder("folder")
    for path in ("missing.txt", "folder"):
        with pytest.raises(FileMissingError), area.read(path):
            pass


# Copy, move, delete, folders


def test_a_copy_is_independent_of_its_source(area: FileArea) -> None:
    area.write("a.txt", b"original", modified=MOMENT)
    written = area.copy("a.txt", "copies/b.txt")
    assert written.sha256 == hashlib.sha256(b"original").hexdigest()
    assert area.info("copies/b.txt").modified != MOMENT  # a new file, of now
    area.write("a.txt", b"changed", modified=MOMENT)
    assert _read(area, "copies/b.txt") == b"original"
    area.copy("a.txt", "kept.txt", keep_times=True)
    kept = area.info("kept.txt").modified
    if area.capabilities.set_times:
        assert kept == MOMENT
    else:  # the server gives each file its own time (WebDAV), maybe a second later
        assert kept >= area.info("a.txt").modified > MOMENT


def test_a_copy_replaces_unless_it_must_be_new(area: FileArea) -> None:
    area.write("a.txt", b"a")
    area.write("b.txt", b"b")
    with pytest.raises(FileExistsAlreadyError):
        area.copy("a.txt", "b.txt", new_only=True)
    assert _read(area, "b.txt") == b"b"
    area.copy("a.txt", "b.txt")
    assert _read(area, "b.txt") == b"a"


def test_a_copy_of_a_missing_file_or_a_folder_is_missing(area: FileArea) -> None:
    area.make_folder("folder")
    for source in ("missing.txt", "folder"):
        with pytest.raises(FileMissingError):
            area.copy(source, "target.txt")
    assert _names(area) == ["folder"]


def test_a_move_renames_files_and_folders_and_replaces_a_file(area: FileArea) -> None:
    area.write("a.txt", b"a")
    area.write("old/inner.txt", b"i")
    area.write("target.txt", b"target")
    area.move("a.txt", "folder/b.txt")
    area.move("old", "new")
    area.move("folder/b.txt", "target.txt")
    assert _walked(area) == ["new/inner.txt", "target.txt"]
    assert _read(area, "target.txt") == b"a"
    with pytest.raises(FileMissingError):
        area.move("missing", "x")


def test_a_delete_removes_a_file_and_a_missing_one_is_fine(area: FileArea) -> None:
    area.write("folder/a.txt", b"x")
    area.delete("folder/a.txt")
    area.delete("folder/a.txt")
    area.delete("missing/deeper.txt")
    assert _names(area) == ["folder"]
    assert _names(area, "folder") == []


def test_only_the_own_area_is_cleaned_up_as_a_tree(storage: Storage, area: FileArea) -> None:
    area.write("f/deep/a.txt", b"x")
    area.write("keep.txt", b"y")
    if not storage.own:
        with pytest.raises(PathNotAllowedError):
            area.delete_tree("f")
        assert _walked(area) == ["f/deep/a.txt", "keep.txt"]
        return
    area.delete_tree("f")
    area.delete_tree("f")  # missing is fine
    assert _names(area) == ["keep.txt"]


def test_make_folder_creates_the_folders_above_and_an_existing_one_is_fine(
    area: FileArea,
) -> None:
    area.make_folder("a/b/c")
    area.make_folder("a/b/c")
    assert area.info("a/b/c").folder
    assert _names(area, "a/b") == ["a/b/c"]
    assert _walked(area) == []  # folders are no files


def test_a_read_only_area_reads_and_refuses_every_write(storage: Storage, area: FileArea) -> None:
    area.write("a.txt", b"x")
    area.make_folder("f")
    reading = storage.make(writable=False)
    assert (area.writable, reading.writable) == (True, False)
    assert _read(reading, "a.txt") == b"x"
    for attempt in (
        lambda: reading.write("b.txt", b"x"),
        lambda: reading.copy("a.txt", "b.txt"),
        lambda: reading.move("a.txt", "b.txt"),
        lambda: reading.delete("a.txt"),
        lambda: reading.delete_tree("f"),
        lambda: reading.make_folder("g"),
    ):
        with pytest.raises(PathNotAllowedError):
            attempt()
    assert _names(area) == ["a.txt", "f"]


# Streams


def test_a_read_stream_is_closed_after_its_block_also_after_an_error(
    storage: Storage, area: FileArea
) -> None:
    area.write("a.txt", b"x")
    before = storage.held()
    with area.read("a.txt") as file:
        file.read()
        assert len(storage.held()) > len(before)  # the measure sees the open file
    assert file.closed
    with pytest.raises(ValueError, match="the caller's own"), area.read("a.txt") as failing:
        raise ValueError("the caller's own")  # passes unchanged, never as the area's error
    assert failing.closed
    assert storage.held() == before


def test_a_walk_stopped_early_leaves_nothing_open(storage: Storage, area: FileArea) -> None:
    for path in ("a/1.txt", "a/b/2.txt", "a/b/c/3.txt", "z.txt"):
        area.write(path, b"x")
    before = storage.held()
    walk = area.files_below()  # a generator, closed by a caller that stops early
    assert str(next(walk).path) == "a/1.txt"
    assert str(next(walk).path) == "a/b/2.txt"
    # Meanwhile a walk of local folders holds them open; a remote area gets each listing whole.
    assert storage.reach is Reach.REMOTE or len(storage.held()) > len(before)
    walk.close()
    assert storage.held() == before


def test_the_methods_that_fail_leave_nothing_open(storage: Storage, area: FileArea) -> None:
    area.write("a.txt", b"x")
    before = storage.held()
    for call in (
        lambda: area.info("missing"),
        lambda: area.read("missing").__enter__(),
        lambda: area.children("a.txt"),
        lambda: area.copy("missing", "b.txt"),
        lambda: area.move("missing", "b.txt"),
        lambda: area.write("a.txt", b"y", new_only=True),
    ):
        with pytest.raises((FileMissingError, FileExistsAlreadyError)):
            call()
    assert storage.held() == before


# The file system refuses


def _named(raised: pytest.ExceptionInfo[AdapterError], key: str, path: str) -> None:
    """The error has the key and names the entry or a folder above it, as the caller wrote it."""
    assert raised.value.message_key == key
    shown = str(raised.value.params["path"])
    assert shown == path or path.startswith(f"{shown}/"), shown


@pytest.fixture
def refusing(area: FileArea) -> None:
    if os.geteuid() == 0:
        pytest.skip("root has every right; the file system cannot refuse")
    area.write("closed/a.txt", b"a")
    area.write("kept/b.txt", b"b")
    area.write("sealed.txt", b"s")


@pytest.mark.usefixtures("refusing")
def test_without_the_right_to_read_every_read_is_the_areas_error(
    storage: Storage, area: FileArea
) -> None:
    if not storage.tells_refusals:
        with storage.forbid("closed"), storage.forbid("sealed.txt"):
            assert _walked(area) == ["kept/b.txt", "sealed.txt"]
            with pytest.raises((AdapterError, FileMissingError)):
                _read(area, "closed/a.txt")
            with pytest.raises((AdapterError, FileMissingError)):
                _read(area, "sealed.txt")
        return
    with storage.forbid("closed"), storage.forbid("sealed.txt"):
        for call, path in (
            (lambda: area.info("closed/a.txt"), "closed/a.txt"),
            (lambda: area.children("closed"), "closed"),
            (lambda: list(area.files_below()), "."),
            (lambda: area.read("closed/a.txt").__enter__(), "closed/a.txt"),
            (lambda: area.read("sealed.txt").__enter__(), "sealed.txt"),
            (lambda: area.copy("sealed.txt", "copy.txt"), "sealed.txt"),
        ):
            with pytest.raises(AdapterError) as raised:
                call()
            _named(raised, "file_unreadable", path)
    assert _names(area) == ["closed", "kept", "sealed.txt"]


@pytest.mark.usefixtures("refusing")
def test_without_the_right_to_write_every_write_is_the_areas_error(
    storage: Storage, area: FileArea
) -> None:
    with storage.forbid("kept", writing=True):
        for call, path in (
            (lambda: area.write("kept/new.txt", b"n"), "kept/new.txt"),
            (lambda: area.copy("sealed.txt", "kept/copy.txt"), "kept/copy.txt"),
            (lambda: area.make_folder("kept/sub"), "kept/sub"),
            (lambda: area.delete("kept/b.txt"), "kept/b.txt"),
            (lambda: area.move("kept/b.txt", "moved.txt"), "kept/b.txt"),
        ):
            with pytest.raises(AdapterError) as raised:
                call()
            _named(raised, "file_unwritable", path)
        if storage.own:
            with pytest.raises(AdapterError) as raised:
                area.delete_tree("kept/b.txt")
            _named(raised, "file_unwritable", "kept/b.txt")
        assert _read(area, "kept/b.txt") == b"b"  # reading stays possible
    assert _walked(area) == ["closed/a.txt", "kept/b.txt", "sealed.txt"]


@pytest.mark.usefixtures("refusing")
def test_an_area_that_cannot_be_opened_is_unhealthy_and_never_raises_for_it(
    storage: Storage, area: FileArea
) -> None:
    assert area.healthy()
    if not storage.tells_refusals:
        before = area.children()
        with storage.forbid("."):
            # rclone shows the folder empty, or, when it could not read it again, as it read it
            # last; it never raises
            assert area.children() in ([], before)
        return
    with storage.forbid("."):
        with pytest.raises(AdapterError) as raised:
            area.children()
        _named(raised, "file_unreadable", ".")
        # A remote area only looks its folder up, which may hold very many entries.
        assert area.healthy() is (storage.reach is Reach.REMOTE)
    assert area.healthy()


# What the area tells about itself


def test_the_area_tells_its_name_space_and_health(area: FileArea) -> None:
    assert area.name
    assert area.healthy()
    assert isinstance(area.free_bytes(), int)
    assert (area.free_bytes() > 0) is area.capabilities.free_space


def test_the_capabilities_hold(storage: Storage, area: FileArea) -> None:
    capabilities = area.capabilities
    assert isinstance(capabilities, StorageCapabilities)
    assert capabilities.reach is storage.reach
    assert area.below("sub").capabilities == capabilities
    assert storage.make(writable=False).capabilities == capabilities
    area.write("a.bin", b"0123456789")
    if capabilities.range_reads:
        assert _read(area, "a.bin", start=6, end=8) == b"67"
    if capabilities.folders:
        area.make_folder("empty")
        assert area.info("empty").folder
        assert "empty" in _names(area)
    if capabilities.atomic_rename:
        area.write("target.bin", b"old")
        area.move("a.bin", "target.bin")
        assert _read(area, "target.bin") == b"0123456789"
        with pytest.raises(FileMissingError):
            area.info("a.bin")


def test_nothing_is_reached_through_a_linked_folder(storage: Storage, area: FileArea) -> None:
    """A server follows a link on the way to an entry by itself; the area must not let it."""
    area.write("real/sub/a.txt", b"content")
    (storage.folder / "linked").symlink_to("real", target_is_directory=True)
    assert _names(area) == ["real"]
    reads: list[Callable[[], object]] = [
        lambda: area.info("linked/sub/a.txt"),
        lambda: area.info("linked/sub"),
        lambda: _read(area, "linked/sub/a.txt"),
        lambda: area.children("linked"),
        lambda: area.children("linked/sub"),
        lambda: _walked(area, "linked"),
        lambda: area.below("linked").info("."),
        lambda: area.below("linked/sub").children(),
        lambda: area.below("linked/sub").info("."),
        lambda: area.move("linked/sub/a.txt", "taken.txt"),
        lambda: area.copy("linked/sub/a.txt", "taken.txt"),
    ]
    for reach in reads:
        with pytest.raises(FileMissingError):
            reach()
    if not storage.hides_links:
        writes: list[Callable[[], object]] = [
            lambda: area.write("linked/sub/a.txt", b"other"),
            lambda: area.make_folder("linked/new"),
            lambda: area.move("real/sub/a.txt", "linked/sub/b.txt"),
        ]
        for write in writes:
            with pytest.raises(AdapterError):
                write()
    with suppress(AdapterError):  # nothing there or refused, both are right
        area.delete("linked/sub/a.txt")
    assert _walked(area) == ["real/sub/a.txt"]
    assert _read(area, "real/sub/a.txt") == b"content"
    if not isinstance(area, RemoteArea):  # a part of a local area cleans up the whole area, no link
        return
    part = storage.folder / "real/sub/.b.txt.0123abcd.part"
    part.write_bytes(b"left behind")
    os.utime(part, (0, 0))
    for folder in ("linked", "linked/sub"):
        linked = area.below(folder)
        assert isinstance(linked, RemoteArea)
        assert linked.remove_parts(MOMENT.timestamp()) == 0
    assert part.exists()


# Files for external programs (`ToolFiles`, SEC-02)

CAT = Path("/bin/cat")
SH = Path("/bin/sh")


@pytest.fixture
def staging(tmp_path: Path) -> Path:
    """The private place of the local copies, empty before and after each test."""
    return tmp_path / "staging"


@pytest.fixture
def tool_files(staging: Path) -> Iterator[ToolFiles]:
    yield StagedToolFiles([Place(staging, keep_bytes=0, keep_share=0.0)])
    assert not staging.exists() or list(staging.iterdir()) == []


@pytest.mark.texts
def test_a_tool_reads_a_file_of_any_area(
    storage: Storage, area: FileArea, tool_files: ToolFiles, staging: Path
) -> None:
    area.write("in/Grüße 1.txt", b"content", modified=MOMENT)
    with tool_files.source(area, "in/Grüße 1.txt") as file:
        assert file.name == "Grüße 1.txt"
        assert ToolRunner(10).run(CAT, ["--", file]).stdout == "content"
        assert file.is_relative_to(staging) == (storage.reach is Reach.REMOTE)
        if storage.reach is Reach.REMOTE:
            assert stat.S_IMODE(file.parent.stat().st_mode) == 0o700
            assert file.stat().st_mtime == area.info("in/Grüße 1.txt").modified.timestamp()
    assert _read(area, "in/Grüße 1.txt") == b"content"


def test_what_is_no_file_never_reaches_a_tool(area: FileArea, tool_files: ToolFiles) -> None:
    area.make_folder("folder")
    for path in ("missing.txt", "folder"):
        with pytest.raises(FileMissingError), tool_files.source(area, path):
            pytest.fail("a tool got it")
    with pytest.raises(PathNotAllowedError), tool_files.source(area, "../outside"):
        pytest.fail("a tool got it")


def test_a_tool_never_gets_a_file_through_a_link(
    storage: Storage, area: FileArea, tool_files: ToolFiles
) -> None:
    """Neither a link to a file nor a file below a linked folder, even when both lead back into the
    area; WebDAV knows no links, and its server shows none."""
    area.write("real/a.txt", b"content")
    (storage.folder / "link.txt").symlink_to("real/a.txt")
    (storage.folder / "linked").symlink_to("real", target_is_directory=True)
    for path in ("link.txt", "linked/a.txt"):
        assert (storage.folder / path).read_bytes() == b"content"  # the file system would follow it
        with pytest.raises(FileMissingError), tool_files.source(area, path):
            pytest.fail(f"a tool got {path}")
    with tool_files.source(area, "real/a.txt") as file:
        assert file.read_bytes() == b"content"


@pytest.mark.texts
def test_a_tool_s_result_enters_the_area_whole(area: FileArea, tool_files: ToolFiles) -> None:
    area.write("out/a.txt", b"old")
    with tool_files.result(area, "out/a.txt", size=100) as made:
        ToolRunner(10).run(SH, ["-c", 'printf new > "$1"', "sh", made.path])
        assert _read(area, "out/a.txt") == b"old"  # nothing of it before the end
        before = made.written
    assert before is None
    assert made.written == Written(3, hashlib.sha256(b"new").hexdigest())
    assert _read(area, "out/a.txt") == b"new"
    assert _names(area, "out") == ["out/a.txt"]


@pytest.mark.texts
@pytest.mark.parametrize("script", ['printf half > "$1"; exit 3', 'printf half > "$1"; sleep 9'])
def test_a_tool_that_fails_or_is_stopped_changes_nothing(
    area: FileArea, tool_files: ToolFiles, script: str
) -> None:
    area.write("a.txt", b"old")
    with (
        pytest.raises(ToolExecutionError),
        tool_files.source(area, "a.txt") as file,
        tool_files.result(area, "a.txt", size=100) as made,
    ):
        ToolRunner(0.5).run(SH, ["-c", script, "sh", made.path, file])
    assert _read(area, "a.txt") == b"old"
    assert _names(area) == ["a.txt"]


@pytest.mark.texts
@pytest.mark.parametrize("script", ["true", 'mkdir "$1"', 'ln -s /etc/passwd "$1"'])
def test_a_tool_that_leaves_no_file_is_an_error(
    area: FileArea, tool_files: ToolFiles, script: str
) -> None:
    with (
        pytest.raises(AdapterError) as raised,
        tool_files.result(area, "a.txt", size=100) as made,
    ):
        ToolRunner(10).run(SH, ["-c", script, "sh", made.path])
    assert (raised.value.message_key, raised.value.params) == (
        "tool_result_missing",
        {"path": "a.txt"},
    )
    assert _names(area) == []


def test_a_result_the_area_would_refuse_is_refused_before_the_tool_runs(
    storage: Storage, area: FileArea, tool_files: ToolFiles
) -> None:
    area.write("a.txt", b"old")
    with (
        pytest.raises(FileExistsAlreadyError),
        tool_files.result(area, "a.txt", size=1, new_only=True),
    ):
        pytest.fail("the tool ran")
    area.make_folder("folder")
    for refusing, name in (
        (area, "con.txt"),
        (area, "new/con/a.txt"),
        (area, "folder"),
        (storage.make(writable=False), "b.txt"),
    ):
        with pytest.raises(PathNotAllowedError), tool_files.result(refusing, name, size=1):
            pytest.fail("the tool ran")


def test_a_result_that_would_eat_into_the_area_s_reserve_is_refused(
    storage: Storage, area: FileArea, tool_files: ToolFiles
) -> None:
    if not area.capabilities.free_space:
        return
    with (
        pytest.raises(AdapterError) as raised,
        tool_files.result(storage.make(reserve=1 << 62), "a.bin", size=MEGABYTE) as made,
    ):
        made.path.write_bytes(b"x" * MEGABYTE)
    assert raised.value.message_key == "data_volume_full"
    assert _names(area) == []
