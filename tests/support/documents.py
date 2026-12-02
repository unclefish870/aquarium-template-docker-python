"""The program's documents in their documentation languages (DOC-06), for the tests that read them.

`pyproject.toml` names the languages (`[tool.app.docs] languages`): with one, a document is
written in it; with English and German, it has an English and a German part in one file. The
generated references are English whatever the choice.
"""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LANGUAGES: list[str] = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"][
    "app"
]["docs"]["languages"]
GENERATED = {"cli.md"}
# The section headings the tests look for, in each language a document may be written in.
HEADINGS = {
    "Exit codes": {"en": "Exit codes", "de": "Exit-Codes"},
    "Log events": {"en": "Log events", "de": "Log-Ereignisse"},
    "Settings": {"en": "Settings", "de": "Einstellungen"},
    "Tables": {"en": "Tables", "de": "Tabellen"},
    "What /config holds": {"en": "What /config holds", "de": "Was /config enthält"},
}
PART_HEADINGS = {"en": "English", "de": "Deutsch"}
# The frame of every document in docs/ except the map (DOC-03): the first and the last section,
# and between them, after the document's own topics, these five in this order where they appear.
FRAME = {
    "en": (
        "Overview",
        "Configuration",
        "Usage",
        "Checking",
        "Good practice",
        "Development and operation",
        "See also",
    ),
    "de": (
        "Überblick",
        "Konfiguration",
        "Benutzung",
        "Prüfen",
        "Gute Praxis",
        "Entwicklung und Betrieb",
        "Siehe auch",
    ),
}
_FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)


def parts(path: Path) -> dict[str, str]:
    """The document's text per language, without the title and the language headings."""
    text = path.read_text(encoding="utf-8").split("\n", 1)[1]
    if len(LANGUAGES) == 1 or path.name in GENERATED:
        return {"en" if path.name in GENERATED else LANGUAGES[0]: text}
    english, german = text.split("\n## Deutsch\n", 1)
    return {"en": english.split("\n## English\n", 1)[1], "de": german}


def section(part: str, heading: str, language: str) -> str:
    """The section under a heading, down to the next heading of the same or a higher level."""
    name = HEADINGS[heading][language]
    found = re.search(rf"^(#+) {re.escape(name)}\n", part, re.MULTILINE)
    assert found, f"no section {name!r}"
    level = len(found.group(1))
    rest = part[found.end() :]
    end = re.search(rf"^#{{1,{level}}} ", rest, re.MULTILINE)
    return rest[: end.start()] if end else rest


def top_sections(part: str) -> list[str]:
    """The headings of a part at its highest level, outside code blocks."""
    found = re.findall(r"^(#+) (.+)$", _FENCE.sub("", part), re.MULTILINE)
    if not found:
        return []
    level = min(len(marks) for marks, _ in found)
    return [name.strip() for marks, name in found if len(marks) == level]
