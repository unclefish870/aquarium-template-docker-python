"""Builds `Settings` from YAML defaults and the overrides in their precedence (FMT-09, FMT-11).

The `Settings` dataclasses are the schema: their fields and types decide which keys app_config.yaml
must contain and which values a dotted key accepts.
"""

import dataclasses
import logging
import typing
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Annotated, Any, Literal, TypeAliasType, cast

from app.kernel.errors import ConfigError, SettingsError
from app.kernel.events import Event
from app.kernel.settings import AtLeast, Settings, Source
from app.platform.files import read_yaml

logger = logging.getLogger(__name__)

# Any (QUA-02): type hints are any typing construct (a class, `Literal[...]`, an alias), which the
# functions below inspect at runtime.

SCHEMA_VERSION = 1
_META_KEYS = frozenset({"schema_version", "user_overridable", "environment"})
_BOOLEANS = {"true": True, "false": False}


@dataclass(frozen=True, slots=True)
class AppConfig:
    """config/backend/app_config.yaml after validation.

    Attributes:
        defaults: Every setting with its default value.
        user_overridable: The keys users may change with `set` (FMT-07).
        environment: Environment variable per key that may override it (FMT-11).
    """

    defaults: Settings
    user_overridable: tuple[str, ...]
    environment: Mapping[str, str] = dataclasses.field(hash=False)


@dataclass(frozen=True, slots=True)
class ResolvedSettings:
    """The settings in effect and where each changeable value comes from."""

    settings: Settings
    sources: Mapping[str, Source] = dataclasses.field(hash=False)


def setting_keys() -> dict[str, Any]:
    """Returns every dotted key of a single value with its type, for example `log.level`.

    Mappings such as `external_paths` and lists such as `backup.exclude` are configured in YAML
    only and have no dotted keys.

    Returns:
        The type of every dotted key, for example `log.level` with its `Literal`.
    """
    return _leaf_keys(Settings, "")


def yaml_only_keys() -> tuple[str, ...]:
    """Returns the keys of mappings and lists, which only app_config.yaml sets.

    Returns:
        For example `external_paths`.
    """
    return tuple(_collection_keys(Settings, ""))


def load_app_config(path: Path) -> AppConfig:
    """Reads and validates app_config.yaml.

    Args:
        path: The file, config/backend/app_config.yaml.

    Returns:
        The defaults, the changeable keys and the environment variables.

    Raises:
        ConfigError: A key is missing, unknown or has a value of the wrong type, or a listed key
            does not exist.
    """
    raw = read_yaml(path)
    if raw["schema_version"] != SCHEMA_VERSION:
        raise ConfigError(
            "config_invalid", file=str(path), detail=f"schema_version {raw['schema_version']}"
        )
    values = {key: value for key, value in raw.items() if key not in _META_KEYS}
    defaults = cast("Settings", _convert(values, Settings, "", path))
    keys = setting_keys()
    overridable = raw.get("user_overridable")
    environment = raw.get("environment")
    if not isinstance(overridable, list) or not all(
        isinstance(key, str) and key in keys for key in overridable
    ):
        raise ConfigError(
            "config_invalid", file=str(path), detail="user_overridable must list known keys"
        )
    if not isinstance(environment, dict) or not all(
        key in keys and isinstance(name, str) for key, name in environment.items()
    ):
        raise ConfigError(
            "config_invalid", file=str(path), detail="environment must map known keys to names"
        )
    return AppConfig(defaults, tuple(overridable), environment)


def resolve(
    config: AppConfig,
    *,
    user: Mapping[str, str],
    environ: Mapping[str, str],
    arguments: Mapping[str, str],
) -> ResolvedSettings:
    """Applies the overrides to the defaults, later ones winning (FMT-11).

    Args:
        config: The validated app_config.yaml.
        user: Values from the user settings; only keys in `user_overridable` are applied.
        environ: The process environment; read for the keys listed in `environment`.
        arguments: Values from CLI arguments, for example `ui.language` from `--lang`.

    Returns:
        The settings in effect and the source of every changeable value.

    Raises:
        SettingsError: A value does not fit its key.
    """
    settings = config.defaults
    sources = dict.fromkeys(config.user_overridable, Source.DEFAULT)
    layers = (
        (
            Source.USER,
            {key: value for key, value in user.items() if key in config.user_overridable},
        ),
        (
            Source.ENVIRONMENT,
            {key: environ[name] for key, name in config.environment.items() if name in environ},
        ),
        (Source.ARGUMENT, arguments),
    )
    for source, values in layers:
        for key, text in values.items():
            settings = with_value(settings, key, parse_value(key, text))
            sources[key] = source
    return ResolvedSettings(settings, sources)


def parse_value(key: str, text: str) -> object:
    """Converts a value's text form, from `set`, XML or the environment, to the key's type.

    Args:
        key: The dotted key.
        text: The value as text.

    Returns:
        The value in the key's type.

    Raises:
        SettingsError: The key is unknown or the text is no valid value for it.
    """
    keys = setting_keys()
    if key not in keys:
        raise SettingsError("setting_unknown", key=key)
    hint = keys[key]
    if typing.get_origin(hint) is Literal:
        if text in typing.get_args(hint):
            return text
        raise SettingsError(
            "setting_invalid", key=key, value=text, allowed=", ".join(typing.get_args(hint))
        )
    if hint is bool:
        if text in _BOOLEANS:
            return _BOOLEANS[text]
        raise SettingsError("setting_invalid", key=key, value=text, allowed="true, false")
    if _base(hint) is int:
        minimum = _minimum(hint)
        if text.isascii() and text.isdecimal() and int(text) >= minimum:
            return int(text)
        allowed = ", ".join(str(n) for n in range(minimum, minimum + 3)) + ", …"
        raise SettingsError("setting_invalid", key=key, value=text, allowed=allowed)
    return text


def format_value(value: object) -> str:
    """Returns the text form of a value, the inverse of `parse_value`.

    Args:
        value: A value of a setting.

    Returns:
        Its text form, as `set` shows and stores it.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def get_value(settings: Settings, key: str) -> object:
    """Returns the value of a dotted key.

    Args:
        settings: The settings.
        key: The dotted key.

    Returns:
        The value.
    """
    value: object = settings
    for part in key.split("."):
        value = getattr(value, part)
    return value


def with_value(settings: Settings, key: str, value: object) -> Settings:
    """Returns a copy of the settings with one dotted key changed.

    Args:
        settings: The settings.
        key: The dotted key.
        value: The new value, already in the key's type.

    Returns:
        The changed copy.
    """
    return cast("Settings", _replace_path(settings, key.split("."), value))


def _replace_path(obj: Any, parts: list[str], value: object) -> Any:
    head, *rest = parts
    return replace(obj, **{head: _replace_path(getattr(obj, head), rest, value) if rest else value})


def _leaf_keys(cls: type, prefix: str) -> dict[str, Any]:
    keys: dict[str, Any] = {}
    for name, hint in typing.get_type_hints(cls, include_extras=True).items():
        target = _unalias(hint)
        if dataclasses.is_dataclass(target):
            keys.update(_leaf_keys(cast("type", target), f"{prefix}{name}."))
        elif typing.get_origin(target) not in {Mapping, tuple}:
            keys[f"{prefix}{name}"] = target
    return keys


def _collection_keys(cls: type, prefix: str) -> list[str]:
    keys: list[str] = []
    for name, hint in typing.get_type_hints(cls).items():
        target = _unalias(hint)
        if dataclasses.is_dataclass(target):
            keys += _collection_keys(cast("type", target), f"{prefix}{name}.")
        elif typing.get_origin(target) in {Mapping, tuple}:
            keys.append(f"{prefix}{name}")
    return keys


def _convert(value: object, hint: Any, key: str, path: Path) -> object:
    target = _unalias(hint)
    if typing.get_origin(target) is Annotated:
        converted = _convert(value, typing.get_args(target)[0], key, path)
        minimum = _minimum(target)
        if isinstance(converted, int) and converted < minimum:
            raise _invalid(path, key, f"must be at least {minimum}")
        return converted
    if dataclasses.is_dataclass(target):
        return _convert_dataclass(value, cast("type", target), key, path)
    if typing.get_origin(target) in {Mapping, tuple}:
        return _convert_collection(value, target, key, path)
    if typing.get_origin(target) is Literal:
        if value in typing.get_args(target):
            return value
        raise _invalid(path, key, f"must be one of {', '.join(map(str, typing.get_args(target)))}")
    if target is Path:
        if isinstance(value, str) and value.startswith("/"):
            return Path(value)
        raise _invalid(path, key, "must be an absolute path")
    if type(value) is not target:
        raise _invalid(path, key, f"must be of type {target.__name__}")
    return value


def _convert_collection(value: object, target: Any, key: str, path: Path) -> object:
    """A mapping such as `external_paths`, or a list such as `backup.exclude`, as a tuple."""
    if typing.get_origin(target) is Mapping:
        if not isinstance(value, dict):
            raise _invalid(path, key, "must be a mapping")
        item_type = typing.get_args(target)[1]
        return {
            name: _convert(item, item_type, f"{key}.{name}", path) for name, item in value.items()
        }
    if not isinstance(value, list):
        raise _invalid(path, key, "must be a list")
    item_type = typing.get_args(target)[0]
    return tuple(_convert(item, item_type, f"{key}[{i}]", path) for i, item in enumerate(value))


def _convert_dataclass(value: object, cls: type, key: str, path: Path) -> object:
    if not isinstance(value, dict):
        raise _invalid(path, key or "(top level)", "must be a mapping")
    hints = typing.get_type_hints(cls, include_extras=True)
    prefix = f"{key}." if key else ""
    unknown = sorted(value.keys() - hints.keys())
    missing = sorted(hints.keys() - value.keys())
    if unknown:
        raise _invalid(path, prefix + str(unknown[0]), "is unknown")
    if missing:
        raise _invalid(path, prefix + missing[0], "is missing")
    return cls(**{name: _convert(value[name], hints[name], prefix + name, path) for name in hints})


def _unalias(hint: Any) -> Any:
    return hint.__value__ if isinstance(hint, TypeAliasType) else hint


def _base(hint: Any) -> Any:
    """The type of a key without its `Annotated` limits."""
    target = _unalias(hint)
    return typing.get_args(target)[0] if typing.get_origin(target) is Annotated else target


def _minimum(hint: Any) -> int:
    """The smallest allowed value of a whole number; 0 without `AtLeast`."""
    target = _unalias(hint)
    limits = typing.get_args(target)[1:] if typing.get_origin(target) is Annotated else ()
    return max((limit.minimum for limit in limits if isinstance(limit, AtLeast)), default=0)


def _invalid(path: Path, key: str, detail: str) -> ConfigError:
    return ConfigError("config_key_invalid", file=str(path), key=key, detail=detail)


def valid_user_values(config: AppConfig, stored: Mapping[str, str]) -> dict[str, str]:
    """Returns the stored values that may apply; every other one is logged and ignored (FMT-09).

    A damaged or outdated settings file must not make the program unusable, so unknown keys, keys
    that are not changeable and invalid values are skipped with a warning.

    Args:
        config: The validated app_config.yaml.
        stored: The values from the user settings file.

    Returns:
        The values that may be applied.
    """
    valid: dict[str, str] = {}
    for key, text in stored.items():
        reason = _rejection(config, key, text)
        if reason is None:
            valid[key] = text
        else:
            logger.warning(Event.SETTINGS_KEY_IGNORED, extra={"key": key, "reason": reason})
    return valid


def _rejection(config: AppConfig, key: str, text: str) -> str | None:
    if key not in config.user_overridable:
        return "setting_not_changeable"
    try:
        parse_value(key, text)
    except SettingsError as error:
        return error.message_key
    return None
