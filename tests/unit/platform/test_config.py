"""Settings from the defaults in YAML and the definition, and overrides (FMT-05, FMT-09, FMT-11)."""

import dataclasses
import tempfile
from pathlib import Path

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ConfigError, SettingsError
from app.kernel.settings import Source
from app.platform import config
from app.platform.config import AppConfig, load_app_config, resolve
from app.platform.settings_definition import Definition
from conftest import shipped_definition

ROOT = Path(__file__).resolve().parents[3]
SHIPPED = ROOT / "config" / "backend" / "app_config.yaml"
DEFINITION = shipped_definition()


def _write(tmp_path: Path, content: dict[str, object]) -> Path:
    path = tmp_path / "app_config.yaml"
    path.write_text(yaml.safe_dump(content), encoding="utf-8")
    return path


def _valid() -> dict[str, object]:
    return yaml.safe_load(SHIPPED.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _changed(name: str, /, **fields: object) -> Definition:
    """The shipped definition with one setting changed."""
    settings = dict(DEFINITION.settings)
    settings[name] = dataclasses.replace(settings[name], **fields)  # type: ignore[arg-type]
    return dataclasses.replace(DEFINITION, settings=settings)


@pytest.fixture
def shipped() -> AppConfig:
    return load_app_config(SHIPPED, DEFINITION)


def test_the_shipped_configuration_loads(shipped: AppConfig) -> None:
    assert shipped.defaults.log.level == "info"
    assert shipped.defaults.ui.language == "en"
    assert shipped.defaults.ui.theme == "system"
    assert shipped.definition.environment() == {
        "log.level": "LOG_LEVEL",
        "web.allowed_hosts": "WEB_ALLOWED_HOSTS",
        "jobs.executor": "JOBS_EXECUTOR",  # aquarium:block parallel
    }


def test_every_single_value_key_is_known() -> None:
    assert set(config.setting_keys()) == {
        "log.level",
        "log.files",
        "log.file_max_bytes",
        "log.file_count",
        "log.events_keep_days",
        "log.audit_keep_days",
        "ui.language",
        "ui.theme",
        "backup.keep.last",
        "backup.keep.daily",
        "backup.keep.weekly",
        "backup.keep.monthly",
        "backup.encrypt",  # aquarium:block backup-encryption
        "jobs.shutdown_grace",
        "jobs.keep_days",
        "jobs.output_keep_days",
        "jobs.executor",  # aquarium:block parallel
        "dump.keep",
        "cache.files_max_mb",
        "protection.originals",  # aquarium:block data-protection
        "tools.timeout_seconds",  # aquarium:block tool-adapter
        "notifications.timeout_seconds",  # aquarium:block notifications
        "web.password_setup",
        "web.allowed_hosts",
        "web.max_request_bytes",
        "web.backup_key",
        "web.two_factor_admins",  # aquarium:block two-factor
    }


@pytest.mark.parametrize(
    ("change", "detail"),
    [
        (lambda c: c["log"].pop("file_count"), "log.file_count is missing"),
        (lambda c: c["log"].update(colour=True), "log.colour is unknown"),
        (lambda c: c["log"].update(file_count=True), "log.file_count must be of type int"),
        (lambda c: c["log"].update(file_max_bytes=0), "log.file_max_bytes must be at least 1"),
        (lambda c: c["log"].update(file_count=-1), "log.file_count must be at least 0"),
        (lambda c: c["jobs"].update(shutdown_grace=0), "jobs.shutdown_grace must be at least 1"),
        (lambda c: c["backup"]["keep"].update(last=-2), "backup.keep.last must be at least 0"),
        (lambda c: c["backup"].update(exclude="logs"), "backup.exclude must be a list"),
        (lambda c: c.update(dump=5), "dump must be a mapping"),
        (lambda c: c["log"].update(level="info"), "log.level is in the settings definition"),
        (lambda c: c.update(ui="en"), "ui.language must be a mapping"),
        (lambda c: c.update(external_paths=[]), "external_paths must be a mapping"),
        (
            lambda c: c.update(
                external_paths={"x": {"path": "rel", "read_only": True, "purpose": ""}}
            ),
            "external_paths.x.path must be an absolute path",
        ),
    ],
)
def test_wrong_keys_and_values_stop_the_start(tmp_path: Path, change: object, detail: str) -> None:
    content = _valid()
    change(content)  # type: ignore[operator]
    with pytest.raises(ConfigError) as raised:
        load_app_config(_write(tmp_path, content), DEFINITION)
    params = raised.value.params
    assert raised.value.message_key == "config_key_invalid"
    assert f"{params['key']} {params['detail']}".startswith(detail)


def test_another_schema_version_stops_the_start(tmp_path: Path) -> None:
    content = _valid()
    content["schema_version"] = 2
    with pytest.raises(ConfigError) as raised:
        load_app_config(_write(tmp_path, content), DEFINITION)
    assert raised.value.message_key == "config_invalid"


@pytest.mark.parametrize(
    ("key", "fields", "detail"),
    [
        ("log.level", {"key": "log.colour"}, "has no field in Settings"),
        ("ui.language", {"choices": ("en", "fr")}, "must be an enum of en, de"),
        ("log.files", {"type": "string"}, "must be a bool"),
        ("web.allowed_hosts", {"type": "bool"}, "must be a string"),
    ],
)
def test_a_definition_that_does_not_match_settings_stops_the_start(
    key: str, fields: dict[str, object], detail: str
) -> None:
    definition = _changed(key, **fields)
    with pytest.raises(ConfigError) as raised:
        load_app_config(SHIPPED, definition)
    assert raised.value.params["detail"] == detail
    assert raised.value.params["file"] == "config/settings/settings.xml"


def test_external_paths_are_read(tmp_path: Path) -> None:
    content = _valid()
    content["external_paths"] = {
        "photos": {"path": "/media/photos", "read_only": True, "purpose": "photos"}
    }
    loaded = load_app_config(_write(tmp_path, content), DEFINITION)
    photos = loaded.defaults.external_paths["photos"]
    assert (photos.path, photos.read_only, photos.purpose) == (
        Path("/media/photos"),
        True,
        "photos",
    )


def test_later_sources_win(shipped: AppConfig) -> None:
    resolved = resolve(
        shipped,
        stored={"log.level": "debug", "ui.language": "de", "log.files": "true"},
        environ={"LOG_LEVEL": "error"},
        arguments={"ui.language": "en"},
    )
    assert resolved.settings.log.level == "error"
    assert resolved.settings.ui.language == "en"
    assert resolved.settings.log.files is True
    assert {k: v for k, v in resolved.sources.items() if v is not Source.DEFAULT} == {
        "log.level": Source.ENVIRONMENT,
        "ui.language": Source.ARGUMENT,
        "log.files": Source.SYSTEM,
    }


def test_without_overrides_the_defaults_apply(shipped: AppConfig) -> None:
    resolved = resolve(shipped, stored={}, environ={}, arguments={})
    assert resolved.settings == shipped.defaults
    assert set(resolved.sources) == set(DEFINITION.settings)
    assert set(resolved.sources.values()) == {Source.DEFAULT}


def test_an_invalid_environment_value_stops_the_start(shipped: AppConfig) -> None:
    with pytest.raises(SettingsError) as raised:
        resolve(shipped, stored={}, environ={"LOG_LEVEL": "loud"}, arguments={})
    assert raised.value.params["key"] == "log.level"


@pytest.mark.parametrize(("value", "text"), [(True, "true"), (False, "false"), (12, "12")])
def test_values_have_one_text_form(value: object, text: str) -> None:
    assert config.format_value(value) == text


def test_only_usable_stored_values_apply() -> None:
    stored = {
        "log.level": "debug",
        "log.files": "maybe",
        "log.file_count": "3",
        "unknown": "x",
        "ui.theme": "dark",
    }
    assert config.usable_values(DEFINITION, "system", stored) == {
        "log.level": "debug",
        "ui.theme": "dark",
    }
    assert config.usable_values(DEFINITION, "user", stored) == {"ui.theme": "dark"}
    assert config.rejection(DEFINITION, "system", "log.files", "maybe") == "setting_invalid"
    assert config.rejection(DEFINITION, "user", "log.level", "debug") == "setting_not_changeable"
    assert config.rejection(DEFINITION, "system", "unknown", "x") == "setting_unknown"
    assert config.rejection(DEFINITION, "team", "ui.theme", "dark") == "setting_not_changeable"


def test_values_are_read_and_replaced_by_dotted_key(shipped: AppConfig) -> None:
    changed = config.with_value(shipped.defaults, "log.level", "debug")
    assert config.get_value(changed, "log.level") == "debug"
    assert config.get_value(changed, "ui.language") == "en"
    assert config.get_value(shipped.defaults, "log.level") == "info"


@given(st.lists(st.text(max_size=6) | st.integers() | st.none(), max_size=4) | st.text(max_size=4))
def test_a_yaml_list_of_texts_loads_or_is_refused(value: object) -> None:
    """QUA-12: `backup.exclude`, a YAML list, accepts texts only."""
    content = _valid()
    content["backup"]["exclude"] = value  # type: ignore[index]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "app_config.yaml"
        path.write_text(yaml.safe_dump(content), encoding="utf-8")
        try:
            loaded = load_app_config(path, DEFINITION)
        except ConfigError:
            assert not (isinstance(value, list) and all(isinstance(v, str) for v in value))
            return
    assert loaded.defaults.backup.exclude == tuple(value)  # type: ignore[arg-type]
