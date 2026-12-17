#!/usr/bin/env python3
"""Writes the SHA256SUMS of every skill: the SHA-256 of each file of the skill (PRI-06).

Run it after every change to a skill's SKILL.md, references/ or assets/, after
scripts/maintain/rule_index.py; the structural test test_the_rule_files_match_their_checksums
checks the files. The format is the one `sha256sum` writes and `sha256sum -c` reads: the paths
relative to the skill, in byte order.

    scripts/dev python scripts/maintain/rule_checksums.py           write
    scripts/dev python scripts/maintain/rule_checksums.py --check   exit 1 when one is out of date
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = Path(".agents/skills")
SUMS = "SHA256SUMS"


def sums(skill: Path) -> str:
    """The SHA256SUMS of one skill folder, as it follows from its files."""
    names = sorted(
        (path.relative_to(skill).as_posix() for path in skill.rglob("*") if path.is_file()),
        key=lambda name: name.encode(),
    )
    lines = [
        f"{hashlib.sha256((skill / name).read_bytes()).hexdigest()}  {name}"
        for name in names
        if name != SUMS
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write every skill's SHA256SUMS, or with --check only compare them."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when one is out of date")
    args = parser.parse_args(argv)
    stale, files = [], 0
    for skill in sorted((ROOT / SKILLS).glob("aquarium-*/")):
        wanted = sums(skill)
        files += wanted.count("\n")
        target = skill / SUMS
        if args.check:
            if not target.is_file() or target.read_text(encoding="utf-8") != wanted:
                stale.append(skill.name)
        else:
            target.write_text(wanted, encoding="utf-8")
    if stale:
        sys.stderr.write(
            f"out of date: {', '.join(stale)}; run scripts/maintain/rule_checksums.py\n"
        )
        return 1
    state = " are current" if args.check else ""
    sys.stdout.write(f"{files} files in the {SUMS} of the skills{state}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
