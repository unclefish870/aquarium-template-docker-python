"""The file gateway on the local file system (DAT-01): what only a local folder can show.

What every area must do, whatever its storage, is in `tests/contract/test_file_area_contract.py`;
here: rights and syncs, links, foreign names, other file systems, the mount table, errors of a
share, and the clean-up of part files.
"""

import errno
import hashlib
import io
import os
import stat
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

import pytest
import stamina
from boltons.fileutils import atomic_save  # type: ignore[import-untyped]  # boltons ships no types

from app.kernel.errors import AdapterError
from app.kernel.files import FileMissingError, Reach, StorageCapabilities
from app.platform import safe_walk, volumes
from app.platform.gateways.file_gateway import StaleParts, remove_parts
from app.platform.gateways.file_gateway.area import PART_SECONDS, LocalArea, is_part, part_name


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    return folder


@pytest.fixture
def area(root: Path) -> LocalArea:
    return LocalArea("data", root, own=True, writable=True)


@pytest.fixture
def outside(tmp_path: Path) -> Path:
    folder = tmp_path / "outside"
    folder.mkdir()
    (folder / "secret.txt").write_bytes(b"outside")
    return folder


def _entries(folder: Path) -> list[str]:
    return sorted(str(path.relative_to(folder)) for path in folder.rglob("*"))


def test_a_file_is_written_atomically_with_group_rights_and_its_checksum(
    area: LocalArea, root: Path
) -> None:
    written = area.write("files/a.txt", b"content")
    assert (root / "files" / "a.txt").read_bytes() == b"content"
    assert written.size == 7
    assert written.sha256 == hashlib.sha256(b"content").hexdigest()
    assert stat.S_IMODE((root / "files" / "a.txt").stat().st_mode) == 0o660
    assert _entries(root) == ["files", "files/a.txt"]  # no part file left


def test_the_file_and_its_folder_are_synced(
    area: LocalArea, monkeypatch: pytest.MonkeyPatch
) -> None:
    synced: list[int] = []
    real = os.fsync

    def counted(fd: int) -> None:
        synced.append(fd)
        real(fd)

    monkeypatch.setattr(os, "fsync", counted)
    area.write("a.txt", b"x")
    assert len(synced) >= 2  # boltons syncs the file, the gateway the folder


def test_a_folder_link_on_the_way_is_never_followed(
    area: LocalArea, root: Path, outside: Path
) -> None:
    (root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(FileMissingError):
        area.info("link/secret.txt")
    with pytest.raises(FileMissingError), area.read("link/secret.txt"):
        pass
    with pytest.raises(AdapterError):
        area.write("link/new.txt", b"x")
    assert sorted(p.name for p in outside.iterdir()) == ["secret.txt"]


def test_a_file_link_is_never_read_and_replaced_itself_on_write(
    area: LocalArea, root: Path, outside: Path
) -> None:
    (root / "link.txt").symlink_to(outside / "secret.txt")
    with pytest.raises(FileMissingError), area.read("link.txt"):
        pass
    area.write("link.txt", b"mine")
    assert not (root / "link.txt").is_symlink()
    assert (outside / "secret.txt").read_bytes() == b"outside"


def test_a_folder_swapped_for_a_link_while_open_is_not_followed(root: Path, outside: Path) -> None:
    # The case the open folder protects against: the folder is replaced after it was opened.
    (root / "sub").mkdir()
    with safe_walk.folder(root, ["sub"], create=False) as fd:
        (root / "sub").rename(root / "old")
        (root / "sub").symlink_to(outside, target_is_directory=True)
        with atomic_save(safe_walk.fd_path(fd, "x.txt"), text_mode=False) as file:
            file.write(b"x")
    assert (root / "old" / "x.txt").read_bytes() == b"x"
    assert sorted(p.name for p in outside.iterdir()) == ["secret.txt"]


def test_listing_and_walking_leave_links_out(area: LocalArea, root: Path, outside: Path) -> None:
    area.write("b/2.txt", b"2")
    area.write("a.txt", b"1")
    area.write("b/c/3.txt", b"3")
    (root / "b" / "link").symlink_to(outside, target_is_directory=True)
    (root / "file_link").symlink_to(outside / "secret.txt")
    names = sorted(str(entry.path) for entry in area.children())
    assert names == ["a.txt", "b"]
    walked = [str(entry.path) for entry in area.files_below()]
    assert walked == ["a.txt", "b/2.txt", "b/c/3.txt"]
    assert [str(entry.path) for entry in area.files_below("b")] == ["b/2.txt", "b/c/3.txt"]


def test_existing_names_of_a_foreign_folder_are_read_as_they_are(root: Path) -> None:
    for name in ["Song #7", "12:30.txt", "ü̈.txt"]:
        (root / name).write_bytes(b"x")
    area = LocalArea("external:music", root, own=False, writable=True)
    assert sorted(str(e.path) for e in area.children()) == sorted(["Song #7", "12:30.txt", "ü̈.txt"])
    with area.read("12:30.txt") as file:
        assert file.read() == b"x"


def test_a_copy_is_independent_also_across_file_systems(area: LocalArea, root: Path) -> None:
    area.write("a.txt", b"original")
    area.copy("a.txt", "b.txt")
    assert (root / "a.txt").stat().st_ino != (root / "b.txt").stat().st_ino
    with (root / "a.txt").open("ab") as file:
        file.write(b" changed in place")
    assert (root / "b.txt").read_bytes() == b"original"
    shm = Path("/dev/shm")  # noqa: S108 - another file system than tmp_path, on purpose
    if shm.is_dir():
        target = LocalArea("shm", shm, own=False, writable=True)
        name = f"file-gateway-test-{os.getpid()}"
        try:
            with area.read("b.txt") as source:
                target.write(name, iter([source.read()]))
            assert (shm / name).read_bytes() == b"original"
        finally:
            (shm / name).unlink(missing_ok=True)


def test_a_missing_area_is_unhealthy_and_a_part_not_yet_created_is_not(
    tmp_path: Path, area: LocalArea
) -> None:
    assert area.healthy()
    assert area.below("not/yet").healthy()  # its first write creates it
    gone = LocalArea("data", tmp_path / "gone", own=True, writable=True)
    assert not gone.healthy()
    assert not gone.below("part").healthy()


@pytest.mark.parametrize(
    ("kind", "reach"),
    [
        ("ext4", Reach.LOCAL),
        ("tmpfs", Reach.LOCAL),
        ("fuse.shfs", Reach.LOCAL),  # Unraid's pool of the machine's disks
        ("fuse.mergerfs", Reach.LOCAL),
        (None, Reach.LOCAL),  # no mount table: nothing says it is a share
        ("nfs4", Reach.SHARE),
        ("cifs", Reach.SHARE),
        ("smb3", Reach.SHARE),
        ("fuse.sshfs", Reach.SHARE),
    ],
)
def test_the_capabilities_follow_the_file_system_of_the_folder(
    root: Path, monkeypatch: pytest.MonkeyPatch, kind: str | None, reach: Reach
) -> None:
    asked: list[Path] = []

    def file_system(folder: Path, _mounts: Path = volumes.MOUNTS) -> str | None:
        asked.append(folder)
        return kind

    monkeypatch.setattr(volumes, "file_system", file_system)
    area = LocalArea("external:nas", root, own=False, writable=True)
    expected = StorageCapabilities(
        reach=reach,
        folders=True,
        atomic_rename=True,
        server_side_copy=False,
        range_reads=True,
        free_space=True,
        set_times=True,
    )
    assert area.capabilities == expected
    assert area.below("a/b").capabilities == expected
    assert asked == [root]  # the mount table is read once


def test_an_error_while_a_file_is_read_is_the_ports_and_the_callers_own_stays_its_own(
    area: LocalArea, monkeypatch: pytest.MonkeyPatch
) -> None:
    area.write("a.txt", b"x" * 10)
    with pytest.raises(OSError, match="the caller's disk") as raised, area.read("a.txt"):
        raise OSError(errno.ENOSPC, "the caller's disk")
    assert type(raised.value) is OSError

    class Gone(io.BufferedReader):
        def readinto(self, _buffer: object) -> int:
            raise OSError(errno.EIO, "the share went away")

    monkeypatch.setattr(os, "fdopen", lambda fd, _mode: Gone(io.FileIO(fd, "rb")))
    with pytest.raises(AdapterError) as failed, area.read("a.txt") as file:
        file.read()
    assert (failed.value.message_key, failed.value.params["path"]) == ("file_unreadable", "a.txt")


def test_a_passing_error_of_a_share_is_tried_again_and_a_final_one_is_not(
    area: LocalArea, monkeypatch: pytest.MonkeyPatch
) -> None:
    area.write("a.txt", b"x")
    real = os.stat
    calls: list[str] = []
    stale = [True]

    def flaky(path: object, *args: object, **kwargs: object) -> os.stat_result:
        calls.append(str(path))
        if stale.pop() if stale else False:
            raise OSError(errno.ESTALE, "stale file handle")
        return real(path, *args, **kwargs)  # type: ignore[arg-type]  # the original, with what it was given

    monkeypatch.setattr(os, "stat", flaky)
    with stamina.set_testing(True, attempts=4, cap=True):
        assert area.info("a.txt").size == 1
        assert len(calls) == 2
        calls.clear()
        with pytest.raises(FileMissingError):
            area.info("missing")
        assert len(calls) == 1  # not found is final: never tried again


def test_a_passing_error_that_stays_is_the_ports_adapter_error(
    area: LocalArea, monkeypatch: pytest.MonkeyPatch
) -> None:
    area.write("a.txt", b"x")
    area.make_folder("f")

    def stale(*_args: object, **_kwargs: object) -> NoReturn:
        raise OSError(errno.ESTALE, "stale file handle")

    monkeypatch.setattr(safe_walk, "folder", stale)
    with stamina.set_testing(True, attempts=4, cap=True):
        for call, key in (
            (lambda: area.info("a.txt"), "file_unreadable"),
            (lambda: area.children("."), "file_unreadable"),
            (lambda: list(area.files_below(".")), "file_unreadable"),
            (lambda: area.read("a.txt").__enter__(), "file_unreadable"),
            (lambda: area.write("b.txt", b"y"), "file_unwritable"),
            (lambda: area.make_folder("g"), "file_unwritable"),
            (lambda: area.move("a.txt", "c.txt"), "file_unwritable"),
            (lambda: area.delete("a.txt"), "file_unwritable"),
        ):
            with pytest.raises(AdapterError) as raised:
                call()
            assert raised.value.message_key == key


NOW = 1_800_000_000.0
OLD = PART_SECONDS + 60


def _aged(path: Path, age: float, content: bytes = b"half") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    os.utime(path, (NOW - age, NOW - age))
    return path


def test_only_the_gateways_own_part_names_are_part_files() -> None:
    assert is_part(".report.csv.0a1b2c3d.part")
    assert is_part(part_name("report.csv"))
    assert not is_part(".report.csv.part")  # no random digits: another program's download
    assert not is_part(".report.csv.0a1b2c3.part")  # seven digits
    assert not is_part(".report.csv.0A1B2C3D.part")  # the gateway writes lower case
    assert not is_part(".report.csv.0a1b2c3g.part")  # no hexadecimal digit
    assert not is_part("report.csv.0a1b2c3d.part")  # not hidden
    assert not is_part(".0a1b2c3d.part")  # no name of a target
    assert not is_part(".report.csv.0a1b2c3d.part.txt")


def test_a_write_that_is_cut_off_leaves_a_file_the_clean_up_knows(
    area: LocalArea, root: Path
) -> None:
    """DAT-17: the name the clean-up looks for is the one a write really uses."""
    seen: list[str] = []

    def pieces() -> Iterator[bytes]:
        yield b"half"
        seen.extend(path.name for path in (root / "files").iterdir())

    area.write("files/report.csv", pieces())
    assert len(seen) == 1
    assert is_part(seen[0])


def test_old_part_files_go_and_everything_else_stays(area: LocalArea, root: Path) -> None:
    """DAT-17: the clean-up removes from the working data its own part files only."""
    gone = [
        _aged(root / "files" / ".report.csv.0a1b2c3d.part", OLD),
        _aged(root / "files" / "2026" / "deep" / ".movie.mkv.ffffffff.part", OLD * 30),
        _aged(root / ".top.txt.00000000.part", OLD),
    ]
    stays = [
        _aged(root / "files" / ".report.csv.1a1b2c3d.part", PART_SECONDS - 60),  # may still run
        _aged(root / "files" / ".report.csv.part", OLD),  # same pattern without the digits
        _aged(root / "files" / ".download.crdownload.part", OLD),
        _aged(root / "files" / "report.csv.0a1b2c3d.part", OLD),  # not hidden
        _aged(root / "files" / "report.csv", OLD * 365),  # working data, however old
        _aged(root / "files" / ".hidden", OLD),
        _aged(root / "folder" / ".named.like.0a1b2c3d.part" / "inside.txt", OLD),  # a folder
    ]
    assert area.remove_parts(NOW - PART_SECONDS) == len(gone)
    assert [path.exists() for path in gone] == [False] * len(gone)
    assert [path.exists() for path in stays] == [True] * len(stays)
    assert area.remove_parts(NOW - PART_SECONDS) == 0


def test_the_clean_up_of_part_files_follows_no_link(
    area: LocalArea, root: Path, outside: Path
) -> None:
    beyond = _aged(outside / ".secret.txt.0a1b2c3d.part", OLD)
    (root / "linked").symlink_to(outside, target_is_directory=True)
    (root / ".link.txt.0a1b2c3d.part").symlink_to(beyond)
    assert area.remove_parts(NOW - PART_SECONDS) == 0
    assert beyond.exists()
    assert (root / ".link.txt.0a1b2c3d.part").is_symlink()


def test_a_read_only_area_and_an_area_inside_another_keep_their_part_files(root: Path) -> None:
    inner = root / "photos"
    in_data = _aged(root / "files" / ".a.txt.0a1b2c3d.part", OLD)
    in_photos = _aged(inner / "album" / ".b.jpg.0a1b2c3d.part", OLD)
    areas = {
        root: LocalArea("data", root, own=True, writable=True),
        inner: LocalArea("external:photos", inner, own=False, writable=False),
    }
    assert remove_parts(areas, NOW) == 1
    assert not in_data.exists()
    assert in_photos.exists()  # read-only, and never reached through the data volume
    areas[inner] = LocalArea("external:photos", inner, own=False, writable=True)
    assert remove_parts(areas, NOW) == 1  # a writable external path is cleaned as its own area
    assert not in_photos.exists()


def test_an_area_that_is_away_costs_the_clean_up_nothing(tmp_path: Path) -> None:
    away = LocalArea("external:nas", tmp_path / "gone", own=False, writable=True)
    assert away.remove_parts(NOW) == 0


def test_the_part_files_are_looked_for_at_the_first_call_and_then_once_a_day(
    area: LocalArea, root: Path
) -> None:
    timer = [1000.0]
    stale = StaleParts({root: area}, clock=lambda: NOW, timer=lambda: timer[0])
    _aged(root / ".a.txt.0a1b2c3d.part", OLD)
    assert stale() == 1
    later = _aged(root / ".b.txt.0a1b2c3d.part", OLD)
    timer[0] += PART_SECONDS - 1
    assert stale() == 0
    assert later.exists()
    timer[0] += 1
    assert stale() == 1
