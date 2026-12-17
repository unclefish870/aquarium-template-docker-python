"""`check file` and the idempotent upload: state that fits together with `/data` (BAK-08)."""

import hashlib
import io
from collections.abc import Collection
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.entrypoints.cli import render_project as render
from app.kernel.errors import PathNotAllowedError
from app.kernel.exit_codes import ExitCode
from app.kernel.files import FileExistsAlreadyError
from app.modules.example import (
    CheckAfterRestore,
    CheckFile,
    CheckStatus,
    FileEntry,
    FileFingerprint,
    FileMissingError,
    SaveFile,
)
from app.modules.example.application.use_cases import check_after_restore
from app.platform.i18n import Translator, load_texts
from fakes.files import InMemoryFileStore
from fakes.fingerprints import InMemoryFingerprintStore

ROOT = Path(__file__).resolve().parents[4]
T = Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), "en")
NOW = datetime(2026, 11, 27, 9, 30, tzinfo=UTC)
FOLDER = Path("/data/files")
FILE = FOLDER / "a.txt"
HELLO = hashlib.sha256(b"hello").hexdigest()


@pytest.fixture
def store() -> InMemoryFileStore:
    return InMemoryFileStore(
        [Path("/data")],
        [FileEntry(Path("/data"), 0, NOW, folder=True), FileEntry(FOLDER, 0, NOW, folder=True)],
    )


@pytest.fixture
def fingerprints() -> InMemoryFingerprintStore:
    return InMemoryFingerprintStore()


def _save(store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore) -> SaveFile:
    return SaveFile(store, FOLDER, fingerprints, lambda: NOW)


def _upload(save: SaveFile, content: bytes = b"hello", name: str = "a.txt") -> None:
    save(name, io.BytesIO(content), len(content))


def test_an_uploaded_file_is_recorded_with_the_checksum_of_its_writing(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    saved = _save(store, fingerprints)("a.txt", io.BytesIO(b"hello"), 5)
    assert saved.sha256 == HELLO
    assert fingerprints.get(str(FILE)) == FileFingerprint(str(FILE), HELLO, 5, NOW)


def test_a_file_that_is_still_the_original_is_intact(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    _upload(_save(store, fingerprints))
    check = CheckFile(store, fingerprints)(FILE)
    assert (check.path, check.status, check.sha256) == (FILE, CheckStatus.INTACT, HELLO)
    assert check.exit_status() == ExitCode.SUCCESS


def test_a_changed_file_is_reported_with_both_checksums_and_exit_code_5(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    _upload(_save(store, fingerprints))
    store.contents[FILE] = b"HELLO"
    check = CheckFile(store, fingerprints)(FILE)
    assert check.status is CheckStatus.CHANGED
    assert check.sha256 == hashlib.sha256(b"HELLO").hexdigest()
    assert check.recorded is not None
    assert check.recorded.sha256 == HELLO
    assert check.exit_status() == ExitCode.INPUT


def test_a_file_nothing_was_recorded_for_is_unknown(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    store.save(FOLDER / "b.txt", io.BytesIO(b"x"), 1)  # a file put there by hand
    check = CheckFile(store, fingerprints)(FOLDER / "b.txt")
    assert (check.status, check.recorded) == (CheckStatus.UNKNOWN, None)
    assert check.exit_status() == ExitCode.INPUT


def test_check_file_refuses_a_folder_a_missing_file_and_a_path_outside_the_roots(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    check = CheckFile(store, fingerprints)
    with pytest.raises(FileMissingError):
        check(FOLDER)
    with pytest.raises(FileMissingError):
        check(FOLDER / "missing.txt")
    with pytest.raises(PathNotAllowedError):
        check(Path("/etc/passwd"))


def test_the_same_upload_again_changes_nothing(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    save = _save(store, fingerprints)
    _upload(save)
    later = SaveFile(store, FOLDER, fingerprints, lambda: datetime(2026, 12, 1, tzinfo=UTC))
    again = later("a.txt", io.BytesIO(b"hello"), 5)
    assert again.sha256 == HELLO
    # the first record stays untouched
    assert fingerprints.get(str(FILE)) == FileFingerprint(str(FILE), HELLO, 5, NOW)


def test_other_bytes_under_the_name_of_a_file_are_refused_and_the_record_stays(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    save = _save(store, fingerprints)
    _upload(save)
    with pytest.raises(FileExistsAlreadyError):
        _upload(save, b"other")
    assert store.contents[FILE] == b"hello"
    assert fingerprints.get(str(FILE)) == FileFingerprint(str(FILE), HELLO, 5, NOW)


def test_the_same_upload_records_a_file_whose_first_import_ended_before_the_record(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    store.save(FILE, io.BytesIO(b"hello"), 5)  # written, then the record was lost
    _upload(_save(store, fingerprints))
    assert fingerprints.get(str(FILE)) == FileFingerprint(str(FILE), HELLO, 5, NOW)


def test_a_new_file_at_the_path_of_a_gone_one_replaces_its_record(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    fingerprints.put(FileFingerprint(str(FILE), "f" * 64, 9, NOW))  # of a file that is gone
    _upload(_save(store, fingerprints))
    assert fingerprints.get(str(FILE)) == FileFingerprint(str(FILE), HELLO, 5, NOW)


def test_check_file_shows_the_verdict_and_the_checksums_that_differ(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    _upload(_save(store, fingerprints))
    check = CheckFile(store, fingerprints)
    intact = render.render_file_check(check(FILE), T)
    assert intact[0] == f"Path: {FILE}"
    assert intact[1].startswith("The file is the original")
    assert len(intact) == 3  # the path, the verdict and the recorded checksum
    store.contents[FILE] = b"HELLO"
    changed = render.render_file_check(check(FILE), T)
    assert changed[1].startswith("The file is not the original")
    assert changed[2].startswith(f"Recorded: {HELLO}")
    assert changed[3].startswith("Now:")


def test_after_a_restore_the_recorded_files_are_compared_with_data_quickly(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    """BAK-08: the records come back with the database, /data stays as it is; nothing is read."""
    save = _save(store, fingerprints)
    _upload(save)  # recorded and there: matches
    _upload(save, b"later", "b.txt")
    fingerprints.put(FileFingerprint(str(FOLDER / "b.txt"), HELLO, 99, NOW))  # another size then
    fingerprints.put(FileFingerprint(str(FOLDER / "gone.txt"), HELLO, 5, NOW))  # not on /data
    store.save(FOLDER / "new.txt", io.BytesIO(b"x"), 1)  # came after the backup: unrecorded
    check = CheckAfterRestore(store, fingerprints, FOLDER)
    assert check.name == "example"
    found = check()
    assert (found.checked, found.missing, found.changed, found.unrecorded) == (3, 1, 1, 1)
    assert found.examples == (
        str(FOLDER / "b.txt"),
        str(FOLDER / "gone.txt"),
        str(FOLDER / "new.txt"),
    )
    assert found.command == "check file"
    assert store.contents[FILE] == b"hello"  # read nothing, changed nothing


def test_after_a_restore_the_examples_stop_at_five_and_a_missing_folder_has_no_files(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    for n in range(7):
        fingerprints.put(FileFingerprint(f"/data/files/{n}.txt", HELLO, 5, NOW))
    found = CheckAfterRestore(store, fingerprints, Path("/data/none"))()
    assert (found.checked, found.missing, found.unrecorded) == (7, 7, 0)
    assert found.examples == tuple(f"/data/files/{n}.txt" for n in range(5))


def test_after_a_restore_matching_files_name_nothing(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    """The program's own marker file in the folder is never an unrecorded file."""
    _upload(_save(store, fingerprints))
    store.save(FOLDER / ".aquarium", io.BytesIO(b"marker"), 6)
    found = CheckAfterRestore(store, fingerprints, FOLDER, ignored=[FOLDER / ".aquarium"])()
    assert (found.checked, found.missing, found.changed, found.unrecorded, found.examples) == (
        1,
        0,
        0,
        0,
        (),
    )


def test_after_a_restore_a_record_outside_every_area_counts_as_missing(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    """A folder of `external_paths` taken out of the settings never stops the whole check."""
    _upload(_save(store, fingerprints))
    fingerprints.put(FileFingerprint("/media/old/b.txt", HELLO, 5, NOW))
    found = CheckAfterRestore(store, fingerprints, FOLDER)()
    assert (found.checked, found.missing, found.changed, found.unrecorded) == (2, 1, 0, 0)
    assert found.examples == ("/media/old/b.txt",)


class _Counted(InMemoryFingerprintStore):
    """The records, counting how many paths the check asks about at once."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[int] = []

    def known(self, paths: Collection[str]) -> frozenset[str]:
        self.asked.append(len(paths))
        return super().known(paths)


def test_after_a_restore_the_files_on_data_are_asked_about_a_group_at_a_time(
    store: InMemoryFileStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DAT-08: never every path of /data in memory at once; the records answer a few at a time."""
    monkeypatch.setattr(check_after_restore, "GROUP", 2)
    counted = _Counted()
    save = _save(store, counted)
    for n in range(3):
        _upload(save, f"file {n}".encode(), f"{n}.txt")
    for n in range(2):
        store.save(FOLDER / f"new{n}.txt", io.BytesIO(b"x"), 1)
    found = CheckAfterRestore(store, counted, FOLDER)()
    assert (found.checked, found.missing, found.changed, found.unrecorded) == (3, 0, 0, 2)
    assert counted.asked == [2, 2, 1]


def test_after_a_restore_the_check_stops_once_its_time_is_up(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    """BAK-08: the program waits for the checks; one that runs out of time raises."""
    save = _save(store, fingerprints)
    for n in range(3):
        _upload(save, f"file {n}".encode(), f"{n}.txt")
    ticks = iter(range(100))
    check = CheckAfterRestore(store, fingerprints, FOLDER, clock=lambda: float(next(ticks)))
    with pytest.raises(TimeoutError):
        check(until=1.5)  # two records in time, the third one late
    in_time = CheckAfterRestore(store, fingerprints, FOLDER, clock=lambda: 0.0)(until=1.0)
    assert (in_time.checked, in_time.missing, in_time.unrecorded) == (3, 0, 0)


def test_after_a_restore_the_check_looks_at_the_time_before_each_file_on_data(
    store: InMemoryFileStore, fingerprints: InMemoryFingerprintStore
) -> None:
    """BAK-08: a slow share is never walked a whole group of files past the time."""
    for n in range(3):
        store.save(FOLDER / f"new{n}.txt", io.BytesIO(b"x"), 1)
    late = CheckAfterRestore(store, fingerprints, FOLDER, clock=lambda: 2.0)
    with pytest.raises(TimeoutError):
        late(until=1.0)  # up before anything was read
    ticks = iter(range(100))
    walked = CheckAfterRestore(store, fingerprints, FOLDER, clock=lambda: float(next(ticks)))
    with pytest.raises(TimeoutError):
        walked(until=2.5)  # the start, then two files in time, the third one late
