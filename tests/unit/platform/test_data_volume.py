"""The data volume the user provides: mounted, writable, marked and the right one (CTR-13)."""

import threading
from pathlib import Path

import pytest

from app.kernel.errors import ConfigError
from app.platform.data_volume import (
    MARKER,
    check_data_volume_mounted,
    is_in_place,
    prepare_data_volume,
)

FOLDERS = {"files": "working data", "exports": "exports"}


@pytest.fixture
def data(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    return folder


@pytest.fixture
def record(tmp_path: Path) -> Path:
    (tmp_path / "config").mkdir()
    return tmp_path / "config" / "data.id"


def _refusal(data: Path, record: Path, **options: bool) -> str:
    with pytest.raises(ConfigError) as refused:
        prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"), **options)
    return refused.value.message_key


def test_an_empty_data_volume_is_set_up_with_its_folders_and_markers(
    data: Path, record: Path
) -> None:
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    identity = (data / MARKER).read_text(encoding="utf-8").strip()
    assert record.read_text(encoding="utf-8").strip() == identity
    for name in ("backups", "files", "exports"):
        assert (data / name / MARKER).is_file()


def test_a_second_start_changes_nothing(data: Path, record: Path) -> None:
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    before = {p: p.read_bytes() for p in data.rglob("*") if p.is_file()}
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    assert {p: p.read_bytes() for p in data.rglob("*") if p.is_file()} == before


def test_lost_and_found_counts_as_empty(data: Path, record: Path) -> None:
    (data / "lost+found").mkdir()
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    assert (data / MARKER).is_file()


def test_a_data_volume_with_foreign_content_and_no_marker_is_refused(
    data: Path, record: Path
) -> None:
    (data / "photos").mkdir()
    assert _refusal(data, record) == "data_volume_marker_missing"
    assert not (data / MARKER).exists()


def test_a_folder_without_its_marker_is_refused(data: Path, record: Path) -> None:
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    (data / "backups" / MARKER).unlink()
    assert _refusal(data, record) == "data_volume_marker_missing"


def test_a_new_folder_of_a_newer_version_is_created(data: Path, record: Path) -> None:
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    prepare_data_volume(
        data, {**FOLDERS, "uploads": "uploads"}, record, lock=record.with_name("volume.lock")
    )
    assert (data / "uploads" / MARKER).is_file()


def test_an_empty_data_volume_is_refused_when_the_config_volume_belongs_to_another(
    data: Path, record: Path
) -> None:
    """A NAS share that failed to mount must not quietly become an empty folder."""
    record.write_text("someone-else\n", encoding="utf-8")
    assert _refusal(data, record) == "data_volume_changed"
    assert not any(data.iterdir())


def test_another_marked_data_volume_is_refused(data: Path, record: Path) -> None:
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    record.write_text("someone-else\n", encoding="utf-8")
    assert _refusal(data, record) == "data_volume_changed"


def test_the_user_can_accept_a_new_data_volume(data: Path, record: Path) -> None:
    record.write_text("someone-else\n", encoding="utf-8")
    prepare_data_volume(
        data, FOLDERS, record, lock=record.with_name("volume.lock"), accept_new=True
    )
    assert record.read_text(encoding="utf-8") == (data / MARKER).read_text(encoding="utf-8")


def test_an_empty_config_volume_takes_over_a_marked_data_volume(data: Path, record: Path) -> None:
    """A new computer or a lost /config: the data volume with the backups is taken as it is."""
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    record.unlink()
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    assert record.read_text(encoding="utf-8") == (data / MARKER).read_text(encoding="utf-8")


def test_a_read_only_data_volume_is_refused(data: Path, record: Path) -> None:
    data.chmod(0o555)
    try:
        assert _refusal(data, record) == "data_volume_not_writable"
    finally:
        data.chmod(0o755)


def test_the_data_volume_must_be_a_mount_of_its_own(tmp_path: Path) -> None:
    mounts = tmp_path / "mounts"
    mounts.write_text(f"overlay / overlay rw 0 0\n/dev/sdb1 {tmp_path} ext4 rw 0 0\n")
    check_data_volume_mounted(tmp_path, mounts)
    with pytest.raises(ConfigError) as refused:
        check_data_volume_mounted(tmp_path / "inside", mounts)
    assert refused.value.message_key == "data_volume_not_mounted"
    check_data_volume_mounted(tmp_path / "inside", tmp_path / "no-mounts")


def test_the_health_check_finds_the_data_volume_by_reading_its_markers(
    data: Path, record: Path
) -> None:
    assert is_in_place(data, record)  # no data volume recorded yet: the next start sets it up
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    before = sorted(data.rglob("*"))
    assert is_in_place(data, record)
    assert sorted(data.rglob("*")) == before  # it writes nothing


@pytest.mark.parametrize("gone", [MARKER, f"backups/{MARKER}"])
def test_a_data_volume_that_dropped_out_is_not_in_place(
    data: Path, record: Path, gone: str
) -> None:
    # A NAS share that is no longer mounted leaves a folder without the markers.
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    (data / gone).unlink()
    assert not is_in_place(data, record)


def test_another_data_volume_is_not_in_place(data: Path, record: Path) -> None:
    prepare_data_volume(data, FOLDERS, record, lock=record.with_name("volume.lock"))
    (data / MARKER).write_text("another\n", encoding="utf-8")
    assert not is_in_place(data, record)


def test_processes_that_start_at_once_set_up_an_empty_data_volume_together(tmp_path: Path) -> None:
    """The first `serve` and a command run right after it prepare the same empty volume."""
    for round_ in range(20):
        data, config = tmp_path / f"data{round_}", tmp_path / f"config{round_}"
        data.mkdir()
        config.mkdir()
        errors: list[BaseException] = []

        def prepare(
            data: Path = data, config: Path = config, errors: list[BaseException] = errors
        ) -> None:
            try:
                prepare_data_volume(data, FOLDERS, config / "data.id", lock=config / "volume.lock")
            except BaseException as error:  # every failure counts
                errors.append(error)

        threads = [threading.Thread(target=prepare) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert errors == []
        assert (config / "data.id").is_file()
        assert is_in_place(data, config / "data.id")
