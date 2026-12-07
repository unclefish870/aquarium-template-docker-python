#!/usr/bin/env python3
"""Template-only checks and release notes for Aquarium standards releases (REL-08, REL-12).

Removed from user projects in M1-S1 (`SET-04`, `[template_only]` in `config/build/blocks.toml`).

Commands:
- `check --version <ver> [--previous <ver>] [--changelog <path>]`:
  verifies that `[standards].version`, `pyproject.toml`, the `SKILL.md` of every Aquarium skill
  and its pointer in `.claude/skills/`, every template-owned block marker in `AGENTS.md` and the
  main skill, the `rules-summary` block parity, every skill's `SHA256SUMS` and `chat/` agree on
  `<ver>`, and so does the line `- Built with: Aquarium v<ver>` in `AGENTS.md`. For a major
  release (a higher major than the newest older `v*` tag or `--previous`; without either, a
  version `X.0.0` from `2.0.0` on), such as a Bootstrap 6 upgrade, requires a `Migration`
  section in the changelog entry.
- `notes --version <ver> [--previous <ver>] [--changelog <path>] [--output <path>]`:
  writes structured GitHub Release notes with the SemVer classification and update instructions.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import chat_package
import update_standards as std

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT_PATH = Path("pyproject.toml")
CLAUDE_SKILLS_DIR = Path(".claude/skills")
# The main skill: its SKILL.md carries versioned blocks, as AGENTS.md does.
MAIN_SKILL_DIR = std.SKILLS_DIR / "aquarium-main"
_FRONTMATTER_VERSION = re.compile(r'^\s*version:\s*"([^"]+)"\s*$', re.MULTILINE)
_BLOCK_VERSION = re.compile(r"<!-- aquarium:begin ([\w-]+) v([^\s>]+) -->")
_CHANGELOG_HEADING = re.compile(r"^##\s+\[?(v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)\]?")
_MIGRATION_HEADING = re.compile(r"^#{2,4}\s+.*migration", re.IGNORECASE | re.MULTILINE)


def pep440_version(version: std.SemVer) -> str:
    """Converts SemVer (e.g. `1.0.0-beta.1`) to PEP 440 (`1.0.0b1`, REL-08)."""
    base = f"{version.major}.{version.minor}.{version.patch}"
    if not version.prerelease:
        return base
    mapping = {"alpha": "a", "beta": "b", "rc": "rc"}
    match = re.fullmatch(r"(alpha|beta|rc)\.(\d+)", version.prerelease)
    if match:
        return f"{base}{mapping[match.group(1)]}{match.group(2)}"
    return f"{base}-{version.prerelease}"


def _previous_tag_version(root: Path, target: std.SemVer) -> std.SemVer | None:
    """Finds the newest SemVer Git tag strictly older than `target`, or `None`."""
    if not (root / ".git").exists():
        return None
    done = subprocess.run(
        ["git", "tag", "--list", "v*"],  # noqa: S607 - git from PATH
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        return None
    older: list[std.SemVer] = []
    for line in done.stdout.splitlines():
        try:
            ver = std.parse_version(line.strip())
        except ValueError:
            continue
        if ver < target and (not ver.prerelease or target.prerelease):
            older.append(ver)
    return max(older) if older else None


def determine_release_kind(
    root: Path, target: std.SemVer, previous: std.SemVer | None = None
) -> str:
    """Classifies a standards release as `major`, `minor` or `patch` (REL-12)."""
    prev = previous if previous is not None else _previous_tag_version(root, target)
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
    """The line `- Built with: Aquarium v<ver>` in AGENTS.md names the release (regeln §6)."""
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
    previous = std.parse_version(raw_previous) if raw_previous else None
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
    elif kind == "major":
        problems.append(
            f"major release {target} requires {changelog.name} with migration notes (REL-12)"
        )
    return problems


# The attachments of every release and what each holds (REL-01, REL-04).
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


def render_release_notes(
    root: Path,
    raw_version: str,
    *,
    raw_previous: str | None = None,
    changelog_path: Path | None = None,
) -> str:
    """The page of an Aquarium release (REL-12): its changes, its attachments, how to check them."""
    target = std.parse_version(raw_version)
    previous = std.parse_version(raw_previous) if raw_previous else None
    kind = determine_release_kind(root, target, previous)
    titles = {
        "major": "Major release — code migration required in existing projects.",
        "minor": "Minor release — new rules, options or building blocks.",
        "patch": "Patch release — clarifications and fixes.",
    }
    targets = tomllib.loads((root / "config/build/targets.toml").read_text(encoding="utf-8"))
    repository = str(targets["standards"]["repository"]).removesuffix("/")
    raw = repository.replace("https://github.com/", "https://raw.githubusercontent.com/")
    changelog = changelog_path if changelog_path is not None else root / std.CHANGELOG_PATH
    body = extract_version_section(changelog, target) if changelog.is_file() else ""
    highlights, changes = _split_highlights(body)
    tag = target.tag
    parts = [
        f"![Aquarium]({raw}/{tag}/.github/readme/aquarium-banner.png)",
        "",
        "Aquarium is a template and rule set for building larger Python programs as Docker "
        "containers with any AI tool.",
        f"This release carries the rules, the code and the complete toolchain of {tag}.",
        "",
        f"**Release kind:** `{kind}` — {titles.get(kind, '')}",
    ]
    if highlights:
        parts.extend(["", "## Highlights", "", highlights])
    if changes:
        parts.extend(["", "## Latest Changes", "", changes])
    parts.extend(["", f"All versions: [CHANGELOG.md]({repository}/blob/{tag}/CHANGELOG.md)"])
    if kind == "major":
        parts.extend(
            [
                "",
                "> **Code migration required (REL-12):** After loading the updated rules, plan and",
                "> run the migration steps above as a milestone of their own.",
            ]
        )
    parts.extend(
        [
            "",
            "## Updating an existing project",
            "",
            "```bash",
            "scripts/update_standards check",
            f"scripts/update_standards apply --version {target}",
            "```",
            "",
            "## Attachments",
            "",
            "| File | Architecture | Holds |",
            "| --- | --- | --- |",
            *(
                f"| `aquarium-{tag}-{name}` | {arch} | {holds} |"
                for name, arch, holds in _ATTACHMENTS
            ),
            "| `SHA256SUMS` | both | the SHA-256 of every attachment |",
            "",
            "## Verify",
            "",
            "```bash",
            f"gh release download {tag} -R {repository.removeprefix('https://github.com/')}",
            "sha256sum --check SHA256SUMS",
            "```",
            "",
            "## Release checks",
            "",
            "- versions, rule checksums and migration notes (`scripts/standards_release.py check`)",
            "- `scripts/gates full` on x86-64 and ARM64, `scripts/gates mutation --all`",
            "- every attachment against `SHA256SUMS` and every file against its entry in "
            "`config/build/targets.toml`",
        ]
    )
    return "\n".join(parts) + "\n"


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
        cmd.add_argument("--previous", default=None, help="override previous SemVer for kind check")
        cmd.add_argument("--changelog", type=Path, default=None, help="path to CHANGELOG.md")
        if name == "notes":
            cmd.add_argument("--output", type=Path, default=None, help="write notes to file")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for scripts/standards_release.py."""
    args = _parser().parse_args(argv)
    try:
        if args.command == "check":
            problems = check_release(
                args.root,
                args.version,
                raw_previous=args.previous,
                changelog_path=args.changelog,
            )
            if problems:
                sys.stderr.writelines(f"standards_release: {item}\n" for item in problems)
                return 1
            sys.stdout.write(f"standards_release: {args.version} verified\n")
            return 0
        notes = render_release_notes(
            args.root,
            args.version,
            raw_previous=args.previous,
            changelog_path=args.changelog,
        )
    except ValueError as error:
        sys.stderr.write(f"standards_release: {error}\n")
        return 1
    if args.output is not None:
        args.output.write_text(notes, encoding="utf-8")
    else:
        sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
