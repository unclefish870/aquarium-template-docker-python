"""User-visible texts from config/frontend/i18n/<language>.json (UI-15)."""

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
        return self._texts[language][key].format_map(params)

    def has(self, key: str) -> bool:
        """Tells whether a key exists."""
        return key in self._texts[self.language]

    def all_texts(self) -> dict[str, str]:
        """Returns every text of the current language with its placeholders (UI-15)."""
        return dict(self._texts[self.language])

    def templates(self, *prefixes: str) -> dict[str, str]:
        """Returns the texts below the prefixes with their placeholders, for Vue (UI-15)."""
        texts = self._texts[self.language]
        return {
            key: text
            for key, text in texts.items()
            if any(key.startswith(f"{prefix}.") for prefix in prefixes)
        }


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
