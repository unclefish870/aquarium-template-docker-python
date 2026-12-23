"""Tests for the template-only standards release workflow and helper (REL-08, REL-12, SET-04)."""

import ast
import hashlib
import json
import os
import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

import prune
import standards_release as rel
import update_standards as std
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
    targets = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    current = targets["standards"]["version"]
    major, minor, _ = (int(part) for part in current.split("."))
    following = f"{major}.{minor + 1}.0"
    assert rel.check_release(ROOT, current) == []
    future = "\n".join(rel.check_release(ROOT, following, raw_previous=current))
    assert f"chat/core.md names Aquarium v{current}, expected v{following}" in future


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


def _git(root: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - fixed git calls on a temporary repository
        ["git", "-c", "user.name=Ada", "-c", "user.email=ada@example.com", *args],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
    )


class _GitHub:
    """GitHub as the page asks it: one account per author, a pull request for some commits."""

    def __init__(self, root: Path, pulls: dict[str, int], earlier: set[str]) -> None:
        self.root = root
        self.pulls = pulls
        self.earlier = earlier

    def commit(self, sha: str) -> tuple[str | None, int | None]:
        subject = subprocess.run(  # noqa: S603 - fixed git call
            ["git", "log", "-1", "--format=%s", sha],  # noqa: S607
            cwd=self.root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        login = "grace" if "grace" in subject else "ada"
        return login, self.pulls.get(subject)

    def contributed_before(self, login: str, ref: str) -> bool:  # noqa: ARG002 - GitHub's signature
        return login in self.earlier


def _released_tree(tmp_path: Path) -> Path:
    """A template with the release v1.0.0 tagged and five commits after it, one of them skipped."""
    tree = _make_template_tree(tmp_path / "tpl", "1.1.0", changelog=_LOG_110)
    _git(tree, "init", "-q", "-b", "main")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "feat: first version")
    _git(tree, "tag", "v1.0.0")
    for subject in (
        "feat(jobs): add a pause button",
        "fix: keep the order of the list (grace)",
        "chore(playground): try something",
        "docs: explain the backup",
        "feat!: drop the old API",
    ):
        _git(tree, "commit", "-q", "--allow-empty", "-m", subject)
    return tree


def test_every_file_of_aquarium_core_since_the_last_tag_is_in_a_step(tmp_path: Path) -> None:
    """REL-12: a project takes code only through Code changes; a file no step brings stays old."""
    tree = tmp_path / "tpl"
    (tree / prune.MANIFEST_PATH).parent.mkdir(parents=True)
    (tree / prune.MANIFEST_PATH).write_text(
        '[core]\nfiles = ["src/**", "tests/**", "uv.lock", ".agents/**"]\n'
        '[template_only]\nfiles = ["README.md"]\n',
        encoding="utf-8",
    )
    for name in ("src/app/a.py", "src/app/b.py", "tests/test_a.py", "uv.lock", "README.md"):
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_text("1\n", encoding="utf-8")
    _git(tree, "init", "-q", "-b", "main")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "feat: first version")
    _git(tree, "tag", "v1.0.0")
    for name in ("src/app/a.py", "tests/test_a.py", "uv.lock", "README.md", ".agents/x/SKILL.md"):
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_text("2\n", encoding="utf-8")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "fix: change a")
    version = std.parse_version("1.0.1")

    def check(steps: str | None) -> list[str]:
        section = "## [1.0.1]\n\n### Fixed\n\n- A.\n"
        section += "" if steps is None else f"\n### Code changes\n\n{steps}\n"
        return rel._check_code_changes(tree, version, None, section)

    assert check(None) == ["1.0.1 changes Aquarium Core but has no Code changes section (REL-12)"]
    missing = check("1. Take `src/app/a.py`; then `scripts/dev --no-build uv lock`.")
    assert missing == [
        "tests/test_a.py changed since v1.0.0, but no step of Code changes for 1.0.1 brings it "
        "(REL-12)"
    ]
    assert check("1. Take `src/app/a.py` and `tests/test_a.py`; then `uv lock`.") == []
    listed = "1. `git -C <template> diff --name-status v1.0.0 v1.0.1 -- src\n   tests` lists them."
    assert check(listed) == [
        "uv.lock changed since v1.0.0, but no step of Code changes for 1.0.1 brings it (REL-12)"
    ]


def test_a_file_that_changed_only_its_version_needs_no_step(tmp_path: Path) -> None:
    """REL-12: the update sets the standards version, the project version is the project's own."""
    tree = tmp_path / "tpl"
    (tree / prune.MANIFEST_PATH).parent.mkdir(parents=True)
    (tree / prune.MANIFEST_PATH).write_text(
        '[core]\nfiles = ["pyproject.toml", "uv.lock"]\n', encoding="utf-8"
    )
    (tree / "pyproject.toml").write_text('name = "a"\nversion = "1.1.0"\n', encoding="utf-8")
    (tree / "uv.lock").write_text('version = "1.1.0"\nrequires = "x"\n', encoding="utf-8")
    _git(tree, "init", "-q", "-b", "main")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "feat: first version")
    _git(tree, "tag", "v1.1.0")
    (tree / "pyproject.toml").write_text('name = "a"\nversion = "1.1.1"\n', encoding="utf-8")
    (tree / "uv.lock").write_text('version = "1.1.1"\nrequires = "y"\n', encoding="utf-8")
    _git(tree, "commit", "-q", "-am", "chore(release): prepare v1.1.1")
    section = "## [1.1.1]\n\n### Fixed\n\n- A.\n\n### Code changes\n\n1. Nothing else.\n"

    problems = rel._check_code_changes(tree, std.parse_version("1.1.1"), None, section)

    assert problems == [
        "uv.lock changed since v1.1.0, but no step of Code changes for 1.1.1 brings it (REL-12)"
    ]


_LOG_110 = (
    "# Changelog\n\n"
    "## [1.1.0] - 2027-02-01\n\n"
    "### Highlights\n\nPauses for jobs.\n\n"
    "### Added\n\n- Add a pause button.\n\n"
    "### Code changes\n\n- Rename `old` to `new` in your module.\n"
)


_OUTLINE = "scripts/maintain/rule_outline.toml"
_BLOCKS = "config/build/blocks.toml"
_SETTINGS = "config/settings/settings.xml"
_CONFIG = "config/backend/app_config.yaml"
_CLI = "docs/cli.md"
_API = "docs/openapi.json"
_LISTS = {
    _OUTLINE: "[rules]\nARC = 2\nREV = [1, 3]\n",
    _BLOCKS: "[core]\nfiles = []\n[block.panes]\nfiles = []\n",
    _SETTINGS: '<setting key="ui.theme" type="enum"/>\n',
    _CONFIG: "areas: {}\nbackup:\n  keep: 5  # kept\n  # aquarium\n  deep:\n    a: 1\n",
    _CLI: "| `-q` | errors only |\n\n### `dir job`\n\n| `--all` | every job |\n",
    _API: '{"paths": {"/jobs": {"get": {}, "parameters": []}}}',
    "scripts/setup.py": 'parser.add_argument(\n    "--name", default=None)\n',
    "scripts/api_exceptions.toml": '["v0.9.0"]\nchanges = ["GET /old removed"]\n',
}


def _changed_tree(root: Path, changed: dict[str, str], message: str = "fix: a") -> Path:
    """The lists a project relies on, released as v1.0.0, and one commit that changes them."""
    for path, text in _LISTS.items():
        _write(root, path, text)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "feat: first version")
    _git(root, "tag", "v1.0.0")
    for path, text in changed.items():
        _write(root, path, text)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--allow-empty", "-m", message)
    return root


@pytest.mark.parametrize(
    ("changed", "message", "level", "reason"),
    [
        ({}, "chore(deps): update packages", "patch", None),
        ({}, "fix(security): close a hole", "patch", None),
        ({}, "feat(jobs): add a pause", "minor", "new feature: "),
        ({}, "fix!: drop the old form", "major", "commit marked breaking: "),
        ({}, "fix: a\n\nBREAKING CHANGE: b is gone", "major", "commit marked breaking: "),
        ({_OUTLINE: "[rules]\nARC = 3\nREV = [1, 3]\n"}, "docs: a", "minor", "rule ID: ARC-03"),
        ({_OUTLINE: "[rules]\nARC = 2\nREV = [3]\n"}, "docs: a", "patch", None),
        ({_BLOCKS: "[block.panes]\n[block.new]\n"}, "fix: a", "minor", "building block: new"),
        ({_BLOCKS: "[block.tiles]\n"}, "fix: a", "major", "renamed building block: panes"),
        ({_SETTINGS: '<setting key="ui.look"/>'}, "fix: a", "major", "renamed setting: ui.theme"),
        ({_CLI: "### `dir task`\n"}, "fix: a", "major", "renamed command: dir job"),
        (
            {_CLI: _LISTS[_CLI] + "| `--open`, `-o` | open ones |\n"},
            "fix: a",
            "minor",
            "new option: dir job --open",
        ),
        (
            {_SETTINGS: _LISTS[_SETTINGS] + '<setting type="int" key="a.b"/>'},
            "fix: a",
            "minor",
            "new setting: a.b",
        ),
        ({_SETTINGS: _LISTS[_SETTINGS] + '<!-- <setting key="a.b"/> -->'}, "fix: a", "patch", None),
        (
            {_CONFIG: "areas: {}\nbackup:\n  many: 5\n  deep:\n"},
            "fix: a",
            "major",
            "setting: backup.keep",
        ),
        (
            {_CONFIG: _LISTS[_CONFIG] + "    b: 1\n  new: 1\n"},
            "fix: a",
            "minor",
            "setting: backup.new",
        ),
        ({_CLI: _LISTS[_CLI] + "\n### `del job`\n"}, "fix: a", "minor", "new command: del job"),
        ({_CLI: "| `-q` | errors only |\n\n### `dir job`\n"}, "fix: a", "patch", None),
        ({_CLI: "| `-v` | more |\n" + _LISTS[_CLI]}, "fix: a", "minor", "new option: aquarium -v"),
        (
            {"scripts/setup.py": _LISTS["scripts/setup.py"] + 'add_argument("-f", "--force")'},
            "fix: a",
            "minor",
            "new option: scripts/setup --force",
        ),
        (
            {"scripts/setup.py": 'add_argument("--name")\nadd_argument("--year")\n'},
            "fix: a",
            "minor",
            "new option: scripts/setup --year",
        ),
        (
            {_API: '{"paths": {"/jobs": {"get": {}, "post": {}}}}'},
            "fix: a",
            "minor",
            "new endpoint: POST /jobs",
        ),
        ({_API: '{"paths": {}}'}, "fix: a", "major", "renamed endpoint: GET /jobs"),
        (
            {"scripts/api_exceptions.toml": '["v1.0.0"]\nchanges = ["GET /jobs changed"]\n'},
            "fix: a",
            "major",
            "breaking changes of the API: 1 in scripts/api_exceptions.toml",
        ),
    ],
)
def test_the_level_follows_from_the_changes_since_the_last_release(
    tmp_path: Path, changed: dict[str, str], message: str, level: str, reason: str | None
) -> None:
    proposal = rel.propose_level(
        _changed_tree(tmp_path, changed, message), std.parse_version("1.0.0"), "HEAD"
    )
    assert proposal is not None
    assert proposal.level == level
    assert str(proposal.lowest) == {"patch": "1.0.1", "minor": "1.1.0", "major": "2.0.0"}[level]
    if reason is None:
        assert proposal.reasons == ()
    else:
        assert reason in proposal.reasons[0][1]  # the highest level comes first


def test_a_removed_list_loses_every_name_and_a_new_one_compares_nothing(tmp_path: Path) -> None:
    tree = _changed_tree(tmp_path, {})
    (tree / _BLOCKS).unlink()
    _git(tree, "commit", "-q", "-am", "fix: drop the list")
    since = std.parse_version("1.0.0")
    proposal = rel.propose_level(tree, since, "HEAD")
    assert proposal is not None
    assert proposal.reasons == (("major", "removed or renamed building block: panes"),)
    _git(tree, "tag", "v2.0.0")
    _write(tree, _BLOCKS, _LISTS[_BLOCKS])
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "fix: list the blocks")
    again = rel.propose_level(tree, std.parse_version("2.0.0"), "HEAD")
    assert again is not None
    assert again.reasons == ()


def test_the_check_refuses_a_version_below_its_changes(tmp_path: Path) -> None:
    tree = _changed_tree(tmp_path, {}, "feat: add a pause")
    (problem,) = rel.check_level(tree, "1.0.1")
    assert "1.0.1 is lower than its changes ask for: minor since v1.0.0, at least 1.1.0" in problem
    assert "feat: add a pause" in problem
    assert rel.check_level(tree, "1.0.1-rc.1") != []
    assert rel.check_level(tree, "1.1.0") == rel.check_level(tree, "1.1.0-rc.1") == []
    assert rel.check_level(tree, "2.0.0") == []  # a higher one is the owner's choice
    migration = "# Changelog\n\n## [1.1.0]\n\n### Migration\n\n- Rename `a`.\n"
    log = _write(tree, "CHANGELOG.md", migration)
    assert "### Migration" in rel.check_level(tree, "1.1.0", changelog_path=log)[0]
    _write(tree, "CHANGELOG.md", migration.replace("### Migration", "### Data\n\n#### Migrations"))
    assert rel.check_level(tree, "1.1.0", changelog_path=log) == []


def test_the_check_compares_with_the_last_stable_release_only(tmp_path: Path) -> None:
    tree = _changed_tree(tmp_path, {}, "feat: add a pause")
    _git(tree, "tag", "v1.1.0-rc.1")
    _git(tree, "commit", "-q", "--allow-empty", "-m", "fix: a")
    for version in ("1.1.0-rc.2", "1.1.0"):
        assert rel.check_level(tree, version, raw_previous="1.1.0-rc.1") == []
    assert rel.check_level(tree, "1.0.0", raw_previous="1.0.0") == []  # check_release names it
    missing = rel.check_level(tree, "1.3.1", raw_previous="1.3.0")
    assert missing == ["Git does not know the tag v1.3.0: `git fetch --tags`"]
    # Once the release is tagged, only what its tag holds counts, not what came after it.
    _git(tree, "tag", "v1.1.0")
    _git(tree, "commit", "-q", "--allow-empty", "-m", "feat!: b")
    assert rel.check_level(tree, "1.1.0") == []


def test_only_the_release_commit_carries_the_owners_exception(tmp_path: Path) -> None:
    tree = _changed_tree(
        tmp_path, {}, "feat: add a pause\n\nRelease-Level-Exception: not the release commit"
    )
    release = "chore(release): prepare v1.0.1"
    for message in (release, f"{release}\n\nRelease-Level-Exception: ", "chore(release): x"):
        _git(tree, "commit", "-q", "--allow-empty", "-m", message)
    assert rel.check_level(tree, "1.0.1") != []
    # As the squash merge writes it: the number of the pull request, then the commit's text.
    text = f"{release} (#9)\n\nVersions.\n\nRelease-Level-Exception: tools of the template only"
    _git(tree, "commit", "-q", "--allow-empty", "-m", text)
    assert rel.check_level(tree, "1.0.1") == []
    assert rel.check_level(tree, "1.0.2") != []  # bound to its own version
    # Several commits in the pull request: GitHub lists each with its text.
    text = (
        "chore(release): prepare v1.0.2 (#10)\n\n* chore(release): prepare v1.0.2\n\n"
        "Release-Level-Exception: tools of the template only\n\n* fix: a\n\nB."
    )
    _git(tree, "commit", "-q", "--allow-empty", "-m", text)
    assert rel.check_level(tree, "1.0.2") == []


def test_the_check_command_passes_with_the_owners_exception(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log = "# Changelog\n\n## [1.0.1]\n\n### Fixed\n\n- A.\n"
    tree = _make_template_tree(tmp_path / "tpl", "1.0.1", changelog=log)
    _git(tree, "init", "-q", "-b", "main")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "feat: first version")
    _git(tree, "tag", "v1.0.0")
    check = ["--root", str(tree), "check", "--version", "1.0.1"]
    assert rel.main(check) == 0
    _git(tree, "commit", "-q", "--allow-empty", "-m", "feat: b")
    assert rel.main(check) == 1
    assert "Release-Level-Exception" in capsys.readouterr().err
    text = "chore(release): prepare v1.0.1\n\nRelease-Level-Exception: tools only"
    _git(tree, "commit", "-q", "--allow-empty", "-m", text)
    assert rel.main(check) == 0


def test_without_an_earlier_release_the_level_is_free(tmp_path: Path) -> None:
    tree = _make_template_tree(tmp_path, "1.0.0")
    assert rel.check_level(tree, "1.0.0") == rel.check_level(tree, "1.0.1") == []
    assert rel.check_level(tree, "1.0.1", raw_previous="1.0.0") == []  # no tag to compare with


def test_the_commands_name_the_level_and_its_reasons(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tree = _changed_tree(tmp_path, {_BLOCKS: "[block.tiles]\n"})
    for tag in ("v1.1.0-rc.1", "v1.0.0.1", "v0.9.0", "vnext"):  # none is the last release
        _git(tree, "tag", tag)
    assert rel.main(["--root", str(tree), "level"]) == 0
    assert capsys.readouterr().out == (
        "Since v1.0.0: major, at least 2.0.0\n"
        "  major\n    removed or renamed building block: panes\n"
        "  minor\n    new building block: tiles\n"
    )
    assert rel.main(["--root", str(tree), "check", "--version", "1.0.1"]) == 1
    assert "1.0.1 is lower than its changes ask for" in capsys.readouterr().err
    _git(tree, "tag", "v2.0.0")
    assert rel.main(["--root", str(tree), "level"]) == 0
    assert "Since v2.0.0: patch, at least 2.0.1\n  nothing asks" in capsys.readouterr().out
    assert rel.main(["--root", str(tmp_path / "none"), "level"]) == 1


def test_every_list_of_the_template_is_read() -> None:
    """A list whose form changed would read as empty, and the level would miss its changes."""
    for names in rel._NAMES:
        found = names.read((ROOT / names.path).read_text(encoding="utf-8"))
        assert len(found) > 5, names.path
    commands = (ROOT / _CLI).read_text(encoding="utf-8")
    assert {"set --reset", "aquarium --json", "aquarium -q"} <= rel._command_options(commands)
    assert "serve" in rel._commands(commands)
    config = yaml.safe_load((ROOT / _CONFIG).read_text(encoding="utf-8"))
    assert rel._config_keys((ROOT / _CONFIG).read_text(encoding="utf-8")) == {
        name
        for section, value in config.items()
        for name in (
            [f"{section}.{key}" for key in value]
            if value and isinstance(value, dict)
            else [section]
        )
    }


# A pull request for every commit of `_released_tree` that the page lists.
_PULLS = {
    "feat(jobs): add a pause button": 6,
    "fix: keep the order of the list (grace)": 7,
    "docs: explain the backup": 9,
    "feat!: drop the old API": 10,
}


def test_a_later_release_lists_its_commits_with_authors_and_pull_requests(tmp_path: Path) -> None:
    tree = _released_tree(tmp_path)
    github = _GitHub(tree, _PULLS, earlier={"ada"})
    notes = rel.render_release_notes(tree, "1.1.0", github=github)
    repo = "https://github.com/example/tpl"

    assert "**Release kind:** `minor`" in notes
    assert "## Highlights\n\nPauses for jobs." in notes
    assert "## [1.1.0]" not in notes
    changed = notes.split("## What's Changed\n\n")[1].split("\n## ")[0]
    # The agent's sections stay, the git-cliff groups are replaced by the commits.
    assert changed.startswith("### Code changes\n\n- Rename `old` to `new` in your module.")
    assert "- Add a pause button.\n" not in changed
    assert (
        changed.index("### Added") < changed.index("### Fixed") < changed.index("### Documentation")
    )
    assert f"- Explain the backup by @ada in [#9]({repo}/pull/9)" in changed
    assert f"- Keep the order of the list (grace) by @grace in [#7]({repo}/pull/7)" in changed
    assert "- **Breaking:** Drop the old API by @ada" in changed
    assert "playground" not in notes
    assert (
        f"## New Contributors\n\n- @grace made their first contribution in [#7]({repo}/pull/7)"
        in notes
    )
    assert "@ada made their first" not in notes
    assert f"**Full Changelog:** {repo}/compare/v1.0.0...v1.1.0" in notes
    assert "scripts/update_standards apply --version 1.1.0" in notes
    assert not re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", notes)  # no emojis


class _Offline:
    """GitHub that does not answer."""

    def commit(self, sha: str) -> tuple[str | None, int | None]:  # noqa: ARG002 - GitHub's
        return None, None

    def contributed_before(self, login: str, ref: str) -> bool:  # noqa: ARG002 - GitHub's
        return True


def test_without_an_answer_of_github_the_page_stops_and_names_every_commit(
    tmp_path: Path,
) -> None:
    tree = _released_tree(tmp_path)
    with pytest.raises(ValueError, match=r"for 4 of 4 commits: [0-9a-f]{7} feat\(jobs\)") as error:
        rel.render_release_notes(tree, "1.1.0", github=_Offline())
    assert "no account" in str(error.value)
    assert "--without-github" in str(error.value)


def test_a_commit_without_a_pull_request_stops_the_page(tmp_path: Path) -> None:
    tree = _released_tree(tmp_path)
    pulls = {
        subject: number
        for subject, number in _PULLS.items()
        if subject != "docs: explain the backup"
    }
    github = _GitHub(tree, pulls, earlier={"ada"})
    with pytest.raises(
        ValueError, match=r"for 1 of 4 commits: [0-9a-f]{7} docs: explain the backup"
    ) as error:
        rel.render_release_notes(tree, "1.1.0", github=github)
    assert "(no pull request)" in str(error.value)


def test_without_github_a_line_names_the_author_and_the_short_hash(tmp_path: Path) -> None:
    tree = _released_tree(tmp_path)
    notes = rel.render_release_notes(tree, "1.1.0", github=_Offline(), without_github=True)
    assert re.search(r"- \*\*jobs:\*\* Add a pause button by Ada in \[`[0-9a-f]{7}`\]", notes)
    assert "## New Contributors" not in notes
    github = _GitHub(tree, {}, earlier={"ada"})
    notes = rel.render_release_notes(tree, "1.1.0", github=github, without_github=True)
    sha = subprocess.run(
        ["git", "log", "-1", "--format=%H", "HEAD~1"],  # noqa: S607
        cwd=tree,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    repo = "https://github.com/example/tpl"
    assert f"- Explain the backup by @ada in [`{sha[:7]}`]({repo}/commit/{sha})" in notes


def test_the_command_stops_without_github_and_goes_on_with_the_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tree = _released_tree(tmp_path)
    monkeypatch.setattr(rel, "GhCli", lambda *_args: _Offline())
    args = ["--root", str(tree), "notes", "--version", "1.1.0"]
    assert rel.main(args) == 1
    assert "GitHub names no account or pull request" in capsys.readouterr().err
    assert rel.main([*args, "--without-github"]) == 0
    assert "Add a pause button by Ada" in capsys.readouterr().out


def test_gh_cli_answers_none_when_gh_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 1, "", "not logged in")

    monkeypatch.setattr(subprocess, "run", failing)
    github = rel.GhCli("example/tpl")
    assert github.commit("abc") == (None, None)
    assert github.contributed_before("grace", "v1.0.0") is True


def test_gh_cli_reads_the_account_and_the_merged_pull_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers = {
        "repos/example/tpl/commits/abc": '{"author": {"login": "grace"}}',
        "repos/example/tpl/commits/abc/pulls": '[{"number": 9, "merged_at": null},'
        ' {"number": 4, "merged_at": "2027-01-01T00:00:00Z"}]',
        "repos/example/tpl/commits?author=grace&sha=v1.0.0&per_page=1": "[]",
    }

    def gh(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, answers[args[2]], "")

    monkeypatch.setattr(subprocess, "run", gh)
    github = rel.GhCli("example/tpl")
    assert github.commit("abc") == ("grace", 4)
    assert github.contributed_before("grace", "v1.0.0") is False


def test_the_first_release_shows_its_changelog_list_and_no_update_steps(tmp_path: Path) -> None:
    log = (
        "# Changelog\n\n## [1.0.0] - 2027-01-01\n\n### Highlights\n\nThe start.\n\n"
        "### Added\n\n- Everything.\n"
    )
    tree = _make_template_tree(tmp_path / "first", "1.0.0", changelog=log)
    notes = rel.render_release_notes(tree, "1.0.0")
    assert "**Release kind:** `first`" in notes
    assert "## What's Changed\n\n### Added\n\n- Everything." in notes
    assert "**Full Changelog:** https://github.com/example/tpl/commits/v1.0.0" in notes
    assert "## Updating an existing project" not in notes
    assert "## New Contributors" not in notes


@pytest.mark.parametrize(
    ("version", "previous", "highlights", "found"),
    [
        ("1.0.1", "1.0.0", "One. Two.", ""),
        ("1.0.1", "1.0.0", "One. Two. Three.", "a patch release have 3 sentences, at most 2"),
        ("1.0.1", "1.0.0", "One. ![a](a.png)", "show 1 picture, a patch release at most 0"),
        ("1.0.1", "1.0.0", 'One. <img src="a.png">', "show 1 picture, a patch release at most 0"),
        ("1.0.1", "1.0.0", "One fix, e.g. the backup. Two.", ""),
        ("1.0.1", "1.0.0", "- one\n- two\n- three", "a patch release have 3 sentences"),
        ("1.1.0", "1.0.0", "![a](a.png) ![b](b.png)", ""),
        ("1.1.0", "1.0.0", "![a](a.png) ![b](b.png) ![c](c.png)", "a minor release at most 2"),
        ("1.0.0", None, "![a](a) ![b](b) ![c](c) ![d](d)", "a first release at most 3"),
    ],
)
def test_the_highlights_stay_within_the_kind_of_the_release(
    tmp_path: Path, version: str, previous: str | None, highlights: str, found: str
) -> None:
    log = f"# Changelog\n\n## [{version}] - 2027-01-01\n\n### Highlights\n\n{highlights}\n"
    tree = _make_template_tree(tmp_path / "t", version, changelog=log)
    problems = "\n".join(rel.check_release(tree, version, raw_previous=previous))
    if found:
        assert found in problems
    else:
        assert "highlights" not in problems


def test_the_page_joins_the_wrapped_lines_of_paragraphs_and_list_items() -> None:
    wrapped = (
        "A paragraph that\nwent on.\n\n- An item that\n  went on.\n  - a nested one\n\n"
        "![A picture](a.png)\nAfter it.\n\n| a | b |\n| - | - |\n\n```bash\nkeep\nthis\n```"
    )
    assert rel.unwrap(wrapped) == (
        "A paragraph that went on.\n\n- An item that went on.\n  - a nested one\n\n"
        "![A picture](a.png)\nAfter it.\n\n| a | b |\n| - | - |\n\n```bash\nkeep\nthis\n```"
    )


def test_footers_squash_merges_and_odd_subjects_are_handled_as_cliff_does(tmp_path: Path) -> None:
    tree = _released_tree(tmp_path)
    for message in (
        "refactor: rename the queue\n\nBREAKING CHANGE: the old name is gone",
        "fix: keep the order of the list (#7) (grace)",
        "Merge something without a type",
        "style: tidy the imports",
    ):
        _git(tree, "commit", "-q", "--allow-empty", "-m", message)
    github = _GitHub(tree, {"fix: keep the order of the list (#7) (grace)": 7}, earlier={"ada"})
    notes = rel.render_release_notes(tree, "1.1.0", github=github, without_github=True)
    assert "- **Breaking:** Rename the queue by @ada" in notes
    assert "without a type" not in notes  # not a Conventional Commit: left out as in cliff.toml
    assert "### Other\n\n- Tidy the imports by @ada" in notes
    commits = rel.release_commits(tree, "v1.0.0", "HEAD")
    assert commits is not None
    squash = rel.Commit("a" * 40, "Grace", "fix: keep it (#12)", login="grace", pull=12)
    line = rel._change_line(squash, "https://github.com/example/tpl")
    assert line == "- Keep it by @grace in [#12](https://github.com/example/tpl/pull/12)"


def test_pre_releases_before_the_first_stable_release_are_the_first_release(
    tmp_path: Path,
) -> None:
    log = "# Changelog\n\n## [1.0.0-rc.2] - 2027-01-01\n\n### Added\n\n- Everything.\n"
    tree = _make_template_tree(
        tmp_path / "rc", "1.0.0-rc.2", pyproject_version="1.0.0rc2", changelog=log
    )
    _git(tree, "init", "-q", "-b", "main")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "feat: first version")
    _git(tree, "tag", "v1.0.0-rc.1")
    notes = rel.render_release_notes(tree, "1.0.0-rc.2")
    assert "**Release kind:** `first` — the complete template" in notes
    assert "## Updating an existing project" not in notes
    assert "- Everything." in notes


def test_written_sections_keep_a_code_block_whole() -> None:
    rest = "### Migration\n\n```md\n### Added\n- x\n```\n\nDone.\n\n### Added\n\n- y\n"
    assert rel._written_sections(rest) == "### Migration\n\n```md\n### Added\n- x\n```\n\nDone."


def test_unwrap_leaves_code_rules_html_and_hard_breaks_alone() -> None:
    text = (
        "~~~\na\nb\n~~~\n\nIntro:\n\n    code1\n    code2\n\nPara\n---\n\n"
        "Line with break  \nnext\n\n<details>\ninside\n\n1) one\n2) two\n\n"
        "> a quote\n> that goes on"
    )
    assert rel.unwrap(text) == (
        "~~~\na\nb\n~~~\n\nIntro:\n\n    code1\n    code2\n\nPara\n---\n\n"
        "Line with break  \nnext\n\n<details>\ninside\n\n1) one\n2) two\n\n> a quote that goes on"
    )


def test_gh_cli_gives_up_when_gh_is_missing_or_hangs(monkeypatch: pytest.MonkeyPatch) -> None:
    def hangs(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(args, 20)

    monkeypatch.setattr(subprocess, "run", hangs)
    assert rel.GhCli("example/tpl", "v1.0.0", "v1.1.0").commit("abc") == (None, None)

    def missing(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError(args[0])

    monkeypatch.setattr(subprocess, "run", missing)
    assert rel.GhCli("example/tpl").contributed_before("grace", "v1.0.0") is True


def test_gh_cli_takes_the_accounts_from_one_comparison(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def gh(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if "--paginate" in args:
            return subprocess.CompletedProcess(args, 0, "abc\tgrace\ndef\t\n", "")
        return subprocess.CompletedProcess(args, 0, "[]", "")

    monkeypatch.setattr(subprocess, "run", gh)
    github = rel.GhCli("example/tpl", "v1.0.0", "v1.1.0")
    assert github.commit("abc") == ("grace", None)
    assert github.commit("abc") == ("grace", None)
    compares = [c for c in calls if "--paginate" in c]
    assert len(compares) == 1
    assert "repos/example/tpl/compare/v1.0.0...v1.1.0?per_page=100" in compares[0]


def test_the_scripts_of_the_workflow_run_on_its_python() -> None:
    """The workflow runs standards_release.py with the Python of setup-python, not the dev one."""
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/standards-release.yml").read_text(encoding="utf-8")
    )
    steps = workflow["jobs"]["check"]["steps"]
    setup = next(s for s in steps if s.get("uses", "").startswith("actions/setup-python@"))
    major, minor = map(int, str(setup["with"]["python-version"]).split("."))
    todo, seen = ["standards_release"], set()
    while todo:
        name = todo.pop()
        path = ROOT / "scripts" / f"{name}.py"
        if name in seen or not path.is_file():
            continue
        seen.add(name)
        tree = ast.parse(path.read_text(encoding="utf-8"), feature_version=(major, minor))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                todo += [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                todo.append(node.module.split(".")[0])
    assert {"standards_release", "update_standards", "chat_package"} <= seen
    targets = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    per_file = targets["tool"]["ruff"]["per-file-target-version"]
    for name in seen:
        assert per_file.get(f"scripts/{name}.py") == f"py{major}{minor}", name


def test_only_the_ci_check_and_the_notes_step_read_github_with_a_token() -> None:
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/standards-release.yml").read_text(encoding="utf-8")
    )
    check = workflow["jobs"]["check"]
    assert check["permissions"] == {"contents": "read", "pull-requests": "read", "actions": "read"}
    with_token = [s["name"] for s in check["steps"] if "GH_TOKEN" in s.get("env", {})]
    assert with_token == [_CI_CHECK, "Render release notes"]


_CI_CHECK = "Check that the release pull request ran the whole suite green"


def _tag_git(repo: Path, *args: str) -> str:
    env = {"PATH": os.environ["PATH"], "HOME": str(repo.parent), "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(  # noqa: S603 - fixed git calls on a temporary repository
        ["git", "-C", str(repo), *args],  # noqa: S607 - git from PATH
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _tag_commit(repo: Path, name: str) -> str:
    (repo / name).write_text(name, encoding="utf-8")
    _tag_git(repo, "add", name)
    _tag_git(repo, "commit", "-q", "-m", f"chore: {name}")
    return _tag_git(repo, "rev-parse", "HEAD")


@dataclass(frozen=True)
class _CiCase:
    tag: str = "v1.3.0"
    behind_main: bool = False
    squash: bool = True
    base_ref: str = "main"
    head_ref: str = "release-1.3.0"
    head_repo: str | None = "example/tpl"
    extra_pr: bool = False
    jobs: str = "Mutation scores"
    release_json: dict[str, object] | None = None


def _ci_check(tmp_path: Path, case: _CiCase = _CiCase()) -> tuple[int, str, dict[str, str]]:
    """Run the tag check of the workflow against a release squashed onto main."""
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    _tag_git(repo, "init", "-q", "-b", "main")
    _tag_git(repo, "config", "user.name", "t")
    _tag_git(repo, "config", "user.email", "t@example.invalid")
    _tag_commit(repo, "a")
    _tag_git(repo, "switch", "-q", "-c", case.head_ref)
    head = _tag_commit(repo, "release")
    head_tree = _tag_git(repo, "rev-parse", f"{head}^{{tree}}")
    _tag_git(repo, "switch", "-q", "main")
    if case.behind_main:
        _tag_commit(repo, "later")
    if case.squash:
        _tag_git(repo, "merge", "-q", "--squash", case.head_ref)
        _tag_git(repo, "commit", "-q", "-m", "chore(release): prepare v1.3.0 (#9)")
    else:
        _tag_git(repo, "merge", "-q", "--no-ff", "-m", "Merge pull request #9", case.head_ref)
    tag_sha = _tag_git(repo, "rev-parse", "HEAD")
    _tag_git(repo, "tag", case.tag)
    # Simulate a deleted remote branch: the checkout does not necessarily hold `head` locally.
    _tag_git(repo, "branch", "-D", case.head_ref)
    pulls: list[dict[str, object]] = []
    if case.extra_pr:
        pulls.append(
            {
                "number": 8,
                "merged_at": "2026-12-19T09:00:00Z",
                "merge_commit_sha": "0" * 40,
                "base": {"ref": "main"},
                "head": {"ref": "unrelated", "sha": "1" * 40, "repo": {"full_name": "example/tpl"}},
            }
        )
    pulls.append(
        {
            "number": 9,
            "merged_at": "2026-12-20T09:00:00Z",
            "merge_commit_sha": tag_sha,
            "base": {"ref": case.base_ref},
            "head": {
                "ref": case.head_ref,
                "sha": head,
                "repo": None if case.head_repo is None else {"full_name": case.head_repo},
            },
        }
    )
    pulls_json = json.dumps(pulls)
    head_commit_json = json.dumps({"sha": head, "commit": {"tree": {"sha": head_tree}}})
    release_cmd = (
        f"printf %s {json.dumps(case.release_json)!r}"
        if case.release_json is not None
        else "exit 1"
    )
    # A stand-in for `gh`: answers releases/tags, commits/{sha}/pulls, commits/{head}, and CI runs.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "gh"
    fake.write_text(
        "#!/bin/sh\n"
        'case "$*" in\n'
        f'  *"releases/tags/{case.tag}"*) {release_cmd} ;;\n'
        f'  *"commits/{tag_sha}/pulls?per_page=100"*) printf %s {pulls_json!r} ;;\n'
        f'  *"commits/{head}"*) printf %s {head_commit_json!r} ;;\n'
        f'  *"workflows/ci.yml/runs"*"head_sha={head}"*) echo 41 ;;\n'
        '  *"runs/41/jobs"*) [ "$GH_FAKE_JOBS" = "Mutation scores" ] && echo 7 ;;\n'
        "esac\n"
        "exit 0\n",
        encoding="utf-8",
    )
    fake.chmod(0o755)
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/standards-release.yml").read_text(encoding="utf-8")
    )
    step = next(s for s in workflow["jobs"]["check"]["steps"] if s.get("name") == _CI_CHECK)
    gh_out = tmp_path / "github_output.txt"
    env = {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "TAG": case.tag,
        "GH_REPO": "example/tpl",
        "GH_TOKEN": "x",
        "GH_FAKE_JOBS": case.jobs,
        "GITHUB_OUTPUT": str(gh_out),
    }
    done = subprocess.run(  # noqa: S603 - the step of the workflow on a temporary repository
        [  # noqa: S607 - bash as on GitHub, with the script of this repository
            "bash",
            "--noprofile",
            "--norc",
            "-eo",
            "pipefail",
            "-c",
            step["run"].replace(
                "scripts/standards_release.py", str(ROOT / "scripts/standards_release.py")
            ),
        ],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    outputs = (
        dict(
            line.split("=", 1)
            for line in gh_out.read_text(encoding="utf-8").splitlines()
            if "=" in line
        )
        if gh_out.is_file()
        else {}
    )
    return done.returncode, done.stdout + done.stderr, outputs


def test_the_release_needs_the_green_whole_suite_of_its_pull_request(tmp_path: Path) -> None:
    code, out, outputs = _ci_check(tmp_path / "single")
    assert code == 0, out
    assert "ran the whole suite green" in out
    assert outputs["toolchain_prerelease"] == "false"

    code_multi, out_multi, _ = _ci_check(tmp_path / "multi", _CiCase(extra_pr=True))
    assert code_multi == 0, out_multi


@pytest.mark.parametrize(
    ("label", "case", "message"),
    [
        ("tag on a merge commit instead of a squash", _CiCase(squash=False), "squash commit"),
        ("release branch behind main", _CiCase(behind_main=True), "does not hold the tree"),
        ("pull request targeting wrong base branch", _CiCase(base_ref="develop"), "release-1.3.0"),
        ("pull request from another branch", _CiCase(head_ref="other-branch"), "release-1.3.0"),
        ("pull request from a fork", _CiCase(head_repo="other/tpl"), "release-1.3.0"),
        ("pull request from a deleted fork", _CiCase(head_repo=None), "release-1.3.0"),
        (
            "pull request without the whole mutation suite",
            _CiCase(jobs="Check gates"),
            "No green CI run",
        ),
        (
            "mistagged code pre-release without toolchain marker",
            _CiCase(tag="v2.0.0-rc.1"),
            "release-2.0.0-rc.1",
        ),
    ],
)
def test_no_release_without_the_whole_suite_for_the_tree_of_its_tag(
    tmp_path: Path, label: str, case: _CiCase, message: str
) -> None:
    code, out, outputs = _ci_check(tmp_path, case)
    assert code != 0, label
    assert message in out, out
    assert outputs["toolchain_prerelease"] == "false"


def test_toolchain_prerelease_skips_only_when_published_with_marker(tmp_path: Path) -> None:
    """Published toolchain pre-releases skip cleanly; drafts and real Code-RCs still fail."""
    published_toolchain = {
        "draft": False,
        "prerelease": True,
        "body": f"{std.TOOLCHAIN_PRERELEASE_MARKER}\n\nPrepared toolchain files.",
    }
    code, out, outputs = _ci_check(
        tmp_path / "ok", _CiCase(tag="v1.4.0-rc.1", release_json=published_toolchain)
    )
    assert code == 0, out
    assert outputs["toolchain_prerelease"] == "true"

    draft_toolchain = {**published_toolchain, "draft": True}
    code_draft, _, out_draft = _ci_check(
        tmp_path / "draft", _CiCase(tag="v1.4.0-rc.1", release_json=draft_toolchain)
    )
    assert code_draft != 0
    assert out_draft["toolchain_prerelease"] == "false"

    code_rc = {"draft": False, "prerelease": True, "body": "Regular code release candidate."}
    code_unmarked, _, out_unmarked = _ci_check(
        tmp_path / "code-rc", _CiCase(tag="v2.0.0-rc.1", release_json=code_rc)
    )
    assert code_unmarked != 0
    assert out_unmarked["toolchain_prerelease"] == "false"


def test_release_version_handles_tags_prereleases_and_workflow_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Version step stays token-free, validates SemVer, and flags prereleases and dry runs."""

    def run_version(
        ref_name: str, *, event: str = "push", input_version: str = ""
    ) -> tuple[int, dict[str, str]]:
        out = tmp_path / f"out-{event}-{ref_name or input_version}.txt"
        out.unlink(missing_ok=True)
        monkeypatch.setenv("EVENT_NAME", event)
        monkeypatch.setenv("REF_NAME", ref_name)
        monkeypatch.setenv("INPUT_VERSION", input_version)
        monkeypatch.setenv("GITHUB_OUTPUT", str(out))
        code = rel.release_version()
        pairs = (
            dict(
                line.split("=", 1)
                for line in out.read_text(encoding="utf-8").splitlines()
                if "=" in line
            )
            if out.is_file()
            else {}
        )
        return code, pairs

    code, out_stable = run_version("v1.3.0")
    assert code == 0
    assert out_stable == {
        "version": "1.3.0",
        "tag": "v1.3.0",
        "publish": "true",
        "prerelease": "false",
    }

    code, out_pre = run_version("v1.4.0-rc.1")
    assert code == 0
    assert out_pre == {
        "version": "1.4.0-rc.1",
        "tag": "v1.4.0-rc.1",
        "publish": "true",
        "prerelease": "true",
    }

    code, out_dry = run_version("", event="workflow_dispatch", input_version="2.0.0-rc.1")
    assert code == 0
    assert out_dry == {
        "version": "2.0.0-rc.1",
        "tag": "v2.0.0-rc.1",
        "publish": "false",
        "prerelease": "true",
    }

    code_bad, _ = run_version("v1.0.0;id")
    assert code_bad == 1
    assert rel.pep440_version(std.parse_version("1.4.0-rc.01")) == "1.4.0rc1"
