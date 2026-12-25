#!/usr/bin/env python3
"""Template-only checks and release notes for Aquarium standards releases (REL-08, REL-12).

Removed from user projects in M1-S1 (`SET-04`, `[template_only]` in `config/build/blocks.toml`).

There are two kinds of releases, `vX.Y.Z` and the release candidate `vX.Y.Z-rc.N`, and both are made
by these commands in the same way: the same page, the same attachments (maintaining/release.md).

Commands:
- `check --version <ver> [--previous <ver>] [--changelog <path>]`:
  verifies that `[standards].version`, `pyproject.toml`, the `SKILL.md` of every Aquarium skill
  and its pointer in `.claude/skills/`, every template-owned block marker in `AGENTS.md` and the
  main skill, the `rules-summary` block parity, every skill's `SHA256SUMS` and `chat/` agree on
  `<ver>`, and so does the line `- Built with: Aquarium v<ver>` in `AGENTS.md`. For a major
  release (a higher major than the last release or `--previous`; without either, a version
  `X.0.0` from `2.0.0` on), such as a Bootstrap 6 upgrade, requires a `Migration` section in the
  changelog entry. The highlights stay within the kind of the release: a patch at most two
  sentences and no picture, a minor two pictures, a major and the first release three. The
  version skips none and is no lower than the level `level` proposes, and a release holds no
  archived file that no release candidate held before, all without an exception. The page this
  entry makes has the form of every release (`scripts/maintain/check_release_notes.py`).
  `--previous` compares with another release than the last one, never with a candidate.
- `level`: proposes major, minor or patch from the changes since the last release tag, by the
  table of `maintaining/release.md`, names every reason and says whether a release candidate has
  to come first. It reads committed changes whose gates ran: `scripts/api_stability.py` finds
  the breaking changes of the API.
- `notes --version <ver> [--previous <ver>] [--changelog <path>] [--output <path>]
  [--without-github]`:
  writes the release page: banner, kind, highlights, the changes, new contributors, the full
  changelog link, update instructions, attachments and how to verify them, always in this form
  (`scripts/maintain/check_release_notes.py`). The first release takes its short list from the
  changelog entry; every later one, a release candidate too, lists the commits since the last
  release `vX.Y.Z` by kind, each with its author and pull request (or short hash), asking GitHub
  through `gh api` (signed in, or `GH_TOKEN`). A commit GitHub names no account or pull request
  for stops the page with an error that names it; only `--without-github` lets such a line name
  the author and the short hash instead. No emojis. With `--github-output NAME` the page becomes
  the output NAME of the workflow's step (`GITHUB_OUTPUT`).
- `version`: the version of the release from the tag pushed (`REF_NAME`) or the input of a dry
  run (`INPUT_VERSION`, `EVENT_NAME` workflow_dispatch), as the step's outputs `version`, `tag`,
  `publish` and `prerelease`; every other tag is refused.
- `ci-green` (`TAG`, `GH_REPO`): proves that the tag is the squashed commit of `release-X.Y.Z` on
  `main` holding the exact tree its pull request's CI ran green, and that the run on `main` after
  the merge is green. The pull request of a release ran the whole suite with the job "Mutation
  scores"; that of a release candidate ran the short check, never the long run.
- `publish <tag> [--confirm]`: the only way a draft goes online. Refuses unless the draft is
  complete: its version, its title, its mark as a pre-release, its page, which `notes` writes once
  more to compare, the six attachments with their checksums, every file of the toolchain and the
  CI. Only what is online on GitHub counts here as an earlier release or candidate, a tag alone
  does not. Without `--confirm` it changes nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Protocol

import chat_package
import prune
import update_standards as std
from maintain import check_release_notes

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT_PATH = Path("pyproject.toml")
CLAUDE_SKILLS_DIR = Path(".claude/skills")
# The main skill: its SKILL.md carries versioned blocks, as AGENTS.md does.
MAIN_SKILL_DIR = std.SKILLS_DIR / "aquarium-main"
_FRONTMATTER_VERSION = re.compile(r'^\s*version:\s*"([^"]+)"\s*$', re.MULTILINE)
_BLOCK_VERSION = re.compile(r"<!-- aquarium:begin ([\w-]+) v([^\s>]+) -->")
_CHANGELOG_HEADING = re.compile(r"^##\s+\[?(v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)\]?")
_MIGRATION_HEADING = re.compile(r"^#{2,4}\s+.*migration", re.IGNORECASE | re.MULTILINE)
_CODE_CHANGES = re.compile(r"^### Code changes\s*$(.*?)(?=^### |\Z)", re.MULTILINE | re.DOTALL)
# A step that has the project take every changed file of some folders: `git ... diff
# --name-status vA vB -- <folders>` (REL-12).
_DIFF_STEP = re.compile(r"diff --name-status v\S+ v\S+ -- ([^`]+)`")
# What `scripts/update_standards apply` brings itself: skills, chat package, AGENTS.md (REL-12).
_UPDATED_ALONE = (".agents/", ".claude/skills/", "chat/", "AGENTS.md")
# The command that puts Aquarium's code before and after the update into Git: it brings every file.
_CODE_STEP = "scripts/update_standards code"
# Files a command writes: a step that runs the command brings them.
_WRITTEN_BY = {
    "THIRD_PARTY_NOTICES.md": "licenses generate",
    "reference/seed/reference.tinydb": "licenses generate",  # aquarium:variant reef
    "uv.lock": "uv lock",
    "docs/cli.md": "generate_docs.py",
    "docs/openapi.json": "generate_docs.py",
    "frontend/src/api/generated.ts": "generate_docs.py",
}


def pep440_version(version: std.SemVer) -> str:
    """Converts SemVer (e.g. `1.0.0-beta.1`) to PEP 440 (`1.0.0b1`, REL-08)."""
    base = f"{version.major}.{version.minor}.{version.patch}"
    if not version.prerelease:
        return base
    mapping = {"alpha": "a", "beta": "b", "rc": "rc"}
    match = re.fullmatch(r"(alpha|beta|rc)\.(\d+)", version.prerelease)
    if match:
        return f"{base}{mapping[match.group(1)]}{int(match.group(2))}"
    return f"{base}-{version.prerelease}"


def _tagged(
    root: Path, online: frozenset[str] | None = None, *, merged: str | None = None
) -> list[std.SemVer]:
    """Every release and release candidate tagged in Git.

    Args:
        root: The template repository.
        online: The tags whose release is published; given, no other tag counts.
        merged: Only what this Git ref holds.
    """
    held = ("--merged", merged) if merged else ()
    tags = (_git(root, "tag", "--list", "v*", *held) or "").splitlines()
    return [
        std.parse_version(tag)
        for tag in tags
        if _TAG.fullmatch(tag) and (online is None or tag in online)
    ]


def _releases(root: Path, online: frozenset[str] | None = None) -> list[std.SemVer]:
    """Every release `vX.Y.Z` in Git. A release candidate is none."""
    return [version for version in _tagged(root, online) if not version.prerelease]


def _last_release(
    root: Path, target: std.SemVer, online: frozenset[str] | None = None
) -> std.SemVer | None:
    """The newest release `vX.Y.Z` in Git older than `target`, or `None`.

    A release candidate is never the last release: a candidate and the release after it both hold
    everything since the last `vX.Y.Z`.
    """
    return max((version for version in _releases(root, online) if version < target), default=None)


def _previous(raw: str | None) -> std.SemVer | None:
    """The release to compare with instead of the last one.

    Raises:
        ValueError: It is a release candidate, which nothing is ever compared with.
    """
    version = std.parse_version(raw) if raw else None
    if version is not None and version.prerelease:
        raise ValueError(f"{version} is a release candidate: compare with the release before it")
    return version


def determine_release_kind(
    root: Path, target: std.SemVer, previous: std.SemVer | None = None
) -> str:
    """Classifies a standards release as `major`, `minor` or `patch` (REL-12)."""
    prev = previous if previous is not None else _last_release(root, target)
    if prev is not None:
        return std.classify_change(prev, target)
    if target.major >= 2 and target.minor == 0 and target.patch == 0:  # noqa: PLR2004 - a major version from 2 on
        return "major"
    if target.minor > 0 and target.patch == 0:
        return "minor"
    return "patch"


def extract_version_section(changelog: Path, version: std.SemVer) -> str:
    """Extracts the single `CHANGELOG.md` section for `version`, or empty string."""
    if not changelog.is_file():
        return ""
    lines: list[str] = []
    inside = False
    for line in changelog.read_text(encoding="utf-8").splitlines(keepends=True):
        if match := _CHANGELOG_HEADING.match(line):
            if inside:
                break
            try:
                found = std.parse_version(match.group(1))
            except ValueError:
                continue
            inside = found == version
            if inside:
                lines.append(line)
        elif inside:
            lines.append(line)
    return "".join(lines).strip()


def _rules_summary_block(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if "<!-- aquarium:begin rules-summary " not in text:
        return ""
    return text.split("<!-- aquarium:begin rules-summary ", 1)[1].split("<!-- aquarium:end", 1)[0]


def _check_built_with(root: Path, expected: str) -> list[str]:
    """The line `- Built with: Aquarium v<ver>` in AGENTS.md names the release."""
    agents = root / std.AGENTS_PATH
    built = std._BUILT_WITH.search(agents.read_text(encoding="utf-8")) if agents.is_file() else None
    if built is None:
        return [f"{std.AGENTS_PATH} has no line `- Built with: Aquarium v…`"]
    if built.group(2) != expected:
        return [
            f"{std.AGENTS_PATH} says Built with Aquarium v{built.group(2)}, expected v{expected}"
        ]
    return []


def _check_metadata_versions(root: Path, target: std.SemVer) -> list[str]:
    problems: list[str] = []
    expected = str(target)
    try:
        standards = std.load_standards(root)
        if standards.version != target:
            problems.append(
                f"config/build/targets.toml [standards].version is {standards.version}, "
                f"expected {expected}"
            )
    except ValueError as exc:
        problems.append(str(exc))

    pyproject = root / PYPROJECT_PATH
    if pyproject.is_file():
        proj_ver = str(
            tomllib.loads(pyproject.read_text(encoding="utf-8"))
            .get("project", {})
            .get("version", "")
        )
        expected_pep = pep440_version(target)
        if proj_ver != expected_pep:
            problems.append(
                f"pyproject.toml [project].version is {proj_ver!r}, expected {expected_pep!r}"
            )
    else:
        problems.append("missing pyproject.toml")

    problems.extend(_check_built_with(root, expected))
    skills = std.skill_dirs(root)
    if not skills:
        problems.append(f"missing {MAIN_SKILL_DIR / 'SKILL.md'}")
    for rel in [
        *(skill / "SKILL.md" for skill in skills),
        *(CLAUDE_SKILLS_DIR / skill.name / "SKILL.md" for skill in skills),
    ]:
        path = root / rel
        if not path.is_file():
            if rel.parts[0] != CLAUDE_SKILLS_DIR.parts[0]:
                problems.append(f"missing {rel}")
            continue
        match = _FRONTMATTER_VERSION.search(path.read_text(encoding="utf-8"))
        found = match.group(1) if match else ""
        if found != expected:
            problems.append(f"{rel} metadata.version is {found!r}, expected {expected!r}")
    return problems


def _check_block_markers(root: Path, target: std.SemVer) -> list[str]:
    problems: list[str] = []
    expected = str(target)
    for rel in (std.AGENTS_PATH, MAIN_SKILL_DIR / "SKILL.md"):
        path = root / rel
        if not path.is_file():
            problems.append(f"missing {rel}")
            continue
        markers = _BLOCK_VERSION.findall(path.read_text(encoding="utf-8"))
        if not markers:
            problems.append(f"{rel} has no versioned template-owned blocks")
        for block_name, found_ver in markers:
            if found_ver != expected:
                problems.append(f"{rel} block `{block_name}` is v{found_ver}, expected v{expected}")
    agents = root / std.AGENTS_PATH
    skill = root / MAIN_SKILL_DIR / "SKILL.md"
    if (
        agents.is_file()
        and skill.is_file()
        and _rules_summary_block(agents) != _rules_summary_block(skill)
    ):
        problems.append("AGENTS.md rules-summary block differs from the main skill's SKILL.md")
    return problems


def check_release(
    root: Path,
    raw_version: str,
    *,
    raw_previous: str | None = None,
    changelog_path: Path | None = None,
) -> list[str]:
    """Validates every precondition for a standards release (REL-08, REL-12)."""
    target = std.parse_version(raw_version)
    previous = _previous(raw_previous)
    kind = determine_release_kind(root, target, previous)
    if kind in {"downgrade", "same"}:
        return [f"release version {target} must be newer than previous version {previous}"]

    problems = _check_metadata_versions(root, target)
    problems.extend(_check_block_markers(root, target))
    problems.extend(std.verify_all_skill_checksums(root))
    if (root / chat_package.CHAT_DIR).is_dir():
        problems.extend(chat_package.check_chat_package(root, expected_version=str(target)))

    changelog = changelog_path if changelog_path is not None else root / std.CHANGELOG_PATH
    if changelog.is_file():
        section = extract_version_section(changelog, target)
        if not section:
            problems.append(f"{changelog.name} has no section for {target}")
        elif kind == "major" and not _MIGRATION_HEADING.search(section):
            problems.append(
                f"major release {target} needs a Migration section in {changelog.name} (REL-12)"
            )
        problems.extend(
            highlight_problems(
                root, raw_version, raw_previous=raw_previous, changelog_path=changelog
            )
        )
        problems.extend(_check_code_changes(root, target, previous, section))
    elif kind == "major":
        problems.append(
            f"major release {target} requires {changelog.name} with migration notes (REL-12)"
        )
    return problems


class Offline:
    """No GitHub: for a page that is only checked for its form."""

    def commit(self, sha: str) -> tuple[str | None, int | None]:  # noqa: ARG002 - as GitHub
        """No account and no pull request."""
        return None, None

    def contributed_before(self, login: str, ref: str) -> bool:  # noqa: ARG002 - as GitHub
        """Nobody is new."""
        return True


def check_page(
    root: Path,
    raw_version: str,
    *,
    raw_previous: str | None = None,
    changelog_path: Path | None = None,
) -> list[str]:
    """The page this changelog entry makes has the form of every release."""
    changelog = changelog_path if changelog_path is not None else root / std.CHANGELOG_PATH
    if not extract_version_section(changelog, std.parse_version(raw_version)):
        return []  # check_release names the missing entry
    page = render_release_notes(
        root,
        raw_version,
        raw_previous=raw_previous,
        changelog_path=changelog_path,
        github=Offline(),
        without_github=True,
    )
    return check_release_notes.form_problems(page, check_release_notes.groups())


def _check_code_changes(
    root: Path, target: std.SemVer, previous: std.SemVer | None, section: str
) -> list[str]:
    """Every file of Aquarium Core changed since the last tag is in a step of `Code changes`.

    A project takes code only through those steps (REL-12): a file no step names stays old in
    it, as a test with the old version did in 1.0.1. A step names a file, runs the command that
    writes it, or lists the changes of its folder with `git diff --name-status`;
    `scripts/update_standards code` brings them all. Each step says whom it concerns.
    """
    before = previous or _last_release(root, target)
    end = _end_ref(root, target.tag)
    changed = None if before is None else _git(root, "diff", "--name-only", before.tag, end)
    manifest_file = root / prune.MANIFEST_PATH
    if before is None or not changed or not manifest_file.is_file():
        return []
    manifest = prune.load_manifest(root)
    core = [
        name
        for name in changed.splitlines()
        if prune.is_core_owned(manifest, name) and not name.startswith(_UPDATED_ALONE)
    ]
    core = [name for name in core if not _only_the_version(root, before, target, end, name)]
    if not core:
        return []
    found = _CODE_CHANGES.search(section)
    if found is None:
        return [f"{target} changes Aquarium Core but has no Code changes section (REL-12)"]
    unmarked = _unmarked_steps(found.group(1), prune.variant_names(manifest))
    steps = " ".join(found.group(1).split())
    if _CODE_STEP in steps:
        return unmarked
    folders = [folder for step in _DIFF_STEP.finditer(steps) for folder in step.group(1).split()]
    return unmarked + [
        f"{name} changed since v{before}, but no step of Code changes for {target} brings it "
        "(REL-12)"
        for name in core
        if name not in steps
        and _WRITTEN_BY.get(name, "\0") not in steps
        and not any(
            name == folder or name.startswith(f"{folder.rstrip('/')}/") for folder in folders
        )
    ]


def _unmarked_steps(steps: str, variants: list[str]) -> list[str]:
    """The code steps that do not say which variants they concern, once there are variants."""
    if not variants:
        return []
    known = {"all", *variants}
    problems = []
    for line in steps.splitlines():
        if not re.match(r"\d+\. ", line):
            continue
        marked = std.STEP_FOR.match(line)
        if marked is None or not set(marked.group(1).lower().split(", ")) <= known:
            allowed = ", ".join(
                f"[{name if name == 'all' else name.capitalize()}]" for name in sorted(known)
            )
            problems.append(
                f"a step of Code changes does not say whom it concerns ({allowed}): {line[:60]} "
                "(REL-12)"
            )
    return problems


def _only_the_version(
    root: Path, before: std.SemVer, target: std.SemVer, end: str, name: str
) -> bool:
    """The file changed only where it names the version of the template.

    `update_standards apply` sets `[standards].version` itself, and the version in
    `pyproject.toml` and what is written from it is the project's own: no step brings them. A
    release candidate has two spellings, `1.4.0-rc.1` and by PEP 440 `1.4.0rc1`.
    """
    diff = _git(root, "diff", "--unified=0", f"v{before}", end, "--", name) or ""
    lines = diff.splitlines()
    removed = [line[1:] for line in lines if line.startswith("-") and not line.startswith("---")]
    added = [line[1:] for line in lines if line.startswith("+") and not line.startswith("+++")]
    spellings = ((str(before), str(target)), (pep440_version(before), pep440_version(target)))
    return (
        bool(removed)
        and len(removed) == len(added)
        and all(
            new != old and new in {old.replace(was, now) for was, now in spellings}
            for old, new in zip(removed, added, strict=True)
        )
    )


# How far a release raises the version, from low to high; the highest level found wins.
_LEVELS = ("patch", "minor", "major")
_API_DOCUMENT = "docs/openapi.json"
_API_EXCEPTIONS = "scripts/api_exceptions.toml"
_API_METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
_COMMAND = re.compile(r"^### `([^`]+)`$")
_OPTION_ROW = re.compile(r"^\| `(-[^`]*)`")
_LONG_OPTION = re.compile(r"--[a-z][\w-]*")
_SETUP_OPTION = re.compile(r"add_argument\(\s*(?:\"-\w\",\s*)?\"(--[a-z][\w-]*)\"")
_XML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_SETTING = re.compile(r"<setting\b[^>]*?\skey=\"([^\"]+)\"")
_YAML_KEY = re.compile(r"^(?P<indent> {2})?(?P<key>[a-z_]\w*):(?P<value>[^#]*)")


def _rule_ids(text: str) -> set[str]:
    """The rule IDs of `rule_outline.toml`: a number stands for 01 to N, a list names them."""
    rules = tomllib.loads(text).get("rules", {})
    return {
        f"{prefix}-{number:02}"
        for prefix, numbers in rules.items()
        for number in (range(1, numbers + 1) if isinstance(numbers, int) else numbers)
    }


def _building_blocks(text: str) -> set[str]:
    return set(tomllib.loads(text).get("block", {}))


def _settings(text: str) -> set[str]:
    """The settings people change, from settings.xml."""
    return set(_SETTING.findall(_XML_COMMENT.sub("", text)))


def _config_keys(text: str) -> set[str]:
    """The keys of app_config.yaml, `<section>.<key>`; a section of its own value by its name.

    What lies deeper is a value of its key. The workflow has no YAML package to read it with.
    """
    keys, section = set(), ""
    for line in text.splitlines():
        found = _YAML_KEY.match(line)
        if found is None:
            continue
        if found["indent"]:
            keys.add(f"{section}.{found['key']}")
            continue
        section = found["key"]
        if found["value"].strip():
            keys.add(section)
    return keys


def _commands(text: str) -> set[str]:
    """The commands of docs/cli.md, each a verb with its object."""
    return {found.group(1) for line in text.splitlines() if (found := _COMMAND.match(line))}


def _command_options(text: str) -> set[str]:
    """The options of docs/cli.md, each with its command; the global ones with `aquarium`."""
    options, command = set(), "aquarium"
    for line in text.splitlines():
        if heading := _COMMAND.match(line):
            command = heading.group(1)
        elif line.startswith("## "):
            command = "aquarium"
        elif row := _OPTION_ROW.match(line):
            long = _LONG_OPTION.search(row.group(1))
            options.add(f"{command} {long.group() if long else row.group(1)}")
    return options


def _setup_options(text: str) -> set[str]:
    return {f"scripts/setup {name}" for name in _SETUP_OPTION.findall(text)}


def _endpoints(text: str) -> set[str]:
    return {
        f"{method.upper()} {path}"
        for path, operations in json.loads(text).get("paths", {}).items()
        for method in operations
        if method in _API_METHODS
    }


@dataclass(frozen=True)
class _Names:
    """Names a project relies on: the file that lists them, and whether losing one breaks it."""

    what: str
    path: str
    read: Callable[[str], set[str]]
    breaking: bool = True


_NAMES = (
    _Names("rule ID", "scripts/maintain/rule_outline.toml", _rule_ids, breaking=False),
    _Names("building block", str(prune.MANIFEST_PATH), _building_blocks),
    _Names("setting", "config/settings/settings.xml", _settings),
    _Names("setting", "config/backend/app_config.yaml", _config_keys),
    _Names("command", "docs/cli.md", _commands),
    _Names("option", "docs/cli.md", _command_options, breaking=False),
    _Names("option", "scripts/setup.py", _setup_options, breaking=False),
    _Names("endpoint", _API_DOCUMENT, _endpoints),
)


def _raised(since: std.SemVer, level: str) -> std.SemVer:
    """The version a release of this level gets after the release `since`."""
    if level == "major":
        return std.SemVer(since.major + 1, 0, 0)
    if level == "minor":
        return std.SemVer(since.major, since.minor + 1, 0)
    return std.SemVer(since.major, since.minor, since.patch + 1)


@dataclass(frozen=True)
class Proposal:
    """The level of a release and why: `(level, reason)`, the reasons of the highest first."""

    since: std.SemVer
    reasons: tuple[tuple[str, str], ...]

    @property
    def level(self) -> str:
        """The highest level a reason asks for; `patch` when nothing raises it."""
        return max((level for level, _ in self.reasons), key=_LEVELS.index, default="patch")

    @property
    def lowest(self) -> std.SemVer:
        """The lowest version of this level after the last release."""
        return _raised(self.since, self.level)


def _name_reasons(root: Path, start: str, end: str) -> list[tuple[str, str]]:
    """What the names a project relies on say: a new one is minor, a lost one major."""
    reasons = []
    for names in _NAMES:
        old, new = (_git(root, "show", f"{ref}:{names.path}") for ref in (start, end))
        if old is None:  # the last release did not list these names: nothing to compare
            continue
        before, after = names.read(old), names.read(new) if new is not None else set()
        if names.breaking and (lost := sorted(before - after)):
            reasons.append(("major", f"removed or renamed {names.what}: {', '.join(lost)}"))
        if added := sorted(after - before):
            reasons.append(("minor", f"new {names.what}: {', '.join(added)}"))
    return reasons


def propose_level(root: Path, since: std.SemVer, end: str, section: str = "") -> Proposal | None:
    """The level of a release from its changes since the release `since` (maintaining/release.md).

    The breaking changes of the API come from `scripts/api_exceptions.toml`: the gates compare
    the API with the last release (`scripts/api_stability.py`), and every breaking change that is
    not listed there fails them.

    Args:
        root: The template repository.
        since: The last release; its tag is where the changes start.
        end: The Git ref the release is made from.
        section: The changelog entry of the release, where there is one.

    Returns:
        The proposal, or `None` when Git does not know the tag of `since`.
    """
    commits = release_commits(root, since.tag, end)
    if commits is None:
        return None
    reasons = []
    if any(part.splitlines()[0].strip() == "### Migration" for part in _sections(section)):
        reasons.append(("major", "existing projects need a migration (`### Migration`)"))
    listed = tomllib.loads(_git(root, "show", f"{end}:{_API_EXCEPTIONS}") or "")
    if changes := listed.get(since.tag, {}).get("changes", []):
        reasons.append(
            ("major", f"breaking changes of the API: {len(changes)} in {_API_EXCEPTIONS}")
        )
    reasons += _name_reasons(root, since.tag, end)
    for commit in commits:
        change = f"{commit.sha[:7]} {commit.subject}"
        if commit.breaking:
            reasons.append(("major", f"commit marked breaking: {change}"))
        elif _group(commit.subject) == "Added":
            reasons.append(("minor", f"new feature: {change}"))
    reasons.sort(key=lambda reason: -_LEVELS.index(reason[0]))
    return Proposal(since, tuple(reasons))


def _skipped(
    root: Path, target: std.SemVer, since: std.SemVer, online: frozenset[str] | None
) -> list[str]:
    """Why `target` is not the next version after the release `since`, or nothing."""
    release = std.SemVer(target.major, target.minor, target.patch)
    newest = max(_releases(root, online), default=since)
    if release < newest or (target.prerelease and release == newest):
        return [f"{target} comes too late: {newest} is released already"]
    following = [_raised(since, level) for level in _LEVELS]
    if release not in following:
        allowed = ", ".join(str(version) for version in following)
        return [f"{target} skips a version: after {since} comes one of {allowed}"]
    number = int(target.prerelease.partition(".")[2] or 1)
    before = std.parse_version(f"{release}-rc.{number - 1}") if number > 1 else None
    if before is not None and before not in _tagged(root, online):
        return [f"{target} skips a candidate: there is no {before}"]
    return []


def _archived_files(root: Path, ref: str) -> set[tuple[str, str]]:
    """Name and SHA-256 of every file the build takes from a release, as of a Git ref."""
    targets = tomllib.loads(_git(root, "show", f"{ref}:{std.TARGETS_PATH}") or "")
    return {
        (str(entry["name"]), str(entry["sha256"]))
        for entry in targets.get("file", [])
        if entry["from"] == "release"
    }


def untried_files(
    root: Path, since: std.SemVer, end: str, online: frozenset[str] | None = None
) -> list[str]:
    """The archived files at `end` that neither the release `since` nor a candidate after it held.

    Such a file, a new SQLite extension for example, comes from Aquarium's own releases alone, so
    a release candidate carries it before a release does (maintaining/release.md).
    """
    tried = _archived_files(root, since.tag).union(
        *(
            _archived_files(root, version.tag)
            for version in _tagged(root, online, merged=end)
            if version.prerelease and version > since
        )
    )
    return sorted({name for name, _ in _archived_files(root, end) - tried})


def _has_older_entry(changelog: Path, target: std.SemVer) -> bool:
    """Whether the changelog has a release `X.Y.Z` before `target`."""
    lines = changelog.read_text(encoding="utf-8").splitlines() if changelog.is_file() else []
    named = [found.group(1) for line in lines if (found := _CHANGELOG_HEADING.match(line))]
    return any(std.parse_version(name) < target for name in named if "-" not in name)


def check_level(
    root: Path,
    raw_version: str,
    *,
    raw_previous: str | None = None,
    changelog_path: Path | None = None,
    online: frozenset[str] | None = None,
) -> list[str]:
    """The version follows the last release without a gap, no lower than its changes ask for.

    A release whose archived files changed also needs a release candidate that held them.

    Args:
        root: The template repository.
        raw_version: The version to check.
        raw_previous: The release to compare with instead of the last one.
        changelog_path: The changelog, when it is not the one of `root`.
        online: The tags of the published releases, as `publish` reads them from GitHub; without
            it every tag in Git counts.
    """
    target = std.parse_version(raw_version)
    if not _TAG.fullmatch(target.tag):
        return [f"{target} is neither a release X.Y.Z nor a release candidate X.Y.Z-rc.N"]
    # A pre-release counts by the release it leads to, always against the last stable one.
    release = std.SemVer(target.major, target.minor, target.patch)
    changelog = changelog_path if changelog_path is not None else root / std.CHANGELOG_PATH
    known = (root / ".git").exists()
    since = _previous(raw_previous) or _last_release(root, release, online)
    if since is None:  # only the first release has none before it
        lost = known and _has_older_entry(changelog, release)
        return [f"Git knows no release before {release}: `git fetch --tags`"] if lost else []
    if release <= since:  # check_release names a downgrade
        return []
    if skipped := _skipped(root, target, since, online):
        return skipped
    end = _end_ref(root, target.tag)
    proposal = propose_level(root, since, end, extract_version_section(changelog, target))
    if proposal is None:
        return [f"Git does not know the tag {since.tag}: `git fetch --tags`"] if known else []
    problems = []
    if release < proposal.lowest:
        why = "; ".join(reason for level, reason in proposal.reasons if level == proposal.level)
        problems.append(
            f"{target} is lower than its changes ask for: {proposal.level} since {since.tag}, at "
            f"least {proposal.lowest} ({why})"
        )
    if not target.prerelease and (untried := untried_files(root, since, end, online)):
        problems.append(
            f"{target} needs a release candidate first, no release held: {', '.join(untried)}"
        )
    return problems


def print_level(root: Path) -> int:
    """Prints the proposed level of the next release and its reasons."""
    releases = _releases(root)
    proposal = propose_level(root, max(releases), "HEAD") if releases else None
    if proposal is None:
        sys.stderr.write("standards_release: no release tag vX.Y.Z before this commit\n")
        return 1
    lines = [f"Since {proposal.since.tag}: {proposal.level}, at least {proposal.lowest}"]
    for level, reasons in itertools.groupby(proposal.reasons, key=lambda reason: reason[0]):
        lines += [f"  {level}", *(f"    {reason}" for _, reason in reasons)]
    if not proposal.reasons:
        lines.append("  nothing asks for more than a patch")
    if untried := untried_files(root, proposal.since, "HEAD"):
        lines.append(
            f"A release candidate has to come first, no release held: {', '.join(untried)}"
        )
    else:
        tried = _archived_files(root, "HEAD") - _archived_files(root, proposal.since.tag)
        why = "a candidate held every changed one" if tried else "no archived file changed"
        lines.append(f"No release candidate has to come first: {why}")
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


# The attachments of every release and every release candidate, and what each holds (REL-01,
# REL-04); none goes online without all of them (`publish`).
_SUMS = "SHA256SUMS"
_ATTACHMENTS = (
    ("toolchain-x86-64.tar", "x86-64", "what the build takes from the release"),
    ("toolchain-arm64.tar", "ARM64", "what the build takes from the release"),
    ("sources.tar", "both", "the source packages of the handed-out images"),
    ("sbom.tar.zst", "both", "an SPDX SBOM of the base image per architecture"),
    (
        "toolchain.json",
        "both",
        "every file with its version, architecture, SHA-256, source and archives",
    ),
)


def _split_highlights(body: str) -> tuple[str, str]:
    """The `### Highlights` of a changelog section, and the rest: the changes by kind."""
    match = re.search(r"^### Highlights\n(.*?)(?=^### |\Z)", body, re.MULTILINE | re.DOTALL)
    if match is None:
        return "", body.strip()
    return match.group(1).strip(), (body[: match.start()] + body[match.end() :]).strip()


# How much a release page shows above its changes: pictures and sentences of the highlights, by
# the kind of the release. A patch says at most two sentences and shows no picture; the first
# release gives an overview with a few pictures from the README.
_HIGHLIGHT_PICTURES = {"patch": 0, "minor": 2, "major": 3, "first": 3}
_PATCH_SENTENCES = 2
_PICTURE = re.compile(r"!\[[^\]]*\]\(|<img\b", re.IGNORECASE)
_ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e|etc|vs|cf|approx)\.", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?P<text>.*)$", re.MULTILINE)


def _sentences(text: str) -> int:
    """Sentences of a text; a list item without a period counts as one."""
    text = _ABBREVIATION.sub("", _PICTURE.sub("", text))
    open_items = sum(1 for item in _LIST_ITEM.finditer(text) if not _SENTENCE_END.search(item[0]))
    return len(_SENTENCE_END.findall(text)) + open_items


def highlight_problems(
    root: Path, raw_version: str, *, raw_previous: str | None = None, changelog_path: Path
) -> list[str]:
    """The highlights of the changelog entry stay within what a release of its kind shows."""
    target, name = std.parse_version(raw_version), changelog_path.name
    kind = release_kind(root, target, _previous(raw_previous))
    highlights, _ = _split_highlights(extract_version_section(changelog_path, target))
    problems = []
    limit = _HIGHLIGHT_PICTURES.get(kind)
    pictures = len(_PICTURE.findall(highlights))
    if limit is not None and pictures > limit:
        noun = "picture" if pictures == 1 else "pictures"
        problems.append(
            f"{name}: the highlights show {pictures} {noun}, a {kind} release at most {limit}"
        )
    sentences = _sentences(highlights)
    if kind == "patch" and sentences > _PATCH_SENTENCES:
        problems.append(
            f"{name}: the highlights of a patch release have {sentences} sentences, "
            f"at most {_PATCH_SENTENCES}"
        )
    return problems


# The groups of the changes, in the order and by the patterns of cliff.toml: the first pattern
# that matches the subject decides. As in cliff.toml, a subject that is no Conventional Commit is
# left out; a Conventional Commit of a type no pattern names goes last.
_GROUPS = (
    (re.compile(r"^feat"), "Added"),
    (re.compile(r"^fix"), "Fixed"),
    (re.compile(r"^perf"), "Performance"),
    (re.compile(r"^refactor"), "Changed"),
    (re.compile(r"^docs"), "Documentation"),
    (re.compile(r"^(?:build|ci)"), "Build and CI"),
    (re.compile(r"^test"), "Tests"),
    (re.compile(r"^chore"), "Maintenance"),
)
_OTHER = "Other"
_SKIPPED = re.compile(r"^chore\((?:playground|version)\)")
_SUBJECT = re.compile(r"^(?P<type>[a-zA-Z]+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?: (?P<text>.+)$")
_BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE: ", re.MULTILINE)
_PULL_SUFFIX = re.compile(r" \(#(?P<number>\d+)\)$")


@dataclass(frozen=True)
class Commit:
    """A commit of the release, with what GitHub knows about it when it can be asked."""

    sha: str
    author: str
    subject: str
    breaking: bool = False
    login: str | None = None
    pull: int | None = None


class GitHub(Protocol):
    """What the release page asks GitHub: the account and pull request of a commit."""

    def commit(self, sha: str) -> tuple[str | None, int | None]:
        """The GitHub account of the commit's author and the pull request that brought it."""
        ...

    def contributed_before(self, login: str, ref: str) -> bool:
        """Whether the account has a commit in the history of `ref`."""
        ...


class GhCli:
    """GitHub through `gh api`, signed in or with `GH_TOKEN`; every failed call answers `None`.

    The accounts of all commits come from one comparison of the two releases, page by page;
    only the pull request costs a call per commit. A call that hangs gives up after 20 seconds.
    """

    def __init__(self, slug: str, base: str | None = None, head: str | None = None) -> None:
        self.slug = slug
        self.base = base
        self.head = head
        self._logins: dict[str, str] | None = None

    def _gh(self, *args: str) -> str | None:
        try:
            done = subprocess.run(  # noqa: S603 - a fixed gh call; the path is built here
                ["gh", "api", *args],  # noqa: S607 - gh from PATH
                capture_output=True,
                text=True,
                check=False,
                timeout=20,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        return done.stdout if done.returncode == 0 else None

    def _api(self, path: str) -> Any:
        out = self._gh(path)
        if out is None:
            return None
        try:
            return json.loads(out)
        except json.JSONDecodeError:
            return None

    def _compared_logins(self) -> dict[str, str]:
        """Every commit between the two releases with its author's account, in one comparison."""
        if self._logins is not None:
            return self._logins
        out = ""
        if self.base and self.head:
            jq = '.commits[] | [.sha, (.author.login // "")] | @tsv'
            path = f"repos/{self.slug}/compare/{self.base}...{self.head}?per_page=100"
            out = self._gh("--paginate", path, "--jq", jq) or ""
        pairs = (line.partition("\t") for line in out.splitlines())
        self._logins = {sha: login for sha, _, login in pairs if login}
        return self._logins

    def commit(self, sha: str) -> tuple[str | None, int | None]:
        """The author's account and the lowest merged pull request that holds the commit."""
        login = self._compared_logins().get(sha)
        if login is None:
            data = self._api(f"repos/{self.slug}/commits/{sha}")
            author = data.get("author") if isinstance(data, dict) else None
            login = author.get("login") if isinstance(author, dict) else None
        pulls = self._api(f"repos/{self.slug}/commits/{sha}/pulls")
        numbers = [p["number"] for p in pulls or [] if isinstance(p, dict) and p.get("merged_at")]
        return login, (min(numbers) if numbers else None)

    def contributed_before(self, login: str, ref: str) -> bool:
        """Whether the account has a commit in the history of `ref`."""
        data = self._api(f"repos/{self.slug}/commits?author={login}&sha={ref}&per_page=1")
        # An unknown answer counts as an earlier contribution: nobody is welcomed by mistake.
        return data is None or bool(data)


def _git(root: Path, *args: str) -> str | None:
    if not (root / ".git").exists():
        return None
    done = subprocess.run(  # noqa: S603 - git with arguments of this script
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout if done.returncode == 0 else None


def release_commits(root: Path, start: str, end: str) -> list[Commit] | None:
    """The commits from `start` (excluded) to `end`, oldest first; `None` without both in Git.

    Left out as in cliff.toml: `chore(playground)`, `chore(version)` and every subject that is no
    Conventional Commit. A `!` or a `BREAKING CHANGE:` footer marks a breaking change.
    """
    out = _git(
        root,
        "log",
        "--reverse",
        "--no-merges",
        "--format=%H%x1f%an%x1f%s%x1f%b%x1e",
        f"{start}..{end}",
    )
    if out is None:
        return None
    commits = []
    for record in out.split("\x1e"):
        if not record.strip():
            continue
        sha, author, subject, body = record.strip("\n").split("\x1f", 3)
        match = _SUBJECT.match(subject)
        if match is None or _SKIPPED.match(subject):
            continue
        breaking = bool(match.group("bang")) or bool(_BREAKING_FOOTER.search(body))
        commits.append(Commit(sha, author, subject, breaking))
    return commits


def _end_ref(root: Path, tag: str) -> str:
    """The tag when it exists, before tagging the commit that is checked out."""
    return tag if _git(root, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}") else "HEAD"


def _upper_first(text: str) -> str:
    return text[:1].upper() + text[1:]


def _where(commit: Commit, repository: str) -> str:
    if commit.pull is not None:
        return f"[#{commit.pull}]({repository}/pull/{commit.pull})"
    return f"[`{commit.sha[:7]}`]({repository}/commit/{commit.sha})"


def _change_line(commit: Commit, repository: str) -> str:
    """One change as cliff.toml writes it (scope in bold), with its author and pull request."""
    match = _SUBJECT.match(commit.subject)
    text = _upper_first(match.group("text") if match else commit.subject)
    # A squash merge ends its subject with the number of its pull request, which the line names.
    suffix = _PULL_SUFFIX.search(text)
    if suffix and commit.pull is not None and int(suffix.group("number")) == commit.pull:
        text = text[: suffix.start()]
    if match and match.group("scope"):
        text = f"**{match.group('scope')}:** {text}"
    if commit.breaking:
        text = f"**Breaking:** {text}"
    who = f"@{commit.login}" if commit.login else commit.author
    return f"- {text} by {who} in {_where(commit, repository)}"


def _group(subject: str) -> str:
    return next((name for pattern, name in _GROUPS if pattern.match(subject)), _OTHER)


def render_changes(commits: list[Commit], repository: str) -> str:
    """The commits grouped by kind as in cliff.toml, each with its author and pull request."""
    order = [*dict.fromkeys(name for _, name in _GROUPS), _OTHER]
    groups: dict[str, list[str]] = {group: [] for group in order}
    for commit in commits:
        groups[_group(commit.subject)].append(_change_line(commit, repository))
    parts = []
    for group in order:
        if groups[group]:
            parts.extend([f"### {group}", "", *groups[group], ""])
    return "\n".join(parts).strip()


def new_contributors(
    commits: list[Commit], repository: str, github: GitHub, previous_tag: str
) -> list[str]:
    """One line for every account whose first commit is in this release."""
    lines = []
    seen: set[str] = set()
    for commit in commits:
        if commit.login is None or commit.login in seen:
            continue
        seen.add(commit.login)
        if not github.contributed_before(commit.login, previous_tag):
            where = _where(commit, repository)
            lines.append(f"- @{commit.login} made their first contribution in {where}")
    return lines


# The sections git-cliff writes; every other section of a changelog entry is written by the agent
# (migration, code changes) and stays on the page when the changes come from the commits.
_CLIFF_SECTIONS = {name for _, name in _GROUPS}
_FENCE = re.compile(r"^\s*(?P<mark>```|~~~)")


def _sections(text: str) -> list[str]:
    """The `### ` sections of a text, never split inside a code block."""
    sections: list[list[str]] = [[]]
    fence = None
    for line in text.splitlines():
        if mark := _FENCE.match(line):
            fence = None if fence == mark.group("mark") else fence or mark.group("mark")
        if fence is None and line.startswith("### ") and sections[-1]:
            sections.append([])
        sections[-1].append(line)
    return ["\n".join(lines).strip() for lines in sections if "\n".join(lines).strip()]


def _written_sections(rest: str) -> str:
    """The sections of a changelog entry that git-cliff does not write."""
    kept = []
    for section in _sections(rest):
        heading = re.match(r"### (.+)", section)
        if not (heading and heading.group(1).strip() in _CLIFF_SECTIONS):
            kept.append(section)
    return "\n\n".join(kept)


# A line that starts a block of its own: empty, a list item, a heading, a table row, a picture,
# a quote, a rule or HTML.
_BLOCK_START = re.compile(r"\s*(?:$|[-*+] |\d+[.)] |#|\||!\[|>|<|---|\*\*\*|___)")
# A line that ends a paragraph: a heading, a table row, a picture, a rule, HTML, or a hard break.
_BLOCK_END = re.compile(r"\s*(?:#|\||!\[|<|---\s*$|\*\*\*\s*$|___\s*$)|.*(?: {2}|\\)$")


def _in_code_span(text: str) -> bool:
    """Whether a code span that begins in this text is still open at its end."""
    return "`" in re.sub(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)", "", text)


def unwrap(markdown: str) -> str:
    """Joins the wrapped lines of every paragraph, list item and quote into one line.

    The changelog is wrapped at 120 characters; a GitHub release page shows every line break, so
    the page gets one line per paragraph. Code blocks (fenced or indented), tables, pictures,
    rules, HTML and hard breaks stay as they are.
    """
    lines: list[str] = []
    fence = None
    for line in markdown.splitlines():
        if mark := _FENCE.match(line):
            fence = None if fence == mark.group("mark") else fence or mark.group("mark")
            lines.append(line)
            continue
        previous = lines[-1] if lines else ""
        indented_code = line.startswith("    ") and not previous.strip()
        quote = re.match(r"\s*> ?(?P<text>.*)$", line)
        continues_quote = (
            fence is None
            and quote
            and previous.lstrip().startswith(">")
            and quote["text"]
            and (
                not _BLOCK_START.match(quote["text"])
                or (quote["text"].lstrip()[:1] == "<" and _in_code_span(previous))
            )
            and not _BLOCK_END.match(previous)
        )
        if continues_quote and quote:
            lines[-1] = f"{previous.rstrip()} {quote['text'].strip()}"
            continue
        joins = (
            fence is None
            and not indented_code
            and previous.strip()
            and not previous.startswith("    ")
            and not previous.lstrip().startswith(">")
            # "<name>" at the start of a line is no HTML while a code span is open.
            and (
                not _BLOCK_START.match(line)
                or (line.lstrip()[:1] == "<" and _in_code_span(previous))
            )
            and not _BLOCK_END.match(previous)
        )
        if joins:
            lines[-1] = f"{previous.rstrip()} {line.strip()}"
        else:
            lines.append(line)
    return "\n".join(lines)


def release_kind(root: Path, target: std.SemVer, previous: std.SemVer | None) -> str:
    """`first` until a release is out (its candidates too), else major, minor or patch."""
    if previous is None and _last_release(root, target) is None:
        return "first"
    return determine_release_kind(root, target, previous)


def _on_github(commits: list[Commit], github: GitHub, *, without_github: bool) -> list[Commit]:
    """The commits with their accounts and pull requests; stops the page where one is missing.

    Without them a line names the author and the short hash, which a release page must not: the
    account and the pull request are how a reader finds the change and the one who made it.
    """
    commits = [
        Commit(c.sha, c.author, c.subject, c.breaking, *github.commit(c.sha)) for c in commits
    ]
    missing = [c for c in commits if c.login is None or c.pull is None]
    if without_github or not missing:
        return commits
    lines = "; ".join(
        f"{c.sha[:7]} {c.subject} ({'no account' if c.login is None else 'no pull request'})"
        for c in missing
    )
    raise ValueError(
        f"GitHub names no account or pull request for {len(missing)} of {len(commits)} commits: "
        f"{lines}. Is `gh` signed in on this machine (or GH_TOKEN set), and did every change come "
        "through a pull request? --without-github writes the author and the short hash instead."
    )


def render_release_notes(  # noqa: PLR0913 - the release, where it comes from, and GitHub
    root: Path,
    raw_version: str,
    *,
    raw_previous: str | None = None,
    changelog_path: Path | None = None,
    github: GitHub | None = None,
    without_github: bool = False,
) -> str:
    """The page of an Aquarium release (REL-12): its changes, its attachments, how to check them.

    A release candidate has the page of a release; only what differs reads differently: how a
    project loads it, and what the CI ran. The first release shows the short list of its changelog
    entry; every later one lists the commits since the last release, each with its author and pull
    request (or short hash), welcomes new contributors and links the full comparison. Without Git
    the page falls back to the changelog entry. A commit without an account or a pull request on
    GitHub raises `ValueError`, unless `without_github` lets its line name the author and the
    short hash.
    """
    target = std.parse_version(raw_version)
    previous = _previous(raw_previous)
    kind = release_kind(root, target, previous)
    older = previous or _last_release(root, target)
    titles = {
        "major": "Major release — code migration required in existing projects.",
        "minor": "Minor release — new rules, options or building blocks.",
        "patch": "Patch release — clarifications and fixes.",
        "first": "the complete template, its rules and its toolchain.",
    }
    targets = tomllib.loads((root / "config/build/targets.toml").read_text(encoding="utf-8"))
    repository = str(targets["standards"]["repository"]).removesuffix("/")
    slug = repository.removeprefix("https://github.com/")
    changelog = changelog_path if changelog_path is not None else root / std.CHANGELOG_PATH
    body = extract_version_section(changelog, target) if changelog.is_file() else ""
    # The entry without its heading `## [X.Y.Z] - date`: the page has a title of its own.
    heading, _, entry = body.partition("\n")
    highlights, changes = _split_highlights(entry if _CHANGELOG_HEADING.match(heading) else body)
    tag = target.tag
    flag, gates = (
        (
            " --include-prerelease",
            "`scripts/gates check`, the stress tests and the image on x86-64 and ARM64",
        )
        if target.prerelease
        else ("", "`scripts/gates full` on x86-64 and ARM64, `scripts/gates mutation --all`")
    )
    end = _end_ref(root, tag)
    commits = release_commits(root, older.tag, end) if older and kind != "first" else None
    contributors: list[str] = []
    if older is not None and commits is not None:
        head = tag if end == tag else (_git(root, "rev-parse", "HEAD") or "").strip()
        github = github or GhCli(slug, older.tag, head or None)
        commits = _on_github(commits, github, without_github=without_github)
        written = _written_sections(changes)
        changes = "\n\n".join(
            part for part in (written, render_changes(commits, repository)) if part
        )
        contributors = new_contributors(commits, repository, github, older.tag)
    parts = [
        # Through github.com/…/raw/<tag>/: shown in a private repository to its members too.
        f"![Aquarium]({repository}/raw/{tag}/.github/readme/aquarium-banner.png)",
        "",
        f"**Release kind:** `{kind}` — {titles.get(kind, '')}",
    ]
    if highlights:
        parts.extend(["", "## Highlights", "", unwrap(highlights)])
    if changes:
        parts.extend(["", "## What's Changed", "", unwrap(changes)])
    if contributors:
        parts.extend(["", "## New Contributors", "", *contributors])
    full = f"compare/{older.tag}...{tag}" if older else f"commits/{tag}"
    parts.extend(["", f"**Full Changelog:** {repository}/{full}"])
    parts.extend(["", f"All versions: [CHANGELOG.md]({repository}/blob/{tag}/CHANGELOG.md)"])
    if kind == "major":
        parts.extend(
            [
                "",
                "> **Code migration required (REL-12):** After loading the updated rules, plan "
                "and run the migration steps above as a milestone of their own.",
            ]
        )
    if kind != "first":
        parts.extend(
            [
                "",
                "## Updating an existing project",
                "",
                "```bash",
                f"scripts/update_standards check{flag}",
                f"scripts/update_standards apply --version {target}",
                "```",
            ]
        )
    parts.extend(
        [
            "",
            "## Attachments",
            "",
            "| File | Architecture | Holds |",
            "| --- | --- | --- |",
            *(
                f"| `aquarium-{tag}-{name}` | {arch} | {holds} |"
                for name, arch, holds in _ATTACHMENTS
            ),
            f"| `{_SUMS}` | both | the SHA-256 of every attachment |",
            "",
            "## Verify",
            "",
            "```bash",
            f"gh release download {tag} -R {repository.removeprefix('https://github.com/')}",
            f"sha256sum --check {_SUMS}",
            "```",
            "",
            "## Release checks",
            "",
            "- versions, rule checksums and migration notes (`scripts/standards_release.py check`)",
            f"- {gates}",
            f"- every attachment against `{_SUMS}` and every file against its entry in "
            "`config/build/targets.toml`",
        ]
    )
    return "\n".join(parts) + "\n"


def _step_output(name: str, value: str) -> None:
    """An output of the workflow's step: to GITHUB_OUTPUT on GitHub, to stdout on a computer.

    A value of several lines goes between delimiters no line of it can be (`openssl rand`'s
    16 bytes, as the step had them).
    """
    if "\n" in value:
        delimiter = f"{name}-{secrets.token_hex(16)}"
        line = (
            f"{name}<<{delimiter}\n{value}{'' if value.endswith(chr(10)) else chr(10)}{delimiter}\n"
        )
    else:
        line = f"{name}={value}\n"
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with Path(target).open("a", encoding="utf-8") as out:
            out.write(line)
    else:
        sys.stdout.write(line)


# The tag of a release, or of a release candidate: always with the dot, never another stage.
_TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[1-9][0-9]*)?")


def release_version() -> int:
    """The version of the release: from the tag pushed, or the input of a dry run by hand."""
    by_hand = os.environ.get("EVENT_NAME") == "workflow_dispatch"
    raw = os.environ.get("INPUT_VERSION" if by_hand else "REF_NAME", "")
    tag = f"v{raw.removeprefix('v')}" if by_hand else raw
    # Nothing else may pass on: a tag name may also carry quotes, `;` or `$(`.
    if not _TAG.fullmatch(tag):
        sys.stderr.write(f"neither a release vX.Y.Z nor a release candidate vX.Y.Z-rc.N: {raw}\n")
        return 1
    version = tag.removeprefix("v")
    for name, value in (
        ("version", version),
        ("tag", tag),
        ("publish", "false" if by_hand else "true"),
        ("prerelease", "true" if "-" in version else "false"),
    ):
        _step_output(name, value)
    return 0


def _release_pr_head(repo: str, commit: str, expected_branch: str) -> str | None:
    """Head SHA of the merged release PR squashed onto `main` as `commit`, or None."""
    pulls = json.loads(_gh_api(f"repos/{repo}/commits/{commit}/pulls?per_page=100"))
    if not isinstance(pulls, list):
        return None
    for item in pulls:
        if not isinstance(item, dict) or not item.get("merged_at"):
            continue
        if item.get("merge_commit_sha") != commit:
            continue
        base = item.get("base")
        if not isinstance(base, dict) or base.get("ref") != "main":
            continue
        head = item.get("head")
        if not isinstance(head, dict):
            continue
        head_repo = head.get("repo")
        if not isinstance(head_repo, dict) or head_repo.get("full_name") != repo:
            continue
        sha = head.get("sha")
        if head.get("ref") == expected_branch and isinstance(sha, str):
            return sha
    return None


def _head_tree_sha(repo: str, head: str) -> str | None:
    """Git tree SHA of `head` as recorded on GitHub, or None if malformed."""
    head_info = json.loads(_gh_api(f"repos/{repo}/commits/{head}"))
    commit_obj = head_info.get("commit") if isinstance(head_info, dict) else None
    tree_obj = commit_obj.get("tree") if isinstance(commit_obj, dict) else None
    sha = tree_obj.get("sha") if isinstance(tree_obj, dict) else None
    return sha if isinstance(sha, str) else None


def _green_runs(repo: str, event: str, commit: str) -> list[str]:
    """The IDs of the green CI runs for `event` on `commit`, a push only to `main`.

    The push of a tag also starts a run, which tests nothing in the template.
    """
    on_main = ("-f", "branch=main") if event == "push" else ()
    runs = _gh_api(
        "-X", "GET", f"repos/{repo}/actions/workflows/ci.yml/runs", "-f", f"event={event}",
        "-f", f"head_sha={commit}", "-f", "status=success", *on_main,
        "--jq", ".workflow_runs[].id",
    )  # fmt: skip
    return runs.split()


def _ran_every_mutant(repo: str, run: str) -> bool:
    """Whether the run has the green job `Mutation scores`, which only the long run has."""
    scores = _gh_api(
        f"repos/{repo}/actions/runs/{run}/jobs?per_page=100",
        "--jq",
        '.jobs[] | select(.name == "Mutation scores" and .conclusion == "success") | .id',
    )
    return bool(scores.strip())


def check_ci(root: Path, repo: str, tag: str) -> str:
    """What the CI ran green for the commit of `tag`, read from Git here and from GitHub.

    The tag sits on the squashed commit of `release-X.Y.Z` on `main` and holds the tree its pull
    request was tested with. That pull request ran the long run with every mutant for a release,
    and the short check for a release candidate; the run on `main` after the merge is green.

    Raises:
        ValueError: When any of it is missing.
    """
    commits = (_git(root, "rev-list", "--parents", "-n", "1", f"{tag}^{{commit}}") or "").split()
    if len(commits) != 2:  # noqa: PLR2004 - a squash commit has exactly one parent
        raise ValueError(f"{tag} is not a squash commit of a release pull request")
    commit = commits[0]
    branch = f"release-{tag.removeprefix('v')}"
    head = _release_pr_head(repo, commit, branch)
    if head is None:
        raise ValueError(
            f"{tag} ({commit[:7]}) is not the squashed release pull request of {branch}"
        )
    tree = (_git(root, "rev-parse", f"{commit}^{{tree}}") or "").strip()
    if not tree or tree != _head_tree_sha(repo, head):
        raise ValueError(f"{tag} does not hold the tree of its release branch ({head[:7]})")
    runs = _green_runs(repo, "pull_request", head)
    if "-" in tag:
        wanted = "the short check"
    else:
        wanted = "the whole mutation suite"
        runs = [run for run in runs if _ran_every_mutant(repo, run)]
    if not runs:
        raise ValueError(f"No green CI run with {wanted} for {head}, the head of {branch}")
    after = _green_runs(repo, "push", commit)
    if not after:
        raise ValueError(f"No green CI run on main for {commit} yet, the commit of {tag}")
    return f"{wanted} in run {runs[0]} on {head[:7]}, everything on main in run {after[0]}"


def ci_green(root: Path) -> int:
    """The step of the workflow: the CI is green for the tag (`TAG`, `GH_REPO`), or it fails."""
    ran = check_ci(root, os.environ["GH_REPO"], os.environ["TAG"])
    sys.stdout.write(f"The CI is green: {ran}\n")
    return 0


def _gh(*args: str) -> str:
    """What `gh` answers; a failed call ends the step, as `set -e` did."""
    return subprocess.check_output(["gh", *args], text=True)  # noqa: S603, S607 - gh


def _gh_api(*args: str) -> str:
    return _gh("api", *args)


@dataclass(frozen=True)
class Draft:
    """A release on GitHub before it goes online, as `publish` checks it."""

    tag: str
    # The commit the tag names on GitHub.
    commit: str
    online: bool
    prerelease: bool
    title: str
    page: str
    # The attachments by name with the SHA-256 GitHub states for each.
    attachments: dict[str, str]
    # The text of `SHA256SUMS` and of the list of every file (`…-toolchain.json`).
    sums: str
    listing: str


def _attachment_names(tag: str) -> list[str]:
    return [*(f"aquarium-{tag}-{name}" for name, _, _ in _ATTACHMENTS), _SUMS]


def read_draft(repo: str, tag: str) -> Draft:
    """The release of `tag` with its attachments, a draft too, which only `gh release` finds."""
    address = _gh("release", "view", tag, "-R", repo, "--json", "apiUrl", "--jq", ".apiUrl")
    path = address.strip().removeprefix("https://api.github.com/")
    release = json.loads(_gh_api(path))
    assets = json.loads(_gh_api(f"{path}/assets?per_page=100"))
    attachments = {
        str(asset["name"]): str(asset["digest"] or "").removeprefix("sha256:") for asset in assets
    }

    def content(name: str) -> str:
        if name not in attachments:
            return ""
        return _gh("release", "download", tag, "-R", repo, "-p", name, "-O", "-")

    return Draft(
        tag=tag,
        commit=_gh_api(f"repos/{repo}/commits/{tag}", "--jq", ".sha").strip(),
        online=not release["draft"],
        prerelease=bool(release["prerelease"]),
        title=str(release["name"] or ""),
        page=str(release["body"] or ""),
        attachments=attachments,
        sums=content(_SUMS),
        listing=content(f"aquarium-{tag}-toolchain.json"),
    )


def draft_problems(draft: Draft, files: list[dict[str, Any]]) -> list[str]:
    """What a draft lacks to be a release; nothing when it is complete (maintaining/release.md).

    Args:
        draft: The release on GitHub.
        files: The `[[file]]` entries of `config/build/targets.toml` at the tag.
    """
    problems = []
    if draft.online:
        problems.append("it is online already, and a published release never changes")
    if draft.prerelease is not ("-" in draft.tag):
        problems.append("only a release candidate is marked as a pre-release, and always")
    if draft.title != f"Aquarium {draft.tag}":
        problems.append(f"the title is {draft.title!r}, not 'Aquarium {draft.tag}'")
    groups = check_release_notes.groups()
    problems += [f"page: {found}" for found in check_release_notes.problems(draft.page, groups)]
    names = _attachment_names(draft.tag)
    problems += [f"page: names no attachment {name}" for name in names if name not in draft.page]
    problems += [f"attachment missing: {name}" for name in names if name not in draft.attachments]
    problems += [f"unknown attachment: {name}" for name in draft.attachments if name not in names]
    sums = {
        name: digest for digest, _, name in (s.partition("  ") for s in draft.sums.splitlines())
    }
    sums[_SUMS] = hashlib.sha256(draft.sums.encode()).hexdigest()
    problems += [
        f"{name} does not match {_SUMS}"
        for name, digest in draft.attachments.items()
        if name in names and sums.get(name) != digest
    ]
    listed = {(e["file"], e["size"], e["sha256"]) for e in json.loads(draft.listing or "[]")}
    problems += [
        f"in no archive: {entry['name']}"
        for entry in files
        if entry["from"] in {"release", "sources"}
        and (entry["name"], entry["size"], entry["sha256"]) not in listed
    ]
    return problems


def online_releases(repo: str) -> frozenset[str]:
    """The tags of every release and release candidate that is online on GitHub."""
    listed = _gh_api(
        "--paginate", f"repos/{repo}/releases?per_page=100",
        "--jq", ".[] | select(.draft | not) | .tag_name",
    )  # fmt: skip
    return frozenset(listed.split())


def page_differences(root: Path, tag: str, page: str, changelog: Path) -> list[str]:
    """Where the page of a draft differs from the one `notes` writes for its tag."""
    try:
        wanted = render_release_notes(root, tag, changelog_path=changelog)
    except ValueError as error:
        return [f"page: {error}"]
    lines = (text.replace("\r\n", "\n").strip().split("\n") for text in (page, wanted))
    different = [pair for pair in itertools.zip_longest(*lines, fillvalue="") if len(set(pair)) > 1]
    return [
        f"page: not as `notes` writes it, first {found!r} instead of {expected!r}"
        for found, expected in different[:1]
    ]


def publish(root: Path, tag: str, *, confirm: bool) -> int:
    """Puts a complete draft online; the only way a release or a release candidate goes out.

    A published release is locked for good: GitHub takes no further file, and its tag keeps its
    name and its commit. So everything is checked before, and nothing incomplete goes online.
    """
    shown = _git(root, "show", f"{tag}:{std.TARGETS_PATH}") if _TAG.fullmatch(tag) else None
    if shown is None:
        raise ValueError(f"Git knows no release tag {tag}: `git fetch origin tag {tag}`")
    targets = tomllib.loads(shown)
    repo = std.repo_slug(str(targets["standards"]["repository"]))
    draft = read_draft(repo, tag)
    with tempfile.TemporaryDirectory() as folder:
        # The changelog as the tag holds it, whatever is checked out.
        changelog = Path(folder) / std.CHANGELOG_PATH
        entries = _git(root, "show", f"{tag}:{std.CHANGELOG_PATH}") or ""
        changelog.write_text(entries, encoding="utf-8")
        problems = [
            *check_level(root, tag, changelog_path=changelog, online=online_releases(repo)),
            *draft_problems(draft, targets.get("file", [])),
            *highlight_problems(root, tag, changelog_path=changelog),
            *page_differences(root, tag, draft.page, changelog),
        ]
    if draft.commit != (_git(root, "rev-parse", f"{tag}^{{commit}}") or "").strip():
        problems.append(f"the tag {tag} names another commit on GitHub: {draft.commit}")
    ran = ""
    try:
        ran = check_ci(root, repo, tag)
    except ValueError as error:
        problems.append(str(error))
    if _reported(problems):
        return 1
    sys.stdout.write(
        f"{draft.title}: complete\n"
        f"  attachments: {len(draft.attachments)}, each as {_SUMS} says\n"
        f"  toolchain: every file of {std.TARGETS_PATH}\n"
        f"  CI: {ran}\n"
    )
    if not confirm:
        sys.stdout.write("Publishing needs the owner's yes and is final; then add --confirm\n")
        return 0
    marks = ("--prerelease", "--latest=false") if draft.prerelease else ("--latest",)
    _gh("release", "edit", tag, "-R", repo, "--draft=false", *marks)
    if read_draft(repo, tag) != replace(draft, online=True):
        raise ValueError(f"{tag} is online, but not as its draft was")
    sys.stdout.write(f"{draft.title} is online: https://github.com/{repo}/releases/tag/{tag}\n")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scripts/standards_release.py",
        description="Validate and render notes for Aquarium standards releases (template-only).",
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="template repository root")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("check", "verify version parity, skill checksums and major migration notes"),
        ("notes", "render GitHub release notes for the version"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--version", required=True, help="release SemVer, e.g. 1.0.0 or v2.0.0")
        cmd.add_argument(
            "--previous", default=None, help="compare with this release instead of the last one"
        )
        cmd.add_argument("--changelog", type=Path, default=None, help="path to CHANGELOG.md")
        if name == "notes":
            cmd.add_argument("--output", type=Path, default=None, help="write notes to file")
            cmd.add_argument(
                "--github-output",
                default=None,
                metavar="NAME",
                help="write notes as the output NAME of the workflow's step (GITHUB_OUTPUT)",
            )
            cmd.add_argument(
                "--without-github",
                action="store_true",
                help="name the author and short hash where GitHub names no account or pull request",
            )
    sub.add_parser("level", help="propose the level from the changes since the last release")
    sub.add_parser("version", help="the release's version from the tag or the dry run's input")
    sub.add_parser("ci-green", help="the CI ran green for the commit of the tag")
    online = sub.add_parser("publish", help="put a complete draft online, the only way to do it")
    online.add_argument("tag", help="the tag of the draft, vX.Y.Z or vX.Y.Z-rc.N")
    online.add_argument("--confirm", action="store_true", help="with the owner's yes: publish it")
    return parser


def _reported(problems: list[str]) -> bool:
    """Names every problem; whether there is one."""
    sys.stderr.writelines(f"standards_release: {problem}\n" for problem in problems)
    return bool(problems)


def _check(args: argparse.Namespace) -> int:
    problems = [
        problem
        for check in (check_release, check_level, check_page)
        for problem in check(
            args.root, args.version, raw_previous=args.previous, changelog_path=args.changelog
        )
    ]
    if _reported(problems):
        return 1
    sys.stdout.write(f"standards_release: {args.version} verified\n")
    return 0


def _notes(args: argparse.Namespace) -> int:
    notes = render_release_notes(
        args.root,
        args.version,
        raw_previous=args.previous,
        changelog_path=args.changelog,
        without_github=args.without_github,
    )
    if not args.without_github:
        changelog = args.changelog or args.root / std.CHANGELOG_PATH
        problems = check_release_notes.problems(notes, check_release_notes.groups())
        problems += highlight_problems(
            args.root, args.version, raw_previous=args.previous, changelog_path=changelog
        )
        if _reported(problems):
            return 1
    if args.output is not None:
        args.output.write_text(notes, encoding="utf-8")
    if args.github_output is not None:
        _step_output(args.github_output, notes)
    elif args.output is None:
        sys.stdout.write(notes)
    return 0


_COMMANDS: dict[str, Callable[[argparse.Namespace], int]] = {
    "check": _check,
    "notes": _notes,
    "level": lambda args: print_level(args.root),
    "version": lambda _: release_version(),
    "ci-green": lambda args: ci_green(args.root),
    "publish": lambda args: publish(args.root, args.tag, confirm=args.confirm),
}


def main(argv: list[str] | None = None) -> int:
    """Entry point for scripts/standards_release.py; a failed call of git or GitHub fails it."""
    args = _parser().parse_args(argv)
    try:
        return _COMMANDS[args.command](args)
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        sys.stderr.write(f"standards_release: {error}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
