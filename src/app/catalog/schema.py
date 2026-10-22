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
from typing import Any, Literal, TypeAliasType

# Any (QUA-02): a JSON Schema document nests freely, and type hints are any typing construct,
# which the functions below inspect at runtime.
type JsonSchema = dict[str, Any]
type JsonValue = bool | int | float | str | list[JsonValue] | dict[str, JsonValue] | None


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
    if isinstance(hint, TypeAliasType):
        return _schema(hint.__value__)
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin is UnionType or origin is typing.Union:
        return {"anyOf": [_schema(arg) for arg in args]}
    if origin is Literal:
        return {"enum": list(args)}
    if origin is tuple or origin is list:
        return {"type": "array", "items": _schema(args[0])}
    if origin is Mapping or origin is dict:
        return {"type": "object", "additionalProperties": _schema(args[1])}
    if dataclasses.is_dataclass(hint):
        hints = typing.get_type_hints(hint)
        return {
            "type": "object",
            "properties": {name: _schema(field_hint) for name, field_hint in hints.items()},
            "required": list(hints),
            "additionalProperties": False,
        }
    return _scalar_schema(hint)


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
