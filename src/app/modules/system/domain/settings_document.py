"""A settings document (FMT-07): values of settings as JSON, the same in every Aquarium variant.

```json
{
  "format": "aquarium-settings",
  "version": 1,
  "program": {"name": "app", "version": "0.1.0"},
  "created": "2026-11-10T18:30:00+00:00",
  "system": {"log.level": "info", "backup.exclude": ["cache"]},
  "roles": {"admin": {"ui.theme": "dark"}},
  "users": {"anna": {"ui.theme": "light", "ui.language": "de"}},
  "documents": {"anna": {"layouts": {"workbench": [{"id": "jobs", "x": 0, "y": 0, "w": 6, "h": 2}]}}
  }
}
```

A section the document does not cover is missing. `documents` holds what an account keeps beside
its settings, by the name of its kind, such as the layouts of its dashboards (block `dashboard`);
only a document of the preferences of one account has it, and a kind this program does not keep is
left out on import. Values are JSON values of the setting's type:
`true`/`false`, a number, a text, or a list of texts for a list. On import a text in the form
`set` takes counts as well, such as `"true"` or `"a,b"`; the definition decides what is valid.
These functions work on the parsed object; the text of JSON is written and read by an adapter
(FMT-12: each parser in its loader module).
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from typing import cast

from app.kernel.errors import ConfigError
from app.kernel.settings import Scope
from app.modules.system.domain.setting import StoredValue

FORMAT = "aquarium-settings"
VERSION = 1
# The largest document read, in bytes: far beyond any real one.
MAX_BYTES = 1_000_000

# The section of each scope; `system` holds the values, the others a subject each.
_SECTIONS: Mapping[Scope, str] = {"system": "system", "role": "roles", "user": "users"}
_HEAD = frozenset({"format", "version", "program", "created"})
# The section of what accounts keep beside their settings, by account and kind.
DOCUMENTS = "documents"

type JsonValue = bool | int | float | str | list[str]
"""A setting's value in a document."""


def encode(
    values: Sequence[StoredValue],
    typed: Callable[[str, str], object],
    program: tuple[str, str],
    created: datetime,
    documents: Mapping[str, Mapping[str, object]] | None = None,
) -> dict[str, object]:
    """The document of these values, in the order given.

    Args:
        values: The values, in text form.
        typed: The value of a key's text form, as the definition reads it (`parse`).
        program: The program's name and version.
        created: When it was made.
        documents: What accounts keep beside their settings, by account and kind; none for
            none.
    """
    document: dict[str, object] = {
        "format": FORMAT,
        "version": VERSION,
        "program": {"name": program[0], "version": program[1]},
        "created": created.replace(microsecond=0).isoformat(),
    }
    for value in values:
        section = _SECTIONS[value.scope]
        item = _json(typed(value.key, value.value))
        if value.scope == "system":
            cast("dict[str, object]", document.setdefault(section, {}))[value.key] = item
        else:
            subjects = cast("dict[str, dict[str, object]]", document.setdefault(section, {}))
            subjects.setdefault(value.subject, {})[value.key] = item
    if documents:
        document[DOCUMENTS] = {account: dict(kinds) for account, kinds in documents.items()}
    return document


def decode(document: object, file: str) -> tuple[StoredValue, ...]:
    """The values of a parsed document, in text form, in its order.

    Args:
        document: The document, as JSON parsed it.
        file: Its name, for the message.

    Raises:
        ConfigError: It is no settings document of this format and version (`config_invalid`).
    """
    root = _root(document, file)
    values: list[StoredValue] = []
    for scope, section in _SECTIONS.items():
        if section not in root:
            continue
        found = _object(root[section], f'"{section}"', file)
        if scope == "system":
            values.extend(_values(scope, "", found, section, file))
            continue
        for subject, inner in found.items():
            where = f"{section}.{subject}"
            values.extend(_values(scope, subject, _object(inner, f'"{where}"', file), where, file))
    return tuple(values)


def documents_of(document: object, file: str) -> dict[str, dict[str, object]]:
    """What accounts keep beside their settings, by account and kind; empty without any.

    Args:
        document: The document, as JSON parsed it.
        file: Its name, for the message.

    Raises:
        ConfigError: It is no settings document of this format and version, or `documents`
            is no object of objects (`config_invalid`).
    """
    root = _root(document, file)
    if DOCUMENTS not in root:
        return {}
    found = _object(root[DOCUMENTS], f'"{DOCUMENTS}"', file)
    return {
        account: _object(kinds, f'"{DOCUMENTS}.{account}"', file)
        for account, kinds in found.items()
    }


def invalid(file: str, detail: str) -> ConfigError:
    """The refusal of a document that is no settings document, with the reason."""
    return ConfigError("config_invalid", file=file, detail=detail)


def _root(document: object, file: str) -> dict[str, object]:
    """The document's object, once its head says it is one of this format and version."""
    root = _object(document, "the document", file)
    if root.get("format") != FORMAT:
        raise invalid(file, f'"format" is not "{FORMAT}"')
    if root.get("version") != VERSION:
        raise invalid(file, f'"version" {root.get("version")!r} is not {VERSION}')
    unknown = set(root) - _HEAD - set(_SECTIONS.values()) - {DOCUMENTS}
    if unknown:
        raise invalid(file, f"unknown entries {', '.join(sorted(unknown))}")
    return root


def _values(
    scope: Scope, subject: str, values: Mapping[str, object], where: str, file: str
) -> list[StoredValue]:
    return [
        StoredValue(scope, subject, key, _text(value, f"{where}.{key}", file))
        for key, value in values.items()
    ]


def _object(value: object, where: str, file: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise invalid(file, f"{where} is no JSON object")
    return cast("dict[str, object]", value)


def _json(value: object) -> JsonValue:
    """A value of the definition as JSON: a list of texts for a list, else as it is."""
    if isinstance(value, tuple):
        return [str(entry) for entry in cast("tuple[object, ...]", value)]
    return cast("JsonValue", value)


def _text(value: object, where: str, file: str) -> str:
    """The text form of a JSON value, as `set` takes it.

    Raises:
        ConfigError: It is no value a setting can have: `null`, an object, or a list of other
            than texts, numbers and truth values, or with an entry that holds a comma.
    """
    if isinstance(value, list):
        entries = [_scalar(entry, where, file) for entry in cast("list[object]", value)]
        if any("," in entry for entry in entries):
            raise invalid(file, f'an entry of "{where}" holds a comma')
        return ",".join(entries)
    return _scalar(value, where, file)


def _scalar(value: object, where: str, file: str) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return format(Decimal(repr(value)).normalize(), "f")
    if isinstance(value, str):
        return value
    raise invalid(file, f'"{where}" is no value of a setting')
