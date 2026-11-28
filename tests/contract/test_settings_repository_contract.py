"""The fake and the SQLite settings repository behave the same (QUA-09, system module)."""

from pathlib import Path

import pytest

from app.kernel.errors import ChangedMeanwhileError, NotFoundError, SettingsError
from app.kernel.settings import Source
from app.modules.system import SettingEntry, SettingsRepository, StoredValue
from app.modules.system.adapters.django_settings import (
    DjangoSettingsRepository,
    peek_system_values,
)
from app.platform.database import Database
from conftest import shipped_config
from databases import core_database, written
from fakes.system import FakeSettingsRepository

ROOT = Path(__file__).resolve().parents[2]
LEVELS = {"debug", "info", "warning", "error", "critical"}
ROLES = {"anna": "operate", "admin": "admin"}


def _role(name: str) -> str:
    if name not in ROLES:
        raise NotFoundError("account_unknown", user=name)
    return ROLES[name]


def _database(tmp_path: Path) -> Database:
    database = core_database(tmp_path / "core.sqlite", tmp_path)
    return database


@pytest.fixture(params=["fake", "real"])
def repository(request: pytest.FixtureRequest, tmp_path: Path) -> SettingsRepository:
    """The shipped changeable settings; LOG_LEVEL=error is set in the environment."""
    defaults = {"ui.language": "en", "ui.theme": "system", "log.level": "info"}
    defaults["log.files"] = "false"
    defaults["web.allowed_hosts"] = ""
    defaults["web.trusted_proxies"] = ""
    defaults["web.base_path"] = ""
    defaults["web.backup_key"] = "false"
    defaults["web.two_factor_admins"] = "false"  # aquarium:block two-factor
    defaults["transfer.max_upload_gb"] = "10"
    # aquarium:begin block external-access
    defaults["mcp.schedule_changes"] = "false"
    defaults["mcp.client_ids"] = ""
    defaults["mcp.open_registration"] = "false"
    # aquarium:end block external-access
    defaults["example.skip_hidden"] = "false"  # aquarium:block example
    defaults["example.extensions"] = ""  # aquarium:block example
    if request.param == "fake":
        return FakeSettingsRepository(
            defaults,
            allowed={
                "log.files": {"true", "false"},
                "log.level": LEVELS,
                "ui.language": {
                    "en",
                    # aquarium:begin language de
                    "de",
                    # aquarium:end language de
                },
                "ui.theme": {"system", "light", "dark"},
            },
            overrides={"log.level": ("error", Source.ENVIRONMENT)},
            roles=ROLES,
        )
    _database(tmp_path)
    return DjangoSettingsRepository(shipped_config(), {"LOG_LEVEL": "error"}, {}, role_of=_role)


def test_entries_follow_the_definition_with_their_sources(repository: SettingsRepository) -> None:
    assert repository.entries() == (
        SettingEntry("ui.language", "en", "en", Source.DEFAULT),
        SettingEntry("ui.theme", "system", "system", Source.DEFAULT),
        SettingEntry("log.level", "error", "info", Source.ENVIRONMENT),
        SettingEntry("log.files", "false", "false", Source.DEFAULT),
        SettingEntry("web.allowed_hosts", "", "", Source.DEFAULT),
        SettingEntry("web.trusted_proxies", "", "", Source.DEFAULT),
        SettingEntry("web.base_path", "", "", Source.DEFAULT),
        SettingEntry("web.backup_key", "false", "false", Source.DEFAULT),
        # aquarium:begin block two-factor
        SettingEntry("web.two_factor_admins", "false", "false", Source.DEFAULT),
        # aquarium:end block two-factor
        SettingEntry("transfer.max_upload_gb", "10", "10", Source.DEFAULT),
        # aquarium:begin block external-access
        SettingEntry("mcp.schedule_changes", "false", "false", Source.DEFAULT),
        SettingEntry("mcp.client_ids", "", "", Source.DEFAULT),
        SettingEntry("mcp.open_registration", "false", "false", Source.DEFAULT),
        # aquarium:end block external-access
        # aquarium:begin block example
        SettingEntry("example.skip_hidden", "false", "false", Source.DEFAULT),
        SettingEntry("example.extensions", "", "", Source.DEFAULT),
        # aquarium:end block example
    )


def test_every_account_changes_its_theme_and_language_itself(
    repository: SettingsRepository,
) -> None:
    owned = repository.owned()
    assert {"ui.language", "ui.theme"} <= owned  # bricks may add more, such as their sounds
    assert all(key.startswith("ui.") for key in owned)  # never one of the administrators'


def test_values_that_fit_together_pass_the_check(repository: SettingsRepository) -> None:
    repository.check_change("ui.theme", "dark", "user", "anna")
    repository.check_change("log.level", None)


def test_a_stored_value_is_in_effect(repository: SettingsRepository) -> None:
    repository.store("ui.theme", repository.validate("ui.theme", "dark"))
    assert repository.entries()[1] == SettingEntry("ui.theme", "dark", "system", Source.SYSTEM)


def test_removing_brings_back_the_default(repository: SettingsRepository) -> None:
    repository.store("ui.theme", "dark")
    repository.remove("ui.theme")
    repository.remove("log.files")
    assert repository.entries()[1] == SettingEntry("ui.theme", "system", "system", Source.DEFAULT)


def test_the_environment_wins_over_a_stored_value(repository: SettingsRepository) -> None:
    repository.store("log.level", "debug")
    assert repository.entries()[2] == SettingEntry("log.level", "error", "info", Source.ENVIRONMENT)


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
    assert repository.describe("ui.language") == repository.entries()[0]


def test_valid_values_come_back_unchanged(repository: SettingsRepository) -> None:
    assert repository.validate("log.files", "true") == "true"
    assert repository.validate("log.level", "debug") == "debug"


def test_every_change_raises_the_version(repository: SettingsRepository) -> None:
    start = repository.version()
    repository.store("ui.theme", "dark")
    repository.remove("ui.theme")
    assert repository.version() == start + 2


def test_a_change_with_an_old_token_is_refused(repository: SettingsRepository) -> None:
    read = repository.token()
    repository.store("ui.theme", "dark", version=read)
    with pytest.raises(ChangedMeanwhileError):
        repository.store("log.files", "true", version=read)
    with pytest.raises(ChangedMeanwhileError):
        repository.remove("ui.theme", version=read)
    assert repository.describe("log.files").value == "false"
    assert repository.describe("ui.theme").value == "dark"


def test_each_subject_has_a_token_of_its_own(repository: SettingsRepository) -> None:
    """UI-18: two accounts change their own values at once; neither refuses the other."""
    anna, admin = repository.token("user", "anna"), repository.token("user", "admin")
    system, role = repository.token(), repository.token("role", "operate")
    repository.store("ui.theme", "dark", scope="user", subject="admin", version=admin)
    repository.store("ui.theme", "light", scope="user", subject="anna", version=anna)
    repository.store("log.files", "true", version=system)
    repository.store("ui.theme", "dark", scope="role", subject="operate", version=role)
    assert repository.token("user", "anna") == anna + 1
    with pytest.raises(ChangedMeanwhileError):
        repository.remove("ui.theme", scope="user", subject="anna", version=anna)
    assert repository.describe("ui.theme", "user", "anna").value == "light"


def test_an_account_inherits_from_the_program_and_its_role(repository: SettingsRepository) -> None:
    repository.store("ui.theme", "dark")
    assert repository.describe("ui.theme", "user", "anna") == SettingEntry(
        "ui.theme", "dark", "system", Source.SYSTEM
    )
    repository.store("ui.theme", "light", scope="role", subject="operate")
    repository.store("ui.theme", "dark", scope="user", subject="admin")
    assert repository.describe("ui.theme", "user", "anna").source is Source.ROLE
    assert repository.describe("ui.theme", "user", "admin") == SettingEntry(
        "ui.theme", "dark", "system", Source.USER
    )
    assert repository.describe("ui.theme", "role", "admin").value == "dark"
    keys = [e.key for e in repository.entries("user", "anna")]
    assert keys[:2] == ["ui.language", "ui.theme"]
    assert set(keys) == repository.owned()  # an account's scope holds only preferences


def test_a_program_setting_has_no_value_per_account(repository: SettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        repository.describe("log.level", "user", "anna")
    assert raised.value.message_key == "setting_not_changeable"


def test_an_unknown_account_is_refused(repository: SettingsRepository) -> None:
    with pytest.raises(NotFoundError):
        repository.describe("ui.theme", "user", "nobody")


def test_a_preview_changes_nothing(repository: SettingsRepository) -> None:
    repository.store("ui.theme", "dark", scope="role", subject="operate")
    start = repository.version()
    assert repository.preview("ui.theme", "light", "user", "anna").source is Source.USER
    assert repository.preview("ui.theme", None, "role", "operate").source is Source.DEFAULT
    assert repository.describe("ui.theme", "user", "anna").value == "dark"
    assert repository.version() == start


def test_the_environment_fixes_a_value_for_every_preview(repository: SettingsRepository) -> None:
    assert repository.preview("log.level", "debug").source is Source.ENVIRONMENT


def _real(tmp_path: Path) -> tuple[DjangoSettingsRepository, Database]:
    database = _database(tmp_path)
    repository = DjangoSettingsRepository(
        shipped_config(), {}, {}, role_of=_role, accounts=lambda: tuple(ROLES)
    )
    return repository, database


def test_the_default_of_the_program_is_stored_as_no_value(tmp_path: Path) -> None:
    repository, database = _real(tmp_path)
    repository.store("ui.theme", "dark")
    repository.store("ui.theme", "system")
    assert database.count("setting") == 0
    assert repository.version() == 2


def test_a_subject_s_token_goes_with_its_values(tmp_path: Path) -> None:
    """A deleted account starts afresh; a renamed role's values change under its new name."""
    repository, _ = _real(tmp_path)
    repository.store("ui.theme", "dark", scope="user", subject="anna")
    repository.store("ui.theme", "dark", scope="role", subject="helpers")
    repository.forget("anna")
    assert repository.token("user", "anna") == 0
    renamed = repository.token("role", "crew")
    repository.rename_role("helpers", "crew")
    assert (repository.token("role", "helpers"), repository.token("role", "crew")) == (
        0,
        renamed + 1,
    )
    loaded = repository.token("user", "admin")
    repository.load((StoredValue("user", "admin", "ui.theme", "light"),))
    assert repository.token("user", "admin") == loaded + 1


def test_the_start_reads_the_values_without_changing_anything(tmp_path: Path) -> None:
    repository, database = _real(tmp_path)
    assert peek_system_values(database.path) == (0, {})
    repository.store("log.level", "debug")
    repository.store("ui.theme", "dark", scope="user", subject="anna")
    assert peek_system_values(database.path) == (2, {"log.level": "debug"})
    assert peek_system_values(tmp_path / "missing.sqlite") == (-1, {})
    assert not (tmp_path / "missing.sqlite").exists()


def test_an_account_that_is_deleted_loses_its_values(tmp_path: Path) -> None:
    repository, _ = _real(tmp_path)
    repository.store("ui.theme", "dark", scope="user", subject="anna")
    repository.forget("anna")
    assert repository.describe("ui.theme", "user", "anna").source is Source.DEFAULT


def test_the_start_check_renames_removes_and_reports(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    repository, database = _real(tmp_path)
    with written(database) as connection:
        connection.executemany(
            "INSERT INTO setting (scope, subject, key, value) VALUES (?, ?, ?, ?)",
            [
                ("system", "", "ui.look", "dark"),
                ("system", "", "log.colour", "red"),
                ("system", "", "log.files", "maybe"),
                ("role", "guest", "ui.theme", "dark"),
            ],
        )
    config = shipped_config()
    definition = config.definition
    renamed = type(definition)(
        definition.settings,
        definition.groups,
        definition.scopes,
        definition.roles,
        {"ui.look": "ui.theme"},
        frozenset({"log.colour"}),
    )
    repository = DjangoSettingsRepository(
        type(config)(config.defaults, renamed), {}, {}, role_of=_role
    )
    repository.reconcile()
    assert repository.describe("ui.theme").value == "dark"
    assert database.count("setting") == 3  # the invalid values stay for an older version
    reported = {
        (vars(r)["key"], vars(r)["reason"]) for r in events.records if vars(r).get("reason")
    }
    assert reported == {
        ("log.files", "setting_invalid"),
        ("ui.theme", "setting_subject_invalid"),
    }
