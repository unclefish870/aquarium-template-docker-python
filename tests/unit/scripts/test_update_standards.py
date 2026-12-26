"""Unit tests for scripts/update_standards.py (REL-12, REL-13, PRI-06)."""

import hashlib
import json
import subprocess
import urllib.error
from email.message import Message
from pathlib import Path

import pytest

import prune
import update_standards as std
from blocks import ROOT

_MARK = "aquarium"

BLOCKS_TEMPLATE = """\
[core]
files = ["AGENTS.md", "config/build/**", ".agents/skills/aquarium-*/**"]

[block.alpha]
kind = "asked"
about = "Alpha feature."
files = ["src/alpha/**"]

[block.beta]
kind = "by need"
about = "Beta feature."
files = ["src/beta/**"]

[pointer.claude]
files = ["CLAUDE.md", ".claude/skills/aquarium-*/**"]

[pointer.gemini]
files = ["GEMINI.md"]
"""

BLOCKS_PROJECT = """\
[core]
files = ["AGENTS.md", "config/build/**", ".agents/skills/aquarium-*/**"]

[block.beta]
kind = "by need"
about = "Beta feature."
files = ["src/beta/**"]

[pointer.claude]
files = ["CLAUDE.md", ".claude/skills/aquarium-*/**"]
"""


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _targets(version: str, *, update_check: bool = True, declined: list[str] | None = None) -> str:
    declined_str = ", ".join(f'"{v}"' for v in (declined or []))
    return (
        "# comment stays\n"
        "[standards]\n"
        f'version = "{version}"\n'
        'repository = "https://github.com/example/aquarium-template"\n'
        'license = "MIT"\n'
        'copyright = "Copyright (c) 2026 Example"\n'
        f"update_check = {'true' if update_check else 'false'}\n"
        f"declined = [{declined_str}]\n"
    )


def _agents(version: str, *, name: str, rule_text: str, extra_block: str = "") -> str:
    alpha_line = f"Alpha line. <!-- {_MARK}:block alpha -->\n"
    return (
        "# AGENTS.md\n\n"
        "## 1. About this project\n\n"
        "<!-- project-owned -->\n"
        f"- Name: {name}\n"
        f"- Built with: Aquarium v{version} (see `[standards]` in `config/build/targets.toml`)\n\n"
        "## 2. Mandatory first action\n\n"
        f"<!-- {_MARK}:begin first-action v{version} -->\n"
        f"Load skill v{version}.\n"
        f"<!-- {_MARK}:end first-action -->\n\n"
        "## 3. Binding rules summary\n\n"
        f"<!-- {_MARK}:begin rules-summary v{version} -->\n"
        f"{rule_text}\n"
        f"<!-- {_MARK}:end rules-summary -->\n\n"
        "## 4. Commands\n\n"
        f"<!-- {_MARK}:begin commands v{version} -->\n"
        "Core command.\n"
        f"{alpha_line}"
        f"<!-- {_MARK}:end commands -->\n"
        f"{extra_block}\n"
        "## 9. Current state\n\n"
        "<!-- project-owned -->\n"
        "- Milestone: M2\n"
    )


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


def _make_project(root: Path, version: str = "1.0.0", **kwargs: object) -> Path:
    _write(root, "config/build/targets.toml", _targets(version, **kwargs))  # type: ignore[arg-type]  # keyword arguments from a dict
    _write(root, "config/build/blocks.toml", BLOCKS_PROJECT)
    _write(root, "AGENTS.md", _agents(version, name="my-app", rule_text="Rule v1"))
    _write(root, "CLAUDE.md", "Old Claude pointer\n")
    _write(root, ".claude/skills/aquarium-main/SKILL.md", "Old Claude skill pointer\n")
    _write(root, "src/app/custom.py", "CUSTOM = True\n")
    _write_skill(
        root,
        {
            "SKILL.md": f"skill {version}\n",
            "references/old.md": "removed later\n",
            "references/release.md": "release v1\n",
        },
    )
    _write_skill(root, {"SKILL.md": "a skill the template no longer has\n"}, name="aquarium-old")
    return root


def _make_template(
    root: Path,
    version: str = "1.1.0",
    *,
    corrupt_skill: bool = False,
    with_changelog: str = "",
    extra_block: str = "",
) -> Path:
    _write(root, "config/build/targets.toml", _targets(version))
    _write(root, "config/build/blocks.toml", BLOCKS_TEMPLATE)
    _write(
        root,
        "AGENTS.md",
        _agents(
            version, name="not decided yet", rule_text=f"Rule {version}", extra_block=extra_block
        ),
    )
    _write(root, "CLAUDE.md", f"Claude pointer {version}\n")
    _write(root, ".claude/skills/aquarium-main/SKILL.md", f"Claude skill pointer {version}\n")
    _write(root, "GEMINI.md", f"Gemini pointer {version}\n")
    _write(root, "src/app/custom.py", "TEMPLATE = True\n")
    _write_skill(
        root,
        {
            "SKILL.md": f"skill {version}\n",
            "references/release.md": f"release {version}\n",
            "references/new.md": f"new {version}\n",
        },
        corrupt=corrupt_skill,
    )
    _write(root, "chat/core.md", f"Chat {version}\nAlpha chat. <!-- {_MARK}:block alpha -->\n")
    if with_changelog:
        _write(root, "CHANGELOG.md", with_changelog)
    return root


def test_semver_parsing_ordering_and_classification() -> None:
    v1 = std.parse_version("v1.0.0")
    v1_beta = std.parse_version("1.0.0-beta.1")
    v1_patch = std.parse_version("1.0.1")
    v1_minor = std.parse_version("1.1.0")
    v2 = std.parse_version("2.0.0")
    assert v1_beta < v1 < v1_patch < v1_minor < v2
    assert std.classify_change(v1, v1) == "same"
    assert std.classify_change(v1, v1_beta) == "downgrade"
    assert std.classify_change(v1, v1_patch) == "patch"
    assert std.classify_change(v1, v1_minor) == "minor"
    assert std.classify_change(v1, v2) == "major"
    assert std.repo_slug("https://github.com/owner/repo.git") == "owner/repo"
    assert std.repo_slug("owner/repo") == "owner/repo"
    with pytest.raises(ValueError, match="invalid semantic version"):
        std.parse_version("toolchain-2026-10-21")


def test_check_offers_update_respects_declined_and_offers_newer_version(tmp_path: Path) -> None:
    project = _make_project(tmp_path / "proj", "1.0.0")
    releases = [
        std.ReleaseInfo(std.parse_version("1.0.0"), "v1.0.0", "https://example/1", "init", False),
        std.ReleaseInfo(
            std.parse_version("1.1.0"), "v1.1.0", "https://example/1.1", "New rule", False
        ),
        std.ReleaseInfo(
            std.parse_version("2.0.0-beta.1"),
            "v2.0.0-beta.1",
            "https://example/2b1",
            "Pre-release",
            True,
        ),
    ]

    result = std.check_updates(project, fetcher=lambda _repo: releases)
    assert result.status == "update_available"
    assert str(result.latest) == "1.1.0"
    assert result.kind == "minor"

    assert std.decline_version(project, "v1.1.0") == ["1.1.0"]
    declined_res = std.check_updates(project, fetcher=lambda _repo: releases)
    assert declined_res.status == "declined"
    assert str(declined_res.latest) == "1.1.0"

    releases.append(
        std.ReleaseInfo(
            std.parse_version("1.2.0"), "v1.2.0", "https://example/1.2", "Another rule", False
        )
    )
    newer_res = std.check_updates(project, fetcher=lambda _repo: releases)
    assert newer_res.status == "update_available"
    # The way to 1.2.0 leads through the declined 1.1.0: no version is skipped (REL-12).
    assert [str(rel.version) for rel in newer_res.releases] == ["1.1.0"]
    assert newer_res.detail == "then one after the other: 1.2.0"
    with pytest.raises(ValueError, match=r"1\.2\.0 skips 1\.1\.0"):
        std.apply_update(project, version="1.2.0", fetcher=lambda _repo: releases)

    only_pre = [rel for rel in releases if rel.prerelease]
    pre_res = std.check_updates(project, include_prerelease=True, fetcher=lambda _repo: only_pre)
    assert str(pre_res.latest) == "2.0.0-beta.1"
    assert pre_res.kind == "major"


def test_check_handles_disabled_and_offline_gracefully(tmp_path: Path) -> None:
    project = _make_project(tmp_path / "proj", "1.0.0", update_check=False)
    disabled = std.check_updates(project, fetcher=lambda _repo: [])
    assert disabled.status == "disabled"

    def fail(_repo: str) -> list[std.ReleaseInfo]:
        raise urllib.error.URLError("no network")

    offline = std.check_updates(project, force=True, fetcher=fail)
    assert offline.status == "offline"
    assert "cannot reach" in offline.detail


def test_apply_replaces_only_template_owned_files_and_respects_pruned_parts(
    tmp_path: Path,
) -> None:
    project = _make_project(tmp_path / "proj", "1.0.0", declined=["1.1.0", "3.0.0"])
    changelog = (
        "# Changelog\n\n"
        "## [2.0.0] - 2026-12-01\n\n"
        "### Migration\n\n"
        "- Migrate stylesheets to Bootstrap 6 tokens.\n\n"
        "## [1.0.0] - 2026-11-28\n\n"
        "- Initial release.\n"
    )
    extra = (
        f"\n<!-- {_MARK}:begin future-block v2.0.0 -->\n"
        "Future guidance.\n"
        f"<!-- {_MARK}:end future-block -->\n"
    )
    template = _make_template(
        tmp_path / "tpl", "2.0.0", with_changelog=changelog, extra_block=extra
    )

    dry = std.apply_update(project, source=template, dry_run=True)
    assert dry.kind == "major"
    assert (project / ".agents/skills/aquarium-main/references/old.md").exists()
    assert std.load_standards(project).version == std.parse_version("1.0.0")

    report = std.apply_update(project, source=template, dry_run=False)
    assert report.kind == "major"
    assert "gemini" in report.skipped_pointers
    assert "future-block" in report.new_agents_blocks
    assert "Bootstrap 6" in report.migration_notes
    assert "Initial release" not in report.migration_notes

    # Skill mirrored cleanly and passes checksums.
    assert (project / ".agents/skills/aquarium-main/references/new.md").is_file()
    assert not (project / ".agents/skills/aquarium-main/references/old.md").exists()
    assert std.verify_skill_checksums(project / ".agents/skills/aquarium-main") == []
    # A skill the template no longer has goes, with its folder.
    assert not (project / ".agents/skills/aquarium-old").exists()
    assert ".agents/skills/aquarium-old/SKILL.md" in report.removed_files

    # Active pointer updated; pruned pointer NOT restored.
    assert (project / "CLAUDE.md").read_text(encoding="utf-8") == "Claude pointer 2.0.0\n"
    assert not (project / "GEMINI.md").exists()

    # AGENTS.md template blocks updated, pruned block `alpha` stripped, project-owned untouched.
    agents = (project / "AGENTS.md").read_text(encoding="utf-8")
    assert "- Name: my-app\n" in agents
    assert "- Milestone: M2\n" in agents
    assert "- Built with: Aquarium v2.0.0 " in agents
    assert "Rule 2.0.0" in agents
    assert "Load skill v2.0.0." in agents
    assert "Alpha line." not in agents

    # Chat package synced with pruned block `alpha` stripped.
    chat_text = (project / "chat/core.md").read_text(encoding="utf-8")
    assert "Chat 2.0.0" in chat_text
    assert "Alpha chat." not in chat_text

    # Project code untouched.
    assert (project / "src/app/custom.py").read_text(encoding="utf-8") == "CUSTOM = True\n"

    # [standards] updated; declined <= 2.0.0 pruned, newer declined kept.
    updated_cfg = std.load_standards(project)
    assert updated_cfg.version == std.parse_version("2.0.0")
    assert [str(v) for v in updated_cfg.declined] == ["3.0.0"]


def test_apply_rejects_downgrade_and_corrupt_skill_checksums(tmp_path: Path) -> None:
    project = _make_project(tmp_path / "proj", "2.0.0")
    older = _make_template(tmp_path / "older", "1.0.0")
    with pytest.raises(ValueError, match="refusing downgrade"):
        std.apply_update(project, source=older)

    corrupt = _make_template(tmp_path / "corrupt", "2.1.0", corrupt_skill=True)
    with pytest.raises(ValueError, match="checksum verification failed"):
        std.apply_update(project, source=corrupt)
    assert std.load_standards(project).version == std.parse_version("2.0.0")


def test_cli_check_json_decline_and_apply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _make_project(tmp_path / "proj", "1.0.0")
    template = _make_template(tmp_path / "tpl", "1.1.0")
    release = std.ReleaseInfo(
        std.parse_version("1.1.0"), "v1.1.0", "https://example/v1.1.0", "Line 1\nLine 2", False
    )
    monkeypatch.setattr(std, "fetch_releases", lambda _repo: [release])

    assert std.main(["--root", str(project), "check", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == "update_available"
    assert data["latest"] == "1.1.0"

    assert std.main(["--root", str(project), "decline", "1.1.0"]) == 0
    assert "1.1.0" in capsys.readouterr().out

    assert std.main(["--root", str(project)]) == 0
    assert "was declined" in capsys.readouterr().out

    assert std.main(["--root", str(project), "apply", "--from", str(template)]) == 0
    out = capsys.readouterr().out
    assert "Updated v1.0.0 -> v1.1.0" in out
    assert "pruned pointers kept absent: gemini" in out


def test_parse_release_list_ignores_drafts_and_toolchain_tags() -> None:
    payload = [
        {"tag_name": "toolchain-2026-10-21", "draft": False, "prerelease": False, "body": ""},
        {"tag_name": "v1.3.0", "draft": True, "prerelease": False, "body": "draft"},
        {"tag_name": "v1.1.0", "draft": False, "prerelease": False, "html_url": "u", "body": "ok"},
    ]
    parsed = std._parse_release_list(payload)
    assert [r.tag for r in parsed] == ["v1.1.0"]


@pytest.mark.texts
def test_shell_wrapper_runs_help_in_dev_container() -> None:
    wrapper = ROOT / "scripts" / "update_standards"
    result = subprocess.run(  # noqa: S603 - a fixed command line of the test
        [str(wrapper), "--help"],
        cwd=ROOT,
        env={"PATH": "/usr/bin:/bin:/opt/python/bin", "AQUARIUM_DEV_CONTAINER": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "check" in result.stdout
    assert "apply" in result.stdout
    assert "decline" in result.stdout


def _release(version: str) -> std.ReleaseInfo:
    return std.ReleaseInfo(std.parse_version(version), f"v{version}", "", "", False)


def test_a_declined_major_leaves_the_newer_minor_on_offer(tmp_path: Path) -> None:
    """REL-13: a decline holds for exactly that version; apply never takes a declined one."""
    project = _make_project(tmp_path / "proj", "1.0.0", declined=["2.0.0"])
    releases = [_release("1.5.0"), _release("2.0.0")]
    result = std.check_updates(project, fetcher=lambda _repo: releases)
    assert (result.status, str(result.latest), result.kind) == (
        "update_available",
        "1.5.0",
        "minor",
    )

    only_declined = [_release("2.0.0")]
    assert std.check_updates(project, fetcher=lambda _repo: only_declined).status == "declined"
    with pytest.raises(ValueError, match="declined"):
        std.apply_update(project, fetcher=lambda _repo: only_declined)


def test_decline_writes_the_list_when_the_project_has_none(tmp_path: Path) -> None:
    project = _make_project(tmp_path / "proj", "1.0.0")
    targets = project / "config/build/targets.toml"
    targets.write_text(
        targets.read_text(encoding="utf-8").replace("declined = []\n", ""), encoding="utf-8"
    )
    assert std.decline_version(project, "1.1.0") == ["1.1.0"]
    assert [str(v) for v in std.load_standards(project).declined] == ["1.1.0"]


def test_a_private_template_is_named_as_such(tmp_path: Path) -> None:
    """A 404 of the release list is not a missing network."""
    project = _make_project(tmp_path / "proj", "1.0.0")

    def private(_repo: str) -> list[std.ReleaseInfo]:
        raise urllib.error.HTTPError("https://api.github.com", 404, "Not Found", Message(), None)

    result = std.check_updates(project, fetcher=private)
    assert result.status == "offline"
    assert "private or does not exist" in result.detail
    assert "GH_TOKEN" in result.detail
    assert f"gh release view -R {std.load_standards(project).repository} --json tagName" in (
        result.detail
    )


def test_apply_never_writes_through_a_link(tmp_path: Path) -> None:
    project = _make_project(tmp_path / "proj", "1.0.0")
    template = _make_template(tmp_path / "tpl", "1.1.0")
    (project / "CLAUDE.md").unlink()
    (project / "CLAUDE.md").symlink_to(project / "AGENTS.md")
    agents_before = (project / "AGENTS.md").read_text(encoding="utf-8")
    report = std.apply_update(project, source=template)
    assert "CLAUDE.md" in report.links
    assert "Claude pointer" not in (project / "AGENTS.md").read_text(encoding="utf-8")
    assert agents_before.split("<!--")[0] in (project / "AGENTS.md").read_text(encoding="utf-8")


def test_apply_keeps_the_skill_of_a_pruned_block_and_its_pointer_away(tmp_path: Path) -> None:
    """BLK-03: a block's own skill comes only with its block, its pointer only with the skill."""
    project = _make_project(tmp_path / "project")
    _write(project, ".claude/skills/aquarium-alpha/SKILL.md", "a pointer left behind\n")
    template = _make_template(tmp_path / "template")
    blocks = template / "config/build/blocks.toml"
    blocks.write_text(
        blocks.read_text(encoding="utf-8")
        .replace(
            'files = ["src/alpha/**"]',
            'files = ["src/alpha/**", ".agents/skills/aquarium-alpha/**"]',
        )
        .replace(
            'files = ["src/beta/**"]', 'files = ["src/beta/**", ".agents/skills/aquarium-beta/**"]'
        ),
        encoding="utf-8",
    )
    for skill in ("aquarium-alpha", "aquarium-beta"):
        _write_skill(template, {"SKILL.md": f"{skill}\n"}, name=skill)
        _write(template, f".claude/skills/{skill}/SKILL.md", f"{skill} pointer\n")

    report = std.apply_update(project, source=template)

    assert not (project / ".agents/skills/aquarium-alpha").exists()  # alpha was pruned
    assert not (project / ".claude/skills/aquarium-alpha").exists()
    assert ".claude/skills/aquarium-alpha/SKILL.md" in report.removed_files
    assert (project / ".agents/skills/aquarium-beta/SKILL.md").is_file()  # beta is kept
    assert (project / ".claude/skills/aquarium-beta/SKILL.md").is_file()
    assert std.verify_all_skill_checksums(project) == []


def test_apply_syncs_path_hints_and_keeps_project_settings_untouched(tmp_path: Path) -> None:
    """SET-05, REL-12: path hints follow blocks/tools; settings.json stays project-editable."""
    project = _make_project(tmp_path / "project")
    custom_settings = '{"permissions": {"allow": ["Bash(custom)"]}}\n'
    _write(project, ".claude/settings.json", custom_settings)
    _write(project, ".claude/rules/aquarium-alpha.md", "stale hint of pruned block\n")
    _write(project, ".claude/rules/aquarium-main.md", "old hint\n")
    _write(project, ".claude/rules/project-own.md", "project's own rule stays\n")
    claude_files = (
        'files = ["CLAUDE.md", ".claude/skills/aquarium-*/**", '
        '".claude/rules/aquarium-*.md", ".claude/settings.json"]'
    )
    proj_blocks = project / "config/build/blocks.toml"
    proj_blocks.write_text(
        proj_blocks.read_text(encoding="utf-8").replace(
            'files = ["CLAUDE.md", ".claude/skills/aquarium-*/**"]',
            claude_files,
        ),
        encoding="utf-8",
    )

    template = _make_template(tmp_path / "template")
    tb = template / "config/build/blocks.toml"
    tb.write_text(
        tb.read_text(encoding="utf-8")
        .replace(
            'files = ["src/alpha/**"]',
            'files = ["src/alpha/**", ".agents/skills/aquarium-alpha/**"]',
        )
        .replace(
            'files = ["CLAUDE.md", ".claude/skills/aquarium-*/**"]',
            claude_files,
        ),
        encoding="utf-8",
    )
    _write_skill(template, {"SKILL.md": "alpha\n"}, name="aquarium-alpha")
    _write(template, ".claude/settings.json", '{"permissions": {"deny": []}}\n')
    _write(template, ".claude/rules/aquarium-main.md", "new hint v2\n")
    _write(template, ".claude/rules/aquarium-alpha.md", "alpha hint\n")

    report = std.apply_update(project, source=template)

    assert (project / ".claude/rules/aquarium-main.md").read_text(
        encoding="utf-8"
    ) == "new hint v2\n"
    assert not (project / ".claude/rules/aquarium-alpha.md").exists()
    assert ".claude/rules/aquarium-alpha.md" in report.removed_files
    assert (project / ".claude/rules/project-own.md").read_text(encoding="utf-8") == (
        "project's own rule stays\n"
    )
    assert (project / ".claude/settings.json").read_text(encoding="utf-8") == custom_settings
    assert ".claude/settings.json" not in report.updated_files


def test_extract_changelog_range_reads_git_cliff_headings(tmp_path: Path) -> None:
    """REL-12: `git-cliff` headings `## [X.Y.Z] - YYYY-MM-DD` feed the once-per-update summary."""
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(
        "# Changelog\n\n"
        "## [1.2.0] - 2026-12-15\n\n### Added\n- New hook\n\n"
        "## [1.1.0] - 2026-12-01\n\n### Fixed\n- Path hints\n\n"
        "## [1.0.0] - 2026-11-01\n\n### Added\n- Initial release\n",
        encoding="utf-8",
    )
    notes = std.extract_changelog_range(
        changelog, std.parse_version("1.0.0"), std.parse_version("1.2.0")
    )
    assert "## [1.2.0] - 2026-12-15" in notes
    assert "## [1.1.0] - 2026-12-01" in notes
    assert "1.0.0" not in notes


def _variants_template(root: Path, version: str, code: str, *, variants: bool) -> Path:
    """A template with a file of the core and a store, with the variants or from before them."""
    _make_template(root, version)
    names = ("reef", "lagoon")
    folders = {name: f"{prune.VARIANTS_DIR}/{name}/" for name in names} if variants else {"": ""}
    manifest = BLOCKS_TEMPLATE.replace('"config/build/**"', '"config/build/**", "src/core.py"')
    for name, folder in folders.items():
        _write(root, f"{folder}src/store.py", f"{name or 'reef'} store {code}\n")
        if name:
            manifest += (
                f'\n[variant.{name}]\nfiles = ["{folder}src/store.py",'
                f' ".agents/skills/aquarium-{name}/**"]\nnames = ["{name} store"]\n'
            )
            _write_skill(root, {"SKILL.md": f"The {name}.\n"}, name=f"aquarium-{name}")
        else:
            manifest = manifest.replace('"src/core.py"', '"src/core.py", "src/store.py"')
    _write(root, "config/build/blocks.toml", manifest)
    _write(root, "src/core.py", f"first = 1\nsame = 2\nkeep = 3\nlast = 4  # {code}\n")
    _write(root, "src/alpha/part.py", f"alpha {code}\n")
    return root


def test_apply_brings_only_the_skill_of_the_project_s_own_variant(tmp_path: Path) -> None:
    template = _variants_template(tmp_path / "template", "1.1.0", "new", variants=True)
    before = _make_project(tmp_path / "before", "1.0.0")  # names no variant: it is Reef
    std.apply_update(before, source=template)
    skills = {path.name for path in std.skill_dirs(before)}
    assert "aquarium-reef" in skills
    assert "aquarium-lagoon" not in skills
    lagoon = _make_project(tmp_path / "lagoon", "1.0.0")
    targets = (lagoon / std.TARGETS_PATH).read_text(encoding="utf-8")
    chosen = targets.replace("[standards]\n", '[standards]\nvariant = "lagoon"\n')
    _write(lagoon, "config/build/targets.toml", chosen)
    std.apply_update(lagoon, source=template)
    skills = {path.name for path in std.skill_dirs(lagoon)}
    assert "aquarium-lagoon" in skills
    assert "aquarium-reef" not in skills
    assert 'variant = "lagoon"' in (lagoon / std.TARGETS_PATH).read_text(encoding="utf-8")


def test_a_project_sees_only_the_code_steps_of_its_variant(tmp_path: Path) -> None:
    changelog = _write(
        tmp_path,
        "CHANGELOG.md",
        "## 1.2.0\n\n### Code changes\n\nHow to.\n\n1. [all] For everybody.\n   More of it.\n"
        "2. [Reef] For Reef.\n   - Its part.\n3. [Lagoon, Atoll] For two.\n\n"
        "### Fixed\n\n- A bug.\n\n"
        "## 1.1.0\n\n### Code changes\n\n1. [Reef] Reef again.\n\n"
        "## 1.0.1\n\n### Code changes\n\n1. **Without a mark.**\n",
    )
    versions = std.parse_version("1.0.0"), std.parse_version("1.2.0")
    reef = std.extract_changelog_range(changelog, *versions)
    assert "For Reef.\n   - Its part." in reef
    assert "For two" not in reef
    assert "### Fixed\n\n- A bug." in reef
    lagoon = std.extract_changelog_range(changelog, *versions, "lagoon")
    assert "For everybody.\n   More of it." in lagoon
    assert "Its part" not in lagoon
    assert "For two" in lagoon
    assert "No step concerns a project of the variant Lagoon." in lagoon
    assert "Reef again" not in lagoon
    assert "Without a mark" in lagoon


def _git(folder: Path, *args: str) -> str:
    identity = ("-c", "user.name=t", "-c", "user.email=t@localhost")
    done = subprocess.run(  # noqa: S603 - git with the test's arguments
        ["git", *identity, *args],  # noqa: S607 - git from PATH
        cwd=folder,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def test_the_code_of_an_update_merges_with_the_project_s_own_changes(tmp_path: Path) -> None:
    """REL-12: before and after as the project has them; Git merges what changed between them."""
    old = _variants_template(tmp_path / "old", "1.0.0", "old", variants=False)
    new = _variants_template(tmp_path / "new", "1.1.0", "new", variants=True)
    project = _make_project(tmp_path / "project", "1.0.0")
    for name in ("src/store.py", "src/core.py", "config/build/blocks.toml"):
        _write(project, name, (old / name).read_text(encoding="utf-8"))
    _write(project, "src/own.py", "the project's own\n")
    pinned = '[project]\nname = "{}"\nversion = "{}"\nlicense = "MIT"\npins = [{}]\n'
    for root, name, version, pins in (
        (old, "aquarium", "1.0.0", "1"),
        (new, "aquarium", "1.1.0rc1", "2"),
        (project, "mine", "0.4.0", "1"),
    ):
        _write(root, "pyproject.toml", pinned.format(name, version, pins))
        _write(root, "docs/cli.md", f"written for {name} {version}\n")
    prune.prune_repository(
        project, prune.Selection(blocks=frozenset({"alpha"}), pointers=frozenset({"gemini"}))
    )
    core = (project / "src/core.py").read_text(encoding="utf-8")
    _write(project, "src/core.py", core.replace("first = 1", "first = 100"))
    _git(project, "init", "-q")
    _git(project, "add", "-A")
    _git(project, "commit", "-qm", "project")
    laid_out = tmp_path / "laid-out"
    std.lay_out_code(project, old, new, laid_out)
    assert _git(laid_out, "tag").split() == ["after", "before"]
    names = _git(laid_out, "ls-files").split()
    assert "src/store.py" in names
    assert not [name for name in names if "alpha" in name or "lagoon" in name or "gemini" in name]
    assert not [name for name in names if name.startswith("variants/")]
    _git(project, "fetch", "-q", str(laid_out))
    _git(project, "cherry-pick", "--no-commit", "FETCH_HEAD")
    core = (project / "src/core.py").read_text(encoding="utf-8")
    assert core == "first = 100\nsame = 2\nkeep = 3\nlast = 4  # new\n"  # both changes
    assert (project / "src/store.py").read_text(encoding="utf-8") == "reef store new\n"
    # The template's version is no change, and what a command writes anew makes no conflict.
    merged = (project / "pyproject.toml").read_text(encoding="utf-8")
    assert merged == pinned.format("mine", "0.4.0", "2")
    assert (project / "docs/cli.md").read_text(encoding="utf-8") == "written for mine 0.4.0\n"
    with pytest.raises(ValueError, match="is not empty"):
        std.lay_out_code(project, old, new, laid_out)
