"""The fake and the XML settings repository behave the same (QUA-09, system module)."""

from pathlib import Path

import pytest

from app.kernel.errors import ChangedMeanwhileError, SettingsError
from app.kernel.settings import Source
from app.modules.system import SettingEntry, SettingsRepository
from app.modules.system.adapters.xml_settings import XmlSettingsRepository
from app.platform.config import load_app_config
from app.platform.user_settings import UserSettingsFile
from fakes.system import FakeSettingsRepository

ROOT = Path(__file__).resolve().parents[2]
LEVELS = {"debug", "info", "warning", "error", "critical"}


@pytest.fixture(params=["fake", "real"])
def repository(request: pytest.FixtureRequest, tmp_path: Path) -> SettingsRepository:
    """The shipped changeable settings; LOG_LEVEL=error is set in the environment."""
    defaults = {"log.files": "false", "log.level": "info", "ui.language": "en"}
    defaults["web.allowed_hosts"] = ""
    defaults["web.backup_key"] = "false"
    defaults["web.two_factor_admins"] = "false"  # aquarium:block two-factor
    if request.param == "fake":
        return FakeSettingsRepository(
            defaults,
            allowed={
                "log.files": {"true", "false"},
                "log.level": LEVELS,
                "ui.language": {"en", "de"},
            },
            overrides={"log.level": ("error", Source.ENVIRONMENT)},
        )
    config = load_app_config(ROOT / "config" / "backend" / "app_config.yaml")
    file = UserSettingsFile(
        tmp_path / "user_settings.xml", ROOT / "config" / "settings" / "user_settings.default.xml"
    )
    return XmlSettingsRepository(config, file, {"LOG_LEVEL": "error"}, {})


def test_entries_are_sorted_with_their_sources(repository: SettingsRepository) -> None:
    assert repository.entries() == (
        SettingEntry("log.files", "false", "false", Source.DEFAULT),
        SettingEntry("log.level", "error", "info", Source.ENVIRONMENT),
        SettingEntry("ui.language", "en", "en", Source.DEFAULT),
        SettingEntry("web.allowed_hosts", "", "", Source.DEFAULT),
        SettingEntry("web.backup_key", "false", "false", Source.DEFAULT),
        # aquarium:begin block two-factor
        SettingEntry("web.two_factor_admins", "false", "false", Source.DEFAULT),
        # aquarium:end block two-factor
    )


def test_a_stored_value_is_in_effect(repository: SettingsRepository) -> None:
    repository.store("ui.language", repository.validate("ui.language", "de"))
    assert repository.entries()[2] == SettingEntry("ui.language", "de", "en", Source.USER)


def test_removing_brings_back_the_default(repository: SettingsRepository) -> None:
    repository.store("ui.language", "de")
    repository.remove("ui.language")
    repository.remove("log.files")
    assert repository.entries()[2] == SettingEntry("ui.language", "en", "en", Source.DEFAULT)


def test_the_environment_wins_over_a_stored_value(repository: SettingsRepository) -> None:
    repository.store("log.level", "debug")
    assert repository.entries()[1] == SettingEntry("log.level", "error", "info", Source.ENVIRONMENT)


@pytest.mark.parametrize(
    ("key", "value"), [("log.level", "loud"), ("log.files", "yes"), ("ui.language", "fr")]
)
def test_invalid_values_are_rejected(repository: SettingsRepository, key: str, value: str) -> None:
    with pytest.raises(SettingsError) as raised:
        repository.validate(key, value)
    assert raised.value.message_key == "setting_invalid"


@pytest.mark.parametrize(
    ("key", "message"),
    [("log.file_count", "setting_not_changeable"), ("log.colour", "setting_unknown")],
)
def test_keys_that_cannot_be_changed_are_rejected(
    repository: SettingsRepository, key: str, message: str
) -> None:
    for call in (lambda: repository.validate(key, "1"), lambda: repository.describe(key)):
        with pytest.raises(SettingsError) as raised:
            call()
        assert raised.value.message_key == message


def test_describe_returns_the_entry(repository: SettingsRepository) -> None:
    assert repository.describe("ui.language") == repository.entries()[2]


def test_valid_values_come_back_unchanged(repository: SettingsRepository) -> None:
    assert repository.validate("log.files", "true") == "true"
    assert repository.validate("log.level", "debug") == "debug"


def test_every_change_raises_the_version(repository: SettingsRepository) -> None:
    start = repository.version()
    repository.store("ui.language", "de")
    repository.remove("ui.language")
    assert repository.version() == start + 2


def test_a_change_with_an_old_version_is_refused(repository: SettingsRepository) -> None:
    read = repository.version()
    repository.store("ui.language", "de", version=read)
    with pytest.raises(ChangedMeanwhileError):
        repository.store("log.files", "true", version=read)
    with pytest.raises(ChangedMeanwhileError):
        repository.remove("ui.language", version=read)
    assert repository.describe("log.files").value == "false"
    assert repository.describe("ui.language").value == "de"
