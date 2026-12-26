"""The documentation matches the program and has the form of its languages (DOC-06, DOC-10)."""

import re
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

import documents
import generate_docs
from app.bootstrap import MODULE_SETTINGS
from app.catalog.commands import COMMANDS
from app.catalog.model import Command
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.platform.config import setting_keys, yaml_only_keys
from blocks import sources
from conftest import shipped_definition
from documents import (
    FRAME,
    GENERATED,
    LANGUAGE_HEADINGS,
    LANGUAGES,
    PART_HEADINGS,
    notice,
    parts,
    section,
    top_sections,
)

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

ROOT = Path(__file__).resolve().parents[2]
DOCS = sorted((ROOT / "docs").glob("*.md"))


def _table_names(path: Path, heading: str) -> list[set[str]]:
    """The names in the first column of a section's table, in every language of the document."""
    return [
        set(re.findall(r"^\| `([^`]+)` \|", section(part, heading, language), re.MULTILINE))
        for language, part in parts(path).items()
    ]


def test_the_command_reference_is_generated_from_the_catalog() -> None:
    assert (ROOT / "docs" / "cli.md").read_text(encoding="utf-8") == generate_docs.render()


def test_a_plain_text_shows_word_for_word_in_markdown() -> None:
    plain = generate_docs._plain
    assert plain("such as *.raw or **/x") == r"such as \*.raw or \*\*/x"
    assert plain("settings-<time>.xml | `a` [b] \\") == r"settings-\<time\>.xml \| \`a\` \[b\] \\"
    assert plain("web.backup_key") == "web.backup_key"


def test_the_table_of_the_settings_users_change_is_generated_from_their_definition() -> None:
    assert (ROOT / "docs" / "configuration.md").read_text(
        encoding="utf-8"
    ) == generate_docs.render_settings()


def test_the_tables_of_what_the_program_keeps_are_generated_from_the_data_map() -> None:
    assert (ROOT / "docs" / "data.md").read_text(encoding="utf-8") == generate_docs.render_data()


def test_every_part_of_a_document_gets_its_generated_table() -> None:
    """DOC-06: a document in several languages has the region in each part, each the same table."""
    region = "<!-- generated: data config -->\nold\n<!-- end generated -->"
    two = f"## English\n\n{region}\n\n---\n\n## Français\n\n{region}\n"
    filled = generate_docs._filled(two, "data config", "| new |\n")
    assert filled.count("<!-- generated: data config -->\n| new |\n<!-- end generated -->") == 2
    assert "old" not in filled
    with pytest.raises(ValueError, match="needs a region"):
        generate_docs._filled("## English\n", "data config", "| new |\n")


def test_the_openapi_document_is_generated_from_the_catalog() -> None:
    assert (ROOT / "docs" / "openapi.json").read_text(
        encoding="utf-8"
    ) == generate_docs.render_openapi()


def test_the_api_client_of_the_browser_is_generated_from_the_catalog() -> None:
    generated = ROOT / "frontend" / "src" / "api" / "generated.ts"
    assert generated.read_text(encoding="utf-8") == generate_docs.render_client()


def test_every_exit_code_is_documented() -> None:
    for documented in _table_names(ROOT / "docs" / "operations.md", "Exit codes"):
        assert documented == {str(code.value) for code in ExitCode}


def test_every_log_event_is_documented() -> None:
    for documented in _table_names(ROOT / "docs" / "operations.md", "Log events"):
        assert documented == {event.value for event in Event}


def test_every_setting_and_environment_variable_is_documented() -> None:
    environment = shipped_definition().environment()
    path = ROOT / "docs" / "configuration.md"
    for documented in _table_names(path, "Settings"):
        assert documented == {*setting_keys(MODULE_SETTINGS), *yaml_only_keys(MODULE_SETTINGS)}
    for part in parts(path).values():
        for key, variable in environment.items():
            assert re.search(rf"^\| `{re.escape(key)}` \|.*\| `{variable}` \|", part, re.MULTILINE)


def test_a_documented_list_default_is_the_list_of_app_config() -> None:
    """A default that is a list names every entry of `config/backend/app_config.yaml`, no other."""
    config = yaml.safe_load((ROOT / "config/backend/app_config.yaml").read_text(encoding="utf-8"))
    row = re.compile(r"^\| `([a-z_]+\.[a-z_.]+)` \| [^|]* \| ([^|]*) \|", re.MULTILINE)
    checked = 0
    for part in parts(ROOT / "docs" / "configuration.md").values():
        for key, default in row.findall(part):
            value: object = config
            for step in key.split("."):
                value = value.get(step) if isinstance(value, dict) else None
            if isinstance(value, list):
                assert set(re.findall(r"`([^`]+)`", default)) == {str(v) for v in value}, key
                checked += 1
    assert checked


@pytest.mark.parametrize("path", DOCS, ids=lambda path: path.name)
def test_every_document_has_the_form_of_the_documentation_languages(path: Path) -> None:
    """DOC-06: one language without language headings, or one part per language, all alike."""
    text = path.read_text(encoding="utf-8")
    names = "|".join(re.escape(name) for name in PART_HEADINGS.values())
    if len(LANGUAGES) == 1 or path.name in GENERATED:
        assert not re.search(rf"^## ({names})$", text, re.MULTILINE)
        assert not re.search(r"^> \[[^\]]+\]\(#[^)]+\) · \[", text, re.MULTILINE)
        return
    assert notice(LANGUAGES) in text
    for language in LANGUAGES[1:]:
        assert f"\n---\n\n## {PART_HEADINGS[language]}\n" in text
    first, *others = parts(path).values()
    blocks = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
    tables = re.compile(r"^\|.*\|$", re.MULTILINE)
    for other in others:
        assert re.findall(r"^#+ ", first, re.MULTILINE) == re.findall(r"^#+ ", other, re.MULTILINE)
        assert blocks.findall(first) == blocks.findall(other)
        assert len(tables.findall(first)) == len(tables.findall(other))


def test_a_document_in_english_and_german_is_read_per_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A project that chose English and German: each part is found, and its sections."""
    monkeypatch.setattr(documents, "LANGUAGES", ["en", "de"])
    path = tmp_path / "operations.md"
    path.write_text(
        "# Operations · Betrieb\n\n"
        + notice(["en", "de"])
        + "\n\n## English\n\n### Exit codes\n\n| `0` | ok |\n\n### Logs\n\nx\n\n---\n\n"
        "## Deutsch\n\n### Exit-Codes\n\n| `0` | gut |\n\n### Logs\n\nx\n",
        encoding="utf-8",
    )
    found = documents.parts(path)
    assert list(found) == ["en", "de"]
    assert [
        documents.section(part, "Exit codes", language).strip() for language, part in found.items()
    ] == ["| `0` | ok |", "| `0` | gut |"]


FRAMED = [path for path in DOCS if path.name != "README.md"]


@pytest.mark.parametrize("path", FRAMED, ids=lambda path: path.name)
def test_every_document_has_the_frame(path: Path) -> None:
    """DOC-03: `Overview` first, `See also` last, the five frame sections after its own topics."""
    for language, part in parts(path).items():
        frame = FRAME[language]
        names = top_sections(part)
        assert names[:1] == [frame[0]], f"{language}: the first section is not {frame[0]!r}"
        assert names[-1:] == [frame[-1]], f"{language}: the last section is not {frame[-1]!r}"
        inner = names[1:-1]
        middle = [name for name in inner if name in frame[1:-1]]
        assert middle == sorted(middle, key=frame.index), f"{language}: frame order {middle}"
        assert inner[len(inner) - len(middle) :] == middle, (
            f"{language}: a topic stands after {middle[0] if middle else ''!r}"
        )


def test_the_map_names_every_file_and_folder_of_docs_and_nothing_else() -> None:
    """DOC-03: `docs/README.md` has a row for everything in `docs/`, and no row without a file.

    A folder with a README is linked by it, which opens outside GitHub too.
    """
    text = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"^\| \[[^\]]+\]\(([^)]+)\) \|", text, re.MULTILINE)
    named = {link.removesuffix("README.md") for link in links}
    present = {
        path.name + ("/" if path.is_dir() else "")
        for path in (ROOT / "docs").iterdir()
        if path.name != "README.md"
    }
    assert named == present


_FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)
_LINK = re.compile(r"\]\(([^)\s]+)\)")
_HEADING = re.compile(r"^#{1,6} +(.+?) *$", re.MULTILINE)


def _anchors(text: str) -> set[str]:
    """The anchors GitHub gives the headings of a Markdown document."""
    anchors = set()
    for heading in _HEADING.findall(_FENCE.sub("", text)):
        plain = re.sub(r"[`*]", "", heading).lower()
        anchors.add(re.sub(r"[^\w\- ]", "", plain).replace(" ", "-"))
    return anchors


@pytest.mark.parametrize("path", DOCS, ids=lambda path: path.name)
def test_every_link_of_a_document_leads_to_a_file_and_heading(path: Path) -> None:
    """A link between the documents opens the file, and the heading it names is there."""
    broken = []
    for link in _LINK.findall(_FENCE.sub("", path.read_text(encoding="utf-8"))):
        if link.startswith(("https://", "http://", "mailto:")):
            continue
        file, _, anchor = link.partition("#")
        target = (path.parent / file).resolve() if file else path
        if not target.exists():
            broken.append(f"{link}: no such file")
        elif (
            anchor
            and target.suffix == ".md"
            and anchor not in _anchors(target.read_text(encoding="utf-8"))
        ):
            broken.append(f"{link}: no such heading")
    assert broken == []


def test_the_frame_is_found_in_both_parts_and_out_of_code_blocks() -> None:
    """Guards the helper: a heading inside a code block is no section, each part has its frame."""
    part = "### Overview\n\nx\n\n```bash\n# not a heading\n```\n\n#### Detail\n\n### See also\n"
    assert top_sections(part) == ["Overview", "See also"]


def test_every_documentation_language_has_its_headings() -> None:
    """DOC-06: each language once, English first when chosen, and each with every heading."""
    assert LANGUAGES
    assert len(set(LANGUAGES)) == len(LANGUAGES)
    assert "en" not in LANGUAGES or LANGUAGES[0] == "en"
    english = LANGUAGE_HEADINGS["en"]
    for language in LANGUAGES:
        table = LANGUAGE_HEADINGS.get(language)
        assert table is not None, f"{language}: no table in config/build/doc_headings.toml"
        assert set(table) == set(english), language
        assert set(table["sections"]) == set(english["sections"]), language
        assert len(table["frame"]) == len(english["frame"]), language


def test_a_document_in_three_languages_is_read_per_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DOC-06: a language besides English and German is a part of its own, by its name."""
    monkeypatch.setattr(documents, "LANGUAGES", ["en", "de", "fr"])
    monkeypatch.setitem(documents.PART_HEADINGS, "fr", "Français")
    path = tmp_path / "ui.md"
    path.write_text(
        "# Interface\n\n" + notice(["en", "de", "fr"]) + "\n\n## English\n\nen\n\n---\n\n"
        "## Deutsch\n\nde\n\n---\n\n## Français\n\nfr\n",
        encoding="utf-8",
    )
    assert notice(["en", "de", "fr"]) == (
        "> [English](#english) · [Deutsch](#deutsch) · [Français](#français)"
    )
    assert {key: part.strip("\n-") for key, part in documents.parts(path).items()} == {
        "en": "en",
        "de": "de",
        "fr": "fr",
    }


# Places the documents name that the template does not ship: the project fills them.
NOT_SHIPPED = {
    "frontend/reports/treemap.html",  # written by scripts/vue.py treemap, never committed
    "frontend/reports/screenshots/",  # written by a visual comparison that failed, never committed
    "src/app/entrypoints/web/static/build/vue/",  # written by scripts/vue.py build, never committed
}


@pytest.mark.parametrize("path", DOCS, ids=lambda path: path.name)
def test_every_file_test_and_name_the_documents_point_to_exists(path: Path) -> None:
    """A row of the threat model or a pointer in the text must lead to code that is there."""
    text = path.read_text(encoding="utf-8")
    places = r"(?:src|tests|scripts|frontend|config|data|docs)/[^`\s<>*]+"
    for place in set(re.findall(rf"`({places})`", text)) - NOT_SHIPPED:
        assert (ROOT / place.rstrip(":")).exists(), place
    for file, names in re.findall(rf"`({places}\.(?:py|ts))`: ((?:`test_\w+`(?:, )?)+)", text):
        source = (ROOT / file).read_text(encoding="utf-8")
        for name in re.findall(r"`(test_\w+)`", names):
            assert f"def {name}(" in source, f"{file}: {name}"
    for file, names in re.findall(rf"`({places}\.py)` \(((?:`\w+(?:\.\w+)?`(?:, )?)+)\)", text):
        source = (ROOT / file).read_text(encoding="utf-8")
        for name in re.findall(r"`(\w+(?:\.\w+)?)`", names):
            assert re.search(rf"\b{name.rsplit('.', 1)[-1]}\b", source), f"{file}: {name}"


def test_the_threat_model_is_read_by_the_pointer_check() -> None:
    """Guards the patterns above: they find the tests and names of docs/security.md."""
    text = (ROOT / "docs" / "security.md").read_text(encoding="utf-8")
    assert len(re.findall(r"`tests/[^`]+\.py`: `test_", text)) > 50
    assert len(re.findall(r"`src/[^`]+\.py` \(`", text)) > 30


def test_every_database_table_is_documented() -> None:
    """DOC-10: every table of the models and the reference migrations has a row in docs/data.md.

    Django's own tables (auth, sessions, migrations) are Django's documentation's.
    """
    models = [path.read_text(encoding="utf-8") for path in sources(pattern="models.py")]
    modeled = {m.group(1) for text in models for m in re.finditer(r'db_table = "(\w+)"', text)}
    assert {"job", "event", "web_account"} <= modeled
    created = modeled
    for language, part in parts(ROOT / "docs" / "data.md").items():
        tables = section(part, "Tables", language)
        assert created <= set(re.findall(r"^\| `([^`]+)` \|", tables, re.MULTILINE))
        # DAT-17: every table says how long it keeps its rows.
        for row in re.findall(r"^\| `[^`]+` \|.*$", tables, re.MULTILINE):
            cells = [cell.strip() for cell in row.strip("|").split(" | ")]
            assert len(cells) >= 4 and cells[3], f"no retention: {row[:60]}"


def test_the_tabler_reference_is_of_the_version_in_the_lock() -> None:
    """UI-06: docs/reference/tabler/ belongs to the Tabler the stylesheet is built from."""
    package = (ROOT / "frontend" / "package.json").read_text(encoding="utf-8")
    version = re.search(r'"@tabler/core": "([^"]+)"', package)
    assert version is not None
    folder = ROOT / "docs" / "reference" / "tabler"
    assert f"`@tabler/core` {version.group(1)} " in (folder / "README.md").read_text(
        encoding="utf-8"
    )
    pages = sorted(folder.rglob("*.md"))
    assert len(pages) > 1
    for page in pages:
        if page.name != "README.md":
            head = page.read_text(encoding="utf-8").splitlines()[0]
            assert f"@tabler/core@{version.group(1)} " in head, page.name


# DOC-05, DOC-10: the function IDs of the commands and the headings of the specification, in each
# language part (DOC-06: `## F-…` in one language, `### F-…` under `## English` and `## Deutsch`).
_FUNCTION = re.compile(r"^(##|###) (F-[A-Z0-9]+-\d{2})\b")
_LANGUAGE_PART = re.compile(
    rf"^## ({'|'.join(re.escape(name) for name in PART_HEADINGS.values())})[ \t]*$", re.MULTILINE
)
# A function written in the plan but not built yet (PLN-10): its entry starts with this line.
_PLANNED_WORDS = "|".join(re.escape(str(table["planned"])) for table in LANGUAGE_HEADINGS.values())
_PLANNED = re.compile(rf"^- \*\*({_PLANNED_WORDS}):\*\* M\d+-S\d+")


def _spec_parts(spec: str) -> list[tuple[str, str, str]]:
    """The language parts outside code blocks, with their name and their headings' level.

    One part at `##` without language headings; otherwise each part at `###` from its heading on.
    """
    pieces = _LANGUAGE_PART.split(_FENCE.sub("", spec.replace("\r\n", "\n")))
    if len(pieces) == 1:
        return [("", "##", pieces[0])]
    return [(f" ({pieces[i]})", "###", pieces[i + 1]) for i in range(1, len(pieces), 2)]


def _function_headings(text: str) -> list[tuple[str, str, bool]]:
    """Each `F-…` heading: its level, its ID, and whether its first line marks it planned."""
    headings: list[tuple[str, str, bool]] = []
    waiting: tuple[str, str] | None = None
    for line in text.split("\n"):
        heading = _FUNCTION.match(line)
        if waiting and (heading or line.strip()):
            headings.append((*waiting, bool(_PLANNED.match(line))))
            waiting = None
        if heading:
            waiting = (heading[1], heading[2])
    if waiting:
        headings.append((*waiting, False))
    return headings


def _function_drift(spec: str | None, commands: tuple[Command, ...]) -> list[str]:
    """What differs between the commands' function IDs and the `F-…` headings of each part."""
    named = {command.function for command in commands if command.function}
    found: list[str] = []
    for part, level, text in _spec_parts(spec) if spec else [("", "##", "")]:
        every = _function_headings(text)
        headings = [(fid, planned) for at, fid, planned in every if at == level]
        ids = [fid for fid, _ in headings]
        planned = {fid for fid, marked in headings if marked}
        found += [
            f"{fid}{part}: two headings" for fid in sorted({i for i in ids if ids.count(i) > 1})
        ]
        found += [
            f"{fid}{part}: no command offers it" for fid in sorted(set(ids) - named - planned)
        ]
        found += [f"{fid}{part}: built, still marked planned" for fid in sorted(planned & named)]
        found += [
            f"{fid}{part}: not in docs/functional-spec.md" for fid in sorted(named - set(ids))
        ]
        found += [f"{fid}{part}: {at} instead of {level}" for at, fid, _ in every if at != level]
    return found


def test_every_function_id_of_the_code_and_of_the_specification_matches() -> None:
    """DOC-05: every function a command offers has one heading, and every heading a command."""
    spec = ROOT / "docs" / "functional-spec.md"
    text = spec.read_text(encoding="utf-8") if spec.exists() else None
    assert _function_drift(text, COMMANDS) == []


def test_the_function_check_finds_each_kind() -> None:
    def offering(*ids: str) -> tuple[Command, ...]:
        base = next(command for command in COMMANDS if command.key == "dir_job")
        return tuple(replace(base, function=fid) for fid in ids)

    spec = (
        "## F-LIST-01 List\n\n## F-LIST-01 Again\n\n## F-SHOW-01 Show\n\n"
        "## F-PLAN-01 Plan\n\n- **Planned:** M3-S2\n\n## F-DONE-01 Done\n\n- **Planned:** M2-S1\n"
    )
    assert _function_drift(spec, offering("F-LIST-01", "F-SEND-01", "F-DONE-01")) == [
        "F-LIST-01: two headings",
        "F-SHOW-01: no command offers it",
        "F-DONE-01: built, still marked planned",
        "F-SEND-01: not in docs/functional-spec.md",
    ]
    assert _function_drift(None, offering()) == []


def test_the_function_check_reads_each_language_part() -> None:
    """DOC-06: in English and German, each part holds every function once, one level down."""
    base = next(command for command in COMMANDS if command.key == "dir_job")
    commands = (replace(base, function="F-LIST-01"),)
    spec = (
        "# Functional specification\n\n## English\n\n### F-LIST-01 List\n\n- **Purpose:** x\n\n"
        "### F-PLAN-01 Plan\n\n- **Planned:** M3-S2\n\n---\n\n## Deutsch\n\n"
        "### F-LIST-01 Liste\n\n- **Zweck:** x\n\n### F-PLAN-01 Plan\n\n- **Geplant:** M3-S2\n"
    )
    assert _function_drift(spec, commands) == []
    german_missing = spec.replace("### F-LIST-01 Liste", "### Liste")
    assert _function_drift(german_missing, commands) == [
        "F-LIST-01 (Deutsch): not in docs/functional-spec.md"
    ]
    english_too_high = spec.replace("### F-PLAN-01 Plan", "## F-PLAN-01 Plan", 1)
    assert _function_drift(english_too_high, commands) == ["F-PLAN-01 (English): ## instead of ###"]
    windows = spec.replace("\n", "\r\n").replace("## Deutsch\r\n", "## Deutsch  \r\n")
    assert _function_drift(windows, commands) == []


@pytest.mark.parametrize(
    "spec",
    [
        "## F-LIST-01 List\n\n```markdown\n## F-DEMO-01 Example\n## English\n```\n",
        "## F-LIST-01 List\n\n~~~\n## F-DEMO-01 Example\n~~~\n",
        "## F-LIST-01 List\n\n## F-PLAN-01 Plan\n \n- **Planned:** M3-S2\n",
        "## F-LIST-01 List\n\n## F-PLAN-01 Plan\n- **Planned:** M3-S2",
    ],
)
def test_the_function_check_skips_code_blocks_and_blank_lines(spec: str) -> None:
    base = next(command for command in COMMANDS if command.key == "dir_job")
    assert _function_drift(spec, (replace(base, function="F-LIST-01"),)) == []


def test_the_function_check_counts_only_the_level_of_its_part() -> None:
    """DOC-06: one language at `##`; an `F-…` heading one level off is named, never counted."""
    base = next(command for command in COMMANDS if command.key == "dir_job")
    spec = "## F-LIST-01 List\n\n### F-LIST-01 Details\n"
    assert _function_drift(spec, (replace(base, function="F-LIST-01"),)) == [
        "F-LIST-01: ### instead of ##"
    ]
