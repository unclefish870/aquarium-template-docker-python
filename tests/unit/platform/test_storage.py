"""The storage the user provides: mounted, writable, marked and the right one (CTR-13)."""

from pathlib import Path

import pytest

from app.kernel.errors import ConfigError
from app.platform.storage import MARKER, check_storage_mounted, is_in_place, prepare_storage

FOLDERS = {"files": "working data", "exports": "exports"}


@pytest.fixture
def storage(tmp_path: Path) -> Path:
    folder = tmp_path / "storage"
    folder.mkdir()
    return folder


@pytest.fixture
def record(tmp_path: Path) -> Path:
    (tmp_path / "data").mkdir()
    return tmp_path / "data" / "storage.id"


def _refusal(storage: Path, record: Path, **options: bool) -> str:
    with pytest.raises(ConfigError) as refused:
        prepare_storage(storage, FOLDERS, record, **options)
    return refused.value.message_key


def test_an_empty_storage_is_set_up_with_its_folders_and_markers(
    storage: Path, record: Path
) -> None:
    prepare_storage(storage, FOLDERS, record)
    identity = (storage / MARKER).read_text(encoding="utf-8").strip()
    assert record.read_text(encoding="utf-8").strip() == identity
    for name in ("backups", "files", "exports"):
        assert (storage / name / MARKER).is_file()


def test_a_second_start_changes_nothing(storage: Path, record: Path) -> None:
    prepare_storage(storage, FOLDERS, record)
    before = {p: p.read_bytes() for p in storage.rglob("*") if p.is_file()}
    prepare_storage(storage, FOLDERS, record)
    assert {p: p.read_bytes() for p in storage.rglob("*") if p.is_file()} == before


def test_lost_and_found_counts_as_empty(storage: Path, record: Path) -> None:
    (storage / "lost+found").mkdir()
    prepare_storage(storage, FOLDERS, record)
    assert (storage / MARKER).is_file()


def test_a_storage_with_foreign_content_and_no_marker_is_refused(
    storage: Path, record: Path
) -> None:
    (storage / "photos").mkdir()
    assert _refusal(storage, record) == "storage_marker_missing"
    assert not (storage / MARKER).exists()


def test_a_folder_without_its_marker_is_refused(storage: Path, record: Path) -> None:
    prepare_storage(storage, FOLDERS, record)
    (storage / "backups" / MARKER).unlink()
    assert _refusal(storage, record) == "storage_marker_missing"


def test_a_new_folder_of_a_newer_version_is_created(storage: Path, record: Path) -> None:
    prepare_storage(storage, FOLDERS, record)
    prepare_storage(storage, {**FOLDERS, "uploads": "uploads"}, record)
    assert (storage / "uploads" / MARKER).is_file()


def test_an_empty_storage_is_refused_when_the_data_belongs_to_another(
    storage: Path, record: Path
) -> None:
    """A NAS share that failed to mount must not quietly become an empty folder."""
    record.write_text("someone-else\n", encoding="utf-8")
    assert _refusal(storage, record) == "storage_changed"
    assert not any(storage.iterdir())


def test_another_marked_storage_is_refused(storage: Path, record: Path) -> None:
    prepare_storage(storage, FOLDERS, record)
    record.write_text("someone-else\n", encoding="utf-8")
    assert _refusal(storage, record) == "storage_changed"


def test_the_user_can_accept_a_new_storage(storage: Path, record: Path) -> None:
    record.write_text("someone-else\n", encoding="utf-8")
    prepare_storage(storage, FOLDERS, record, accept_new=True)
    assert record.read_text(encoding="utf-8") == (storage / MARKER).read_text(encoding="utf-8")


def test_empty_data_takes_over_a_marked_storage(storage: Path, record: Path) -> None:
    """A new computer or a lost /data: the storage with the backups is taken as it is."""
    prepare_storage(storage, FOLDERS, record)
    record.unlink()
    prepare_storage(storage, FOLDERS, record)
    assert record.read_text(encoding="utf-8") == (storage / MARKER).read_text(encoding="utf-8")


def test_a_read_only_storage_is_refused(storage: Path, record: Path) -> None:
    storage.chmod(0o555)
    try:
        assert _refusal(storage, record) == "storage_not_writable"
    finally:
        storage.chmod(0o755)


def test_the_storage_must_be_a_mount_of_its_own(tmp_path: Path) -> None:
    mounts = tmp_path / "mounts"
    mounts.write_text(f"overlay / overlay rw 0 0\n/dev/sdb1 {tmp_path} ext4 rw 0 0\n")
    check_storage_mounted(tmp_path, mounts)
    with pytest.raises(ConfigError) as refused:
        check_storage_mounted(tmp_path / "inside", mounts)
    assert refused.value.message_key == "storage_not_mounted"
    check_storage_mounted(tmp_path / "inside", tmp_path / "no-mounts")


def test_the_health_check_finds_the_storage_by_reading_its_markers(
    storage: Path, record: Path
) -> None:
    assert is_in_place(storage, record)  # no storage recorded yet: the next start sets it up
    prepare_storage(storage, FOLDERS, record)
    before = sorted(storage.rglob("*"))
    assert is_in_place(storage, record)
    assert sorted(storage.rglob("*")) == before  # it writes nothing


@pytest.mark.parametrize("gone", [MARKER, f"backups/{MARKER}"])
def test_a_storage_that_dropped_out_is_not_in_place(storage: Path, record: Path, gone: str) -> None:
    # A NAS share that is no longer mounted leaves a folder without the markers.
    prepare_storage(storage, FOLDERS, record)
    (storage / gone).unlink()
    assert not is_in_place(storage, record)


def test_another_storage_is_not_in_place(storage: Path, record: Path) -> None:
    prepare_storage(storage, FOLDERS, record)
    (storage / MARKER).write_text("another\n", encoding="utf-8")
    assert not is_in_place(storage, record)
