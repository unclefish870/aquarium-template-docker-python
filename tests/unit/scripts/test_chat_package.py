"""Tests for scripts/chat_package.py (DOC-13)."""

from __future__ import annotations

import re
import shutil
import tomllib
from pathlib import Path

import pytest

import chat_package
import prune  # aquarium:block external-access
from blocks import ROOT

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts


def _copy_skill_tree(dst: Path) -> None:
    shutil.copytree(ROOT / ".agents/skills", dst / ".agents/skills")
    (dst / "config/build").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "config/build/targets.toml", dst / "config/build/targets.toml")
    (dst / "chat").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "chat/core.md", dst / "chat/core.md")
    shutil.copy2(ROOT / "chat/README.md", dst / "chat/README.md")


def test_render_knowledge_produces_four_bundles_with_traps_and_templates() -> None:
    rendered = chat_package.render_knowledge(ROOT)
    assert list(rendered) == [bundle.filename for bundle in chat_package.BUNDLES]
    assert len(rendered) == 4
    # Traps from S3 and Markdown templates flow in automatically; raw license files stay out.
    assert re.search(r"^## \d+\. Traps$", rendered["knowledge-02-program.md"], re.MULTILINE)
    assert "from django.tasks import task" in rendered["knowledge-02-program.md"]
    assert "PEP 695" in rendered["knowledge-03-quality-and-delivery.md"]
    assert "# Appendix: Templates" in rendered["knowledge-04-index-and-templates.md"]
    assert "> **Template:** `plan.md`" in rendered["knowledge-04-index-and-templates.md"]
    assert "GPL-3.0-only.txt" not in rendered["knowledge-04-index-and-templates.md"]
    # Every rule ID across all active skills appears exactly once.
    skill_ids = [
        rid
        for path in sorted((ROOT / ".agents/skills").glob("aquarium-*/references/rules-*.md"))
        for rid in chat_package.extract_rule_ids(path.read_text(encoding="utf-8"))
    ]
    all_ids = [rid for text in rendered.values() for rid in chat_package.extract_rule_ids(text)]
    assert len(all_ids) == len(set(all_ids))
    assert set(all_ids) == set(skill_ids)
    assert len(all_ids) >= 290


# aquarium:begin block external-access
def test_pruning_external_access_matches_regenerated_knowledge_byte_for_byte(
    tmp_path: Path,
) -> None:
    full = chat_package.render_knowledge(ROOT)
    stripped = prune.without_markers(
        full["knowledge-03-quality-and-delivery.md"], {("block", "external-access")}
    )

    pruned_tree = tmp_path / "pruned"
    _copy_skill_tree(pruned_tree)
    shutil.rmtree(pruned_tree / ".agents/skills/aquarium-external-access")
    regenerated = chat_package.render_knowledge(pruned_tree)

    assert stripped == regenerated["knowledge-03-quality-and-delivery.md"]
    assert "# Skill: aquarium-external-access" not in stripped
    assert "## MCP-01 " not in stripped


# aquarium:end block external-access


def test_check_catches_limit_version_drift_missing_refs_and_stale_files(tmp_path: Path) -> None:
    tree = tmp_path / "repo"
    _copy_skill_tree(tree)
    chat_package.write_knowledge(tree)
    assert chat_package.check_chat_package(tree) == []

    # Oversized core.md and wrong version.
    core = tree / "chat/core.md"
    core.write_text("Aquarium v0.9.0\n" + ("x" * (chat_package.CORE_MAX_CHARS + 10)), "utf-8")
    problems = "\n".join(chat_package.check_chat_package(tree))
    assert "limit 8000" in problems
    version = tomllib.loads((tree / "config/build/targets.toml").read_text(encoding="utf-8"))
    assert f"expected v{version['standards']['version']}" in problems
    assert "does not reference knowledge-01-workflow.md" in problems

    # Restore core, break one knowledge file and drop an extra stale one.
    shutil.copy2(ROOT / "chat/core.md", core)
    (tree / "chat/knowledge-01-workflow.md").write_text("stale\n", encoding="utf-8")
    (tree / "chat/knowledge-99-stale.md").write_text("old\n", encoding="utf-8")
    (tree / "chat/README.md").unlink()
    stale_problems = "\n".join(chat_package.check_chat_package(tree))
    assert "chat/knowledge-01-workflow.md is out of date" in stale_problems
    assert "unexpected generated file chat/knowledge-99-stale.md" in stale_problems
    assert "missing chat/README.md" in stale_problems


def test_cli_write_and_check_roundtrip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tree = tmp_path / "cli"
    _copy_skill_tree(tree)
    (tree / "chat/knowledge-99-stale.md").write_text("old\n", encoding="utf-8")

    assert chat_package.main(["--root", str(tree), "--check"]) == 1
    assert "missing chat/knowledge-01-workflow.md" in capsys.readouterr().err

    assert chat_package.main(["--root", str(tree)]) == 0
    out = capsys.readouterr().out
    assert "wrote chat/knowledge-01-workflow.md" in out
    assert not (tree / "chat/knowledge-99-stale.md").exists()

    assert chat_package.main(["--root", str(tree), "--check"]) == 0
