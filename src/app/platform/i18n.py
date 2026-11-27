"""User-visible texts from config/frontend/i18n/<language>.json (UI-15).

A number that names something counted takes its words in the form of the number, as ICU writes
it: `{files, plural, one {# file} other {# files}}`. `#` stands for the number; `=0` and the
like pick an exact number before the category; `other` is always there. The Vue app does the same
with the browser's plural rules (frontend/src/texts.ts); here a number is `one` exactly when it
is 1, the rule of English and German, and another language's further categories fall to `other`.
"""

import re
from collections.abc import Mapping
from pathlib import Path

from app.kernel.errors import ConfigError, InvocationError
from app.platform.files import Document, read_json

# Descriptions in `--help --json` are always given in English too (CLI-06).
ENGLISH = "en"


class Translator:
    """Looks up texts by dotted key, for example `error.path_not_allowed`.

    Args:
        texts: Per language code, the texts by dotted key.
        language: The language of `text()`.

    Raises:
        SettingsError: The language has no text file.
    """

    def __init__(self, texts: Mapping[str, Mapping[str, str]], language: str) -> None:
        if language not in texts:
            raise InvocationError(
                "language_unknown", language=language, available=", ".join(sorted(texts))
            )
        self._texts = texts
        self.language = language

    @property
    def languages(self) -> tuple[str, ...]:
        """The available language codes, sorted."""
        return tuple(sorted(self._texts))

    def with_language(self, language: str) -> Translator:
        """Returns a translator for another language with the same texts."""
        return Translator(self._texts, language)

    def text(self, key: str, /, **params: object) -> str:
        """Returns a key's text in the current language, placeholders like `{path}` filled in.

        Raises:
            KeyError: The key does not exist; the structural tests keep every language complete.
        """
        return self.text_in(self.language, key, **params)

    def text_in(self, language: str, key: str, /, **params: object) -> str:
        """Returns the text of a key in the given language."""
        return fill(self._texts[language][key], params)

    def has(self, key: str) -> bool:
        """Tells whether a key exists."""
        return key in self._texts[self.language]

    def all_texts(self) -> dict[str, str]:
        """Returns every text of the current language with its placeholders (UI-15)."""
        return dict(self._texts[self.language])


_PLURAL = re.compile(r"\{(\w+), plural,")
_FORM = re.compile(r"\s*(=\d+|zero|one|two|few|many|other)\s*\{")


def fill(text: str, params: Mapping[str, object]) -> str:
    """The text with its plural forms chosen and its placeholders filled in.

    Raises:
        ValueError: A plural form is not closed or has no `other`.
    """
    return _plurals(text, params).format_map(params)


def _plurals(text: str, params: Mapping[str, object]) -> str:
    """Replaces each `{name, plural, …}` by the form of `name`, `#` by `{name}`."""
    parts: list[str] = []
    rest = text
    while (found := _PLURAL.search(rest)) is not None:
        name = found[1]
        forms, end = plural_forms(rest, found.end())
        if "other" not in forms:
            raise ValueError(f"the plural form of {name} has no other: {text}")
        number = _number(params.get(name))
        exact = forms.get(f"={number:g}") if number is not None else None
        chosen = exact or forms.get(_category(number)) or forms["other"]
        parts += [rest[: found.start()], chosen.replace("#", "{" + name + "}")]
        rest = rest[end:]
    return "".join(parts) + rest


def plural_forms(text: str, start: int) -> tuple[dict[str, str], int]:
    """The forms of a plural block whose selectors begin at `start`, and the index after it.

    Raises:
        ValueError: The block is not closed.
    """
    forms: dict[str, str] = {}
    position = start
    while (form := _FORM.match(text, position)) is not None:
        depth, index = 1, form.end()
        while depth and index < len(text):
            depth += {"{": 1, "}": -1}.get(text[index], 0)
            index += 1
        if depth:
            raise ValueError(f"a plural form is not closed: {text}")
        forms[form[1]] = text[form.end() : index - 1]
        position = index
    closing = text.find("}", position)
    if closing < 0 or text[position:closing].strip():
        raise ValueError(f"a plural block is not closed: {text}")
    return forms, closing + 1


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value


def _category(number: float | None) -> str:
    return "one" if number == 1 else "other"


def load_texts(folder: Path) -> dict[str, dict[str, str]]:
    """Reads every `<language>.json` in the folder into texts by dotted key.

    Args:
        folder: The folder config/frontend/i18n/.

    Returns:
        Per language code, the texts by dotted key.

    Raises:
        ConfigError: A file is invalid, holds something other than texts, or the folder has no
            English file.
    """
    texts = {path.stem: _flatten(read_json(path), path) for path in sorted(folder.glob("*.json"))}
    if ENGLISH not in texts:
        raise ConfigError("config_missing", file=str(folder / f"{ENGLISH}.json"))
    return texts


def _flatten(tree: Document, path: Path, prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in tree.items():
        if isinstance(value, dict):
            flat.update(_flatten(value, path, f"{prefix}{key}."))
        elif isinstance(value, str):
            flat[f"{prefix}{key}"] = value
        else:
            raise ConfigError(
                "config_key_invalid", file=str(path), key=prefix + key, detail="must be a text"
            )
    return flat
