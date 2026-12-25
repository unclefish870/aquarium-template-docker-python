"""One contract for the layouts of the dashboards: fake and document (QUA-09, DAT-07)."""

from pathlib import Path

import pytest

from app.kernel.errors import ChangedMeanwhileError
from app.modules.dashboard import Dashboard, Layouts, LayoutStore, Place
from app.modules.dashboard.adapters.document_layouts import (
    GROUP,
    TABLE,
    DocumentLayouts,
    document_id,
)
from app.platform.config_files import ConfigFiles
from app.platform.document_record import Changeset, Put
from app.platform.document_writer import DocumentFiles
from app.platform.documents import Documents, group_file
from fakes.dashboard import InMemoryLayouts

WORKBENCH = Dashboard("workbench", (Place("jobs", 0, 0, 6, 2), Place("memory", 6, 0, 6, 3)))
OTHER = Dashboard("other", (Place("a", 0, 0, 12, 1),))


@pytest.fixture(params=["fake", "document"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> LayoutStore:
    if request.param == "fake":
        return InMemoryLayouts()
    Documents.forget_all()
    files = DocumentFiles(tmp_path / "documents", ConfigFiles(tmp_path), tmp_path / "locks")
    return DocumentLayouts(tmp_path / "documents", files.write_one)


def test_an_account_without_layouts_has_none_at_version_0(store: LayoutStore) -> None:
    assert store.layouts("ada") == Layouts("ada")


def test_layouts_come_back_as_kept_each_with_a_new_version(store: LayoutStore) -> None:
    assert store.keep("ada", (OTHER, WORKBENCH), 0) == Layouts("ada", 1, (OTHER, WORKBENCH))
    assert store.keep("ada", (WORKBENCH,), 1) == Layouts("ada", 2, (WORKBENCH,))
    assert store.layouts("ada") == Layouts("ada", 2, (WORKBENCH,))
    assert store.layouts("bob") == Layouts("bob")


def test_a_change_at_an_older_version_is_refused_and_changes_nothing(store: LayoutStore) -> None:
    store.keep("ada", (WORKBENCH,), 0)
    with pytest.raises(ChangedMeanwhileError):
        store.keep("ada", (OTHER,), 0)
    assert store.layouts("ada") == Layouts("ada", 1, (WORKBENCH,))


def test_without_dashboards_the_record_goes(store: LayoutStore) -> None:
    store.keep("ada", (WORKBENCH,), 0)
    assert store.keep("ada", (), 1) == Layouts("ada")
    assert store.layouts("ada") == Layouts("ada")


def test_forget_removes_the_record_at_any_version(store: LayoutStore) -> None:
    store.keep("ada", (WORKBENCH,), 0)
    store.keep("bob", (OTHER,), 0)
    store.forget("ada")
    store.forget("carl")  # none: fine
    assert store.layouts("ada") == Layouts("ada")
    assert store.layouts("bob") == Layouts("bob", 1, (OTHER,))


# -- the document alone -------------------------------------------------------------------------


@pytest.fixture
def files(tmp_path: Path) -> DocumentFiles:
    Documents.forget_all()
    return DocumentFiles(tmp_path / "documents", ConfigFiles(tmp_path), tmp_path / "locks")


def test_a_document_of_another_account_under_the_same_id_counts_as_none(
    files: DocumentFiles, tmp_path: Path
) -> None:
    files.write_one(
        GROUP,
        Changeset(
            [Put(TABLE, document_id("ada"), {"account": "eve", "version": 3, "dashboards": {}})]
        ),
    )
    tiny = DocumentLayouts(tmp_path / "documents", files.write_one)
    assert tiny.layouts("ada") == Layouts("ada")
    tiny.forget("ada")  # leaves eve's alone
    assert Documents.of(group_file(tmp_path / "documents", "dashboard")).get(
        TABLE, document_id("ada")
    )


def test_a_document_this_version_cannot_read_counts_as_none_at_its_version(
    files: DocumentFiles, tmp_path: Path
) -> None:
    broken = {"account": "ada", "version": 4, "dashboards": {"workbench": "no list"}}
    files.write_one(GROUP, Changeset([Put(TABLE, document_id("ada"), broken)]))
    tiny = DocumentLayouts(tmp_path / "documents", files.write_one)
    assert tiny.layouts("ada") == Layouts("ada", 4)
    assert tiny.keep("ada", (WORKBENCH,), 4) == Layouts("ada", 5, (WORKBENCH,))


def test_the_id_is_stable_and_within_the_documents_range() -> None:
    assert document_id("ada") == document_id("ada") != document_id("adb")
    assert 1 <= document_id("ada") < 2**56 + 1
