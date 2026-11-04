"""The settings definition config/settings/settings.xml (FMT-07, FMT-10), checked against its XSD.

The definition names the settings users change: their group, type, default, limits, the scopes a
value may be stored in, who changes it, label, widget, whether it needs a restart, and the
environment variable that fixes it (FMT-11). `set`, `edit preference`, the API, the settings page
and docs/configuration.md all come from it. Exported settings documents use the same schema.

The schema check needs `xmlschema`, whose import alone takes about half a second. The shipped
definition is checked against the schema by the gate and the build; the start reads it with the
checks below, which refuse what the schema refuses for the definition. Documents from outside,
such as an import, are always checked against the schema.
"""

import re
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

from defusedxml import DefusedXmlException  # type: ignore[import-untyped]
from defusedxml.ElementTree import fromstring  # type: ignore[import-untyped]

from app.kernel.errors import ConfigError, SettingsError
from app.kernel.settings import Scope
from app.platform.files import unreadable

if TYPE_CHECKING:
    import xmlschema

NAMESPACE = "urn:aquarium:settings:1"
_NS = f"{{{NAMESPACE}}}"
_BOOLEANS = ("true", "false")
_WHOLE = re.compile(r"-?[0-9]+")
# What the schema demands of the definition, checked at the start without it (settings.xsd).
_KEY = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+")
_NAME = re.compile(r"[a-z][a-z0-9_]*")
_ENVIRONMENT = re.compile(r"[A-Z][A-Z0-9_]*")
_REQUIRED = ("key", "type", "default", "scopes", "label", "help")
_FLAGS = {"true": True, "1": True, "false": False, "0": False}

type ValueType = Literal["bool", "int", "enum", "string"]
type Widget = Literal["switch", "number", "select", "text", "code"]
type Language = Literal["json", "yaml", "toml", "markdown"]
type Change = Literal["admin", "owner"]

_WIDGETS: Mapping[ValueType, Widget] = {
    "bool": "switch",
    "int": "number",
    "enum": "select",
    "string": "text",
}
# `code`: a string in the code editor, in the language the setting names.
_ALL_WIDGETS = frozenset({*_WIDGETS.values(), "code"})
_LANGUAGES = frozenset({"json", "yaml", "toml", "markdown"})


@dataclass(frozen=True, slots=True)
class SettingDefinition:
    """One setting users change.

    Attributes:
        key: The dotted key, for example `log.level`.
        group: The name of its group on the settings page.
        type: How its value is written and checked.
        default: The value without any stored one, in text form.
        scopes: Where a value may be stored; empty when only the environment changes it.
        change: `owner` when an account changes its own value of scope `user`; otherwise only
            administrators change it.
        label: The text key of its label.
        help: The text key of what it does, for the page and the documentation.
        widget: How the settings page shows it; `code` in the code editor.
        restart: A change takes effect at the next start only.
        environment: The environment variable that fixes it for everyone, if any.
        minimum: The smallest whole number, if limited.
        maximum: The largest whole number, if limited.
        pattern: The regular expression a text must match as a whole, if any.
        choices: The allowed values of an `enum`.
        language: The language of a `code` widget; the server checks that JSON, YAML and TOML
            can be read, Markdown not.
    """

    key: str
    group: str
    type: ValueType
    default: str
    scopes: tuple[Scope, ...]
    change: Change
    label: str
    help: str
    widget: Widget
    restart: bool
    environment: str | None = None
    minimum: int | None = None
    maximum: int | None = None
    pattern: str | None = None
    choices: tuple[str, ...] = ()
    language: Language | None = None

    def parse(self, text: str) -> bool | int | str:
        """Converts a value's text form, from `set`, the API, an import or the environment.

        Raises:
            SettingsError: The text is no valid value for this setting (`setting_invalid`).
        """
        match self.type:
            case "bool":
                if text in _BOOLEANS:
                    return text == "true"
            case "int":
                if _WHOLE.fullmatch(text) and self._within(int(text)):
                    return int(text)
            case "enum":
                if text in self.choices:
                    return text
            case "string":
                self._readable(text)
                if self.pattern is None or re.fullmatch(self.pattern, text):
                    return text
        raise SettingsError("setting_invalid", key=self.key, value=text, allowed=self.allowed())

    def _readable(self, text: str) -> None:
        """Refuses JSON, YAML or TOML of a `code` widget that cannot be read; any Markdown."""
        if self.language is None or self.language == "markdown":
            return
        problem = unreadable(text, self.language)
        if problem is not None:
            language = self.language.upper()
            raise SettingsError(
                "setting_unreadable", key=self.key, language=language, detail=problem
            )

    def allowed(self) -> str:
        """The allowed values, for the message of a refused one."""
        match self.type:
            case "bool":
                return ", ".join(_BOOLEANS)
            case "enum":
                return ", ".join(self.choices)
            case "int":
                low = "…" if self.minimum is None else str(self.minimum)
                high = "…" if self.maximum is None else str(self.maximum)
                return f"{low} to {high}"
            case "string" if self.language not in {None, "markdown"}:
                return f"{str(self.language).upper()} that can be read"
            case "string":
                return "any text" if self.pattern is None else f"text matching {self.pattern}"

    def _within(self, number: int) -> bool:
        return (self.minimum is None or number >= self.minimum) and (
            self.maximum is None or number <= self.maximum
        )


@dataclass(frozen=True, slots=True)
class SettingGroup:
    """One group of the settings page with its settings.

    Attributes:
        name: The group's name, the first part of its keys.
        label: The text key of its heading.
        settings: Its settings, in the order of the page.
    """

    name: str
    label: str
    settings: tuple[SettingDefinition, ...]


@dataclass(frozen=True, slots=True)
class DefinitionForm:
    """The definition as the browser reads it (FMT-10): JSON made from the XML on every call.

    Nothing of it is stored; the XML stays the one source. The settings page builds its fields
    from it, the account page its preferences; a setting without scopes is fixed by the
    environment only and shown nowhere.

    Attributes:
        scopes: The scopes this program knows.
        roles: The roles a value of scope `role` may name.
        groups: The groups with their settings, in the order of the page.
    """

    scopes: tuple[Scope, ...]
    roles: tuple[str, ...]
    groups: tuple[SettingGroup, ...]


@dataclass(frozen=True, slots=True)
class Definition:
    """config/settings/settings.xml after the schema check.

    Attributes:
        settings: Every setting by key, in the order of the page.
        groups: The groups in the order of the page, each with the text key of its label.
        scopes: The scopes this program knows.
        roles: The roles a value of scope `role` may name.
        renamed: Old keys and their new names, for stored values of earlier versions.
        removed: Old keys whose stored values are dropped.
    """

    settings: Mapping[str, SettingDefinition] = field(hash=False)
    groups: tuple[tuple[str, str], ...]
    scopes: tuple[Scope, ...]
    roles: tuple[str, ...]
    renamed: Mapping[str, str] = field(hash=False)
    removed: frozenset[str]

    def get(self, key: str) -> SettingDefinition:
        """Returns one setting.

        Raises:
            SettingsError: There is no such setting (`setting_unknown`).
        """
        found = self.settings.get(key)
        if found is None:
            raise SettingsError("setting_unknown", key=key)
        return found

    def environment(self) -> dict[str, str]:
        """The environment variable of every setting that has one, by key."""
        return {key: s.environment for key, s in self.settings.items() if s.environment}

    def changeable(self, scope: Scope) -> tuple[SettingDefinition, ...]:
        """The settings whose values may be stored in a scope, in the order of the page."""
        return tuple(s for s in self.settings.values() if scope in s.scopes)

    def form(self) -> DefinitionForm:
        """The definition for the browser, by group in the order of the page."""
        groups = tuple(
            SettingGroup(name, label, tuple(s for s in self.settings.values() if s.group == name))
            for name, label in self.groups
        )
        return DefinitionForm(self.scopes, self.roles, groups)


def read_document(content: bytes, schema: xmlschema.XMLSchema | None, name: str) -> ET.Element:
    """Parses a settings document safely and checks it against the schema (FMT-12).

    Args:
        content: The document.
        schema: The settings schema; `None` only for the shipped definition at the start.
        name: Where it comes from, for the message.

    Returns:
        Its root element.

    Raises:
        ConfigError: It is no well-formed XML, holds a DTD or does not fit the schema.
    """
    try:
        root: ET.Element = fromstring(content, forbid_dtd=True)
    except (ET.ParseError, DefusedXmlException, ValueError) as error:
        raise ConfigError("config_invalid", file=name, detail=str(error)) from error
    # Location hints in a document from outside never make the schema load another one.
    errors = None if schema is None else schema.iter_errors(root, use_location_hints=False)
    problem = None if errors is None else next(iter(errors), None)
    if problem is not None:
        raise ConfigError("config_invalid", file=name, detail=_reason(problem))
    return root


def load_schema(path: Path) -> xmlschema.XMLSchema:
    """Reads the shipped settings schema.

    Raises:
        ConfigError: It is missing or no valid XSD.
    """
    import xmlschema  # noqa: PLC0415 - only where a document is checked against the schema

    try:  # only the shipped files: the schema imports nothing from the network
        return xmlschema.XMLSchema(str(path), allow="local", defuse="always")
    except (OSError, xmlschema.XMLSchemaException) as error:
        raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error


def load_definition(path: Path, schema: xmlschema.XMLSchema | None = None) -> Definition:
    """Reads and checks config/settings/settings.xml.

    Besides the schema, every setting must fit itself: its default is a valid value, an `enum`
    has choices and only an `enum` has them, limits and patterns belong to their type, and its
    scopes are among those of the program.

    Args:
        path: The definition.
        schema: The settings schema, for the gate and the build; the start leaves it out and
            checks the form itself.

    Raises:
        ConfigError: The file is missing, does not fit the schema or a setting does not fit itself.
    """
    try:
        content = path.read_bytes()
    except OSError as error:
        raise ConfigError("config_missing", file=str(path)) from error
    root = read_document(content, schema, str(path))
    if root.tag != f"{_NS}definition":
        raise ConfigError("config_invalid", file=str(path), detail=f"root element {root.tag}")
    if schema is None:
        _check_form(root, path)
    scopes = cast("tuple[Scope, ...]", tuple(root.get("scopes", "").split()))
    settings: dict[str, SettingDefinition] = {}
    groups: list[tuple[str, str]] = []
    for group in root.iter(f"{_NS}group"):
        groups.append((group.get("name", ""), group.get("label", "")))
        for element in group.iter(f"{_NS}setting"):
            setting = _setting(element, group.get("name", ""))
            _check(setting, scopes, path)
            settings[setting.key] = setting
    renamed = {e.get("from", ""): e.get("to", "") for e in root.iter(f"{_NS}renamed")}
    removed = frozenset(e.get("key", "") for e in root.iter(f"{_NS}removed"))
    for old in (*renamed, *removed):
        if old in settings:
            raise _invalid(path, old, "is defined and also renamed or removed")
    for old, new in renamed.items():
        if new not in settings:
            raise _invalid(path, old, f"is renamed to {new}, which is not defined")
    return Definition(
        settings, tuple(groups), scopes, tuple(root.get("roles", "").split()), renamed, removed
    )


def _check_form(root: ET.Element, path: Path) -> None:
    """What settings.xsd demands of the definition, without loading it (see the module)."""
    known = {"system", "role", "user"}
    if not set(root.get("scopes", "").split()) <= known or root.get("roles") is None:
        raise ConfigError("config_invalid", file=str(path), detail="scopes or roles of the root")
    seen: set[str] = set()
    for group in root.iter(f"{_NS}group"):
        if not _NAME.fullmatch(group.get("name", "")) or not group.get("label"):
            raise ConfigError("config_invalid", file=str(path), detail="a group's name or label")
        for element in group.iter(f"{_NS}setting"):
            key = element.get("key", "")
            missing = [name for name in _REQUIRED if element.get(name) is None]
            problems = [
                missing and f"misses {', '.join(missing)}",
                not _KEY.fullmatch(key) and "has no dotted key",
                key in seen and "is defined twice",
                element.get("type") not in _WIDGETS and "has an unknown type",
                element.get("change", "admin") not in {"admin", "owner"}
                and "has an unknown change",
                element.get("widget", "text") not in _ALL_WIDGETS and "has an unknown widget",
                element.get("language", "json") not in _LANGUAGES and "has an unknown language",
                element.get("restart", "false") not in _FLAGS and "has no boolean restart",
                not set(element.get("scopes", "").split()) <= known and "has an unknown scope",
                element.get("env") is not None
                and not _ENVIRONMENT.fullmatch(element.get("env", ""))
                and "has an invalid environment variable",
                any(not _WHOLE.fullmatch(element.get(limit) or "0") for limit in ("min", "max"))
                and "has a limit that is no whole number",
            ]
            problem = next((p for p in problems if p), None)
            if problem:
                raise _invalid(path, key or "(no key)", problem)
            seen.add(key)


def _setting(element: ET.Element, group: str) -> SettingDefinition:
    kind = cast("ValueType", element.get("type", ""))
    return SettingDefinition(
        key=element.get("key", ""),
        group=group,
        type=kind,
        default=element.get("default", ""),
        scopes=cast("tuple[Scope, ...]", tuple(element.get("scopes", "").split())),
        change=cast("Change", element.get("change", "admin")),
        label=element.get("label", ""),
        help=element.get("help", ""),
        widget=cast("Widget", element.get("widget", _WIDGETS[kind])),
        restart=_FLAGS[element.get("restart", "false")],
        environment=element.get("env"),
        minimum=_number(element.get("min")),
        maximum=_number(element.get("max")),
        pattern=element.get("pattern"),
        choices=tuple(choice.text or "" for choice in element.iter(f"{_NS}choice")),
        language=cast("Language | None", element.get("language")),
    )


def _check(setting: SettingDefinition, scopes: tuple[Scope, ...], path: Path) -> None:
    key = setting.key
    if (setting.type == "enum") != bool(setting.choices):
        raise _invalid(path, key, "has choices exactly when its type is enum")
    if setting.type != "int" and (setting.minimum is not None or setting.maximum is not None):
        raise _invalid(path, key, "has limits, but only int has them")
    if setting.pattern is not None:
        if setting.type != "string":
            raise _invalid(path, key, "has a pattern, but only string has one")
        try:
            re.compile(setting.pattern)
        except re.error as error:
            raise _invalid(path, key, f"has an invalid pattern: {error}") from error
    _check_code(setting, path)
    if not set(setting.scopes) <= set(scopes):
        raise _invalid(path, key, "names a scope the program does not know")
    if setting.change == "owner" and "user" not in setting.scopes:
        raise _invalid(path, key, "is changed by its owner, but has no scope user")
    try:
        setting.parse(setting.default)
    except SettingsError as error:
        raise _invalid(path, key, f"has an invalid default {setting.default!r}") from error


def _check_code(setting: SettingDefinition, path: Path) -> None:
    """The widget `code` with its language, only for a string (XSD 1.0 cannot say it)."""
    if (setting.widget == "code") != (setting.language is not None):
        raise _invalid(path, setting.key, "names a language exactly when its widget is code")
    if setting.widget == "code" and setting.type != "string":
        raise _invalid(path, setting.key, "has the widget code, but only string has it")


def _number(text: str | None) -> int | None:
    return None if text is None else int(text)


def _reason(problem: xmlschema.XMLSchemaValidationError) -> str:
    where = f" at {problem.path}" if problem.path else ""
    return f"{problem.reason or problem.message}{where}"


def _invalid(path: Path, key: str, detail: str) -> ConfigError:
    return ConfigError("config_key_invalid", file=str(path), key=key, detail=detail)
