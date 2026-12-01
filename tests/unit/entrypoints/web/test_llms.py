"""`/llms.txt` from pyproject.toml and the catalog (UI-17)."""

from pathlib import Path

from app.catalog.commands import COMMANDS
from app.entrypoints.web.llms import llms_txt
from app.kernel.program import ProgramInfo
from app.platform.i18n import Translator, load_texts

ROOT = Path(__file__).resolve().parents[4]
_LANGUAGE = "en"
_LANGUAGE = "de"  # aquarium:language de
TEXTS = Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), _LANGUAGE)


def test_the_guide_names_the_discovery_chain_and_every_command_in_english() -> None:
    program = ProgramInfo(
        "myprog", "1.2.3", "3.14.8", "x86_64", "Sorts photos.", "https://example.org/r"
    )
    text = llms_txt(program, COMMANDS, TEXTS)
    assert text.startswith("# myprog\n\n> Sorts photos.\n\nVersion 1.2.3.")
    assert "`myprog --help --json`" in text
    assert "[Command reference](https://example.org/r/blob/main/docs/cli.md)" in text
    assert "[README](https://example.org/r#readme)" in text
    # aquarium:begin block external-access
    assert "[MCP](https://example.org/r/blob/main/docs/mcp.md)" in text
    assert "`docker exec -i <container> myprog mcp --profile read`" in text
    # aquarium:end block external-access
    for command in COMMANDS:
        summary = TEXTS.text_in("en", f"command.{command.key}.summary")
        assert f"`myprog {command.name}" in text
        assert summary in text
    assert text.endswith("\n")
    assert not text.endswith("\n\n")


def test_without_description_and_repository_nothing_is_made_up() -> None:
    program = ProgramInfo("myprog", "1.0.0", "3.14.8", "aarch64")
    text = llms_txt(program, COMMANDS[:1], TEXTS)
    assert ">" not in text.split("## Discovery")[0]
    assert "## Docs" not in text
    assert "http" not in text
