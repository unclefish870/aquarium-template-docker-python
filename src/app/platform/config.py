"""Builds `Settings` from the defaults and the overrides in their precedence (FMT-09, FMT-11).

The `Settings` dataclasses are the schema: their fields and types decide which keys must have a
default. Each key has it in exactly one place: app_config.yaml, or the settings definition for the
settings users change (FMT-07), whose types, limits and choices must match the dataclasses.
"""

import dataclasses
import typing
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Annotated, Any, Literal, TypeAliasType, cast

from app.kernel.errors import ConfigError, SettingsError
from app.kernel.settings import AtLeast, Scope, Settings, Source
from app.platform.files import read_yaml
from app.platform.settings_definition import Definition, SettingDefinition

# Any (QUA-02): type hints are any typing construct (a class, `Literal[...]`, an alias), which the
# functions below inspect at runtime.

SCHEMA_VERSION = 1
_META_KEYS = frozenset({"schema_version"})


@dataclass(frozen=True, slots=True)
class AppConfig:
    """config/backend/app_config.yaml and the settings definition after validation.

    Attributes:
        defaults: Every setting with its default value.
        definition: The settings users change (FMT-07).
    """

    defaults: Settings
    definition: Definition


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


def load_app_config(path: Path, definition: Definition) -> AppConfig:
    """Reads and validates app_config.yaml together with the settings definition.

    Args:
        path: The file, config/backend/app_config.yaml.
        definition: The settings definition, which holds the defaults of the settings users change.

    Returns:
        The defaults and the definition.

    Raises:
        ConfigError: A key is missing, unknown, in both files, or has a value of the wrong type,
            or a defined setting does not match its field in `Settings`.
    """
    raw = read_yaml(path)
    if raw["schema_version"] != SCHEMA_VERSION:
        raise ConfigError(
            "config_invalid", file=str(path), detail=f"schema_version {raw['schema_version']}"
        )
    values = {key: value for key, value in raw.items() if key not in _META_KEYS}
    keys = setting_keys()
    for setting in definition.settings.values():
        _check_field(setting, keys)
        _put_default(values, setting, path)
    defaults = cast("Settings", _convert(values, Settings, "", path))
    return AppConfig(defaults, definition)


def resolve(
    config: AppConfig,
    *,
    stored: Mapping[str, str],
    environ: Mapping[str, str],
    arguments: Mapping[str, str],
) -> ResolvedSettings:
    """Applies the overrides to the defaults, later ones winning (FMT-11).

    Args:
        config: The validated configuration.
        stored: The values stored in scope `system`, already checked with `usable_values`.
        environ: The process environment; read for the settings that name a variable.
        arguments: Values from CLI arguments, for example `ui.language` from `--lang`.

    Returns:
        The settings in effect and the source of every defined setting.

    Raises:
        SettingsError: A value from the environment or an argument does not fit its key.
    """
    definition = config.definition
    settings = config.defaults
    sources = dict.fromkeys(definition.settings, Source.DEFAULT)
    variables = definition.environment()
    from_environment = {k: environ[name] for k, name in variables.items() if name in environ}
    layers = (
        (Source.SYSTEM, stored),
        (Source.ENVIRONMENT, from_environment),
        (Source.ARGUMENT, arguments),
    )
    for source, values in layers:
        for key, text in values.items():
            settings = with_value(settings, key, definition.get(key).parse(text))
            sources[key] = source
    return ResolvedSettings(settings, sources)


def format_value(value: object) -> str:
    """Returns the text form of a value, the inverse of `SettingDefinition.parse`.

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


def usable_values(
    definition: Definition, scope: Scope, stored: Mapping[str, str]
) -> dict[str, str]:
    """Returns the stored values that may apply; every other one is ignored (FMT-09).

    Stored values of another version or a damaged database must not make the program unusable,
    so unknown keys, keys that may not be stored in the scope and invalid values are skipped; the
    start check reports them once (`DjangoSettingsRepository.reconcile`).

    Args:
        definition: The settings definition.
        scope: The scope the values are stored in.
        stored: The stored values of one subject.

    Returns:
        The values that may be applied.
    """
    return {k: v for k, v in stored.items() if rejection(definition, scope, k, v) is None}


def rejection(definition: Definition, scope: str, key: str, text: str) -> str | None:
    """Why a stored value does not apply, as a message key; `None` if it does.

    Args:
        definition: The settings definition.
        scope: The scope it is stored in.
        key: Its key.
        text: Its value.
    """
    try:
        setting = definition.get(key)
        if scope not in setting.scopes:  # also an unknown scope
            return "setting_not_changeable"
        setting.parse(text)
    except SettingsError as error:
        return error.message_key
    return None


def _check_field(setting: SettingDefinition, keys: Mapping[str, Any]) -> None:
    """The defined setting matches its field in `Settings`: type, limits and choices."""
    key = setting.key
    if key not in keys:
        raise _defined(key, "has no field in Settings")
    hint = _unalias(keys[key])
    if typing.get_origin(hint) is Literal:
        if setting.type != "enum" or set(setting.choices) != set(typing.get_args(hint)):
            raise _defined(key, f"must be an enum of {', '.join(typing.get_args(hint))}")
    elif hint is bool:
        if setting.type != "bool":
            raise _defined(key, "must be a bool")
    elif _base(hint) is int:
        minimum = _minimum(hint)
        if setting.type != "int" or (setting.minimum or 0) < minimum:
            raise _defined(key, f"must be an int of at least {minimum}")
    elif hint is not str or setting.type != "string":
        raise _defined(key, "must be a string")


def _put_default(values: dict[str, Any], setting: SettingDefinition, path: Path) -> None:
    """Puts a defined default into the YAML values, where it must not be already."""
    *parents, name = setting.key.split(".")
    level = values
    for part in parents:
        level = level.setdefault(part, {})
        if not isinstance(level, dict):
            raise _invalid(path, setting.key, "must be a mapping")
    if name in level:
        raise _invalid(path, setting.key, "is in the settings definition; its default is there")
    level[name] = setting.parse(setting.default)


def _defined(key: str, detail: str) -> ConfigError:
    file = "config/settings/settings.xml"
    return ConfigError("config_key_invalid", file=file, key=key, detail=detail)
