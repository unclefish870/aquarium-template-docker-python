"""The XML user settings file: create, read safely, migrate, write atomically (FMT-07, FMT-09)."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ChangedMeanwhileError, SettingsError, UnsupportedVersionError
from app.kernel.events import Event
from app.platform.user_settings import UserSettingsFile

ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = ROOT / "config" / "settings" / "user_settings.default.xml"


@pytest.fixture
def file(tmp_path: Path) -> UserSettingsFile:
    return UserSettingsFile(tmp_path / "settings" / "user_settings.xml", TEMPLATE)


def test_the_file_is_created_from_the_template(
    file: UserSettingsFile, tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    assert file.read() == {}
    assert (tmp_path / "settings" / "user_settings.xml").read_bytes() == TEMPLATE.read_bytes()
    assert [record.msg for record in events.records] == [Event.SETTINGS_CREATED]


def test_written_values_read_back(file: UserSettingsFile, tmp_path: Path) -> None:
    file.write({"ui.language": "de", "log.level": "debug"})
    assert file.read() == {"ui.language": "de", "log.level": "debug"}
    text = (tmp_path / "settings" / "user_settings.xml").read_text(encoding="utf-8")
    assert text.index("log.level") < text.index("ui.language")
    assert "Managed by the program" in text


def test_every_write_raises_the_revision(file: UserSettingsFile) -> None:
    assert file.revision() == 0  # the template has none
    file.write({"ui.language": "de"})
    assert file.update(lambda stored: stored | {"log.level": "debug"}) == 2
    assert file.revision() == 2
    assert file.read() == {"ui.language": "de", "log.level": "debug"}


def test_a_change_from_an_old_revision_is_refused_and_writes_nothing(
    file: UserSettingsFile,
) -> None:
    file.write({"ui.language": "de"})
    with pytest.raises(ChangedMeanwhileError) as refused:
        file.update(lambda _stored: {}, expected=0)
    assert refused.value.params == {"version": 0, "current": 1}
    assert file.update(lambda _stored: {}, expected=1) == 2
    assert file.read() == {}


def test_changes_hold_the_lock_file(tmp_path: Path) -> None:
    lock = tmp_path / "locks" / "settings.lock"
    file = UserSettingsFile(tmp_path / "user_settings.xml", TEMPLATE, lock=lock)
    file.write({"ui.language": "de"})
    assert lock.is_file()


def _xml_char(char: str) -> bool:
    return (
        char in "\t\n"
        or " " <= char <= "\ud7ff"
        or "\ue000" <= char <= "\ufffd"
        or char >= "\U00010000"
    )


@given(st.dictionaries(st.text(min_size=1), st.text()))
def test_values_read_back_or_are_refused(
    tmp_path_factory: pytest.TempPathFactory, values: dict[str, str]
) -> None:
    file = UserSettingsFile(tmp_path_factory.mktemp("settings") / "user_settings.xml", TEMPLATE)
    storable = all(_xml_char(char) for text in [*values, *values.values()] for char in text)
    if storable:
        file.write(values)
        assert file.read() == values
    else:
        with pytest.raises(SettingsError):
            file.write(values)


def test_a_control_character_is_refused_and_the_file_kept(file: UserSettingsFile) -> None:
    file.write({"ui.language": "de"})
    with pytest.raises(SettingsError) as raised:
        file.write({"ui.language": "de", "x": "a\x1fb"})
    assert raised.value.params == {"key": "x"}
    assert file.read() == {"ui.language": "de"}


@pytest.mark.parametrize(
    "content",
    [
        b"<settings",
        b"<other schemaVersion='1'/>",
        b"<settings schemaVersion='one'/>",
        b"<!DOCTYPE x [<!ENTITY a 'b'>]><settings schemaVersion='1'>&a;</settings>",
        b'<!DOCTYPE s SYSTEM "file:///etc/passwd"><settings schemaVersion="1"/>',
    ],
)
def test_a_damaged_file_is_kept_aside_and_replaced(
    file: UserSettingsFile, tmp_path: Path, content: bytes, events: pytest.LogCaptureFixture
) -> None:
    folder = tmp_path / "settings"
    folder.mkdir()
    (folder / "user_settings.xml").write_bytes(content)
    assert file.read() == {}
    kept = [path for path in folder.iterdir() if ".damaged-" in path.name]
    assert len(kept) == 1
    assert kept[0].read_bytes() == content
    assert Event.SETTINGS_DAMAGED in [record.msg for record in events.records]


def test_a_newer_file_is_refused(file: UserSettingsFile, tmp_path: Path) -> None:
    folder = tmp_path / "settings"
    folder.mkdir()
    (folder / "user_settings.xml").write_bytes(b"<settings schemaVersion='2'/>")
    with pytest.raises(UnsupportedVersionError) as raised:
        file.read()
    assert raised.value.params["version"] == 2


def _rename_key(root: ET.Element) -> None:
    for element in root.iter("setting"):
        if element.get("key") == "language":
            element.set("key", "ui.language")


def test_an_older_file_is_migrated_after_a_backup(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    folder = tmp_path / "settings"
    folder.mkdir()
    old = b"<settings schemaVersion='1'><setting key='language'>de</setting></settings>"
    (folder / "user_settings.xml").write_bytes(old)
    file = UserSettingsFile(
        folder / "user_settings.xml", TEMPLATE, migrations={1: _rename_key}, version=2
    )
    assert file.read() == {"ui.language": "de"}
    backups = [path for path in folder.iterdir() if ".v1-" in path.name]
    assert [backup.read_bytes() for backup in backups] == [old]
    assert 'schemaVersion="2"' in (folder / "user_settings.xml").read_text(encoding="utf-8")
    migrated = next(record for record in events.records if record.msg is Event.SETTINGS_MIGRATED)
    assert vars(migrated)["from_version"] == 1


def test_an_unwritable_folder_is_reported(tmp_path: Path) -> None:
    blocker = tmp_path / "settings"
    blocker.write_text("a file where the folder should be", encoding="utf-8")
    with pytest.raises(SettingsError) as raised:
        UserSettingsFile(blocker / "user_settings.xml", TEMPLATE).read()
    assert raised.value.message_key == "settings_unwritable"


def test_an_older_file_without_migration_path_counts_as_damaged(tmp_path: Path) -> None:
    folder = tmp_path / "settings"
    folder.mkdir()
    (folder / "user_settings.xml").write_bytes(b"<settings schemaVersion='0'/>")
    assert UserSettingsFile(folder / "user_settings.xml", TEMPLATE).read() == {}
    assert len(list(folder.glob("*.damaged-*"))) == 1


def test_a_damaged_file_in_a_read_only_folder_is_a_settings_error(tmp_path: Path) -> None:
    folder = tmp_path / "settings"
    folder.mkdir()
    (folder / "user_settings.xml").write_bytes(b"<settings")
    folder.chmod(0o500)
    try:
        with pytest.raises(SettingsError) as raised:
            UserSettingsFile(folder / "user_settings.xml", TEMPLATE).read()
    finally:
        folder.chmod(0o700)
    assert raised.value.message_key == "settings_unwritable"


def test_peek_reads_without_changing_anything(tmp_path: Path) -> None:
    path = tmp_path / "settings" / "user_settings.xml"
    file = UserSettingsFile(path, TEMPLATE)
    assert file.peek() is None
    assert not path.exists()
    file.write({"ui.language": "de"})
    assert file.peek() == {"ui.language": "de"}
    for content in (b"<settings", b"<settings schemaVersion='2'/>"):
        path.write_bytes(content)
        assert file.peek() is None
        assert path.read_bytes() == content
