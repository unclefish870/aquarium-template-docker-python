"""The local file store with generated names and paths (QUA-12, example module)."""

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import PathNotAllowedError
from app.kernel.paths import AppPaths
from app.modules.example import FileMissingError
from app.modules.example.adapters.local_files import LocalFileStore

NAMES = st.text(
    st.characters(codec="utf-8", exclude_characters="/\x00"), min_size=1, max_size=20
).filter(lambda name: name not in {".", ".."})
PARTS = st.lists(st.sampled_from(["..", ".", "a", "data", "etc"]) | NAMES, max_size=5)


@given(NAMES)
def test_any_file_name_is_listed_and_shown(
    tmp_path_factory: pytest.TempPathFactory, name: str
) -> None:
    root = tmp_path_factory.mktemp("data")
    try:
        (root / name).write_bytes(b"x")
    except OSError:  # longer than the file system allows
        return
    store = LocalFileStore(AppPaths(Path("/app"), root, root / "storage", root / "secrets"))
    assert [entry.path.name for entry in store.children(root)] == [name]
    assert store.entry(root / name).size == 1


@given(PARTS)
def test_any_path_is_inside_the_roots_or_refused(
    tmp_path_factory: pytest.TempPathFactory, parts: list[str]
) -> None:
    root = tmp_path_factory.mktemp("data")
    store = LocalFileStore(AppPaths(Path("/app"), root, root / "storage", root / "secrets"))
    try:
        entry = store.entry(root.joinpath(*parts))
    except PathNotAllowedError, FileMissingError:
        return
    except OSError:  # a name longer than the file system allows
        return
    assert entry.path.is_relative_to(root)
