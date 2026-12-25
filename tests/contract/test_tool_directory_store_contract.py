"""One contract for the record of the tool directory: fake and document (QUA-09, DAT-07)."""

from pathlib import Path

import pytest

from app.modules.system import DirectoryStore, SystemProfile, ToolDirectory, ToolEntry, ToolState
from app.modules.system.adapters.document_tool_directory import DocumentToolDirectory
from app.platform.config_files import ConfigFiles
from app.platform.document_writer import DocumentFiles
from app.platform.documents import Documents
from fakes.system import InMemoryToolDirectory

SYSTEM = SystemProfile("aarch64", 4, "400000 100000", 2_000_000_000, "3.14.8", "6.0", "2.5", "")
DIGEST = "ab" * 32
TOOLS = (
    ToolEntry("a", Path("/opt/tools/a/a"), ToolState.OK, "1.2", DIGEST),
    ToolEntry("b", Path("/usr/bin/b"), ToolState.UNFIT, "0.9", DIGEST, ("jpeg", "png")),
    ToolEntry("c", Path("/usr/bin/c"), ToolState.FAILED, None, DIGEST),
    ToolEntry("d", Path("/usr/bin/d"), ToolState.MISSING),
)


@pytest.fixture(params=["fake", "document"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> DirectoryStore:
    if request.param == "fake":
        return InMemoryToolDirectory()
    Documents.forget_all()
    files = DocumentFiles(tmp_path / "documents", ConfigFiles(tmp_path), tmp_path / "locks")
    return DocumentToolDirectory(tmp_path / "documents", files.write_one)


def test_without_a_record_there_is_none(store: DirectoryStore) -> None:
    assert store.recorded() is None


def test_the_record_comes_back_as_it_was_written(store: DirectoryStore) -> None:
    directory = ToolDirectory(SYSTEM, TOOLS)
    store.record(directory)
    assert store.recorded() == directory


def test_a_new_record_replaces_the_one_before(store: DirectoryStore) -> None:
    store.record(ToolDirectory(SYSTEM, TOOLS))
    later = ToolDirectory(
        SystemProfile("x86_64", 1, None, None, "3.14.9", "6.1", "2.6", "debian:13-slim@sha256:1"),
        TOOLS[:1],
    )
    store.record(later)
    assert store.recorded() == later


def test_a_record_without_tools_keeps_the_system(store: DirectoryStore) -> None:
    store.record(ToolDirectory(SYSTEM))
    found = store.recorded()
    assert found is not None
    assert (found.system, found.tools) == (SYSTEM, ())
