"""The documentation matches the program and keeps its bilingual form (DOC-06, DOC-10)."""

import re
from pathlib import Path

import pytest

import generate_docs
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.platform.config import load_app_config, setting_keys, yaml_only_keys

ROOT = Path(__file__).resolve().parents[2]
DOCS = sorted((ROOT / "docs").glob("*.md"))
NOTICE = (
    "> **English:** This document is bilingual. The English version comes first, the German "
    "version follows below. The English version is authoritative."
)


def _parts(path: Path) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    english, german = text.split("\n## Deutsch\n", 1)
    return english.split("\n## English\n", 1)[1], german


def _table_names(part: str, heading: str) -> set[str]:
    section = part.split(f"\n### {heading}\n", 1)[1].split("\n### ", 1)[0]
    return set(re.findall(r"^\| `([^`]+)` \|", section, re.MULTILINE))


def test_the_command_reference_is_generated_from_the_catalog() -> None:
    assert (ROOT / "docs" / "cli.md").read_text(encoding="utf-8") == generate_docs.render()


@pytest.mark.parametrize(("part", "heading"), [(0, "Exit codes"), (1, "Exit-Codes")])
def test_every_exit_code_is_documented(part: int, heading: str) -> None:
    documented = _table_names(_parts(ROOT / "docs" / "operations.md")[part], heading)
    assert documented == {str(code.value) for code in ExitCode}


@pytest.mark.parametrize(("part", "heading"), [(0, "Log events"), (1, "Log-Ereignisse")])
def test_every_log_event_is_documented(part: int, heading: str) -> None:
    documented = _table_names(_parts(ROOT / "docs" / "operations.md")[part], heading)
    assert documented == {event.value for event in Event}


@pytest.mark.parametrize(("part", "heading"), [(0, "Settings"), (1, "Einstellungen")])
def test_every_setting_and_environment_variable_is_documented(part: int, heading: str) -> None:
    text = _parts(ROOT / "docs" / "configuration.md")[part]
    assert _table_names(text, heading) == {*setting_keys(), *yaml_only_keys()}
    environment = load_app_config(ROOT / "config" / "backend" / "app_config.yaml").environment
    for key, variable in environment.items():
        assert re.search(rf"^\| `{re.escape(key)}` \|.*\| `{variable}` \|", text, re.MULTILINE)


@pytest.mark.parametrize("path", DOCS, ids=lambda path: path.name)
def test_bilingual_documents_have_both_parts_with_the_same_structure(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert NOTICE in text
    assert "> [English](#english) · [Deutsch](#deutsch)" in text
    assert "\n---\n\n## Deutsch\n" in text
    english, german = _parts(path)
    assert re.findall(r"^#+ ", english, re.MULTILINE) == re.findall(r"^#+ ", german, re.MULTILINE)
    blocks = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
    assert blocks.findall(english) == blocks.findall(german)
    tables = re.compile(r"^\|.*\|$", re.MULTILINE)
    assert len(tables.findall(english)) == len(tables.findall(german))


@pytest.mark.parametrize(("part", "heading"), [(0, "Tables"), (1, "Tabellen")])
def test_every_database_table_is_documented(part: int, heading: str) -> None:
    """DOC-10: every table the migrations create has a row in docs/data.md."""
    created = {
        match.group(1)
        for path in (ROOT / "data" / "migrations").rglob("*.sql")
        for match in re.finditer(r"CREATE TABLE (\w+)", path.read_text(encoding="utf-8"))
    }
    text = _parts(ROOT / "docs" / "data.md")[part]
    section = text.split(f"\n#### {heading}\n", 1)[1].split("\n### ", 1)[0] if created else ""
    assert created <= set(re.findall(r"^\| `([^`]+)` \|", section, re.MULTILINE))
