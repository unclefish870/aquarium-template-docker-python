"""`archive file`: the reference for work a person approves first (DAT-10)."""

import io
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.entrypoints.cli import render_project as render
from app.kernel.approval import Approval, ApprovalNeededError
from app.kernel.errors import PathNotAllowedError
from app.kernel.files import FileExistsAlreadyError
from app.modules.example import (
    FileArchived,
    FileEntry,
    FileFingerprint,
    FileMissingError,
    MoveFileToArchive,
)
from app.platform.i18n import Translator, load_texts
from fakes.files import InMemoryFileStore
from fakes.fingerprints import InMemoryFingerprintStore

ROOT = Path(__file__).resolve().parents[4]
T = Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), "en")
NOW = datetime(2026, 12, 23, 9, 30, tzinfo=UTC)
FOLDER = Path("/data/files")
ARCHIVE = FOLDER / "archive"
FILE = FOLDER / "a.txt"
YES = Approval("anna", "a.txt")


@pytest.fixture
def store() -> InMemoryFileStore:
    folders = (Path("/data"), FOLDER, ARCHIVE)
    store = InMemoryFileStore(
        [Path("/data")], [FileEntry(folder, 0, NOW, folder=True) for folder in folders]
    )
    store.save(FILE, io.BytesIO(b"hello"), 5)
    return store


@pytest.fixture
def fingerprints() -> InMemoryFingerprintStore:
    store = InMemoryFingerprintStore()
    store.put(FileFingerprint(str(FILE), "a" * 64, 5, NOW))
    return store


@pytest.fixture
def archive(store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore) -> MoveFileToArchive:
    return MoveFileToArchive(store, fingerprints, FOLDER, ARCHIVE)


def test_the_first_run_asks_and_changes_nothing(
    archive: MoveFileToArchive, store: InMemoryFileStore
) -> None:
    with pytest.raises(ApprovalNeededError) as asked:
        archive(str(FILE))
    assert (asked.value.question, asked.value.values) == ("archive_file", {"file": "a.txt"})
    assert asked.value.needs_input
    assert T.text(f"approval.{asked.value.question}", **asked.value.values).startswith("Move a.txt")
    assert store.entry(FILE).size == 5


def test_a_dry_run_asks_nobody(archive: MoveFileToArchive, store: InMemoryFileStore) -> None:
    preview = archive(FILE, dry_run=True)
    assert preview == FileArchived(FILE, ARCHIVE / "a.txt", 5)
    assert render.render_file_archived(preview, T) == [
        "/data/files/a.txt would move to /data/files/archive/a.txt, once approved."
    ]
    assert store.entry(FILE).size == 5


def test_the_approved_run_moves_the_file_and_its_record(
    archive: MoveFileToArchive, store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    done = archive(FILE, approval=YES)
    assert done == FileArchived(FILE, ARCHIVE / "a.txt", 5, changed=True)
    assert render.render_file_archived(done, T) == [
        "/data/files/a.txt is now /data/files/archive/a.txt."
    ]
    assert store.entry(ARCHIVE / "a.txt").size == 5
    with pytest.raises(FileMissingError):
        store.entry(FILE)
    assert fingerprints.get(str(FILE)) is None
    assert fingerprints.get(str(ARCHIVE / "a.txt")) is not None


@pytest.mark.parametrize("typed", [None, "", "b.txt", "A.TXT"])
def test_another_name_than_the_file_s_asks_again(
    archive: MoveFileToArchive, typed: str | None
) -> None:
    with pytest.raises(ApprovalNeededError):
        archive(FILE, approval=Approval("anna", typed))


def test_everything_is_checked_again_in_the_approved_run(
    archive: MoveFileToArchive, store: InMemoryFileStore
) -> None:
    store.save(ARCHIVE / "a.txt", io.BytesIO(b"other"), 5)
    with pytest.raises(FileExistsAlreadyError):
        archive(FILE, approval=YES)
    with pytest.raises(FileMissingError):
        archive(FOLDER / "gone.txt", approval=YES)


@pytest.mark.parametrize("path", ["/data", "/data/files/archive/x.txt", "/etc/passwd"])
def test_only_a_file_of_the_folder_goes_into_the_archive(
    archive: MoveFileToArchive, store: InMemoryFileStore, path: str
) -> None:
    store.save(ARCHIVE / "x.txt", io.BytesIO(b"x"), 1)
    with pytest.raises(PathNotAllowedError):
        archive(path, approval=YES)
    with pytest.raises(FileMissingError):
        archive(ARCHIVE, approval=YES)  # a folder
