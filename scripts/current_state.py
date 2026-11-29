#!/usr/bin/env python3
"""Checks `AGENTS.md` section "Current state" for structure and step commits (GIT-12, DOC-11).

    scripts/dev python3 scripts/current_state.py

- Structure check (always): `AGENTS.md` contains `## 9. Current state` marked
  `<!-- project-owned -->` with the five fields `Milestone`, `Step`, `Done`, `Next` and
  `Open points`. Once section 1 (`About this project`) is filled in (no longer the template
  placeholder), none of the fields may keep the placeholder and `Milestone`, `Step`, `Done` and
  `Next` must hold real values.
- Commit check (pre-commit hook, GIT-04, GIT-12, DOC-09): in a configured project, every commit
  updates section "Current state" in the staged `AGENTS.md` compared to `HEAD`; an amend
  (`AQUARIUM_COMMIT=amend`, set by `scripts/hooks/pre-commit`) compares with the commit before.
  Not checked: the first commit, a merge, rebase, cherry-pick or revert in progress, and a commit
  that only touches `playground/` or `records/`. The gates (`AQUARIUM_GATES=1`, set by
  `scripts/gates`) stage everything into a temporary index; they check only the form, because no
  commit is being made.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENTS_FILE = "AGENTS.md"
PROJECT_OWNED_MARKER = "<!-- project-owned -->"
PLACEHOLDER = "not decided yet"
REQUIRED_FIELDS: tuple[str, ...] = ("Milestone", "Step", "Done", "Next", "Open points")
NON_DASH_FIELDS: frozenset[str] = frozenset({"Milestone", "Step", "Done", "Next"})
EMPTY_MARKERS: frozenset[str] = frozenset({"", "-", "\u2013", "\u2014", "tbd", "todo"})
_CANONICAL_FIELDS: dict[str, str] = {name.lower(): name for name in REQUIRED_FIELDS}
_FIELD_BULLET = re.compile(r"^-\s+([A-Za-z][A-Za-z ]*):\s*(.*)$")
_IN_PROGRESS_HEADS: tuple[str, ...] = (
    "MERGE_HEAD",
    "REBASE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    # A rebase that stops at `edit` leaves no REBASE_HEAD, only its folder.
    "rebase-merge",
    "rebase-apply",
)
# The template's placeholder line of section 1; a purpose that merely mentions the words is no
# placeholder (GIT-12).
_UNCONFIGURED = re.compile(r"(?mi)^- Name: not decided yet\b")
# Commits that only touch these folders carry no step: experiments and the session records.
_EXEMPT_FOLDERS: tuple[str, ...] = ("playground/", "records/")


def extract_section(text: str, title: str) -> str | None:
    """Returns the body of `## <n>. <title>` or `## <title>`, or `None` when missing."""
    heading = re.compile(rf"^##\s+(?:\d+\.\s+)?{re.escape(title)}\s*$", re.IGNORECASE)
    lines: list[str] = []
    inside = False
    for line in text.replace("\r\n", "\n").splitlines():
        if line.startswith("## "):
            if inside:
                break
            inside = bool(heading.match(line))
        elif inside:
            lines.append(line)
    return "\n".join(lines) if inside else None


def is_unconfigured(agents_text: str) -> bool:
    """Whether `AGENTS.md` still shows the template's unconfigured placeholder in section 1."""
    about = extract_section(agents_text, "About this project")
    return about is None or bool(_UNCONFIGURED.search(about))


def parse_state_fields(section_text: str) -> dict[str, str]:
    """Parses the bullet fields of `## 9. Current state` into canonical field names."""
    fields: dict[str, list[str]] = {}
    current: str | None = None
    for raw in section_text.replace("\r\n", "\n").splitlines():
        if raw.strip() == PROJECT_OWNED_MARKER:
            continue
        match = _FIELD_BULLET.match(raw)
        if match:
            key = _CANONICAL_FIELDS.get(match.group(1).strip().lower())
            current = key
            if key is not None:
                fields[key] = [match.group(2).strip()]
            continue
        if current is not None and raw.strip():
            fields[current].append(raw.strip())
    return {key: "\n".join(part for part in parts if part).strip() for key, parts in fields.items()}


def normalize_section(section_text: str) -> str:
    """Normalizes line endings and outer whitespace for a fair content comparison."""
    lines = [line.rstrip() for line in section_text.replace("\r\n", "\n").splitlines()]
    return "\n".join(lines).strip()


def validate_agents_md(agents_text: str) -> list[str]:
    """Checks the structure and values of `## 9. Current state` in `agents_text`."""
    section = extract_section(agents_text, "Current state")
    if section is None:
        return ['AGENTS.md is missing section "## 9. Current state" (DOC-11, GIT-12).']
    errors: list[str] = []
    if PROJECT_OWNED_MARKER not in section:
        errors.append(
            f'AGENTS.md section "9. Current state" must keep `{PROJECT_OWNED_MARKER}` (DOC-11).'
        )
    fields = parse_state_fields(section)
    configured = not is_unconfigured(agents_text)
    for name in REQUIRED_FIELDS:
        errors.extend(_validate_field(name, fields.get(name), configured=configured))
    return errors


def _validate_field(name: str, value: str | None, *, configured: bool) -> list[str]:
    if value is None:
        return [f'AGENTS.md "Current state" is missing field `{name}:` (DOC-11, GIT-12).']
    cleaned = value.strip()
    if not cleaned:
        return [f'AGENTS.md "Current state" field `{name}` is empty (GIT-12).']
    if not configured:
        return []
    lowered = cleaned.lower()
    if PLACEHOLDER in lowered:
        return [
            f'AGENTS.md "Current state" field `{name}` still holds the template placeholder '
            "(GIT-12)."
        ]
    if name in NON_DASH_FIELDS and lowered in EMPTY_MARKERS:
        return [f'AGENTS.md "Current state" field `{name}` needs a concrete value (GIT-12).']
    return []


def validate_file(path: Path) -> list[str]:
    """Validates `AGENTS.md` on disk."""
    if not path.is_file():
        return [f"{path.name} is missing (DOC-11)."]
    return validate_agents_md(path.read_text(encoding="utf-8"))


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed git commands
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


def _is_git_repo(root: Path) -> bool:
    return _git(root, "rev-parse", "--is-inside-work-tree").stdout.strip() == "true"


def _has_head(root: Path) -> bool:
    return _git(root, "rev-parse", "--verify", "--quiet", "HEAD").returncode == 0


def _operation_in_progress(root: Path) -> bool:
    for marker in _IN_PROGRESS_HEADS:
        shown = _git(root, "rev-parse", "--git-path", marker)
        if shown.returncode != 0:
            continue
        candidate = Path(shown.stdout.strip())
        resolved = candidate if candidate.is_absolute() else root / candidate
        if resolved.exists():
            return True
    return False


def _staged_files(root: Path) -> list[str]:
    result = _git(root, "diff", "--cached", "--name-only", "-z")
    if result.returncode != 0 or not result.stdout:
        return []
    return [entry for entry in result.stdout.split("\0") if entry]


def _git_show(root: Path, spec: str) -> str | None:
    result = _git(root, "show", spec)
    return result.stdout if result.returncode == 0 else None


_UNCHANGED = (
    'AGENTS.md section "9. Current state" is unchanged in this commit (GIT-04, GIT-12, '
    "DOC-09). Update Milestone, Step, Done, Next and Open points in AGENTS.md and stage it "
    "in the same commit."
)


def _check_commit_diff(root: Path, current_text: str, *, amend: bool) -> list[str]:
    """Verifies that `## 9. Current state` changed compared to the commit it follows.

    That is `HEAD`, or for an amend the commit before `HEAD`, since the amended commit replaces
    `HEAD`; an amend of the first commit has none and is not checked.
    """
    before = "HEAD~1" if amend else "HEAD"
    head_text = _git_show(root, f"{before}:{AGENTS_FILE}")
    current_section = extract_section(current_text, "Current state")
    head_section = extract_section(head_text, "Current state") if head_text is not None else None
    if current_section is None or head_section is None:
        return []
    if normalize_section(current_section) == normalize_section(head_section):
        return [_UNCHANGED]
    return []


def check_repository(root: Path, *, structure_only: bool = False) -> list[str]:
    """Checks `AGENTS.md` structure and, on step commits, that "Current state" was updated."""
    gates = os.environ.get("AQUARIUM_GATES") == "1"
    staged = [] if structure_only or gates or not _is_git_repo(root) else _staged_files(root)
    if not staged:
        return validate_file(root / AGENTS_FILE)
    current_text = _git_show(root, f":{AGENTS_FILE}")
    if current_text is None:
        return [f"{AGENTS_FILE} is missing from the commit (DOC-11)."]
    if errors := validate_agents_md(current_text):
        return errors
    skip_diff = (
        is_unconfigured(current_text)
        or not _has_head(root)
        or _operation_in_progress(root)
        or all(path.startswith(_EXEMPT_FOLDERS) for path in staged)
    )
    amend = os.environ.get("AQUARIUM_COMMIT") == "amend"
    return [] if skip_diff else _check_commit_diff(root, current_text, amend=amend)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scripts/current_state.py",
        description='Check AGENTS.md section "Current state" (GIT-12, DOC-11).',
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root (default: here)")
    parser.add_argument(
        "--structure-only",
        action="store_true",
        help='only validate the form of "Current state", without checking the Git commit diff',
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the pre-commit hook and direct checks."""
    args = _parser().parse_args(argv)
    errors = check_repository(args.root, structure_only=args.structure_only)
    if errors:
        sys.stderr.writelines(f"current-state: {error}\n" for error in errors)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
