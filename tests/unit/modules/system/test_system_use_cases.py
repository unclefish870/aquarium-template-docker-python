"""`health`, `status` and `set` against fakes (system module)."""

import logging
from pathlib import Path

import pytest

from app.kernel.errors import ChangedMeanwhileError, SettingsError
from app.kernel.events import Event
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import LogSettings, Source, UiSettings
from app.modules.system import (
    CheckHealth,
    CheckResult,
    DataPart,
    ManageSettings,
    SettingEntry,
    ShowStatus,
    VolumeStatus,
)
from conftest import settings_with
from fakes.system import FakeProbe, FakeServer, FakeSettingsRepository, FakeVolumes


def test_check_health_runs_every_probe_in_order() -> None:
    report = CheckHealth(
        [FakeProbe("data_volume", healthy=True), FakeProbe("settings", healthy=False)]
    )()
    assert report.checks == (
        CheckResult("data_volume", healthy=True),
        CheckResult("settings", healthy=False),
    )


SERVER = FakeServer()


def test_show_status_collects_program_settings_and_volumes() -> None:
    paths = AppPaths(Path("/app"), Path("/data"), Path("/backups"), Path("/run/secrets"))
    settings = settings_with(LogSettings("info", True, 1, 1, 30, 365), UiSettings("de"))
    volumes = FakeVolumes({Path("/data"): 1234}, writable={Path("/data")})
    report = ShowStatus(
        ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64"),
        lambda: settings,
        paths,
        volumes,
        SERVER,
    )()
    assert (report.program, report.version, report.python, report.architecture) == (
        "myprog",
        "1.2.3",
        "3.14.8",
        "aarch64",
    )
    assert report.language == "de"
    assert report.log_files is True
    assert report.volumes == (
        VolumeStatus("data", Path("/data"), 1234, writable=True),
        VolumeStatus("backups", Path("/backups"), None, writable=False),
    )
    assert report.same_device is False
    assert report.server == SERVER.server()
    assert report.data == (DataPart("program.sqlite", 3000), DataPart("logs", 1000))
    shared = FakeVolumes({}, writable=set(), same_device=True)
    program = ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64")
    assert ShowStatus(program, lambda: settings, paths, shared, SERVER)().same_device is True


@pytest.fixture
def repository() -> FakeSettingsRepository:
    return FakeSettingsRepository(
        {"log.level": "info", "ui.language": "en"},
        allowed={"log.level": {"debug", "info"}},
        overrides={},
    )


def test_set_without_key_shows_every_setting(repository: FakeSettingsRepository) -> None:
    view = ManageSettings(repository)()
    assert [entry.key for entry in view.entries] == ["log.level", "ui.language"]
    assert view.changed is False


def test_set_with_key_shows_one_setting(repository: FakeSettingsRepository) -> None:
    view = ManageSettings(repository)("ui.language")
    assert view.entries == (SettingEntry("ui.language", "en", "en", Source.DEFAULT),)
    assert view.changed is False


def test_set_with_value_stores_it(
    repository: FakeSettingsRepository, events: pytest.LogCaptureFixture
) -> None:
    view = ManageSettings(repository)("log.level", "debug")
    assert repository.stored == {"log.level": "debug"}
    assert view.entries == (SettingEntry("log.level", "debug", "info", Source.USER),)
    assert view.changed is True
    record = next(r for r in events.records if r.msg is Event.SETTINGS_CHANGED)
    assert (record.levelno, vars(record)["key"], vars(record)["value"], vars(record)["reset"]) == (
        logging.INFO,
        "log.level",
        "debug",
        False,
    )


def test_set_with_reset_removes_the_stored_value(repository: FakeSettingsRepository) -> None:
    repository.store("log.level", "debug")
    view = ManageSettings(repository)("log.level", reset=True)
    assert repository.stored == {}
    assert view.entries == (SettingEntry("log.level", "info", "info", Source.DEFAULT),)
    assert view.changed is True


def test_dry_run_shows_the_outcome_and_stores_nothing(repository: FakeSettingsRepository) -> None:
    view = ManageSettings(repository)("log.level", "debug", dry_run=True)
    assert repository.stored == {}
    assert view.entries == (SettingEntry("log.level", "debug", "info", Source.USER),)
    assert view.changed is False


def test_dry_run_of_a_reset_stores_nothing(repository: FakeSettingsRepository) -> None:
    repository.store("log.level", "debug")
    view = ManageSettings(repository)("log.level", reset=True, dry_run=True)
    assert repository.stored == {"log.level": "debug"}
    assert view.entries == (SettingEntry("log.level", "info", "info", Source.DEFAULT),)


def test_an_invalid_value_is_rejected_and_nothing_stored(
    repository: FakeSettingsRepository,
) -> None:
    with pytest.raises(SettingsError) as raised:
        ManageSettings(repository)("log.level", "loud")
    assert raised.value.message_key == "setting_invalid"
    assert repository.stored == {}


def test_a_key_that_cannot_be_changed_is_rejected(repository: FakeSettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        ManageSettings(repository)("log.file_count")
    assert raised.value.message_key == "setting_not_changeable"
    assert raised.value.params == {"key": "log.file_count"}


def test_value_and_reset_together_are_rejected(repository: FakeSettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        ManageSettings(repository)("log.level", "debug", reset=True)
    assert raised.value.message_key == "setting_value_and_reset"
    assert raised.value.params == {"key": "log.level"}
    assert repository.stored == {}


def test_reset_without_key_is_rejected(repository: FakeSettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        ManageSettings(repository)(reset=True)
    assert raised.value.message_key == "setting_key_missing"


def test_an_environment_override_stays_in_effect_after_storing() -> None:
    repository = FakeSettingsRepository(
        {"log.level": "info"}, overrides={"log.level": ("error", Source.ENVIRONMENT)}
    )
    view = ManageSettings(repository)("log.level", "debug")
    assert repository.stored == {"log.level": "debug"}
    assert view.entries == (SettingEntry("log.level", "error", "info", Source.ENVIRONMENT),)


def test_an_unknown_key_is_named_as_unknown(repository: FakeSettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        ManageSettings(repository)("log.levl", "debug")
    assert (raised.value.message_key, raised.value.params) == (
        "setting_unknown",
        {"key": "log.levl"},
    )
    assert repository.stored == {}


def test_every_view_names_the_version_and_a_change_raises_it(
    repository: FakeSettingsRepository,
) -> None:
    manage = ManageSettings(repository)
    assert manage().version == 0
    assert manage("log.level", "debug", version=0).version == 1
    assert manage("log.level", dry_run=True, reset=True).version == 1


def test_a_change_from_an_old_version_is_refused(repository: FakeSettingsRepository) -> None:
    manage = ManageSettings(repository)
    manage("log.level", "debug")
    with pytest.raises(ChangedMeanwhileError):
        manage("log.level", "info", version=0)
    with pytest.raises(ChangedMeanwhileError):
        manage("log.level", reset=True, version=0)
    assert repository.stored == {"log.level": "debug"}
