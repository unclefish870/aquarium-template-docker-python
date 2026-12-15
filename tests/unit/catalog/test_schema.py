"""JSON output and its schema come from the result types (CLI-06)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

# Any (QUA-02): JSON values and the parametrized commands.
from typing import Any, Literal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.catalog.commands import COMMANDS
from app.catalog.schema import json_schema, to_json


class Color(StrEnum):
    RED = "red"


@dataclass(frozen=True, slots=True)
class Inner:
    when: datetime
    path: Path


@dataclass(frozen=True, slots=True)
class Outer:
    name: str
    count: int
    ratio: float
    flag: bool
    color: Color
    mode: Literal["a", "b"]
    note: str | None
    items: tuple[Inner, ...]
    table: Mapping[str, int]


VALUE = Outer(
    "x",
    2,
    0.5,
    True,
    Color.RED,
    "a",
    None,
    (Inner(datetime(2026, 10, 22, tzinfo=UTC), Path("/data")),),
    {"k": 1},
)


def test_values_become_json() -> None:
    assert to_json(VALUE, 3) == {
        "schema_version": 3,
        "name": "x",
        "count": 2,
        "ratio": 0.5,
        "flag": True,
        "color": "red",
        "mode": "a",
        "note": None,
        "items": [{"when": "2026-10-22T00:00:00+00:00", "path": "/data"}],
        "table": {"k": 1},
    }


def test_the_schema_describes_every_field() -> None:
    schema = json_schema(Outer)
    assert schema["required"] == ["schema_version", *Outer.__dataclass_fields__]
    assert schema["additionalProperties"] is False
    properties = schema["properties"]
    assert properties["schema_version"] == {"type": "integer"}
    assert properties["color"] == {"type": "string", "enum": ["red"]}
    assert properties["mode"] == {"enum": ["a", "b"]}
    assert properties["note"] == {"anyOf": [{"type": "string"}, {"type": "null"}]}
    assert properties["items"]["items"]["properties"]["when"] == {
        "type": "string",
        "format": "date-time",
    }
    assert properties["table"] == {"type": "object", "additionalProperties": {"type": "integer"}}


def test_only_dataclasses_become_json() -> None:
    with pytest.raises(TypeError):
        to_json({"a": 1}, 1)
    with pytest.raises(TypeError):
        json_schema(set)


def conforms(value: Any, schema: Mapping[str, Any]) -> bool:
    """A small JSON Schema check for the keywords the generator uses."""
    if "anyOf" in schema:
        return any(conforms(value, option) for option in schema["anyOf"])
    if "enum" in schema and value not in schema["enum"]:
        return False
    kind = schema.get("type")
    if kind == "object":
        properties = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        return (
            isinstance(value, dict)
            and set(schema.get("required", [])) <= value.keys()
            and all(conforms(item, properties.get(key, extra)) for key, item in value.items())
            and (extra is not False or value.keys() <= properties.keys())
        )
    if kind == "array":
        return isinstance(value, list) and all(conforms(item, schema["items"]) for item in value)
    checks = {
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, int | float) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "null": lambda v: v is None,
    }
    return kind is None or checks[kind](value)


@given(st.builds(Outer))
def test_any_value_conforms_to_its_schema(value: Outer) -> None:
    assert conforms(to_json(value, 1), json_schema(Outer))


@pytest.mark.parametrize("command", [c for c in COMMANDS if c.result], ids=lambda c: c.name)
def test_results_of_every_command_conform(command: Any) -> None:
    """A result type with a strategy in tests/support/project_strategies.py takes it (QUA-14)."""

    @given(st.from_type(command.result))
    def check(value: object) -> None:
        assert conforms(to_json(value, command.schema_version), json_schema(command.result))

    check()
