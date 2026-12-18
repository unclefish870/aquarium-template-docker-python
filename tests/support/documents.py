"""The program's documents in their documentation languages (DOC-06), for the tests that read them.

`pyproject.toml` names the languages (`[tool.app.docs] languages`): with one, a document is
written in it; with several, it has one part per language in one file, the first first, each
under the language's own name (`## English`, `## Deutsch`). The names and the headings the tests
look for come from `config/build/doc_headings.toml`. The generated references are English
whatever the choice.
"""

import re
import tomllib
from pathlib import Path

# Any (QUA-02): the tables of a TOML file as tomllib reads them.
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
_APP: dict[str, Any] = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"][
    "app"
]
LANGUAGES: list[str] = _APP["docs"]["languages"]
# The working language (PLN-02): the records and the playground are written in it.
if "language" not in _APP.get("records", {}):
    raise RuntimeError(
        "pyproject.toml has no working language: add [tool.app.records] with language = "
        '"<code>" (the language the records and the playground are written in, e.g. "en")'
    )
WORKING_LANGUAGE: str = _APP["records"]["language"]
GENERATED = {"cli.md"}
# Per language: the name of its part, the frame of DOC-03, the sentence of the map link, the word
# of a planned function and the section headings the tests look for.
HEADINGS_PATH = ROOT / "config" / "build" / "doc_headings.toml"
LANGUAGE_HEADINGS: dict[str, dict[str, Any]] = tomllib.loads(
    HEADINGS_PATH.read_text(encoding="utf-8")
)
# The section headings the tests look for, by their English heading, in each language.
HEADINGS: dict[str, dict[str, str]] = {
    heading: {
        language: str(table["sections"][heading]) for language, table in LANGUAGE_HEADINGS.items()
    }
    for heading in LANGUAGE_HEADINGS["en"]["sections"]
}
PART_HEADINGS: dict[str, str] = {
    language: str(table["part"]) for language, table in LANGUAGE_HEADINGS.items()
}
# The frame of every document in docs/ except the map (DOC-03): the first and the last section,
# and between them, after the document's own topics, these five in this order where they appear.
FRAME: dict[str, tuple[str, ...]] = {
    language: tuple(table["frame"]) for language, table in LANGUAGE_HEADINGS.items()
}
_FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)


def anchor(heading: str) -> str:
    """The anchor GitHub gives a heading: lowercase, spaces as `-`, other signs left out."""
    return re.sub(r"[^\w\- ]", "", re.sub(r"[`*]", "", heading).lower()).replace(" ", "-")


def notice(languages: list[str]) -> str:
    """The line below the title of a document of several languages, with a link to each part."""
    names = [PART_HEADINGS[language] for language in languages]
    return "> " + " · ".join(f"[{name}](#{anchor(name)})" for name in names)


def parts(path: Path) -> dict[str, str]:
    """The document's text per language, without the title and the language headings."""
    text = path.read_text(encoding="utf-8").split("\n", 1)[1]
    if len(LANGUAGES) == 1 or path.name in GENERATED:
        return {"en" if path.name in GENERATED else LANGUAGES[0]: text}
    found: dict[str, str] = {}
    for index, language in enumerate(LANGUAGES):
        head = f"\n## {PART_HEADINGS[language]}\n"
        assert head in text, f"no part {PART_HEADINGS[language]!r}"
        part = text.split(head, 1)[1]
        if index + 1 < len(LANGUAGES):
            part = part.split(f"\n## {PART_HEADINGS[LANGUAGES[index + 1]]}\n", 1)[0]
        found[language] = part
    return found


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
