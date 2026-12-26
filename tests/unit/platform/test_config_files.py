"""The only writer of the config volume (DAT-05, CTR-13): atomic, inside, never through a link."""

import os
import stat
from pathlib import Path

import pytest

from app.kernel.errors import AdapterError, PathNotAllowedError
from app.platform.config_files import ConfigFiles


@pytest.fixture
def files(tmp_path: Path) -> ConfigFiles:
    root = tmp_path / "config"
    root.mkdir()
    return ConfigFiles(root, reserve=0)


def _entries(folder: Path) -> list[str]:
    return sorted(str(path.relative_to(folder)) for path in folder.rglob("*"))


def test_a_file_is_written_with_its_folders_and_group_rights(files: ConfigFiles) -> None:
    files.write("web/secret_key", b"key")
    written = files.root / "web" / "secret_key"
    assert written.read_bytes() == b"key"
    assert stat.S_IMODE(written.stat().st_mode) == 0o660
    assert _entries(files.root) == ["web", "web/secret_key"]  # no temporary file left
    files.write("web/secret_key", b"new")
    assert written.read_bytes() == b"new"


def test_an_exclusive_write_never_replaces_a_file(files: ConfigFiles) -> None:
    files.write("code", b"first", exclusive=True)
    with pytest.raises(FileExistsError):
        files.write("code", b"second", exclusive=True)
    assert (files.root / "code").read_bytes() == b"first"
    assert _entries(files.root) == ["code"]


def test_a_failed_write_leaves_the_old_file_and_no_temporary_one(files: ConfigFiles) -> None:
    files.write("state.json", b"old")
    with pytest.raises(RuntimeError), files.writing("state.json") as file:
        file.write(b"half")
        raise RuntimeError
    assert (files.root / "state.json").read_bytes() == b"old"
    assert _entries(files.root) == ["state.json"]


@pytest.mark.parametrize("path", ["/etc/passwd", "../outside", "a/../../outside", "", "."])
def test_a_path_that_leaves_the_volume_is_refused(files: ConfigFiles, path: str) -> None:
    with pytest.raises(PathNotAllowedError):
        files.write(path, b"x")
    with pytest.raises(PathNotAllowedError):
        files.path(path)


def test_the_status_tells_a_file_from_everything_else(files: ConfigFiles) -> None:
    files.write("a/b.txt", b"four")
    status = files.status("a/b.txt")
    assert status is not None and status.st_size == 4
    (files.root / "link").symlink_to(files.root / "a" / "b.txt")
    (files.root / "way").symlink_to(files.root / "a")
    (files.root / "loop").symlink_to(files.root / "loop")
    for other in ("a", "a/none.txt", "a/b.txt/below", "link", "way/b.txt", "loop/b.txt"):
        assert files.status(other) is None, other


def test_a_link_on_the_way_is_never_followed(files: ConfigFiles, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (files.root / "logs").symlink_to(outside)
    with pytest.raises(NotADirectoryError):
        files.write("logs/app.log", b"x")
    with pytest.raises(NotADirectoryError):
        files.remove("logs/kept")
    assert list(outside.iterdir()) == []


def test_removing_a_link_or_a_tree_never_touches_what_a_link_points_to(
    files: ConfigFiles, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "kept").write_bytes(b"x")
    (files.root / "link").symlink_to(outside / "kept")
    files.remove("link")
    files.make_folder("dumps/old")
    (files.root / "dumps" / "old" / "link").symlink_to(outside)
    files.remove_tree("dumps")
    files.remove_tree("missing")
    files.remove("missing")
    assert _entries(files.root) == []
    assert (outside / "kept").read_bytes() == b"x"


def test_an_entry_moves_within_the_volume(files: ConfigFiles) -> None:
    files.write("update.partial/core.sqlite", b"db")
    files.move("update.partial", "update")
    files.move("update/core.sqlite", "aside/core.sqlite")
    assert _entries(files.root) == ["aside", "aside/core.sqlite", "update"]
    with pytest.raises(FileNotFoundError):
        files.move("missing", "other")


def test_a_second_name_is_the_same_file_and_an_existing_one_stays(files: ConfigFiles) -> None:
    files.write("inbox/uploads/a.part", b"bytes")
    files.link("inbox/uploads/a.part", "inbox/uploads/a.taken")
    first, second = files.path("inbox/uploads/a.part"), files.path("inbox/uploads/a.taken")
    assert first.stat().st_ino == second.stat().st_ino
    files.write("inbox/uploads/b.part", b"other")
    files.link("inbox/uploads/b.part", "inbox/uploads/a.taken")  # taken already: stays
    assert second.read_bytes() == b"bytes"
    with pytest.raises(FileNotFoundError):
        files.link("inbox/uploads/missing.part", "inbox/uploads/missing.taken")


def test_a_copy_keeps_the_time_and_refuses_a_link(files: ConfigFiles, tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_bytes(b"content")
    os.utime(source, (1_000_000_000, 1_000_000_000))
    files.copy(source, "originals/source.txt")
    copy = files.root / "originals" / "source.txt"
    assert (copy.read_bytes(), copy.stat().st_mtime) == (b"content", 1_000_000_000)
    link = tmp_path / "link"
    link.symlink_to(source)
    with pytest.raises(OSError):  # ELOOP: never followed
        files.copy(link, "originals/link")


def test_a_large_write_keeps_the_reserve_free(tmp_path: Path) -> None:
    files = ConfigFiles(tmp_path, reserve=2**62)
    files.write("small", b"x")  # small writes never check, so the program can still start
    with pytest.raises(AdapterError) as refused:
        files.write("large", bytes(1024 * 1024))
    assert refused.value.message_key == "config_volume_full"
    assert refused.value.params["folder"] == str(tmp_path)
    assert str(refused.value.params["needed"]).endswith(" TB")  # sizes for people, never raw bytes
    assert not (tmp_path / "large").exists()


def test_a_writer_below_a_folder_stays_in_it_and_never_follows_a_link_to_it(
    files: ConfigFiles, tmp_path: Path
) -> None:
    cache = files.below("cache")
    cache.write("ab/abc.json", b"{}")
    assert cache.root == files.root / "cache"
    assert (files.root / "cache" / "ab" / "abc.json").read_bytes() == b"{}"
    with pytest.raises(PathNotAllowedError):
        cache.write("../program.version", b"x")
    files.remove_tree("cache")
    outside = tmp_path / "outside"
    outside.mkdir()
    (files.root / "cache").symlink_to(outside)
    with pytest.raises(NotADirectoryError):
        cache.write("ab/abc.json", b"{}")
    assert list(outside.iterdir()) == []


def test_appending_keeps_a_piece_whole_or_not_at_all(files: ConfigFiles) -> None:
    files.write("inbox/part", b"abc")
    with files.appending("inbox/part") as part:
        part.write(b"def")
    assert files.path("inbox/part").read_bytes() == b"abcdef"
    with pytest.raises(RuntimeError), files.appending("inbox/part") as part:
        part.write(b"ghi")
        raise RuntimeError  # the connection broke within the piece
    assert files.path("inbox/part").read_bytes() == b"abcdef"


def test_appending_needs_a_file_and_never_follows_a_link(
    files: ConfigFiles, tmp_path: Path
) -> None:
    with pytest.raises(FileNotFoundError), files.appending("missing"):
        pass
    files.make_folder("folder")
    with pytest.raises(OSError), files.appending("folder"):
        pass
    outside = tmp_path / "outside"
    outside.write_bytes(b"x")
    (files.root / "link").symlink_to(outside)
    with pytest.raises(OSError), files.appending("link"):
        pass
    assert outside.read_bytes() == b"x"


def test_appending_keeps_the_reserve_free(tmp_path: Path) -> None:
    files = ConfigFiles(tmp_path, reserve=0)
    files.write("part", b"")
    # Well beyond the free space: parallel tests free space on the same volume meanwhile.
    beyond = 2 * files.free() + 1
    with pytest.raises(AdapterError), files.appending("part", size=beyond):
        pass
