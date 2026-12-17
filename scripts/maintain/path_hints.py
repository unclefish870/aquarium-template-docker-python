#!/usr/bin/env python3
"""Writes the path hints of the agent tools from scripts/maintain/path_hints.toml (DOC-12).

For every area of the list: `.claude/rules/<name>.md` (front matter `paths:` as a list),
`.github/instructions/<name>.instructions.md` (`applyTo:` separated by commas) and
`.cursor/rules/<name>.mdc` (`description:`, `globs:`, `alwaysApply: false`). Each holds only the
pointer to the skills of its paths. A stale `aquarium-*` file in the three folders is removed.

    scripts/dev python scripts/maintain/path_hints.py           write
    scripts/dev python scripts/maintain/path_hints.py --check   exit 1 when one is out of date
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).resolve().with_name("path_hints.toml")
SKILLS = Path(".agents/skills")


@dataclass(frozen=True)
class Area:
    """An area of the repository: its paths and the skills that apply to them."""

    name: str
    description: str
    paths: tuple[str, ...]
    skills: tuple[str, ...]


def areas(source: Path = SOURCE) -> list[Area]:
    """The areas of the list, each checked for its prefix."""
    found = []
    for entry in tomllib.loads(source.read_text(encoding="utf-8"))["area"]:
        area = Area(
            entry["name"], entry["description"], tuple(entry["paths"]), tuple(entry["skills"])
        )
        if not area.name.startswith("aquarium-"):
            raise ValueError(f"an area's name starts with aquarium-: {area.name}")
        found.append(area)
    return found


def _body(area: Area) -> str:
    skills = "\n".join(f"- `.agents/skills/{skill}/SKILL.md`" for skill in area.skills)
    return (
        f"\n# {area.name} (path hint)\n\n"
        "Before editing files matched by these paths, read and follow:\n\n"
        f"{skills}\n\n"
        "Do not add rules here.\n"
    )


def claude(area: Area) -> str:
    """The hint for Claude Code."""
    paths = "\n".join(f'  - "{path}"' for path in area.paths)
    return f"---\npaths:\n{paths}\n---\n" + _body(area)


def copilot(area: Area) -> str:
    """The hint for GitHub Copilot."""
    return f'---\napplyTo: "{", ".join(area.paths)}"\n---\n' + _body(area)


def cursor(area: Area) -> str:
    """The hint for Cursor."""
    return (
        f'---\ndescription: "{area.description}"\nglobs: "{", ".join(area.paths)}"\n'
        "alwaysApply: false\n---\n" + _body(area)
    )


def wanted(listed: list[Area]) -> dict[Path, dict[str, str]]:
    """The files of every folder, by name."""
    return {
        Path(".claude/rules"): {f"{area.name}.md": claude(area) for area in listed},
        Path(".github/instructions"): {
            f"{area.name}.instructions.md": copilot(area) for area in listed
        },
        Path(".cursor/rules"): {f"{area.name}.mdc": cursor(area) for area in listed},
    }


def _sync(folder: Path, files: dict[str, str], *, check: bool) -> list[str]:
    """Writes the hints of one folder and removes its stale ones, or only names what is stale."""
    if not check:
        (ROOT / folder).mkdir(parents=True, exist_ok=True)
    old = {path.name for path in (ROOT / folder).glob("aquarium-*") if path.is_file()}
    stale = []
    for name, text in files.items():
        target = ROOT / folder / name
        if not check:
            target.write_text(text, encoding="utf-8")
        elif not target.is_file() or target.read_text(encoding="utf-8") != text:
            stale.append(str(folder / name))
    for name in sorted(old - set(files)):
        stale.append(str(folder / name))
        if not check:
            (ROOT / folder / name).unlink()
            sys.stdout.write(f"removed: {folder / name}\n")
    return stale


def main(argv: list[str] | None = None) -> int:
    """Write the hints and remove the stale ones, or with --check only compare them."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when one is out of date")
    args = parser.parse_args(argv)
    listed = areas(SOURCE)
    missing = sorted(
        {skill for area in listed for skill in area.skills}
        - {path.parent.name for path in (ROOT / SKILLS).glob("*/SKILL.md")}
    )
    if missing:
        sys.stderr.write(f"skills that do not exist: {', '.join(missing)}\n")
        return 1
    stale = []
    for folder, files in wanted(listed).items():
        stale += _sync(folder, files, check=args.check)
    if args.check:
        if stale:
            sys.stderr.write(
                f"out of date: {', '.join(stale)}; run scripts/maintain/path_hints.py\n"
            )
            return 1
        return 0
    sys.stdout.write(f"{len(listed)} path hints each for Claude Code, GitHub Copilot and Cursor\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
