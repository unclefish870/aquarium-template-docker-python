"""The template's README, its German version and its page on Aquarium Core match the repository.

QUA-13, DOC-10.

Every link leads to a file and, in a document, to a heading; every figure is the one of its
source; the text keeps its plain style; the German version has the structure of the English one.
The setup step replaces the README with the project's own and removes the other pages and this
folder (SET-04).
"""

import json
import re
import tomllib
from pathlib import Path

# reads the texts of the repository, or starts a program that may (QUA-14)
import pytest

import prune
from app.catalog.verbs import FIXED
from blocks import ROOT, files

pytestmark = pytest.mark.texts

README = ROOT / "README.md"
GERMAN = ROOT / "README.de.md"
CORE = ROOT / "AQUARIUM_CORE.md"
BEFORE = ROOT / "BEFORE_YOU_START.md"
BEFORE_GERMAN = ROOT / "BEFORE_YOU_START.de.md"
VARIANTS = sorted((ROOT / "variants").glob("*/README.md"))
VARIANTS_GERMAN = [page.with_name("README.de.md") for page in VARIANTS]
PAGES = (README, GERMAN, CORE, BEFORE, BEFORE_GERMAN, *VARIANTS, *VARIANTS_GERMAN)
_CODE = re.compile(r"^ *```(bash|text|python)\n(.*?)^ *```", re.MULTILINE | re.DOTALL)
_FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
_MARKDOWN_LINK = re.compile(r"\]\(([^)\s]+)\)")
_HTML_LINK = re.compile(r'(?:href|src|srcset)="([^"]+)"')
_HEADING = re.compile(r"^#{1,6} +(.+?) *$", re.MULTILINE)
_TEST = re.compile(r"^(?:async )?def test_", re.MULTILINE)
_CASE = re.compile(r"^\s*(?:it|test)(?:\.each\([^)]*\))?\(", re.MULTILINE)
_CLAIM = re.compile(
    r"more than ([\d,]+) test functions in Python "
    r"and more than ([\d,]+) test cases in TypeScript"
)
# An en dash and an em dash, by their code points.
_DASHES = ("\u2013", "\u2014")


def _readme() -> str:
    return README.read_text(encoding="utf-8")


def _core() -> str:
    return CORE.read_text(encoding="utf-8")


def _anchors(document: str) -> set[str]:
    """The anchors GitHub gives the headings of a Markdown document."""
    anchors = set()
    for heading in _HEADING.findall(_FENCE.sub("", document)):
        plain = re.sub(r"[`*]", "", heading).lower()
        anchors.add(re.sub(r"[^\w\- ]", "", plain).replace(" ", "-"))
    return anchors


def _links(document: str) -> list[str]:
    text = _FENCE.sub("", document)
    return _MARKDOWN_LINK.findall(text) + _HTML_LINK.findall(text)


def test_every_link_of_the_pages_leads_somewhere() -> None:
    broken = []
    for page in PAGES:
        for link in _links(page.read_text(encoding="utf-8")):
            if link.startswith(("https://", "http://")):
                continue
            path, _, anchor = link.partition("#")
            target = page.parent / path if path else page
            named = page.relative_to(ROOT)
            if not target.exists():
                broken.append(f"{named}: {link}: no such file")
            elif (
                anchor
                and target.suffix == ".md"
                and anchor not in _anchors(target.read_text(encoding="utf-8"))
            ):
                broken.append(f"{named}: {link}: no such heading")
    assert broken == []


def test_the_pages_are_written_in_plain_sentences() -> None:
    """Neither an en dash nor an em dash: a sentence ends, or a colon leads on."""
    lines = [
        f"{page.name}:{number}"
        for page in PAGES
        for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1)
        if any(dash in line for dash in _DASHES)
    ]
    assert lines == []


def _structure(document: str) -> dict[str, object]:
    """What a translation keeps: headings, tables, code, links to files and folded parts."""
    text = _FENCE.sub("", document)
    tables, rows = [], 0
    for line in [*text.splitlines(), ""]:
        if line.startswith("|"):
            rows += 1
        elif rows:
            tables.append(rows)
            rows = 0
    links = _links(document)
    return {
        "headings": [len(marks) for marks in re.findall(r"^(#{1,6}) ", text, re.MULTILINE)],
        "tables": tables,
        "code": _CODE.findall(document),
        "diagrams": document.count("```mermaid"),
        # a link to the other language of a page leads to the page of its own language
        "files": [
            link.replace(".de.md", ".md")
            for link in links
            if not link.startswith("#") and "README" not in link
        ],
        "anchors": sum(link.startswith("#") for link in links),
        "folded": document.count("<details>"),
    }


def test_the_german_readme_has_the_structure_of_the_english_one() -> None:
    """Same sections, tables, commands, pictures and links; only the words differ."""
    english = _structure(_readme())
    german = _structure(GERMAN.read_text(encoding="utf-8"))
    for part, value in english.items():
        assert german[part] == value, part
    assert '<a href="README.de.md">Deutsch</a>' in _readme()
    assert '<a href="README.md">English</a>' in GERMAN.read_text(encoding="utf-8")


def test_the_german_notes_before_the_start_have_the_structure_of_the_english_ones() -> None:
    """The page the README sends a newcomer to says the same in both languages."""
    english = BEFORE.read_text(encoding="utf-8")
    german = BEFORE_GERMAN.read_text(encoding="utf-8")
    assert _structure(german) == _structure(english)
    assert "](BEFORE_YOU_START.md)" in _readme()
    assert "](BEFORE_YOU_START.de.md)" in GERMAN.read_text(encoding="utf-8")


def test_every_variant_has_its_page_in_both_languages() -> None:
    """The README of the family leads to the page of each variant there is, and each back."""
    known = prune.variant_names(prune.load_manifest(ROOT))
    assert [page.parent.name for page in VARIANTS] == known
    for english, german in zip(VARIANTS, VARIANTS_GERMAN, strict=True):
        folder = english.parent.relative_to(ROOT).as_posix()
        assert f"]({folder}/README.md)" in _readme()
        assert f"]({folder}/README.de.md)" in GERMAN.read_text(encoding="utf-8")
        texts = english.read_text(encoding="utf-8"), german.read_text(encoding="utf-8")
        assert _structure(texts[1]) == _structure(texts[0])
        assert "](README.de.md)" in texts[0] and "](README.md)" in texts[1]
        for family, own in zip((README, GERMAN), texts, strict=True):
            # the first link below the badges leads to the table of the family
            table = re.search(r'<a href="(#[^"]+)">', family.read_text(encoding="utf-8"))
            assert table is not None
            assert f"](../../{family.name}{table.group(1)})" in own
        # the shared parts stand once, on the page of the family
        shared = set(_HEADING.findall(_readme())) & set(_HEADING.findall(texts[0]))
        assert shared == set()


def test_no_page_offers_a_variant_that_is_not_there() -> None:
    """A variant without files says in the table of the family that it is on its way."""
    there = {page.parent.name for page in VARIANTS}
    rows = re.findall(r"^\| \*\*\[Aquarium (\w+)\].*\| ([^|]+) \|$", _readme(), re.MULTILINE)
    assert [name for name, _ in rows] == ["Cove", "Reef", "Atoll"]
    for name, state in rows:
        assert (state == "**ready to use**") == (name.lower() in there), name


def test_the_badge_of_the_release_never_shows_a_candidate() -> None:
    """The version of `main` may be that of a candidate; GitHub's latest release never is one."""
    badges = {
        re.search(r'<a href="([^"]+)"><img src="([^"]+)" alt="Release">', page.read_text("utf-8"))
        for page in (README, GERMAN)
    }
    for badge in badges:
        assert badge is not None
        assert badge.group(1).endswith("/releases/latest")
        assert "img.shields.io/github/v/release/" in badge.group(2)
        assert "include_prereleases" not in badge.group(2)


def test_the_counts_of_the_readme_are_those_of_the_repository() -> None:
    readme = _readme()
    assert "There are specific skills and rules for each area of Aquarium." in readme
    # the numbers of skills and rules change too often to be named
    assert re.search(r"\b\d+ (?:skills|rules)\b", readme) is None

    assert f"There are {len(FIXED)} of them" in readme  # the fixed verbs of CLI-04

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    contracts = len(project["tool"]["importlinter"]["contracts"])
    assert f"{contracts} import contracts" in readme


def test_the_readme_claims_no_more_tests_than_there_are() -> None:
    readme = _readme()
    names = files()
    python = sum(
        len(_TEST.findall((ROOT / name).read_text(encoding="utf-8")))
        for name in names
        if name.startswith("tests/") and name.endswith(".py")
    )
    typescript = sum(
        len(_CASE.findall((ROOT / name).read_text(encoding="utf-8")))
        for name in names
        if name.startswith("frontend/") and name.endswith(".test.ts")
    )
    claimed = _CLAIM.search(readme)
    assert claimed is not None
    assert python > int(claimed.group(1).replace(",", ""))
    assert typescript > int(claimed.group(2).replace(",", ""))


def test_the_entry_the_readme_shows_is_the_one_of_the_catalog() -> None:
    """The entry of the command catalog the README prints is in the code, line for line."""
    shown = re.search(r"^```python\n(TYPE_ERROR = Command\(\n.*?^\)\n)```", _readme(), _FENCE.flags)
    assert shown is not None
    assert shown.group(1) in (ROOT / "src/app/catalog/commands.py").read_text(encoding="utf-8")


def test_the_time_budgets_of_the_gates_are_those_of_the_rule() -> None:
    """The README names the budgets of QUA-14 and no others."""
    rules = (ROOT / ".agents/skills/aquarium-testing/references/rules-testing.md").read_text(
        encoding="utf-8"
    )
    table = rules.split("## QUA-14 ")[1].split("\n## ")[0]
    budgets = dict(
        re.findall(r"^\| `(fast|check|verify|full)` \|[^|]*\| ([^|]+?) \|", table, re.MULTILINE)
    )
    assert budgets == {
        "fast": "≤ 3 min",
        "check": "≤ 4 min",
        "verify": "≤ 10 min",
        "full": "≤ 15 min",
    }
    sentence = (
        "3 minutes before every commit, 4 minutes after a step, 10 minutes at the end of a "
        "milestone and 15 minutes before a release"
    )
    assert sentence in " ".join(_readme().split())


def test_the_figures_of_the_load_test_are_those_of_the_operations_document() -> None:
    page = _core()
    operations = (ROOT / "docs/operations.md").read_text(encoding="utf-8")
    table = operations.split("## Load test")[1].split("\n## ")[0]
    rows = re.findall(r"^\| (x86-64|ARM64) \| (\d+) \| ([\d.]+ s)", table, re.MULTILINE)
    assert len(rows) == 2
    for architecture, requests, slowest in rows:
        assert f"| {architecture} | {requests} | {slowest} |" in page


def _major_minor(version: str) -> str:
    return ".".join(version.split(".")[:2])


def test_the_badges_name_the_pinned_versions() -> None:
    readme = _readme()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    python = re.fullmatch(r"==(\d+\.\d+)\.\*", project["requires-python"])
    assert python is not None
    assert f"badge/python-{python.group(1)}-" in readme
    for package in ("django", "granian"):
        pin = next(item for item in project["dependencies"] if item.startswith(f"{package}=="))
        assert f"badge/{package}-{_major_minor(pin.split('==')[1])}-" in readme
    frontend = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    for label, package in (("vue", "vue"), ("tabler", "@tabler/core")):
        assert f"badge/{label}-{_major_minor(frontend['dependencies'][package])}-" in readme
    assert f"License: {project['license']}" in readme
    assert "label=docker&amp;message=linux/amd64%20%C2%B7%20linux/arm64" in readme


# The repositories of projects that left GitHub, where they live now.
_ELSEWHERE = {
    # CodeMirror moved; its codemirror/dev on GitHub is archived and names this address.
    "https://code.haverbeke.berlin/codemirror/dev",
}


def test_every_external_stack_link_points_to_its_repository() -> None:
    """Every third-party stack link in the Tech stack section points to its repository: on GitHub,
    or where a project that left GitHub lives now."""
    section = _readme().split("## Tech stack", 1)[1].split("\n## ", 1)[0]
    external = [link for link in _links(section) if link.startswith(("https://", "http://"))]
    assert external
    elsewhere = {link for link in external if not link.startswith("https://github.com/")}
    assert elsewhere == _ELSEWHERE


def test_the_pages_and_their_pictures_go_in_the_setup_step() -> None:
    """They show the template, not the program a project builds (SET-04)."""
    blocks = tomllib.loads((ROOT / "config/build/blocks.toml").read_text(encoding="utf-8"))
    template_only = blocks["template_only"]["files"]
    assert {page.name for page in PAGES} <= set(template_only)
    pictures = {
        str(Path(link).parent)
        for page in PAGES
        for link in _links(page.read_text(encoding="utf-8"))
        if link.endswith((".png", ".svg", ".jpg", ".webp"))
        and not link.startswith(("https://", "http://"))
    }
    assert {f"{folder}/**" for folder in pictures} <= set(template_only)
