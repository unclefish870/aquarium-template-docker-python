"""Builds `Settings` from the defaults and the overrides in their precedence (FMT-09, FMT-11).

The `Settings` dataclasses are the schema: their fields and types decide which keys must have a
default. Each key has it in exactly one place: app_config.yaml, or the settings definition for the
settings users change (FMT-07), whose types, limits and choices must match the dataclasses.

A module's settings are its own dataclass, registered by name in bootstrap.py (`MODULE_SETTINGS`):
its section in app_config.yaml and its keys `<module>.<name>` in the definition are checked the
same way, and `Settings.modules` holds the result.
"""

import dataclasses
import re
import typing
from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal, TypeAliasType, cast

from app.kernel.errors import ConfigError, SettingsError
from app.kernel.settings import AtLeast, AtMost, ModuleSettings, Scope, Settings, Source
from app.platform.files import read_yaml
from app.platform.settings_definition import Definition, Number, SettingDefinition

# Any (QUA-02): type hints are any typing construct (a class, `Literal[...]`, an alias), which the
# functions below inspect at runtime, and parsed YAML holds whatever its author wrote until checked.

SCHEMA_VERSION = 1
_META_KEYS = frozenset({"schema_version"})
_MODULE_NAME = re.compile(r"[a-z][a-z0-9_]*")

type ModuleTypes = Mapping[str, type]
"""The settings dataclass of every module that has settings, by module name."""


@dataclass(frozen=True, slots=True)
class AppConfig:
    """config/backend/app_config.yaml and the settings definition after validation.

    Attributes:
        defaults: Every setting with its default value.
        definition: The settings users change (FMT-07).
        modules: The settings dataclass of every module that has settings, by module name.
    """

    defaults: Settings
    definition: Definition
    modules: ModuleTypes = dataclasses.field(default_factory=dict, hash=False)


@dataclass(frozen=True, slots=True)
class ResolvedSettings:
    """The settings in effect and where each changeable value comes from."""

    settings: Settings
    sources: Mapping[str, Source] = dataclasses.field(hash=False)


def setting_keys(modules: ModuleTypes | None = None) -> dict[str, Any]:
    """Returns every dotted key of a single value or a list with its type, e.g. `log.level`.

    Mappings such as `external_paths` are configured in YAML only and have no dotted keys.

    Args:
        modules: The settings dataclasses of the modules, whose keys are `<module>.<name>`.

    Returns:
        The type of every dotted key, for example `log.level` with its `Literal`.
    """
    keys = _leaf_keys(Settings, "")
    for name, kind in (modules or {}).items():
        keys.update(_leaf_keys(kind, f"{name}."))
    return keys


def yaml_only_keys(modules: ModuleTypes | None = None) -> tuple[str, ...]:
    """Returns the keys of mappings, which only app_config.yaml sets.

    Args:
        modules: The settings dataclasses of the modules.

    Returns:
        For example `external_paths`.
    """
    found = _collection_keys(Settings, "")
    for name, kind in (modules or {}).items():
        found += _collection_keys(kind, f"{name}.")
    return tuple(found)


def load_app_config(
    path: Path, definition: Definition, modules: ModuleTypes | None = None
) -> AppConfig:
    """Reads and validates app_config.yaml together with the settings definition.

    Args:
        path: The file, config/backend/app_config.yaml.
        definition: The settings definition, which holds the defaults of the settings users change.
        modules: The settings dataclass of every module that has settings, by module name; its
            section in app_config.yaml and its group in the definition have that name.

    Returns:
        The defaults and the definition.

    Raises:
        ConfigError: A key is missing, unknown, in both files, or has a value of the wrong type,
            a defined setting does not match its field, a module has the name of a section of
            the program, or the defaults of a module do not fit together (its `check`).
    """
    modules = dict(modules or {})
    raw = read_yaml(path)
    if raw["schema_version"] != SCHEMA_VERSION:
        raise ConfigError(
            "config_invalid", file=str(path), detail=f"schema_version {raw['schema_version']}"
        )
    _check_module_names(modules, path)
    values = {key: value for key, value in raw.items() if key not in _META_KEYS}
    keys = setting_keys(modules)
    for setting in definition.settings.values():
        _check_field(setting, keys)
        _put_default(values, setting, path)
    defaults = _convert_settings(values, modules, path)
    for name, problem in _misfits(defaults):
        raise _invalid(path, name, f"does not fit together: {problem.message_key}")
    return AppConfig(defaults, definition, modules)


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
        SettingsError: A value from the environment or an argument does not fit its key, or the
            values of a module do not fit together with them (its `check`).
    """
    definition = config.definition
    sources = dict.fromkeys(definition.settings, Source.DEFAULT)
    # Stored values of a module that do not fit together are ignored, as an invalid one is
    # (FMT-09); the start check reports them (`DjangoSettingsRepository.reconcile`).
    ignored = set(misfitting_modules(config, stored))
    usable = {k: v for k, v in stored.items() if k.split(".", 1)[0] not in ignored}
    variables = definition.environment()
    from_environment = {k: environ[name] for k, name in variables.items() if name in environ}
    layers = (
        (Source.SYSTEM, usable),
        (Source.ENVIRONMENT, from_environment),
        (Source.ARGUMENT, arguments),
    )
    settings = config.defaults
    for source, values in layers:
        for key, text in values.items():
            settings = with_value(settings, key, definition.get(key).parse(text))
            sources[key] = source
    for _, problem in _misfits(settings):
        raise problem
    return ResolvedSettings(settings, sources)


def misfitting_modules(config: AppConfig, values: Mapping[str, str]) -> tuple[str, ...]:
    """The modules whose values do not fit together once these values apply (their `check`).

    Args:
        config: The validated configuration.
        values: Valid values by key, for example those stored in scope `system`.

    Returns:
        The names of the modules whose `check` refuses them.
    """
    return tuple(name for name, _ in _misfits(_applied(config, values)))


def refusals(config: AppConfig, values: Mapping[str, str]) -> tuple[tuple[str, SettingsError], ...]:
    """Every module whose `check` refuses these values, with the refusal, as an import asks.

    Args:
        config: The validated configuration.
        values: The values in effect for a subject by key, in text form.
    """
    return tuple(_misfits(_applied(config, values)))


def check_together(config: AppConfig, values: Mapping[str, str]) -> None:
    """Refuses values that do not fit together, as `set` asks before it stores one.

    Args:
        config: The validated configuration.
        values: The values in effect for a subject by key, with the new one, in text form.

    Raises:
        SettingsError: A module's `check` refuses them; its message says why.
    """
    for _, problem in _misfits(_applied(config, values)):
        raise problem


def _applied(config: AppConfig, values: Mapping[str, str]) -> Settings:
    """The defaults with valid values in text form applied."""
    settings = config.defaults
    for key, text in values.items():
        settings = with_value(settings, key, config.definition.get(key).parse(text))
    return settings


def _misfits(settings: Settings) -> list[tuple[str, SettingsError]]:
    """Every module whose `check` refuses its values, with the refusal."""
    found: list[tuple[str, SettingsError]] = []
    for name, values in settings.modules.by_name.items():
        check = getattr(values, "check", None)
        if check is None:
            continue
        try:
            check()
        except SettingsError as problem:
            found.append((name, problem))
    return found


def format_value(value: object) -> str:
    """Returns the text form of a value, the inverse of `SettingDefinition.parse`.

    A list is its entries separated by commas; a decimal number has no exponent and no trailing
    zeros, so that 1.0 is `1`.

    Args:
        value: A value of a setting.

    Returns:
        Its text form, as `set` shows and stores it.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, tuple):
        return ",".join(map(format_value, value))
    if isinstance(value, float):
        return format(Decimal(repr(value)).normalize(), "f")
    return str(value)


def get_value(settings: Settings, key: str) -> object:
    """Returns the value of a dotted key, also `<module>.<name>` of a module.

    Args:
        settings: The settings.
        key: The dotted key.

    Returns:
        The value.
    """
    head, *rest = key.split(".")
    modules = settings.modules.by_name
    value: object = modules[head] if head in modules else getattr(settings, head)
    for part in rest:
        value = getattr(value, part)
    return value


def with_value(settings: Settings, key: str, value: object) -> Settings:
    """Returns a copy of the settings with one dotted key changed.

    Args:
        settings: The settings.
        key: The dotted key, also `<module>.<name>` of a module.
        value: The new value, already in the key's type.

    Returns:
        The changed copy.
    """
    head, *rest = key.split(".")
    modules = settings.modules.by_name
    if head in modules and rest:
        changed = {**modules, head: _replace_path(modules[head], rest, value)}
        return replace(settings, modules=ModuleSettings(changed))
    return cast("Settings", _replace_path(settings, key.split("."), value))


def _replace_path(obj: Any, parts: list[str], value: object) -> Any:
    head, *rest = parts
    return replace(obj, **{head: _replace_path(getattr(obj, head), rest, value) if rest else value})


def _check_module_names(modules: ModuleTypes, path: Path) -> None:
    """A module's name is a name, and no section of the program has it."""
    sections = {field.name for field in dataclasses.fields(Settings)}
    for name, kind in modules.items():
        if not _MODULE_NAME.fullmatch(name) or name in sections:
            raise _invalid(path, name, "is a module name that is no name or a program section")
        if not dataclasses.is_dataclass(kind):
            raise _invalid(path, name, "has module settings that are no dataclass")


def _convert_settings(values: dict[str, Any], modules: ModuleTypes, path: Path) -> Settings:
    """The program's sections and, under `modules`, the section of every module."""
    sections = {name: values.pop(name, {}) for name in modules}
    hints = typing.get_type_hints(Settings, include_extras=True)
    del hints["modules"]
    fields = _convert_fields(values, hints, "", path)
    by_name = {
        name: _convert_dataclass(sections[name], kind, name, path) for name, kind in modules.items()
    }
    return Settings(**cast("Any", fields), modules=ModuleSettings(by_name))


def _leaf_keys(cls: type, prefix: str) -> dict[str, Any]:
    keys: dict[str, Any] = {}
    for name, hint in typing.get_type_hints(cls, include_extras=True).items():
        target = _unalias(hint)
        if target is ModuleSettings:
            continue
        if dataclasses.is_dataclass(target):
            keys.update(_leaf_keys(cast("type", target), f"{prefix}{name}."))
        elif typing.get_origin(target) is not Mapping:
            keys[f"{prefix}{name}"] = target
    return keys


def _collection_keys(cls: type, prefix: str) -> list[str]:
    keys: list[str] = []
    for name, hint in typing.get_type_hints(cls).items():
        target = _unalias(hint)
        if target is ModuleSettings:
            continue
        if dataclasses.is_dataclass(target):
            keys += _collection_keys(cast("type", target), f"{prefix}{name}.")
        elif typing.get_origin(target) is Mapping:
            keys.append(f"{prefix}{name}")
    return keys


def _check_limits(value: object, hint: Any, key: str, path: Path) -> None:
    """A number lies within the limits of its field (`AtLeast`, `AtMost`)."""
    minimum, maximum = _limits(hint)
    if not isinstance(value, int | float):
        return
    if minimum is not None and value < minimum:
        raise _invalid(path, key, f"must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise _invalid(path, key, f"must be at most {maximum}")


def _convert(value: object, hint: Any, key: str, path: Path) -> object:  # noqa: PLR0911 - one return per kind of type
    target = _unalias(hint)
    if typing.get_origin(target) is Annotated:
        converted = _convert(value, typing.get_args(target)[0], key, path)
        _check_limits(converted, target, key, path)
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
    if target is float and type(value) is int:  # YAML writes 1.0 as 1 too
        return float(value)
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
    hints = typing.get_type_hints(cls, include_extras=True)
    defaults = {
        f.name: f.default for f in dataclasses.fields(cls) if f.default is not dataclasses.MISSING
    }
    return cls(**_convert_fields(value, hints, key, path, defaults))


def _convert_fields(
    value: object,
    hints: Mapping[str, Any],
    key: str,
    path: Path,
    defaults: Mapping[str, object] | None = None,
) -> dict[str, object]:
    if not isinstance(value, dict):
        raise _invalid(path, key or "(top level)", "must be a mapping")
    prefix = f"{key}." if key else ""
    optional = {} if defaults is None else defaults
    unknown = sorted(value.keys() - hints.keys())
    missing = sorted(hints.keys() - value.keys() - optional.keys())
    if unknown:
        raise _invalid(path, prefix + str(unknown[0]), "is unknown")
    if missing:
        raise _invalid(path, prefix + missing[0], "is missing")
    return {
        name: _convert(value[name], hints[name], prefix + name, path)
        if name in value
        else optional[name]
        for name in hints
    }


def _unalias(hint: Any) -> Any:
    return hint.__value__ if isinstance(hint, TypeAliasType) else hint


def _base(hint: Any) -> Any:
    """The type of a key without its `Annotated` limits."""
    target = _unalias(hint)
    return typing.get_args(target)[0] if typing.get_origin(target) is Annotated else target


def _limits(hint: Any) -> tuple[Number | None, Number | None]:
    """The smallest and the largest allowed value of a number (`AtLeast`, `AtMost`), if any."""
    target = _unalias(hint)
    limits = typing.get_args(target)[1:] if typing.get_origin(target) is Annotated else ()
    lows = [limit.minimum for limit in limits if isinstance(limit, AtLeast)]
    highs = [limit.maximum for limit in limits if isinstance(limit, AtMost)]
    return (max(lows) if lows else None), (min(highs) if highs else None)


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
    """The defined setting matches its field: type, list or not, limits and choices."""
    key = setting.key
    if key not in keys:
        raise _defined(key, "has no field in Settings or the settings of its module")
    hint = _item_hint(setting, _unalias(keys[key]))
    if typing.get_origin(hint) is Literal:
        if setting.type != "enum" or set(setting.choices) != set(typing.get_args(hint)):
            raise _defined(key, f"must be an enum of {', '.join(typing.get_args(hint))}")
    elif hint is bool:
        if setting.type != "bool":
            raise _defined(key, "must be a bool")
    elif _base(hint) in {int, float}:
        _check_number(setting, hint)
    elif hint is not str or setting.type != "string":
        raise _defined(key, "must be a string")


def _item_hint(setting: SettingDefinition, hint: Any) -> Any:
    """The type of a field, or of each entry of a list; a list exactly when it is `multiple`."""
    if typing.get_origin(hint) is tuple:
        if not setting.multiple:
            raise _defined(setting.key, "must hold a list (multiple)")
        return _unalias(typing.get_args(hint)[0])
    if setting.multiple:
        raise _defined(setting.key, "holds a list, but its field is no tuple")
    return hint


def _check_number(setting: SettingDefinition, hint: Any) -> None:
    """An `int` or `float` whose limits lie within those of its field."""
    kind = "int" if _base(hint) is int else "float"
    name = "an int" if kind == "int" else "a float"
    minimum, maximum = _limits(hint)
    if setting.type != kind:
        raise _defined(setting.key, f"must be {name}")
    if minimum is not None and (setting.minimum is None or setting.minimum < minimum):
        raise _defined(setting.key, f"must be {name} of at least {minimum}")
    if maximum is not None and (setting.maximum is None or setting.maximum > maximum):
        raise _defined(setting.key, f"must be {name} of at most {maximum}")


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
    default = setting.parse(setting.default)
    level[name] = list(default) if isinstance(default, tuple) else default  # as YAML writes it


def _defined(key: str, detail: str) -> ConfigError:
    file = "config/settings/settings.xml"
    return ConfigError("config_key_invalid", file=file, key=key, detail=detail)
