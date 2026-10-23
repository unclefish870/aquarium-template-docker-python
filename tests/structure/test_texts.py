"""Every text the program shows exists in every UI language (UI-15)."""

import ast
import typing
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.catalog.commands import COMMANDS
from app.catalog.model import Kind
from app.entrypoints.cli.parser import GLOBAL_OPTIONS
from app.kernel import errors
from app.kernel.exit_codes import ExitCode
from app.kernel.settings import Language, Source
from app.platform.config import load_app_config  # aquarium:block web
from app.platform.i18n import load_texts

ROOT = Path(__file__).resolve().parents[2]
TEXTS = load_texts(ROOT / "config" / "frontend" / "i18n")
ERRORS = {
    name
    for name, value in vars(errors).items()
    if isinstance(value, type) and issubclass(value, Exception)
}
TEXT_CALLS = {"text": 0, "message": 0, "ask": 1, "text_in": 1}


def _literal_keys() -> Iterator[tuple[str, str, set[str] | None]]:
    """Text keys written as literals, with the keyword arguments given; `None` if `**` passes more.

    Covers error messages and direct lookups.
    """
    for path in sorted((ROOT / "src").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            function = node.func
            name = function.id if isinstance(function, ast.Name) else getattr(function, "attr", "")
            position = 0 if name in ERRORS or name.endswith("Error") else TEXT_CALLS.get(name)
            if position is None or len(node.args) <= position:
                continue
            argument = node.args[position]
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                prefix = "error." if name in ERRORS or name.endswith("Error") else ""
                keywords = {k.arg for k in node.keywords if k.arg}
                given = None if any(k.arg is None for k in node.keywords) else keywords
                yield f"{path.relative_to(ROOT)}:{node.lineno}", prefix + argument.value, given


def _catalog_keys() -> Iterator[str]:
    for command in COMMANDS:
        yield f"command.{command.key}.summary"
        yield f"command.{command.key}.description"
        yield from (
            f"command.{command.key}.arguments.{argument.name}" for argument in command.arguments
        )
        yield from (
            f"secret.{argument.name}"
            for argument in command.arguments
            if argument.kind is Kind.SECRET
        )
    yield from (f"option.{key}" for _, key in GLOBAL_OPTIONS)
    yield from (f"exit_code.{code.name.lower()}" for code in ExitCode)
    yield from (f"settings.source.{source}" for source in Source if source is not Source.DEFAULT)


def test_every_language_has_the_same_keys() -> None:
    english = set(TEXTS["en"])
    for language, texts in TEXTS.items():
        assert set(texts) == english, language


def test_every_language_has_the_same_placeholders() -> None:
    for key, text in TEXTS["en"].items():
        for language, texts in TEXTS.items():
            assert _placeholders(texts[key]) == _placeholders(text), (language, key)


def test_every_offered_language_has_texts_and_english_always_exists() -> None:
    """UI-15: a project may offer German only; English texts stay for `--help --json` (CLI-06)."""
    assert set(typing.get_args(Language.__value__)) <= set(TEXTS)
    assert "en" in TEXTS


@pytest.mark.parametrize(("place", "key", "given"), list(_literal_keys()))
def test_every_literal_key_exists_with_its_placeholders(
    place: str, key: str, given: set[str] | None
) -> None:
    assert key in TEXTS["en"], place
    if given is not None:
        assert _placeholders(TEXTS["en"][key]) <= given, place


@pytest.mark.parametrize("key", list(_catalog_keys()))
def test_every_catalog_text_exists(key: str) -> None:
    assert key in TEXTS["en"]


# aquarium:begin block web
def test_every_changeable_setting_has_a_label_for_the_settings_page() -> None:
    shipped = load_app_config(ROOT / "config" / "backend" / "app_config.yaml")
    for key in shipped.user_overridable:
        assert f"settings.label.{key}" in TEXTS["en"], key


# aquarium:end block web


def _placeholders(text: str) -> set[str]:
    return {part.split("}", 1)[0] for part in text.split("{")[1:]}
