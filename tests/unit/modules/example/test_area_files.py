"""The example module's files on the file gateway: the areas, never /config (DAT-01, SEC-03)."""

from pathlib import Path

import pytest

from app.kernel.errors import PathNotAllowedError
from app.kernel.paths import AppPaths
from app.kernel.settings import ExternalPath
from app.modules.example import FileMissingError
from app.modules.example.adapters.area_files import AreaFileStore
from app.platform.gateways.file_gateway import StagedToolFiles, areas
from app.platform.scratch import places


@pytest.fixture
def root(tmp_path: Path) -> Path:
    for name in ("config", "data", "photos", "inbox", "outside"):
        (tmp_path / name).mkdir()
    return tmp_path


@pytest.fixture
def store(root: Path) -> AreaFileStore:
    external = {
        "photos": ExternalPath(root / "photos", read_only=True, purpose="photos"),
        "inbox": ExternalPath(root / "inbox", read_only=False, purpose="inbox"),
    }
    paths = AppPaths(Path("/app"), root / "config", root / "data", Path("/run/secrets"), external)
    return AreaFileStore(areas(paths, reserve_mb=1), paths.data, StagedToolFiles(places(paths)))


def test_the_config_volume_is_no_working_data(store: AreaFileStore, root: Path) -> None:
    (root / "config" / "note.txt").write_text("inside")
    for attempt in (
        lambda: store.entry(root / "config" / "note.txt"),
        lambda: store.children(root / "config"),
        lambda: store.read_text(root / "config" / "note.txt"),
        lambda: store.write_text(root / "config" / "new.txt", "x"),
    ):
        with pytest.raises(PathNotAllowedError):
            attempt()
    assert sorted(p.name for p in (root / "config").iterdir()) == ["note.txt"]


def test_the_backups_are_readable_but_not_writable(store: AreaFileStore, root: Path) -> None:
    (root / "data" / "backups").mkdir()
    (root / "data" / "backups" / "a.tar").write_bytes(b"x")
    assert store.entry(root / "data" / "backups" / "a.tar").size == 1
    with pytest.raises(PathNotAllowedError) as raised:
        store.write_text(root / "data" / "backups" / "x", "x")
    assert raised.value.message_key == "path_not_allowed"
    store.write_text(root / "data" / "files" / "x", "x")
    assert (root / "data" / "files" / "x").read_text() == "x"


def test_dot_dot_is_resolved_by_the_text_before_the_area_is_chosen(
    store: AreaFileStore, root: Path
) -> None:
    store.write_text(root / "data" / "y", "y")
    assert store.entry(root / "data" / "x" / ".." / "y").path == root / "data" / "y"
    with pytest.raises(PathNotAllowedError):
        store.entry(root / "data" / ".." / "outside")


def test_a_root_itself_is_an_entry(store: AreaFileStore, root: Path) -> None:
    entry = store.entry(root / "photos")
    assert (entry.path, entry.folder) == (root / "photos", True)


@pytest.mark.parametrize("path", ["relative/file", "/etc/passwd", "{root}/data/../outside/file"])
def test_paths_outside_the_areas_are_not_allowed(
    store: AreaFileStore, root: Path, path: str
) -> None:
    with pytest.raises(PathNotAllowedError) as raised:
        store.entry(Path(path.format(root=root)))
    assert raised.value.message_key == "path_not_allowed"
    assert raised.value.params == {"path": path.format(root=root)}


def test_a_symbolic_link_out_of_an_area_is_never_followed(store: AreaFileStore, root: Path) -> None:
    (root / "outside" / "file").write_text("outside")
    (root / "data" / "link").symlink_to(root / "outside")
    with pytest.raises(FileMissingError):
        store.entry(root / "data" / "link" / "file")
    assert store.read_text(root / "data" / "link" / "file") is None
    assert [e.path.name for e in store.children(root / "data")] == []


def test_writing_into_a_read_only_folder_is_not_allowed(store: AreaFileStore, root: Path) -> None:
    (root / "photos" / "a.jpg").write_bytes(b"x")
    assert store.entry(root / "photos" / "a.jpg").size == 1
    with pytest.raises(PathNotAllowedError):
        store.write_text(root / "photos" / "a.jpg.sha256", "x")
    store.write_text(root / "inbox" / "a.sha256", "x")
    assert (root / "inbox" / "a.sha256").read_text() == "x"
