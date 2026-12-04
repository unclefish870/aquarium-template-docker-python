"""Settings from the defaults in YAML and the definition, and overrides (FMT-05, FMT-09, FMT-11)."""

import dataclasses
import tempfile
from dataclasses import dataclass
from pathlib import Path

# Any (QUA-02): setting definitions built from keyword arguments.
from typing import Annotated, Any

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from app.bootstrap import MODULE_SETTINGS
from app.kernel.errors import ConfigError, SettingsError
from app.kernel.settings import AtLeast, AtMost, Source
from app.platform import config
from app.platform.config import AppConfig, load_app_config, resolve
from app.platform.settings_definition import Definition, SettingDefinition
from conftest import shipped_definition

ROOT = Path(__file__).resolve().parents[3]
SHIPPED = ROOT / "config" / "backend" / "app_config.yaml"
DEFINITION = shipped_definition()


def _write(tmp_path: Path, content: dict[str, object]) -> Path:
    path = tmp_path / "app_config.yaml"
    path.write_text(yaml.safe_dump(content), encoding="utf-8")
    return path


def _valid() -> dict[str, object]:
    return yaml.safe_load(SHIPPED.read_text(encoding="utf-8"))  # type: ignore[no-any-return]  # YAML as it was read


def _changed(name: str, /, **fields: object) -> Definition:
    """The shipped definition with one setting changed."""
    settings = dict(DEFINITION.settings)
    settings[name] = dataclasses.replace(settings[name], **fields)  # type: ignore[arg-type]  # keyword arguments from a dict
    return dataclasses.replace(DEFINITION, settings=settings)


@pytest.fixture
def shipped() -> AppConfig:
    return load_app_config(SHIPPED, DEFINITION, MODULE_SETTINGS)


def test_the_shipped_configuration_loads(shipped: AppConfig) -> None:
    assert shipped.defaults.log.level == "info"
    assert shipped.defaults.ui.language == "en"
    assert shipped.defaults.ui.theme == "system"
    assert shipped.definition.environment() == {
        "log.level": "LOG_LEVEL",
        "web.allowed_hosts": "WEB_ALLOWED_HOSTS",
        "web.trusted_proxies": "WEB_TRUSTED_PROXIES",
        "web.base_path": "WEB_BASE_PATH",
        "jobs.executor": "JOBS_EXECUTOR",
        "jobs.max_parallel": "JOBS_MAX_PARALLEL",
        "web.max_workers": "WEB_MAX_WORKERS",
        "external_db.host": "DB_HOST",  # aquarium:block external-db
        "external_db.port": "DB_PORT",  # aquarium:block external-db
        "external_db.name": "DB_NAME",  # aquarium:block external-db
        "external_db.user": "DB_USER",  # aquarium:block external-db
        "external_db.dialect": "DB_DIALECT",  # aquarium:block external-db
        "external_db.migrate": "DB_MIGRATE",  # aquarium:block external-db
    }


def test_every_key_of_a_single_value_or_a_list_is_known() -> None:
    assert set(config.setting_keys()) == {
        "log.level",
        "log.files",
        "log.file_max_bytes",
        "log.file_count",
        "log.events_keep_days",
        "log.audit_keep_days",
        "log.events_keep_max",
        "log.audit_keep_max",
        "ui.language",
        "ui.theme",
        "ui.sounds",  # aquarium:block feedback
        "ui.speech",  # aquarium:block feedback
        "ui.notifications",  # aquarium:block feedback
        "backup.keep",
        "backup.exclude",
        "backup.signature",
        "backup.encrypt",  # aquarium:block backup-encryption
        "jobs.shutdown_grace",
        "jobs.keep_days",
        "jobs.keep_max",
        "jobs.output_keep_days",
        "jobs.executor",
        "jobs.max_parallel",
        "cache.files_max_mb",
        "transfer.max_upload_gb",
        "transfer.chunk_mb",
        "transfer.unfinished_hours",
        "config.reserve_mb",
        "data.reserve_mb",
        "protection.originals",
        "tools.timeout_seconds",
        "notifications.events",
        "notifications.timeout_seconds",
        "external_db.host",  # aquarium:block external-db
        "external_db.port",  # aquarium:block external-db
        "external_db.name",  # aquarium:block external-db
        "external_db.user",  # aquarium:block external-db
        "external_db.dialect",  # aquarium:block external-db
        "external_db.migrate",  # aquarium:block external-db
        "external_db.pool_size",  # aquarium:block external-db
        "external_db.max_overflow",  # aquarium:block external-db
        "web.password_setup",
        "web.allowed_hosts",
        "web.trusted_proxies",
        "web.base_path",
        "web.max_request_bytes",
        "web.backup_key",
        "web.max_workers",
        "web.two_factor_admins",  # aquarium:block two-factor
        # aquarium:begin block external-access
        "mcp.schedule_changes",
        "mcp.client_ids",
        "mcp.open_registration",
        # aquarium:end block external-access
    }


@pytest.mark.parametrize(
    ("change", "detail"),
    [
        (lambda c: c["log"].pop("file_count"), "log.file_count is missing"),
        (lambda c: c["log"].update(color=True), "log.color is unknown"),
        (lambda c: c["log"].update(file_count=True), "log.file_count must be of type int"),
        (lambda c: c["log"].update(file_max_bytes=0), "log.file_max_bytes must be at least 1"),
        (lambda c: c["log"].update(file_count=-1), "log.file_count must be at least 0"),
        (lambda c: c["jobs"].update(shutdown_grace=0), "jobs.shutdown_grace must be at least 1"),
        (lambda c: c["backup"].update(keep=1), "backup.keep must be at least 2"),
        (lambda c: c["backup"].update(exclude="logs"), "backup.exclude must be a list"),
        (lambda c: c.update(cache=5), "cache must be a mapping"),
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
    change(content)  # type: ignore[operator]  # a parametrized function
    with pytest.raises(ConfigError) as raised:
        load_app_config(_write(tmp_path, content), DEFINITION, MODULE_SETTINGS)
    params = raised.value.params
    assert raised.value.message_key == "config_key_invalid"
    assert f"{params['key']} {params['detail']}".startswith(detail)


def test_another_schema_version_stops_the_start(tmp_path: Path) -> None:
    content = _valid()
    content["schema_version"] = 2
    with pytest.raises(ConfigError) as raised:
        load_app_config(_write(tmp_path, content), DEFINITION, MODULE_SETTINGS)
    assert raised.value.message_key == "config_invalid"


@pytest.mark.parametrize(
    ("key", "fields", "detail"),
    [
        (
            "log.level",
            {"key": "log.color"},
            "has no field in Settings or the settings of its module",
        ),
        ("ui.theme", {"choices": ("system", "blue")}, "must be an enum of system, light, dark"),
        ("log.files", {"type": "string"}, "must be a bool"),
        ("web.allowed_hosts", {"type": "bool"}, "must be a string"),
    ],
)
def test_a_definition_that_does_not_match_settings_stops_the_start(
    key: str, fields: dict[str, object], detail: str
) -> None:
    definition = _changed(key, **fields)
    with pytest.raises(ConfigError) as raised:
        load_app_config(SHIPPED, definition, MODULE_SETTINGS)
    assert raised.value.params["detail"] == detail
    assert raised.value.params["file"] == "config/settings/settings.xml"


def test_external_paths_are_read(tmp_path: Path) -> None:
    content = _valid()
    content["external_paths"] = {
        "photos": {"path": "/media/photos", "read_only": True, "purpose": "photos"}
    }
    loaded = load_app_config(_write(tmp_path, content), DEFINITION, MODULE_SETTINGS)
    photos = loaded.defaults.external_paths["photos"]
    assert (photos.path, photos.read_only, photos.purpose) == (
        Path("/media/photos"),
        True,
        "photos",
    )


# aquarium:begin block external-connections
def test_connection_needs_allow_optional_multiple_and_check_its_type(tmp_path: Path) -> None:
    from app.modules.connections import ConnectionsSettings  # noqa: PLC0415 - the block's module, only in its marked test

    content = _valid()
    content["connections"]["needs"] = {  # type: ignore[index]  # the YAML as it was loaded
        "ha": {"purpose": "lights", "auth": ["bearer"], "probe": "api/"},
        "weather": {"purpose": "weather stations", "auth": ["none"], "probe": "", "multiple": True},
    }
    loaded = load_app_config(_write(tmp_path, content), DEFINITION, MODULE_SETTINGS)
    needs = loaded.defaults.modules.of(ConnectionsSettings).needs
    assert needs["ha"].multiple is False
    assert needs["weather"].multiple is True
    content["connections"]["needs"]["weather"]["multiple"] = "yes"  # type: ignore[index]  # the YAML as it was loaded
    with pytest.raises(ConfigError) as raised:
        load_app_config(_write(tmp_path, content), DEFINITION, MODULE_SETTINGS)
    assert raised.value.params["key"] == "connections.needs.weather.multiple"


# aquarium:end block external-connections


def test_later_sources_win(shipped: AppConfig) -> None:
    resolved = resolve(
        shipped,
        stored={"log.level": "debug", "ui.theme": "dark", "log.files": "true"},
        environ={"LOG_LEVEL": "error"},
        arguments={"ui.theme": "light"},
    )
    assert resolved.settings.log.level == "error"
    assert resolved.settings.ui.theme == "light"
    assert resolved.settings.log.files is True
    assert {k: v for k, v in resolved.sources.items() if v is not Source.DEFAULT} == {
        "log.level": Source.ENVIRONMENT,
        "ui.theme": Source.ARGUMENT,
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


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (True, "true"),
        (False, "false"),
        (12, "12"),
        (0.75, "0.75"),
        (1.0, "1"),
        (1e-05, "0.00001"),
        (("jpg", "png"), "jpg,png"),
        ((), ""),
    ],
)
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
    content["backup"]["exclude"] = value  # type: ignore[index]  # the YAML as it was loaded
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "app_config.yaml"
        path.write_text(yaml.safe_dump(content), encoding="utf-8")
        try:
            loaded = load_app_config(path, DEFINITION, MODULE_SETTINGS)
        except ConfigError:
            assert not (isinstance(value, list) and all(isinstance(v, str) for v in value))
            return
    assert loaded.defaults.backup.exclude == tuple(value)  # type: ignore[arg-type]  # the case's list of strings


@dataclass(frozen=True, slots=True)
class DemoSettings:
    """A module's settings: two limits users change, a list developers set."""

    low: Annotated[float, AtLeast(0.0), AtMost(10.0)]
    high: float
    tags: tuple[str, ...]

    def check(self) -> None:
        if self.low > self.high:
            raise SettingsError("demo_low_above_high", low=self.low, high=self.high)


MODULES = {**MODULE_SETTINGS, "demo": DemoSettings}


def _number(key: str, default: str, **more: Any) -> SettingDefinition:
    label = f"settings.label.{key}"
    return SettingDefinition(
        key, "demo", "float", default, ("system",), "admin", label, label, "number", False, **more
    )


def _demo(**low: Any) -> Definition:
    """The shipped definition with the group `demo`: `demo.low` and `demo.high`."""
    settings = {
        **DEFINITION.settings,
        "demo.low": dataclasses.replace(
            _number("demo.low", "1", minimum=0.0, maximum=10.0, step=0.5), **low
        ),
        "demo.high": _number("demo.high", "5"),
    }
    return dataclasses.replace(DEFINITION, settings=settings)


def _with_demo(tmp_path: Path, section: object, definition: Definition | None = None) -> AppConfig:
    content = _valid()
    content["demo"] = section
    return load_app_config(_write(tmp_path, content), definition or _demo(), MODULES)


def test_a_module_brings_its_settings_in_its_own_section(tmp_path: Path) -> None:
    loaded = _with_demo(tmp_path, {"tags": ["a"]})
    demo = loaded.defaults.modules.of(DemoSettings)
    assert demo == DemoSettings(1.0, 5.0, ("a",))
    assert config.get_value(loaded.defaults, "demo.low") == 1.0
    changed = config.with_value(loaded.defaults, "demo.high", 7.5)
    assert changed.modules.of(DemoSettings).high == 7.5
    assert changed.log == loaded.defaults.log
    assert {"demo.low", "demo.high", "demo.tags"} <= set(config.setting_keys(MODULES))
    assert "example.extensions" in config.setting_keys(MODULE_SETTINGS)  # aquarium:block example


@pytest.mark.parametrize(
    ("section", "detail"),
    [
        (None, "demo.tags is missing"),
        ({"tags": ["a"], "color": 1}, "demo.color is unknown"),
        ({"tags": "a"}, "demo.tags must be a list"),
        ({"tags": [], "low": 2}, "demo.low is in the settings definition"),
    ],
)
def test_a_module_section_is_checked_like_the_others(
    tmp_path: Path, section: object, detail: str
) -> None:
    with pytest.raises(ConfigError) as raised:
        _with_demo(tmp_path, {} if section is None else section)
    params = raised.value.params
    assert f"{params['key']} {params['detail']}".startswith(detail)


def test_a_module_may_not_take_the_name_of_a_section_of_the_program() -> None:
    with pytest.raises(ConfigError) as raised:
        load_app_config(SHIPPED, DEFINITION, {**MODULE_SETTINGS, "log": DemoSettings})
    assert raised.value.params["key"] == "log"


@pytest.mark.parametrize(
    ("change", "detail"),
    [
        ({"type": "int"}, "must be a float"),
        ({"minimum": -1.0}, "must be a float of at least 0.0"),
        ({"maximum": None}, "must be a float of at most 10.0"),
        ({"multiple": True}, "holds a list, but its field is no tuple"),
    ],
)
def test_a_module_setting_matches_its_field(
    tmp_path: Path, change: dict[str, object], detail: str
) -> None:
    with pytest.raises(ConfigError) as raised:
        _with_demo(tmp_path, {"tags": []}, _demo(**change))
    assert raised.value.params["detail"] == detail


def test_defaults_of_a_module_that_do_not_fit_together_stop_the_start(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as raised:
        _with_demo(tmp_path, {"tags": []}, _demo(default="6"))
    assert raised.value.params["key"] == "demo"
    assert "demo_low_above_high" in str(raised.value.params["detail"])


def test_values_of_a_module_that_do_not_fit_together_are_refused_or_ignored(
    tmp_path: Path,
) -> None:
    loaded = _with_demo(tmp_path, {"tags": []})
    config.check_together(loaded, {"demo.low": "4.5", "demo.high": "5"})
    with pytest.raises(SettingsError) as raised:
        config.check_together(loaded, {"demo.low": "6", "demo.high": "5"})
    assert raised.value.message_key == "demo_low_above_high"
    # Stored ones are ignored, as an invalid value is (FMT-09), and named for the start check.
    stored = {"demo.low": "6", "log.level": "debug"}
    assert config.misfitting_modules(loaded, stored) == ("demo",)
    resolved = resolve(loaded, stored=stored, environ={}, arguments={})
    assert resolved.settings.modules.of(DemoSettings).low == 1.0
    assert resolved.settings.log.level == "debug"
