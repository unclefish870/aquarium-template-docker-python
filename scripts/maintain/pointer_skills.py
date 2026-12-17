#!/usr/bin/env python3
"""Writes the pointer skills for Claude Code: `.claude/skills/<name>/SKILL.md` for every skill.

A pointer skill has the head of its skill from `.agents/skills/<name>/SKILL.md`, unchanged, and
below it only the pointer to the original. A pointer without its skill is removed. The structural
test test_every_skill_has_one_pointer_for_claude checks the result. Run it after every change to
the head of a skill.

    scripts/dev python scripts/maintain/pointer_skills.py           write
    scripts/dev python scripts/maintain/pointer_skills.py --check   exit 1 when one is out of date
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = Path(".agents/skills")
POINTERS = Path(".claude/skills")
BODY = (
    "\n# {name} (pointer)\n\n"
    "The skill `{name}` lives in `.agents/skills/{name}/`. "
    "Read `.agents/skills/{name}/SKILL.md` now and follow it,\n"
    "including the files it names.\n\n"
    "Do not add rules here.\n"
)


def wanted(root: Path = ROOT) -> dict[str, str]:
    """The pointer skill of every skill, by the skill's name."""
    found = {}
    for skill in sorted((root / SKILLS).glob("aquarium-*/SKILL.md")):
        text = skill.read_text(encoding="utf-8")
        head = text[: text.index("\n---\n", 4) + 5]
        found[skill.parent.name] = head + BODY.format(name=skill.parent.name)
    return found


def main(argv: list[str] | None = None) -> int:
    """Write the pointer skills and remove the stale ones, or with --check only compare them."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when one is out of date")
    args = parser.parse_args(argv)
    pointers = wanted(ROOT)
    folder = ROOT / POINTERS
    # Only the pointers of Aquarium's skills: another skill of the folder is the project's own.
    present = [path.name for path in folder.glob("aquarium-*") if path.is_dir()]
    stale = sorted(name for name in present if name not in pointers)
    for name, text in pointers.items():
        target = folder / name / "SKILL.md"
        if args.check:
            if not target.is_file() or target.read_text(encoding="utf-8") != text:
                stale.append(name)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    if args.check:
        if stale:
            sys.stderr.write(
                f"out of date: {', '.join(stale)}; run scripts/maintain/pointer_skills.py\n"
            )
            return 1
        return 0
    for name in stale:
        shutil.rmtree(folder / name)
        sys.stdout.write(f"removed: {POINTERS / name}\n")
    sys.stdout.write(f"{len(pointers)} pointer skills in {POINTERS}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
