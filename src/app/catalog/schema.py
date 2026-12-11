"""JSON output of the results (CLI-06): JSON Schema and values, both from the result types.

The result dataclass is the single source of a command's output; schema and values are derived from
it, so they cannot drift apart.
"""

import dataclasses
import typing
from collections.abc import Mapping
from datetime import datetime
from enum import Enum
from pathlib import Path
from types import NoneType, UnionType
from typing import Annotated, Any, Literal, TypeAliasType

from app.kernel.json_value import GROWS, JsonValue

# Any (QUA-02): a JSON Schema document nests freely, and type hints are any typing construct,
# which the functions below inspect at runtime.
type JsonSchema = dict[str, Any]


def json_schema(result: type) -> JsonSchema:
    """Returns the JSON Schema of a result dataclass, `schema_version` included.

    Args:
        result: The result dataclass of a command.

    Returns:
        The JSON Schema of its `--json` output.
    """
    schema = _schema(result)
    schema["properties"] = {"schema_version": {"type": "integer"}, **schema["properties"]}
    schema["required"] = ["schema_version", *schema["required"]]
    return schema


def object_schema(hint: type) -> JsonSchema:
    """Returns the JSON Schema of a dataclass nested in a result, without `schema_version`."""
    return _schema(hint)


def to_json(result: object, schema_version: int) -> dict[str, JsonValue]:
    """Returns a result as a JSON object with its `schema_version` first.

    Args:
        result: A result dataclass instance.
        schema_version: The version of the command's output.

    Returns:
        The JSON object.

    Raises:
        TypeError: The result is no dataclass instance.
    """
    if not dataclasses.is_dataclass(result) or isinstance(result, type):
        raise TypeError(type(result).__name__)
    fields = {
        field.name: _value(getattr(result, field.name)) for field in dataclasses.fields(result)
    }
    return {"schema_version": schema_version, **fields}


def from_json[T](result: type[T], value: JsonValue) -> T:
    """Builds a result again from its JSON object, the reverse of `to_json`.

    A queued job stores its result as JSON; the CLI that waits for it reads it back to show it
    like any other result.

    Args:
        result: The result dataclass of the command.
        value: The JSON object; `schema_version` is ignored.

    Returns:
        The result.

    Raises:
        TypeError: The value does not fit the type.
    """
    if not isinstance(value, dict):
        raise TypeError(f"{result.__name__} needs an object")
    built = _build(result, {k: v for k, v in value.items() if k != "schema_version"})
    if not isinstance(built, result):
        raise TypeError(result.__name__)
    return built


def _build(hint: Any, value: JsonValue) -> object:  # noqa: PLR0911 - one return per JSON type
    if hint is JsonValue:
        return value
    if isinstance(hint, TypeAliasType):
        return _build(hint.__value__, value)
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin is Annotated:
        return _build(args[0], value)
    if origin is UnionType or origin is typing.Union:
        return _build_union(args, value)
    if origin is Literal:
        if value not in args:
            raise TypeError(f"{value!r} is none of {args!r}")
        return value
    if origin in {tuple, list, Mapping, dict}:
        return _build_collection(origin, args, value)
    if dataclasses.is_dataclass(hint) and isinstance(hint, type):
        if not isinstance(value, dict):
            raise TypeError(f"{hint.__name__} needs an object")
        hints = typing.get_type_hints(hint)
        given = (field.name for field in dataclasses.fields(hint) if field.init)  # not derived ones
        return hint(**{name: _build(hints[name], value.get(name)) for name in given})
    return _build_scalar(hint, value)


def _build_collection(origin: Any, args: tuple[Any, ...], value: JsonValue) -> object:
    if origin is tuple or origin is list:
        if not isinstance(value, list):
            raise TypeError(f"{origin.__name__} needs a list")
        items = [_build(args[0], item) for item in value]
        return tuple(items) if origin is tuple else items
    if not isinstance(value, dict):
        raise TypeError(f"{value!r} is no object for a mapping")
    return {key: _build(args[1], item) for key, item in value.items()}


def _build_union(members: tuple[Any, ...], value: JsonValue) -> object:
    """The first member the value fits; `None` fits only `None`."""
    if value is None and NoneType in members:
        return None
    for member in members:
        if member is NoneType:
            continue
        try:
            return _build(member, value)
        except TypeError, ValueError:
            continue
    raise TypeError(f"{value!r} fits none of {members!r}")


def _build_scalar(hint: Any, value: JsonValue) -> object:  # noqa: PLR0911 - one return per type
    if isinstance(hint, type) and issubclass(hint, Enum):
        return hint(value)
    if hint is NoneType and value is None:
        return None
    if hint is bool and isinstance(value, bool):
        return value
    if hint is int and isinstance(value, int) and not isinstance(value, bool):
        return value
    if hint is float and isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    if hint is str and isinstance(value, str):
        return value
    if hint is Path and isinstance(value, str):
        return Path(value)
    if hint is datetime and isinstance(value, str):
        return datetime.fromisoformat(value)
    raise TypeError(f"{value!r} is no {hint!r}")


def _value(value: object) -> JsonValue:  # noqa: PLR0911 - one return per JSON type
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, Enum):
        return _value(value.value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _value(getattr(value, field.name)) for field in dataclasses.fields(value)
        }
    if isinstance(value, Mapping):
        return {str(key): _value(item) for key, item in value.items()}
    if isinstance(value, tuple | list):
        return [_value(item) for item in value]
    raise TypeError(type(value).__name__)


def _schema(hint: Any) -> JsonSchema:  # noqa: PLR0911 - one return per JSON type
    if hint is JsonValue:  # a stored result of any command, for example a job's
        return {}
    if isinstance(hint, TypeAliasType):
        return _schema(hint.__value__)
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin is Annotated:
        return _growing(_schema(args[0])) if GROWS in args[1:] else _schema(args[0])
    if origin is UnionType or origin is typing.Union:
        return {"anyOf": [_schema(arg) for arg in args]}
    if origin is Literal:
        return {"enum": list(args)}
    if origin is tuple or origin is list:
        return {"type": "array", "items": _schema(args[0])}
    if origin is Mapping or origin is dict:
        return {"type": "object", "additionalProperties": _schema(args[1])}
    if dataclasses.is_dataclass(hint):
        hints = typing.get_type_hints(hint, include_extras=True)
        return {
            "type": "object",
            "properties": {name: _schema(field_hint) for name, field_hint in hints.items()},
            "required": list(hints),
            "additionalProperties": False,
        }
    return _scalar_schema(hint)


def _growing(schema: JsonSchema) -> JsonSchema:
    """The schema of a set of values a later version may add to: `x-extensible-enum` (UI-18)."""
    return {**schema, "x-extensible-enum": list(schema["enum"])}


def _scalar_schema(hint: Any) -> JsonSchema:
    if isinstance(hint, type) and issubclass(hint, Enum):
        return {"type": "string", "enum": [member.value for member in hint]}
    scalars: dict[Any, JsonSchema] = {
        NoneType: {"type": "null"},
        bool: {"type": "boolean"},
        int: {"type": "integer"},
        float: {"type": "number"},
        str: {"type": "string"},
        Path: {"type": "string"},
        datetime: {"type": "string", "format": "date-time"},
    }
    if hint not in scalars:
        raise TypeError(f"no JSON form for {hint!r}")
    return dict(scalars[hint])
