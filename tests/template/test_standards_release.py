"""Tests for the template-only standards release workflow and helper (REL-08, REL-12, SET-04)."""

import hashlib
import re
from pathlib import Path

import yaml

import prune
import standards_release as rel
from blocks import BLOCKS, ROOT

_MARK = "aquarium"


def _write(root: Path, path: str, content: str) -> Path:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def _make_template_tree(
    root: Path,
    version: str = "1.0.0",
    *,
    pyproject_version: str | None = None,
    changelog: str | None = None,
) -> Path:
    _write(
        root,
        "config/build/targets.toml",
        f'[standards]\nversion = "{version}"\nrepository = "https://github.com/example/tpl"\n',
    )
    _write(
        root,
        "pyproject.toml",
        f'[project]\nname = "aquarium"\nversion = "{pyproject_version or version}"\n',
    )
    summary = (
        f"<!-- {_MARK}:begin rules-summary v{version} -->\n"
        "1. Rule one.\n"
        f"<!-- {_MARK}:end rules-summary -->\n"
    )
    first_action = (
        f"<!-- {_MARK}:begin first-action v{version} -->\n"
        f"Load.\n"
        f"<!-- {_MARK}:end first-action -->\n"
    )
    built = (
        f"- Built with: Aquarium v{version} (see `[standards]` in `config/build/targets.toml`)\n"
    )
    _write(root, "AGENTS.md", first_action + built + summary)
    skill_md = f'---\nname: aquarium-main\nmetadata:\n  version: "{version}"\n---\n{summary}'
    skill_dir = root / ".agents/skills/aquarium-main"
    _write(skill_dir, "SKILL.md", skill_md)
    digest = hashlib.sha256((skill_dir / "SKILL.md").read_bytes()).hexdigest()
    _write(skill_dir, "SHA256SUMS", f"{digest}  SKILL.md\n")
    _write(
        root,
        ".claude/skills/aquarium-main/SKILL.md",
        f'---\nname: aquarium-main\nmetadata:\n  version: "{version}"\n---\nPointer.\n',
    )
    if changelog is not None:
        _write(root, "CHANGELOG.md", changelog)
    return root


def test_real_template_passes_standards_release_check() -> None:
    assert rel.check_release(ROOT, "1.0.0") == []
    future = "\n".join(rel.check_release(ROOT, "1.1.0", raw_previous="1.0.0"))
    assert "chat/core.md names Aquarium v1.0.0, expected v1.1.0" in future


def test_major_release_requires_migration_notes_and_renders_guidance(tmp_path: Path) -> None:
    tree = _make_template_tree(tmp_path / "no_log", "2.0.0")
    problems = rel.check_release(tree, "2.0.0", raw_previous="1.0.0")
    assert any("requires CHANGELOG.md with migration notes" in p for p in problems)

    bad_log = "# Changelog\n\n## [2.0.0] - 2027-01-01\n\n### Changed\n\n- Bootstrap 6.\n"
    tree_bad = _make_template_tree(tmp_path / "bad_log", "2.0.0", changelog=bad_log)
    problems_bad = rel.check_release(tree_bad, "2.0.0", raw_previous="1.0.0")
    assert any("needs a Migration section" in p for p in problems_bad)

    good_log = (
        "# Changelog\n\n"
        "## [2.0.0] - 2027-01-01\n\n"
        "### Changed\n\n"
        "- Upgrade styling stack to Bootstrap 6.\n\n"
        "### Migration\n\n"
        "- Update Sass token overrides and component classes in a dedicated milestone.\n"
    )
    tree_ok = _make_template_tree(tmp_path / "good_log", "2.0.0", changelog=good_log)
    assert rel.check_release(tree_ok, "2.0.0", raw_previous="1.0.0") == []

    notes = rel.render_release_notes(tree_ok, "2.0.0", raw_previous="1.0.0")
    assert "**Release kind:** `major`" in notes
    assert "Bootstrap 6" in notes
    assert "scripts/update_standards apply --version 2.0.0" in notes
    assert "Code migration required (REL-12)" in notes


def test_check_detects_version_drift_and_prerelease_pep440(tmp_path: Path) -> None:
    pre = _make_template_tree(tmp_path / "pre", "1.1.0-beta.1", pyproject_version="1.1.0b1")
    assert rel.check_release(pre, "1.1.0-beta.1", raw_previous="1.0.0") == []

    drift = _make_template_tree(tmp_path / "drift", "1.1.0", pyproject_version="1.0.0")
    _write(
        drift,
        "AGENTS.md",
        f"<!-- {_MARK}:begin first-action v1.0.0 -->\nLoad.\n"
        f"<!-- {_MARK}:end first-action -->\n"
        "- Built with: Aquarium v1.0.0 (see `[standards]` in `config/build/targets.toml`)\n"
        f"<!-- {_MARK}:begin rules-summary v1.1.0 -->\nChanged.\n"
        f"<!-- {_MARK}:end rules-summary -->\n",
    )
    problems = "\n".join(rel.check_release(drift, "1.1.0", raw_previous="1.0.0"))
    assert "pyproject.toml" in problems
    assert "first-action" in problems
    assert "rules-summary block differs" in problems
    assert "Built with Aquarium v1.0.0, expected v1.1.0" in problems


def test_workflow_file_is_valid_yaml_and_removed_with_template_only(tmp_path: Path) -> None:
    workflow_path = ROOT / ".github/workflows/standards-release.yml"
    assert workflow_path.is_file()
    data = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    # PyYAML parses bare `on` as boolean True.
    triggers = data.get("on", data.get(True))
    assert "v[0-9]+.[0-9]+.[0-9]+*" in triggers["push"]["tags"]
    assert "workflow_dispatch" in triggers

    tpl_only_files = BLOCKS["template_only"]["files"]
    assert ".github/workflows/standards-release.yml" in tpl_only_files
    assert "scripts/standards_release.py" in tpl_only_files

    # Verify pruning --template-only deletes both the workflow and the release helper.
    mini = tmp_path / "mini"
    _write(mini, "config/build/blocks.toml", (ROOT / "config/build/blocks.toml").read_text("utf-8"))
    _write(mini, ".github/workflows/standards-release.yml", "name: x\n")
    _write(mini, "scripts/standards_release.py", "x = 1\n")
    _write(mini, "tests/template/test_x.py", "x = 1\n")
    report = prune.prune_repository(
        mini, prune.Selection(template_only=True), relock=False, regenerate_docs=False
    )
    assert ".github/workflows/standards-release.yml" in report.removed_files
    assert "scripts/standards_release.py" in report.removed_files
    assert not (mini / ".github/workflows/standards-release.yml").exists()
    assert not (mini / "scripts/standards_release.py").exists()


def test_the_workflow_pins_its_actions_and_writes_only_where_it_publishes() -> None:
    """SEC-11: actions by commit SHA, least permissions, no expression inside a script."""
    text = (ROOT / ".github/workflows/standards-release.yml").read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    assert data["permissions"] == {}
    assert "concurrency" in data
    jobs = data["jobs"]
    steps = [step for job in jobs.values() for step in job.get("steps", [])]
    for step in steps:
        assert "${{" not in step.get("run", ""), step.get("name")
    for step in (step for step in steps if "uses" in step):
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", step["uses"]), step["uses"]
    checkout = [step for step in steps if step.get("uses", "").startswith("actions/checkout@")]
    assert all(step["with"]["persist-credentials"] is False for step in checkout)
    for name, job in jobs.items():
        assert job.get("timeout-minutes"), name
        writes = job.get("permissions", {}).get("contents") == "write"
        assert writes == (name == "publish"), name
    assert "checkout" not in str(jobs["publish"])
    assert "--latest" in str(jobs["publish"])
