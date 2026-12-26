"""Every text the program shows exists in every UI language (UI-15)."""

import ast
import builtins
import importlib
import re
import sys
import typing
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

import blocks
from app.catalog.commands import COMMANDS
from app.catalog.model import Kind
from app.entrypoints.cli.parser import GLOBAL_OPTIONS
from app.entrypoints.web.openapi import SIGN_OUT_REASONS
from app.kernel import errors
from app.kernel.exit_codes import ExitCode
from app.kernel.settings import Language, Source
from app.modules.accounts.domain.account import Theme
from app.platform.i18n import load_texts, plural_forms
from blocks import sources
from conftest import shipped_definition

ROOT = Path(__file__).resolve().parents[2]
TEXTS = load_texts(ROOT / "config" / "frontend" / "i18n")
ERRORS = {
    name
    for name, value in vars(errors).items()
    if isinstance(value, type) and issubclass(value, Exception)
}
TEXT_CALLS = {"text": 0, "message": 0, "ask": 1, "text_in": 1}
# A text key written in the interface's code: `t("vue.app.overview")`, a route's title, a bundled
# `offline.*` text.
_FRONTEND_KEY = re.compile(r"""["'`]((?:vue|web|accounts|offline)(?:\.[a-z0-9_]+)+)["'`]""")


def _python_error(function: ast.expr) -> bool:
    """One of Python's own exceptions, such as `ValueError` or `json.JSONDecodeError`.

    Its text is for the developer, never a text key.
    """
    if isinstance(function, ast.Name):
        found = getattr(builtins, function.id, None)
    elif (
        isinstance(function, ast.Attribute)
        and isinstance(function.value, ast.Name)
        and function.value.id in sys.stdlib_module_names
    ):
        found = getattr(importlib.import_module(function.value.id), function.attr, None)
    else:
        return False
    return isinstance(found, type) and issubclass(found, BaseException)


def _sql_names(tree: ast.Module) -> tuple[set[str], set[str]]:
    """The names a module binds to SQLAlchemy: its modules (`sa`) and its functions (`text`)."""
    modules: set[str] = set()
    functions: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {
                alias.asname or alias.name.split(".")[0]
                for alias in node.names
                if alias.name.split(".")[0] == "sqlalchemy"
            }
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "sqlalchemy":
            functions |= {alias.asname or alias.name for alias in node.names}
    return modules, functions


def _sql_call(function: ast.expr, modules: set[str], functions: set[str]) -> bool:
    """A call of SQLAlchemy, such as `sa.text("(CURRENT_TIMESTAMP)")` in a revision: no text key."""
    if isinstance(function, ast.Name):
        return function.id in functions
    return (
        isinstance(function, ast.Attribute)
        and isinstance(function.value, ast.Name)
        and function.value.id in modules
    )


# The question of a job that waits for an approval has texts of its own (DAT-10).
_PREFIXES = {"ApprovalNeededError": "approval."}


def _literal_keys() -> Iterator[tuple[str, str, set[str] | None]]:
    """Text keys written as literals, with the keyword arguments given; `None` if `**` passes more.

    Covers error messages and direct lookups.
    """
    for path in sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules, functions = _sql_names(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            function = node.func
            if _sql_call(function, modules, functions):
                continue
            name = function.id if isinstance(function, ast.Name) else getattr(function, "attr", "")
            app_error = name in ERRORS or (name.endswith("Error") and not _python_error(function))
            position = 0 if app_error else TEXT_CALLS.get(name)
            if position is None or len(node.args) <= position:
                continue
            argument = node.args[position]
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                prefix = _PREFIXES.get(name, "error.") if app_error else ""
                keywords = {k.arg for k in node.keywords if k.arg}
                given = None if any(k.arg is None for k in node.keywords) else keywords
                yield f"{path.relative_to(ROOT)}:{node.lineno}", prefix + argument.value, given


def _catalog_keys() -> Iterator[str]:
    # The command palette names a command by `command.<key>.summary` as well (palette.ts).
    for command in COMMANDS:
        yield f"command.{command.key}.summary"
        yield f"command.{command.key}.description"
        yield from (command.argument_text(argument) for argument in command.arguments)
        yield from (
            f"secret.{argument.name}"
            for argument in command.arguments
            if argument.kind is Kind.SECRET
        )
    yield from (f"option.{key}" for _, key in GLOBAL_OPTIONS)
    yield from (f"exit_code.{code.name.lower()}" for code in ExitCode)
    yield from (f"settings.source.{source}" for source in Source if source is not Source.DEFAULT)


@pytest.mark.parametrize(
    ("call", "python"),
    [
        ("ValueError('x')", True),
        ("json.JSONDecodeError('x', '', 0)", True),
        ("tomllib.TOMLDecodeError('x')", True),
        ("ConfigError('config_invalid')", False),
        ("errors.ConfigError('config_invalid')", False),
        ("app.OwnError('x')", False),
    ],
)
def test_only_pythons_own_exceptions_are_no_text_keys(call: str, python: bool) -> None:
    function = cast("ast.Call", ast.parse(call, mode="eval").body).func
    assert _python_error(function) is python


def test_a_text_of_sqlalchemy_is_no_text_key() -> None:
    """UI-15: `sa.text(...)` of a revision is SQL; the translator's `text(...)` stays a key."""
    tree = ast.parse(
        "import sqlalchemy as sa\n"
        "from sqlalchemy import text as sql\n"
        "sa.text('(CURRENT_TIMESTAMP)')\n"
        "sql('SELECT 1')\n"
        "t.text('error.config_invalid')\n"
        "text('error.config_invalid')\n"
    )
    modules, functions = _sql_names(tree)
    calls = [node.func for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert [_sql_call(call, modules, functions) for call in calls] == [True, True, False, False]


def test_every_language_has_the_same_keys() -> None:
    english = set(TEXTS["en"])
    for language, texts in TEXTS.items():
        assert set(texts) == english, language


def test_every_language_has_the_same_placeholders() -> None:
    for key, text in TEXTS["en"].items():
        for language, texts in TEXTS.items():
            assert _placeholders(texts[key]) == _placeholders(text), (language, key)


# UI-04: the texts call the people who sign in users, never accounts, which a program may mean
# otherwise.
_ACCOUNT = {"en": re.compile(r"\b[Aa]ccounts?\b"), "de": re.compile(r"\bKont(?:o|en|os)\b")}


def test_the_texts_call_the_people_who_sign_in_users_never_accounts() -> None:
    for language, texts in TEXTS.items():
        found = [
            key
            for key, text in texts.items()
            if language in _ACCOUNT and _ACCOUNT[language].search(re.sub(r"\{[^}]*\}", "", text))
        ]
        assert found == [], language


def test_every_language_is_wired_everywhere() -> None:
    """UI-15: a language of the interface is in every place a language needs, and in no other.

    Its texts file, the type `Language`, the choices of `ui.language`, its entry in
    `config/build/blocks.toml` (English is Aquarium Core's) and its name in every texts file for
    the account page; English always, first (CLI-06).
    """
    offered = typing.get_args(Language.__value__)
    assert offered[0] == "en"
    assert set(TEXTS) == set(offered)
    assert shipped_definition().get("ui.language").choices == offered
    assert set(blocks.BLOCKS.get("language", {})) == set(offered) - {"en"}
    for language, texts in TEXTS.items():
        named = {key.rsplit(".", 1)[1] for key in texts if key.startswith("vue.account.languages.")}
        assert named == set(offered), language
    for code, entry in blocks.BLOCKS.get("language", {}).items():
        assert f"config/frontend/i18n/{code}.json" in entry["files"], code
        assert f"vue.account.languages.{code}" in entry["texts"], code


@pytest.mark.parametrize(("place", "key", "given"), list(_literal_keys()))
def test_every_literal_key_exists_with_its_placeholders(
    place: str, key: str, given: set[str] | None
) -> None:
    assert key in TEXTS["en"], place
    if given is not None:
        assert _placeholders(TEXTS["en"][key]) <= given, place


def _frontend_keys() -> Iterator[tuple[str, str]]:
    for path in sorted((ROOT / "frontend" / "src").rglob("*")):
        if path.suffix not in {".ts", ".vue"} or path.name == "generated.ts":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for found in _FRONTEND_KEY.finditer(line):
                yield f"{path.relative_to(ROOT)}:{number}", found[1]


@pytest.mark.parametrize(("place", "key"), list(_frontend_keys()))
def test_every_key_of_the_vue_app_exists(place: str, key: str) -> None:
    assert key in TEXTS["en"], place


def test_the_vue_app_uses_text_keys() -> None:
    assert len(list(_frontend_keys())) > 20


@pytest.mark.parametrize("theme", [theme.value for theme in Theme])
def test_every_theme_has_its_texts_in_the_vue_app(theme: str) -> None:
    """The keys the theme switch builds from the theme's name (ThemeSwitch.vue, palette.ts)."""
    assert f"vue.theme.{theme}" in TEXTS["en"]
    assert f"accounts.themes.{theme}" in TEXTS["en"]


@pytest.mark.parametrize("key", list(_catalog_keys()))
def test_every_catalog_text_exists(key: str) -> None:
    assert key in TEXTS["en"]


def test_every_defined_setting_has_its_texts_for_the_settings_page() -> None:
    definition = shipped_definition()
    keys = {label for _, label in definition.groups}
    for setting in definition.settings.values():
        keys |= {setting.label, setting.help}
    for language, texts in TEXTS.items():
        assert keys <= set(texts), (language, sorted(keys - set(texts)))


def _placeholders(text: str) -> set[str]:
    """`{name}`, and each counted number of `{name, plural, …}`, whose forms write it as `#`."""
    names: set[str] = set()
    parts: list[str] = []
    rest = text
    while (found := _PLURAL.search(rest)) is not None:
        forms, end = plural_forms(rest, found.end())
        names.add(found[1])
        parts += [rest[: found.start()], *forms.values()]
        rest = rest[end:]
    parts.append(rest)
    return names | {name for part in parts for name in re.findall(r"\{(\w+)\}", part)}


_PLURAL = re.compile(r"\{(\w+), plural,")
# A word in both forms at once, such as `file(s)`, `Datei(en)` or `Lauf/Läufe`, instead of the form
# of its number.
_BOTH_FORMS = re.compile(r"\w\((?:s|es|e|en|n|se)\)|\}\s+\w+/\w+")


def test_every_counted_word_takes_the_form_of_its_number() -> None:
    """UI-15: ICU's plural forms, each closed and with `other`; never a word in both forms."""
    for language, texts in TEXTS.items():
        for key, text in texts.items():
            for found in _PLURAL.finditer(text):
                forms, _ = plural_forms(text, found.end())
                assert "other" in forms, (language, key)
            assert not _BOTH_FORMS.search(text), (language, key)


# What the islands show, their own files and the app's components they use (frontend/src/islands/).
_ISLAND_SOURCES = (
    "frontend/src/islands",
    "frontend/src/components/PasswordStrength.vue",
    "frontend/src/components/StepsBar.vue",
    "frontend/src/transfer",
    "frontend/src/two-factor/QrCode.vue",  # aquarium:block two-factor
)


def _island_texts() -> tuple[str, ...]:
    """`TEXTS` of web/islands.py, read without setting Django up."""
    tree = ast.parse((ROOT / "src/app/entrypoints/web/islands.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        target = node.targets[0]
        if isinstance(target, ast.Name) and target.id == "TEXTS":
            return cast("tuple[str, ...]", ast.literal_eval(node.value))
    raise AssertionError("islands.py has no TEXTS")


def _island_keys() -> Iterator[tuple[str, str]]:
    for source in _ISLAND_SOURCES:
        found = ROOT / source
        for path in sorted(found.rglob("*")) if found.is_dir() else [found]:
            lines = path.read_text(encoding="utf-8").splitlines()
            yield from (
                (f"{path.relative_to(ROOT)}:{number}", key[1])
                for number, line in enumerate(lines, 1)
                for key in _FRONTEND_KEY.finditer(line)
            )


@pytest.mark.parametrize(("place", "key"), list(_island_keys()))
def test_every_text_of_an_island_comes_with_its_page(place: str, key: str) -> None:
    """UI-03: Django gives an island only the texts below `islands.TEXTS`, no request asks more."""
    assert key.startswith(_island_texts()), place


@pytest.mark.parametrize("reason", SIGN_OUT_REASONS)
def test_every_reason_of_a_sign_out_has_its_text(reason: str) -> None:
    """The page signed out builds the key from the reason (SignedOutIsland.vue)."""
    assert f"web.signed_out.reason_{reason.replace('-', '_')}" in TEXTS["en"]


# The code that may name a text key: the program, the interface, the scripts and the definitions of
# settings and blocks. The tests do not count, nor the built interface.
_KEY_USERS = ("src/", "frontend/src/", "frontend/build/", "scripts/", "config/")
_KEY_SKIPS = (
    "config/frontend/i18n/",
    "src/app/entrypoints/web/static/build/",
    "frontend/src/api/generated.ts",
)


def _code_naming_keys() -> str:
    return "\n".join(
        content
        for name in blocks.files()
        if name.startswith(_KEY_USERS)
        and not name.startswith(_KEY_SKIPS)
        and name.endswith((".py", ".ts", ".vue", ".html", ".js", ".toml", ".yaml", ".xml"))
        and (content := blocks.text(name)) is not None
    )


def _unused(keys: list[str], code: str) -> list[str]:
    """The keys no code names, whole or as the start of a key it builds (`f"cli.job_{state}"`).

    The code is read once: the names it holds, without a dot at their end, and the quoted starts
    a key is built from (followed by `${`, `{` or the closing quote); then each key is looked up.
    """
    named = {run.rstrip(".") for run in re.findall(r"(?<![\w.])[\w.]+", code)}
    built = set(re.findall(r"""["'`]([\w.]+)(?=\$\{|\{|["'`])""", code))
    unused = []
    for key in keys:
        if key in named:
            continue
        starts = [key[: cut.end()] for cut in re.finditer(r"[._]", key)]
        if not any(start in built for start in starts):
            unused.append(key)
    return unused


@pytest.mark.texts
def test_every_text_is_used() -> None:
    """UI-15: a text no code names any more is removed with that code, in every language."""
    assert _unused(sorted(TEXTS["en"]), _code_naming_keys()) == []


def test_the_check_for_unused_texts_finds_each_kind() -> None:
    code = 't("vue.app.title")\nkey = f"cli.job_{state}"\nprefix = "web.django.login."\n'
    keys = ["vue.app.title", "cli.job_stopped", "web.django.login.title", "web.yes", "vue.app"]
    assert _unused(keys, code) == ["web.yes", "vue.app"]
