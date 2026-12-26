"""Unit tests for scripts/convert.py (CNV-01 through CNV-11)."""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

import pytest
from PIL import Image

import convert as conv
import setup as setup_tool
from blocks import ROOT

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts


@pytest.fixture(autouse=True)
def _clean_git_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Strips inherited `GIT_*` variables so throwaway repos never touch the index of the gates."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)


BLOCKS_SAMPLE = """\
[core]
files = ["AGENTS.md", "config/build/**", ".agents/skills/aquarium-*/**", "README.md", "src/**"]

[pointer.claude]
files = ["CLAUDE.md", ".claude/skills/aquarium-*/**"]

[pointer.gemini]
files = ["GEMINI.md"]

[template_only]
files = ["tests/template/**", ".github/workflows/standards-release.yml"]
"""

TARGETS_SAMPLE = """\
# header comment
[standards]
version = "1.0.0"
repository = "https://github.com/example/aquarium-template"
license = "MIT"
copyright = "Copyright (c) 2026 Example"
update_check = true
declined = []

[python]
version = "3.15.2"
"""


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _write_skill(
    root: Path, files: dict[str, str], *, corrupt: bool = False, name: str = "aquarium-main"
) -> None:
    skill = root / ".agents/skills" / name
    for rel, content in files.items():
        _write(skill, rel, content)
    lines = []
    for rel in sorted(files):
        digest = hashlib.sha256((skill / rel).read_bytes()).hexdigest()
        if corrupt and rel == "SKILL.md":
            digest = "0" * 64
        lines.append(f"{digest}  {rel}")
    _write(skill, "SHA256SUMS", "\n".join(lines) + "\n")


def _make_template(root: Path, *, corrupt_skill: bool = False) -> Path:
    _write(root, "config/build/blocks.toml", BLOCKS_SAMPLE)
    _write(root, "config/build/targets.toml", TARGETS_SAMPLE)
    _write(root, "AGENTS.md", "# AGENTS.md\nTemplate rules.\n")
    _write(root, "CLAUDE.md", "Claude pointer\n")
    _write(root, ".claude/skills/aquarium-main/SKILL.md", "Claude skill pointer\n")
    _write(root, "GEMINI.md", "Gemini pointer\n")
    _write(root, "README.md", "# Template README\n")
    _write(root, "src/app/bootstrap.py", "# bootstrap\n")
    _write(root, "tests/template/test_only.py", "# template only\n")
    _write(root, ".github/workflows/standards-release.yml", "name: release\n")
    _write_skill(
        root,
        {
            "SKILL.md": "skill 1.0.0\n",
            "assets/templates/conversion-inventory.md": (
                "# Conversion Inventory\nVerdict: <Suitable for Aquarium / Not suitable>\n"
            ),
            "assets/templates/conversion-deviation-report.md": (
                "# Deviation Report\nStatus: <draft / approved>\n"
            ),
        },
        corrupt=corrupt_skill,
    )
    _write_skill(
        root,
        {"SKILL.md": "skill\n", "references/rules-conversion.md": "CNV rules\n"},
        name="aquarium-conversion",
    )
    _write_skill(
        root,
        {
            "SKILL.md": "skill\n",
            "references/rules-planning.md": (ROOT / setup_tool.PLANNING_RULES).read_text("utf-8"),
        },
        name="aquarium-planning",
    )
    return root


def _init_git_repo(root: Path, *, remote_url: str = "") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)  # noqa: S607 - git from PATH
    email_cmd = ["git", "config", "user.email", "dev@example.test"]
    subprocess.run(email_cmd, cwd=root, check=True)  # noqa: S603 - a fixed command line of the test
    subprocess.run(["git", "config", "user.name", "Dev"], cwd=root, check=True)  # noqa: S607 - git from PATH
    _write(root, "README.md", "# Existing Project\n")
    _write(root, "legacy.py", "print('hello')\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)  # noqa: S607 - git from PATH
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=root, check=True)  # noqa: S607 - git from PATH
    if remote_url:
        subprocess.run(["git", "remote", "add", "origin", remote_url], cwd=root, check=True)  # noqa: S603, S607 - git from PATH, fixed arguments
    return root


def test_prepare_way_a_template_owned_only_and_full_never_overwrite(tmp_path: Path) -> None:
    template = _make_template(tmp_path / "tpl")
    target = _init_git_repo(tmp_path / "existing")

    # Dry-run leaves target completely untouched.
    dry = conv.prepare_way_a(
        conv.PrepareConfig(
            source=template,
            target=target,
            template_owned_only=True,
            ai_tools=("claude",),
            dry_run=True,
        )
    )
    assert dry.version == "1.0.0"
    assert dry.standards_written is True
    assert not (target / "AGENTS.md").exists()
    assert not (target / "records/conversion/inventory.md").exists()

    # Step 1 (CNV-01): template-owned-only copies skill, AGENTS, active pointer, [standards].
    minimal = conv.prepare_way_a(
        conv.PrepareConfig(
            source=template,
            target=target,
            template_owned_only=True,
            ai_tools=("claude",),
        )
    )
    assert (target / "AGENTS.md").is_file()
    assert (target / "CLAUDE.md").is_file()
    assert not (target / "GEMINI.md").exists()
    assert not (target / "src/app/bootstrap.py").exists()
    assert (target / "config/build/targets.toml").is_file()
    assert "[standards]" in (target / "config/build/targets.toml").read_text(encoding="utf-8")
    assert "records/conversion/inventory.md" in minimal.created_records
    assert "records/conversion/deviation-report.md" in minimal.created_records
    assert (target / "records/conversion/screens").is_dir()

    # Step 2 (CNV-06): full prepare copies remaining template tree, excludes template_only,
    # and never overwrites existing README.md or targets.toml.
    full = conv.prepare_way_a(
        conv.PrepareConfig(source=template, target=target, ai_tools=("claude",))
    )
    assert (target / "src/app/bootstrap.py").is_file()
    assert not (target / "tests/template/test_only.py").exists()
    assert not (target / ".github/workflows/standards-release.yml").exists()
    assert not (target / "GEMINI.md").exists()
    assert "README.md" in full.overlaps
    assert "config/build/targets.toml" in full.overlaps
    assert (target / "README.md").read_text(encoding="utf-8") == "# Existing Project\n"
    assert (target / "legacy.py").read_text(encoding="utf-8") == "print('hello')\n"
    assert "AGENTS.md" in full.identical


def test_prepare_appends_standards_and_rejects_corrupt_skill(tmp_path: Path) -> None:
    template = _make_template(tmp_path / "tpl")
    target = _init_git_repo(tmp_path / "existing")
    _write(target, "config/build/targets.toml", '[custom]\nname = "keep"\n')

    report = conv.prepare_way_a(
        conv.PrepareConfig(source=template, target=target, template_owned_only=True)
    )
    assert report.standards_written is True
    merged = (target / "config/build/targets.toml").read_text(encoding="utf-8")
    assert '[custom]\nname = "keep"' in merged
    assert '[standards]\nversion = "1.0.0"' in merged

    corrupt = _make_template(tmp_path / "corrupt", corrupt_skill=True)
    with pytest.raises(ValueError, match="checksum verification failed"):
        conv.prepare_way_a(conv.PrepareConfig(source=corrupt, target=tmp_path / "other"))


def _write_conversion_plan(
    path: Path, *, start_kind: str = "convert", migration: str = "yes"
) -> None:
    """A plan with every always-asked item of PLN-05 and the conversion items answered."""
    always, _ = setup_tool.mandatory_items(ROOT)
    answers = dict.fromkeys(always, "answered") | {
        "start_kind": start_kind,
        "two_factor": "no",
        "external_access": "no",
        "network_access": "this machine only",
        "conversion_path": "Way A",
        "migration": migration,
    }
    rows = "".join(
        f"| `{key}` | preference | {value} | round | user | - |\n" for key, value in answers.items()
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "# Plan: demo\n\n## Mandatory items\n\n"
        "| Key | Kind | Answer | Origin | Decided by | Reason |\n"
        f"| --- | --- | --- | --- | --- | --- |\n{rows}",
        encoding="utf-8",
    )


def test_check_conversion_enforces_way_a_records_suitability_and_plan(tmp_path: Path) -> None:
    template = _make_template(tmp_path / "tpl")
    target = _init_git_repo(tmp_path / "existing", remote_url="https://github.com/user/my-app.git")
    conv.prepare_way_a(conv.PrepareConfig(source=template, target=target))

    # Raw template placeholders in inventory.md fail CNV-11 check.
    problems = conv.check_conversion(target, way="a")
    assert any("suitability verdict" in item for item in problems)

    # Filling suitability verdict passes basic check without --plan.
    _write(
        target,
        "records/conversion/inventory.md",
        "# Inventory\nVerdict: Suitable for Aquarium (Python web app)\n",
    )
    assert conv.check_conversion(target, way="a") == []

    # Passing --plan requires approved deviation report, conversion_path, migration & start_kind.
    plan = target / "records/plan.md"
    _write_conversion_plan(plan, start_kind="new", migration="<open>")
    plan_problems = conv.check_conversion(target, way="a", plan_path=plan)
    assert any("deviation report is not approved" in item for item in plan_problems)
    assert any("`migration`" in item for item in plan_problems)
    assert any("start_kind" in item for item in plan_problems)

    _write(
        target,
        "records/conversion/deviation-report.md",
        "# Deviation Report\nStatus: approved on 2026-11-28 by user\n",
    )
    _write_conversion_plan(plan, start_kind="extend", migration="approved")
    assert conv.check_conversion(target, way="a", plan_path=plan) == []

    # Template remote is rejected (CNV-06, SET-02).
    remote_cmd = [
        "git",
        "remote",
        "set-url",
        "origin",
        "https://github.com/example/aquarium-template.git",
    ]
    subprocess.run(remote_cmd, cwd=target, check=True)  # noqa: S603 - a fixed command line of the test
    assert any("template repository" in item for item in conv.check_conversion(target, way="a"))


def test_check_conversion_way_a_requires_git_history_while_way_b_allows_fresh_dir(
    tmp_path: Path,
) -> None:
    template = _make_template(tmp_path / "tpl")
    plain = tmp_path / "no-git"
    plain.mkdir()
    conv.prepare_way_a(conv.PrepareConfig(source=template, target=plain))
    _write(
        plain, "records/conversion/inventory.md", "# Inventory\nVerdict: Suitable for Aquarium\n"
    )

    assert any(".git missing" in item for item in conv.check_conversion(plain, way="a"))
    assert conv.check_conversion(plain, way="b") == []


def test_compare_screens_builds_side_by_side_png_and_markdown_report(tmp_path: Path) -> None:
    old_dir = tmp_path / "old"
    new_dir = tmp_path / "new"
    out_dir = tmp_path / "out"
    old_dir.mkdir()
    new_dir.mkdir()

    Image.new("RGB", (100, 80), (200, 50, 50)).save(old_dir / "dashboard.png")
    Image.new("RGB", (120, 100), (50, 100, 200)).save(new_dir / "dashboard.png")
    Image.new("RGB", (80, 60), (0, 0, 0)).save(old_dir / "legacy-only.png")
    Image.new("RGB", (80, 60), (255, 255, 255)).save(new_dir / "new-page.png")

    report = conv.compare_screens(old_dir, new_dir, out_dir)
    assert report.matched == ["dashboard.png"]
    assert report.missing_in_new == ["legacy-only.png"]
    assert report.extra_in_new == ["new-page.png"]

    composite = out_dir / "dashboard-compare.png"
    assert composite.is_file()
    with Image.open(composite) as image:
        assert image.size == (100 + conv._DIVIDER_PX + 120, 100)

    md = (out_dir / "comparison.md").read_text(encoding="utf-8")
    assert "`dashboard`" in md
    assert "100x80" in md and "120x100" in md
    assert "`legacy-only.png`" in md
    assert "`new-page.png`" in md


def test_cli_prepare_check_screens_and_shell_wrapper(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    template = _make_template(tmp_path / "tpl")
    target = _init_git_repo(tmp_path / "repo")

    assert conv.main(["prepare", "--from", str(template), "--target", str(target)]) == 0
    assert "Prepared Way A from Aquarium v1.0.0" in capsys.readouterr().out

    _write(
        target, "records/conversion/inventory.md", "# Inventory\nVerdict: Suitable for Aquarium\n"
    )
    assert conv.main(["check", "--target", str(target), "--way", "a"]) == 0
    assert "Way A check passed" in capsys.readouterr().out

    old_dir = target / "records/conversion/screens"
    new_dir = tmp_path / "rebuilt"
    new_dir.mkdir()
    Image.new("RGB", (40, 30), (10, 20, 30)).save(old_dir / "home.png")
    Image.new("RGB", (40, 30), (30, 20, 10)).save(new_dir / "home.png")
    out_dir = target / "records/conversion/comparison"
    assert (
        conv.main(["screens", "--old", str(old_dir), "--new", str(new_dir), "--out", str(out_dir)])
        == 0
    )
    assert "compared 1 screen(s)" in capsys.readouterr().out

    wrapper = ROOT / "scripts" / "convert"
    result = subprocess.run(  # noqa: S603 - a fixed command line of the test
        [str(wrapper), "--help"],
        cwd=ROOT,
        env={"PATH": "/usr/bin:/bin:/opt/python/bin", "AQUARIUM_DEV_CONTAINER": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "prepare" in result.stdout
    assert "check" in result.stdout
    assert "screens" in result.stdout


@pytest.mark.parametrize(
    ("inventory", "message"),
    [
        ("Verdict: Not suitable, it needs a GPU\n", "Aquarium is declined"),
        ("Verdict: maybe\n", "is neither"),
        ("Verdict: Suitable for Aquarium\n## 2. Origin\nTool: <Lovable / Bolt>\n", "still hold"),
    ],
)
def test_check_conversion_takes_only_a_filled_suitable_inventory(
    tmp_path: Path, inventory: str, message: str
) -> None:
    """CNV-02, CNV-11: an unsuitable program is declined; a placeholder is no answer."""
    template = _make_template(tmp_path / "tpl")
    target = _init_git_repo(tmp_path / "existing")
    conv.prepare_way_a(conv.PrepareConfig(source=template, target=target))
    _write(target, "records/conversion/inventory.md", f"# Inventory\n{inventory}")
    assert any(message in item for item in conv.check_conversion(target, way="a"))


def test_a_draft_deviation_report_is_not_approved(tmp_path: Path) -> None:
    """CNV-03: only `Status: approved on <date> by <name>` approves the migration."""
    template = _make_template(tmp_path / "tpl")
    target = _init_git_repo(tmp_path / "existing")
    conv.prepare_way_a(conv.PrepareConfig(source=template, target=target))
    _write(target, "records/conversion/inventory.md", "Verdict: Suitable for Aquarium\n")
    _write(target, "records/conversion/deviation-report.md", "Status: draft - waiting for user\n")
    plan = target / "records/plan.md"
    _write_conversion_plan(plan)
    problems = conv.check_conversion(target, way="a", plan_path=plan)
    assert any("deviation report is not approved" in item for item in problems)


def test_prepare_takes_the_planning_along_and_refuses_another_version(tmp_path: Path) -> None:
    """CNV-01, CNV-06: the records move with the work; both steps use one template version."""
    template = _make_template(tmp_path / "tpl")
    _write(template, "records/plan.md", "# Plan: demo\n")
    target = _init_git_repo(tmp_path / "existing")
    conv.prepare_way_a(conv.PrepareConfig(source=template, target=target, template_owned_only=True))
    assert (target / "records/plan.md").read_text(encoding="utf-8") == "# Plan: demo\n"

    newer = _make_template(tmp_path / "newer")
    targets = newer / "config/build/targets.toml"
    targets.write_text(
        targets.read_text(encoding="utf-8").replace('version = "1.0.0"', 'version = "1.1.0"'),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"prepared with template 1\.0\.0"):
        conv.prepare_way_a(conv.PrepareConfig(source=newer, target=target))


def test_prepare_never_writes_through_a_link_of_the_target(tmp_path: Path) -> None:
    template = _make_template(tmp_path / "tpl")
    target = _init_git_repo(tmp_path / "existing")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (target / "CLAUDE.md").symlink_to(tmp_path / "missing.md")
    (target / ".agents").symlink_to(elsewhere, target_is_directory=True)
    report = conv.prepare_way_a(
        conv.PrepareConfig(source=template, target=target, template_owned_only=True)
    )
    assert "CLAUDE.md" in report.overlaps
    assert ".agents/skills/aquarium-main/SKILL.md" in report.overlaps
    assert not (tmp_path / "missing.md").exists()
    assert list(elsewhere.iterdir()) == []


def test_prepare_needs_a_target() -> None:
    with pytest.raises(SystemExit):
        conv.main(["prepare", "--from", "."])


def test_fixed_text_in_code_spans_is_no_placeholder() -> None:
    """The pitfall list names `<script>` itself; only an open `<…>` outside code counts."""
    text = "Verdict: Suitable for Aquarium\n## 3. Pitfalls\n| 7 | inline `<script>` | no |\n"
    assert conv._check_inventory(text) == []
    assert conv._check_inventory(text.replace("| no |", "| <yes / no> |"))
