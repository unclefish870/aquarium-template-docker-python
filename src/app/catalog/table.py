"""Lists as tables (DAT-06): the rows of a `dir` result and their columns, for `export <object>`.

The result of every `dir` holds its rows in one tuple field and the cursor of the next page in
`next`; a structural test keeps it so. The columns come from the type of a row, not from the
rows, so that an empty list has its header too: one column per field, a nested object's fields as
`<field>.<inner>`. The values are those of `--json`.
"""

import dataclasses
import typing
from types import NoneType, UnionType
from typing import Any

from app.catalog.schema import to_json
from app.kernel.json_value import JsonValue


def rows_field(result: type) -> str:
    """The name of the field that holds the rows of a list result, such as `jobs`.

    Raises:
        TypeError: The result has no single tuple of rows beside `next`.
    """
    hints = typing.get_type_hints(result)
    rows = [
        field.name
        for field in dataclasses.fields(result)
        if typing.get_origin(hints[field.name]) is tuple
    ]
    if len(rows) != 1 or "next" not in hints:
        raise TypeError(f"{result.__name__} is no list with one tuple of rows and `next`")
    return rows[0]


def columns(result: type) -> tuple[str, ...]:
    """The columns of a list result's rows, in the order of their fields."""
    hints = typing.get_type_hints(result)
    row = typing.get_args(hints[rows_field(result)])[0]
    return tuple(_columns(row, ""))


def page(result: object) -> tuple[list[dict[str, JsonValue]], str | None]:
    """The rows of one page as `--json` shows them, and the cursor of the next page."""
    name = rows_field(type(result))
    records = [_record(row) for row in getattr(result, name)]
    following = getattr(result, "next", None)
    return records, following if isinstance(following, str) else None


def _record(row: object) -> dict[str, JsonValue]:
    record = to_json(row, 0)
    del record["schema_version"]
    return record


def _columns(hint: Any, prefix: str) -> list[str]:  # Any (QUA-02): a type hint of any form
    inner = _without_none(hint)
    if dataclasses.is_dataclass(inner) and isinstance(inner, type):
        hints = typing.get_type_hints(inner)
        found: list[str] = []
        for field in dataclasses.fields(inner):
            found += _columns(hints[field.name], f"{prefix}{field.name}.")
        return found
    return [prefix.removesuffix(".")]


def _without_none(hint: Any) -> Any:  # Any (QUA-02): a type hint of any form
    """`X` for `X | None`; any other hint as it is."""
    if typing.get_origin(hint) in {UnionType, typing.Union}:
        members = [member for member in typing.get_args(hint) if member is not NoneType]
        if len(members) == 1:
            return members[0]
    return hint
