"""The settings definition: its schema, its checks and the values it accepts (FMT-07, FMT-10)."""

import socket
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ConfigError, SettingsError
from app.platform.config import format_value
from app.platform.settings_definition import (
    Condition,
    Definition,
    load_definition,
    load_schema,
    portable_problem,
    read_document,
)
from conftest import shipped_definition

ROOT = Path(__file__).resolve().parents[3]
FOLDER = ROOT / "config" / "settings"
SCHEMA = load_schema(FOLDER / "settings.xsd")
DEFINITION = shipped_definition()
SETTING = (
    '<setting key="log.level" type="enum" default="info" scopes="system" '
    'label="settings.label.log.level" help="settings.help.log.level">'
    "<choice>info</choice><choice>debug</choice></setting>"
)


def _document(*settings: str, after: str = "") -> bytes:
    body = "".join(settings)
    return (
        '<definition xmlns="urn:aquarium:settings:1" scopes="system role user" roles="admin user">'
        f'<group name="log" label="settings.group.log">{body}</group>{after}</definition>'
    ).encode()


def _load(tmp_path: Path, content: bytes) -> Definition:
    path = tmp_path / "settings.xml"
    path.write_bytes(content)
    return load_definition(path, SCHEMA)


def test_the_shipped_definition_names_its_groups_scopes_and_roles() -> None:
    assert [name for name, _ in DEFINITION.groups][:3] == ["ui", "log", "web"]
    assert DEFINITION.scopes == ("system", "role", "user")
    assert DEFINITION.roles == ("read", "operate", "admin")
    language = DEFINITION.get("ui.language")
    assert (language.scopes, language.change, language.widget) == (
        ("system", "role", "user"),
        "owner",
        "select",
    )
    assert DEFINITION.get("log.files").widget == "switch"
    assert DEFINITION.get("log.level").restart
    assert not DEFINITION.get("ui.language").restart
    assert [s.key for s in DEFINITION.changeable("user")][:2] == ["ui.language", "ui.theme"]


def test_the_form_for_the_browser_holds_every_setting_by_group_in_the_order_of_the_page() -> None:
    form = DEFINITION.form()
    assert (form.scopes, form.roles) == (DEFINITION.scopes, DEFINITION.roles)
    assert [(group.name, group.label) for group in form.groups] == list(DEFINITION.groups)
    assert [s for group in form.groups for s in group.settings] == list(
        DEFINITION.settings.values()
    )
    assert all(s.group == group.name for group in form.groups for s in group.settings)


def test_a_key_only_the_environment_changes_has_no_scope() -> None:
    assert DEFINITION.get("jobs.executor").scopes == ()
    assert "jobs.executor" not in {s.key for s in DEFINITION.changeable("system")}


@pytest.mark.parametrize(
    ("key", "text", "value"),
    [
        ("log.level", "debug", "debug"),
        ("log.files", "true", True),
        ("log.files", "false", False),
        ("ui.language", "en", "en"),
        ("ui.language", "de", "de"),  # aquarium:language de
        ("web.allowed_hosts", "", ""),
        ("web.allowed_hosts", "nas.local, photos.example.org", "nas.local, photos.example.org"),
    ],
)
def test_text_values_are_converted(key: str, text: str, value: object) -> None:
    assert DEFINITION.get(key).parse(text) == value
    assert format_value(value) == text


@pytest.mark.parametrize(
    ("key", "text"),
    [
        ("log.level", "DEBUG"),
        ("log.files", "yes"),
        ("ui.language", "fr"),
        ("web.allowed_hosts", "nas.local;evil"),
        ("web.allowed_hosts", "nas.local\n"),
    ],
)
def test_invalid_text_values_are_rejected(key: str, text: str) -> None:
    with pytest.raises(SettingsError) as raised:
        DEFINITION.get(key).parse(text)
    assert raised.value.message_key == "setting_invalid"
    assert raised.value.params["key"] == key


def test_an_unknown_key_is_named() -> None:
    with pytest.raises(SettingsError) as raised:
        DEFINITION.get("log.colour")
    assert raised.value.message_key == "setting_unknown"


@given(st.text())
def test_any_text_is_parsed_or_rejected_cleanly(text: str) -> None:
    for setting in DEFINITION.settings.values():
        try:
            value = setting.parse(text)
        except SettingsError:
            continue
        assert setting.parse(format_value(value)) == value


SYSTEM = 'scopes="system"'
JSON_CODE = "widget='code' language='json'"
# A test definition: the template itself has no setting with the widget code.
CODE = (
    '<setting key="log.filters" type="string" default="{}" scopes="system" widget="code" '
    'language="json" label="settings.label.x" help="settings.help.x"/>'
)


@pytest.mark.parametrize(
    ("language", "good", "bad"),
    [
        ("json", '{"a": [1, 2]}', '{"a": NaN}'),
        ("yaml", "a:\n  - 1\n  - 2\n", "a: [1, 2\n"),
        ("toml", "[a]\nb = 1\n", "[a\nb = 1\n"),
    ],
)
def test_the_code_widget_takes_only_text_its_language_can_read(
    tmp_path: Path, language: str, good: str, bad: str
) -> None:
    """FMT-07: the server reads JSON, YAML and TOML with the program's parsers (FMT-12)."""
    default = {"json": "{}", "yaml": "a: 1", "toml": "a = 1"}[language]
    code = CODE.replace('language="json"', f'language="{language}"').replace("{}", default)
    setting = _load(tmp_path, _document(code)).get("log.filters")
    assert (setting.widget, setting.language) == ("code", language)
    assert setting.allowed() == f"{language.upper()} that can be read"
    assert setting.parse(good) == good
    with pytest.raises(SettingsError) as raised:
        setting.parse(bad)
    assert raised.value.message_key == "setting_unreadable"
    assert raised.value.params["language"] == language.upper()
    assert "\n" not in str(raised.value.params["detail"])


def test_markdown_in_the_code_widget_is_any_text(tmp_path: Path) -> None:
    code = CODE.replace('language="json"', 'language="markdown"').replace("{}", "# Notes")
    setting = _load(tmp_path, _document(code)).get("log.filters")
    assert setting.parse("*[unclosed") == "*[unclosed"
    assert setting.language == "markdown"


def test_whole_numbers_keep_their_limits(tmp_path: Path) -> None:
    number = (
        '<setting key="log.file_count" type="int" default="5" min="1" max="9" scopes="system" '
        'label="settings.label.x" help="settings.help.x"/>'
    )
    setting = _load(tmp_path, _document(number)).get("log.file_count")
    assert setting.parse("9") == 9
    for text in ("0", "10", "٣", "1.5"):
        with pytest.raises(SettingsError) as raised:
            setting.parse(text)
        assert raised.value.params["allowed"] == "1 to 9"


def _setting(attributes: str, choices: str = "") -> str:
    return (
        f'<setting key="log.x" {attributes} scopes="system" label="settings.label.x" '
        f'help="settings.help.x">{choices}</setting>'
    )


FACTOR = _setting(
    'type="float" default="0.75" min="0.5" max="2" step="0.25" unit="settings.unit.x"'
)
KINDS = _setting(
    'type="enum" multiple="true" default="png"',
    "<choice>jpg</choice><choice>png</choice><choice>gif</choice>",
)
HOSTS = _setting('type="string" multiple="true" default="" pattern="[a-z]+(\\.[a-z]+)*"')


def test_decimal_numbers_keep_their_limits_and_steps(tmp_path: Path) -> None:
    setting = _load(tmp_path, _document(FACTOR)).get("log.x")
    assert (setting.minimum, setting.maximum, setting.step, setting.unit) == (
        0.5,
        2.0,
        0.25,
        "settings.unit.x",
    )
    assert setting.parse("1.75") == 1.75
    assert setting.parse("2") == 2.0
    for text in ("0.25", "2.25", "0.6", "1e0", ".5", "1,5", "٣"):
        with pytest.raises(SettingsError) as raised:
            setting.parse(text)
        assert raised.value.params["allowed"] == "0.5 to 2.0 in steps of 0.25"


@pytest.mark.parametrize("kind", ["int", "float"])
def test_a_number_too_long_for_a_setting_is_rejected_like_any_invalid_text(
    tmp_path: Path, kind: str
) -> None:
    setting = _load(tmp_path, _document(_setting(f'type="{kind}" default="1"'))).get("log.x")
    for text in ("9" * 5000, "9" * 400, "1." + "9" * 400):  # int() refuses, float() is infinite
        with pytest.raises(SettingsError) as raised:
            setting.parse(text)
        assert raised.value.message_key == "setting_invalid"


def test_a_list_of_choices_comes_back_in_the_order_of_the_choices(tmp_path: Path) -> None:
    setting = _load(tmp_path, _document(KINDS)).get("log.x")
    assert setting.parse("gif, jpg") == ("jpg", "gif")
    assert setting.parse("") == ()
    assert format_value(setting.parse(" png ,jpg")) == "jpg,png"
    for text in ("jpg,jpg", "jpg,,png", "bmp", ","):
        with pytest.raises(SettingsError) as raised:
            setting.parse(text)
        assert "a list separated by commas" in str(raised.value.params["allowed"])


def test_every_entry_of_a_list_of_texts_matches_the_pattern(tmp_path: Path) -> None:
    setting = _load(tmp_path, _document(HOSTS)).get("log.x")
    assert setting.parse("nas.local, b") == ("nas.local", "b")
    assert setting.parse("  ") == ()
    for text in ("nas.local,B", "a b"):
        with pytest.raises(SettingsError):
            setting.parse(text)


def test_a_setting_applies_when_another_has_a_value(tmp_path: Path) -> None:
    mode = _setting('type="enum" default="simple"', "<choice>simple</choice><choice>fine</choice>")
    when = FACTOR.replace('key="log.x"', 'key="log.y" enabled-when="log.x=fine"')
    definition = _load(tmp_path, _document(mode, when))
    assert definition.get("log.y").enabled_when == Condition("log.x", "fine")
    assert definition.get("log.x").enabled_when is None


@pytest.mark.parametrize(
    "pattern",
    [
        "[A-Za-z0-9.\\-]+",
        "(a|b)*?",
        "(?:ab){2,3}",
        "x{2}y{1,}",
        "^\\d+\\.\\s*$",
        "[^\\]a]",
        "\\/\\{\\}",
    ],
)
def test_a_pattern_both_languages_read_the_same_passes(pattern: str) -> None:
    assert portable_problem(pattern) is None


@pytest.mark.parametrize(
    ("pattern", "problem"),
    [
        ("\\bword", "the escape \\b"),
        ("(a)\\1", "the escape \\1"),
        ("a\\-b", "the escape \\-"),
        ("(?P<name>a)", "(?"),
        ("(?i)a", "(?"),
        ("(?=a)", "(?"),
        ("a{,3}", "{ that starts no quantifier"),
        ("a{x}", "{ that starts no quantifier"),
        ("a}", "a } without"),
        ("a]", "a ] without"),
        ("a*+", "possessive"),
        ("a{2}+", "possessive"),
        ("[]a]", "an empty character class"),
        ("[a[b]", "[ in a character class"),
        ("[a--b]", "-- in a character class"),
        ("[a&&b]", "&& in a character class"),
    ],
)
def test_a_pattern_the_browser_reads_otherwise_is_named(pattern: str, problem: str) -> None:
    found = portable_problem(pattern)
    assert found is not None
    assert problem in found


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        (_document(SETTING.replace('default="info"', 'default="loud"')), "invalid default"),
        (_document(SETTING.replace("<choice>info</choice><choice>debug</choice>", "")), "choices"),
        (_document(SETTING.replace('type="enum"', 'type="string"')), "choices"),
        (_document(SETTING.replace('scopes="system"', 'scopes="system" min="1"')), "limits"),
        (_document(SETTING.replace('scopes="system"', 'scopes="system" change="owner"')), "owner"),
        (_document(SETTING, after='<removed key="log.level"/>'), "also renamed or removed"),
        (_document(SETTING, after='<renamed from="log.old" to="log.new"/>'), "not defined"),
        (_document(SETTING.replace(SYSTEM, f"{SYSTEM} widget='code'")), "language"),
        (_document(SETTING.replace(SYSTEM, f"{SYSTEM} language='json'")), "language exactly"),
        (_document(SETTING.replace(SYSTEM, f"{SYSTEM} {JSON_CODE}")), "only string"),
        (_document(CODE.replace("{}", "{")), "invalid default"),
        (_document(FACTOR.replace('type="float"', 'type="int"')), "no whole number"),
        (_document(FACTOR.replace('step="0.25"', 'step="0.3"')), "invalid default"),
        (_document(FACTOR.replace('min="0.5"', 'min="3"')), "minimum above its maximum"),
        (_document(SETTING.replace(SYSTEM, f'{SYSTEM} unit="settings.unit.x"')), "a unit"),
        (_document(SETTING.replace(SYSTEM, f'{SYSTEM} step="1"')), "a step"),
        (_document(_setting('type="bool" default="false" multiple="true"')), "holds a list"),
        (_document(FACTOR.replace(SYSTEM, f'{SYSTEM} multiple="true"')), "holds a list"),
        (_document(HOSTS.replace("(\\.[a-z]+)*", "\\b")), "reads otherwise: the escape"),
        (_document(CODE.replace(SYSTEM, f'{SYSTEM} multiple="true"')), "code editor"),
        (_document(FACTOR.replace(SYSTEM, f'{SYSTEM} enabled-when="log.z=1"')), "no other"),
        (_document(FACTOR.replace(SYSTEM, f'{SYSTEM} enabled-when="log.x=1"')), "no other"),
        (
            _document(SETTING, FACTOR.replace(SYSTEM, f'{SYSTEM} enabled-when="log.level=loud"')),
            "cannot have",
        ),
        (
            _document(
                SETTING,
                FACTOR.replace(SYSTEM, 'scopes="system user" enabled-when="log.level=info"'),
            ),
            "a scope that log.level does not have",
        ),
    ],
)
def test_a_setting_that_does_not_fit_itself_stops_the_start(
    tmp_path: Path, content: bytes, detail: str
) -> None:
    with pytest.raises(ConfigError) as raised:
        _load(tmp_path, content)
    assert raised.value.message_key == "config_key_invalid"
    assert detail in str(raised.value.params["detail"])


@pytest.mark.parametrize(
    "content",
    [
        b"<definition",  # not well-formed
        _document(SETTING.replace('key="log.level"', 'key="Level"')),  # no dotted key
        _document(SETTING.replace('scopes="system"', 'scopes="everyone"')),
        _document(SETTING, SETTING),  # the same key twice
        _document(SETTING.replace(' help="settings.help.log.level"', "")),
        b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY e "x">]><definition/>',  # a DTD
    ],
)
def test_a_document_the_schema_refuses_stops_the_start(tmp_path: Path, content: bytes) -> None:
    with pytest.raises(ConfigError) as raised:
        _load(tmp_path, content)
    assert raised.value.message_key == "config_invalid"


@pytest.mark.parametrize(
    "change",
    [
        ('key="log.level"', 'key="Level"'),
        ('scopes="system"', 'scopes="everyone"'),
        (' help="settings.help.log.level"', ""),
        ('type="enum"', 'type="list"'),
        ('scopes="system"', 'scopes="system" restart="maybe"'),
        ('scopes="system"', 'scopes="system" widget="slider"'),
        ('scopes="system"', 'scopes="system" widget="code" language="ini"'),
        ('scopes="system"', 'scopes="system" change="anyone"'),
        ('scopes="system"', 'scopes="system" env="log_level"'),
        ('scopes="system"', 'scopes="system" multiple="maybe"'),
        ('scopes="system"', 'scopes="system" unit="MB"'),
        ('scopes="system"', 'scopes="system" enabled-when="debug"'),
        ('scopes="system"', 'scopes="system" step="fine"'),
        ('scopes="system"', 'scopes="system" min="1e3"'),
    ],
)
def test_the_start_refuses_without_the_schema_what_the_schema_refuses(
    tmp_path: Path, change: tuple[str, str]
) -> None:
    content = _document(SETTING.replace(*change))
    path = tmp_path / "settings.xml"
    path.write_bytes(content)
    with pytest.raises(ConfigError):
        load_definition(path)  # as the start reads it
    with pytest.raises(ConfigError):
        load_definition(path, SCHEMA)


def test_location_hints_in_a_document_never_reach_the_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A document from a share may point elsewhere for its schema; the shipped one decides."""

    def no_network(*_args: object) -> None:
        raise AssertionError("the check went to the network")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    hints = (
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'xsi:schemaLocation="urn:aquarium:settings:1 http://198.51.100.7/settings.xsd" '
        'xsi:noNamespaceSchemaLocation="http://198.51.100.7/other.xsd" '
    )
    content = _document(SETTING).replace(b"<definition ", f"<definition {hints}".encode(), 1)
    assert read_document(content, SCHEMA, "settings.xml").tag.endswith("definition")


def test_the_start_reads_the_shipped_definition_as_the_schema_check_does() -> None:
    assert load_definition(FOLDER / "settings.xml") == DEFINITION


def test_the_start_refuses_a_key_defined_twice(tmp_path: Path) -> None:
    path = tmp_path / "settings.xml"
    path.write_bytes(_document(SETTING, SETTING))
    with pytest.raises(ConfigError) as raised:
        load_definition(path)
    assert raised.value.params["detail"] == "is defined twice"


def test_a_missing_definition_is_named(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as raised:
        load_definition(tmp_path / "settings.xml", SCHEMA)
    assert raised.value.message_key == "config_missing"


def test_renamed_and_removed_keys_are_read(tmp_path: Path) -> None:
    after = '<renamed from="log.verbosity" to="log.level"/><removed key="log.colour"/>'
    definition = _load(tmp_path, _document(SETTING, after=after))
    assert definition.renamed == {"log.verbosity": "log.level"}
    assert definition.removed == {"log.colour"}


def test_the_schema_holds_only_the_definition_exports_are_json() -> None:
    content = (
        b'<export xmlns="urn:aquarium:settings:1" program="aquarium" version="1.0.0" '
        b'created="2026-11-02T12:00:00Z"><value scope="user" subject="anna" key="ui.theme">'
        b"dark</value></export>"
    )
    with pytest.raises(ConfigError):
        read_document(content, SCHEMA, "export.xml")
