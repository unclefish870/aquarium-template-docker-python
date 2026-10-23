"""Settings from YAML defaults and overrides (FMT-05, FMT-09, FMT-11)."""

import logging
import tempfile  # aquarium:block backup
from pathlib import Path

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ConfigError, SettingsError
from app.kernel.events import Event
from app.kernel.settings import Source
from app.platform import config
from app.platform.config import AppConfig, load_app_config, parse_value, resolve

ROOT = Path(__file__).resolve().parents[3]
SHIPPED = ROOT / "config" / "backend" / "app_config.yaml"


def _write(tmp_path: Path, content: dict[str, object]) -> Path:
    path = tmp_path / "app_config.yaml"
    path.write_text(yaml.safe_dump(content), encoding="utf-8")
    return path


def _valid() -> dict[str, object]:
    return yaml.safe_load(SHIPPED.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


@pytest.fixture
def shipped() -> AppConfig:
    return load_app_config(SHIPPED)


def test_the_shipped_configuration_loads(shipped: AppConfig) -> None:
    assert shipped.defaults.log.level == "info"
    assert shipped.defaults.ui.language == "en"
    assert set(shipped.user_overridable) == {
        "log.level",
        "log.files",
        "ui.language",
        "web.allowed_hosts",  # aquarium:block web
        "web.backup_key",  # aquarium:block web
    }
    assert shipped.environment == {
        "log.level": "LOG_LEVEL",
        "web.allowed_hosts": "WEB_ALLOWED_HOSTS",  # aquarium:block web
        "jobs.workers": "JOBS_WORKERS",  # aquarium:block parallel
        "jobs.executor": "JOBS_EXECUTOR",  # aquarium:block parallel
    }


def test_every_single_value_key_is_known() -> None:
    assert set(config.setting_keys()) == {
        "log.level",
        "log.files",
        "log.file_max_bytes",
        "log.file_count",
        "ui.language",
        "backup.keep.last",  # aquarium:block backup
        "backup.keep.daily",  # aquarium:block backup
        "backup.keep.weekly",  # aquarium:block backup
        "backup.keep.monthly",  # aquarium:block backup
        "backup.schedule.enabled",  # aquarium:block backup
        "backup.schedule.time",  # aquarium:block backup
        "backup.encrypt",  # aquarium:block backup-encryption
        "jobs.batch_size",  # aquarium:block jobs
        "jobs.workers",  # aquarium:block parallel
        "jobs.executor",  # aquarium:block parallel
        "protection.originals",  # aquarium:block data-protection
        "tools.timeout_seconds",  # aquarium:block tool-adapter
        "notifications.timeout_seconds",  # aquarium:block notifications
        "web.password_setup",  # aquarium:block web
        "web.allowed_hosts",  # aquarium:block web
        "web.recent_events",  # aquarium:block web
        "web.max_request_bytes",  # aquarium:block web
        "web.backup_key",  # aquarium:block web
    }


@pytest.mark.parametrize(
    ("change", "detail"),
    [
        (lambda c: c["log"].pop("files"), "log.files is missing"),
        (lambda c: c["log"].update(colour=True), "log.colour is unknown"),
        (lambda c: c["log"].update(level="loud"), "log.level must be one of"),
        (lambda c: c["log"].update(files="yes"), "log.files must be of type bool"),
        (lambda c: c["log"].update(file_count=True), "log.file_count must be of type int"),
        (lambda c: c["log"].update(file_max_bytes=0), "log.file_max_bytes must be at least 1"),
        (lambda c: c["log"].update(file_count=-1), "log.file_count must be at least 0"),
        # aquarium:begin block jobs
        (lambda c: c["jobs"].update(batch_size=0), "jobs.batch_size must be at least 1"),
        # aquarium:end block jobs
        # aquarium:begin block backup
        (lambda c: c["backup"]["keep"].update(last=-2), "backup.keep.last must be at least 0"),
        (lambda c: c["backup"].update(exclude="logs"), "backup.exclude must be a list"),
        # aquarium:end block backup
        (lambda c: c.update(ui="en"), "ui must be a mapping"),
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
        load_app_config(_write(tmp_path, content))
    params = raised.value.params
    assert raised.value.message_key == "config_key_invalid"
    assert f"{params['key']} {params['detail']}".startswith(detail)


@pytest.mark.parametrize(
    "change",
    [
        lambda c: c.update(schema_version=2),
        lambda c: c.update(user_overridable=["log.colour"]),
        lambda c: c.update(user_overridable="log.level"),
        lambda c: c.update(environment={"log.colour": "X"}),
        lambda c: c.update(environment={"log.level": 1}),
        lambda c: c.update(environment=[]),
    ],
)
def test_wrong_lists_stop_the_start(tmp_path: Path, change: object) -> None:
    content = _valid()
    change(content)  # type: ignore[operator]
    with pytest.raises(ConfigError) as raised:
        load_app_config(_write(tmp_path, content))
    assert raised.value.message_key == "config_invalid"


def test_external_paths_are_read(tmp_path: Path) -> None:
    content = _valid()
    content["external_paths"] = {
        "photos": {"path": "/media/photos", "read_only": True, "purpose": "photos"}
    }
    photos = load_app_config(_write(tmp_path, content)).defaults.external_paths["photos"]
    assert (photos.path, photos.read_only, photos.purpose) == (
        Path("/media/photos"),
        True,
        "photos",
    )


def test_later_sources_win(shipped: AppConfig) -> None:
    resolved = resolve(
        shipped,
        user={"log.level": "debug", "ui.language": "de", "log.files": "true"},
        environ={"LOG_LEVEL": "error"},
        arguments={"ui.language": "en"},
    )
    assert resolved.settings.log.level == "error"
    assert resolved.settings.ui.language == "en"
    assert resolved.settings.log.files is True
    assert dict(resolved.sources) == {
        "log.level": Source.ENVIRONMENT,
        "ui.language": Source.ARGUMENT,
        "log.files": Source.USER,
        "web.allowed_hosts": Source.DEFAULT,  # aquarium:block web
        "web.backup_key": Source.DEFAULT,  # aquarium:block web
    }


def test_without_overrides_the_defaults_apply(shipped: AppConfig) -> None:
    resolved = resolve(shipped, user={}, environ={}, arguments={})
    assert resolved.settings == shipped.defaults
    assert set(resolved.sources.values()) == {Source.DEFAULT}


def test_user_values_of_other_keys_are_not_applied(shipped: AppConfig) -> None:
    resolved = resolve(shipped, user={"log.file_count": "9"}, environ={}, arguments={})
    assert resolved.settings.log.file_count == shipped.defaults.log.file_count


def test_an_invalid_environment_value_stops_the_start(shipped: AppConfig) -> None:
    with pytest.raises(SettingsError) as raised:
        resolve(shipped, user={}, environ={"LOG_LEVEL": "loud"}, arguments={})
    assert raised.value.params["key"] == "log.level"


@pytest.mark.parametrize(
    ("key", "text", "value"),
    [
        ("log.level", "debug", "debug"),
        ("log.files", "true", True),
        ("log.files", "false", False),
        ("log.file_count", "0", 0),
        ("log.file_count", "12", 12),
        ("ui.language", "de", "de"),
    ],
)
def test_text_values_are_converted(key: str, text: str, value: object) -> None:
    assert parse_value(key, text) == value
    assert config.format_value(value) == text


@pytest.mark.parametrize(
    ("key", "text", "message"),
    [
        ("log.level", "DEBUG", "setting_invalid"),
        ("log.files", "yes", "setting_invalid"),
        ("log.file_count", "-1", "setting_invalid"),
        ("log.file_count", "٣", "setting_invalid"),
        ("ui.language", "fr", "setting_invalid"),
        ("log.colour", "red", "setting_unknown"),
    ],
)
def test_invalid_text_values_are_rejected(key: str, text: str, message: str) -> None:
    with pytest.raises(SettingsError) as raised:
        parse_value(key, text)
    assert raised.value.message_key == message


@given(st.text())
def test_any_text_is_parsed_or_rejected_cleanly(text: str) -> None:
    for key in config.setting_keys():
        try:
            value = parse_value(key, text)
        except SettingsError:
            continue
        assert parse_value(key, config.format_value(value)) == value


def test_invalid_stored_values_are_skipped_with_a_warning(
    shipped: AppConfig, events: pytest.LogCaptureFixture
) -> None:
    stored = {"log.level": "debug", "log.files": "maybe", "log.file_count": "3", "unknown": "x"}
    assert config.valid_user_values(shipped, stored) == {"log.level": "debug"}
    ignored = {
        vars(record)["key"]: vars(record)["reason"]
        for record in events.records
        if record.msg is Event.SETTINGS_KEY_IGNORED
    }
    assert ignored == {
        "log.files": "setting_invalid",
        "log.file_count": "setting_not_changeable",
        "unknown": "setting_not_changeable",
    }
    assert {record.levelno for record in events.records} == {logging.WARNING}


def test_values_are_read_and_replaced_by_dotted_key(shipped: AppConfig) -> None:
    changed = config.with_value(shipped.defaults, "log.level", "debug")
    assert config.get_value(changed, "log.level") == "debug"
    assert config.get_value(changed, "ui.language") == "en"
    assert config.get_value(shipped.defaults, "log.level") == "info"


# aquarium:begin block backup
@given(st.lists(st.text(max_size=6) | st.integers() | st.none(), max_size=4) | st.text(max_size=4))
def test_a_yaml_list_of_texts_loads_or_is_refused(value: object) -> None:
    """QUA-12: `backup.exclude`, a YAML list, accepts texts only."""
    content = _valid()
    content["backup"]["exclude"] = value  # type: ignore[index]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "app_config.yaml"
        path.write_text(yaml.safe_dump(content), encoding="utf-8")
        try:
            loaded = load_app_config(path)
        except ConfigError:
            assert not (isinstance(value, list) and all(isinstance(v, str) for v in value))
            return
    assert loaded.defaults.backup.exclude == tuple(value)  # type: ignore[arg-type]


# aquarium:end block backup
