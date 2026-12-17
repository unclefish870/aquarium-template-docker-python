#!/usr/bin/env python3
"""Writes the rule index `aquarium-main/references/index.md` from the rule files of every skill.

The skills come in the order of the skill map of `aquarium-main/SKILL.md`, each with its files
`references/rules-*.md`. The index is part of the skill's checksums: run this first, then
scripts/maintain/rule_checksums.py.

    scripts/dev python scripts/maintain/rule_index.py           write the index
    scripts/dev python scripts/maintain/rule_index.py --check   exit 1 when it is out of date
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = Path(".agents/skills")
MAIN = "aquarium-main"
INDEX = SKILLS / MAIN / "references" / "index.md"
DASH = "\u2013"  # the en dash between the first and the last ID of a span
SPAN = 3  # the shortest run written as a span
_CODE_BLOCK = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
HEAD = [
    "# Rule index",
    "",
    "Every Aquarium rule with its ID, grouped by skill and rule file. Rule IDs are stable; cite "
    "them in plans, ADRs,",
    "commits, reviews and deviation records. This file is generated from the rule files.",
    "",
    "| Skill | File | Prefix | Rules | Load when |",
    "| --- | --- | --- | --- | --- |",
]


def _key(rule: str) -> tuple[str, int]:
    prefix, number = rule.split("-")
    return prefix, int(number)


def spans(ids: list[str]) -> str:
    """The IDs as unbroken runs ("QUA-01\u2013QUA-08, QUA-15, QUA-16"), never across a prefix.

    A run of three or more is written as a span with an en dash, a shorter one as its IDs.
    """
    runs: list[list[str]] = []
    for rule in sorted(ids, key=_key):
        prefix, number = _key(rule)
        if runs and _key(runs[-1][-1]) == (prefix, number - 1):
            runs[-1].append(rule)
        else:
            runs.append([rule])
    return ", ".join(
        f"{run[0]}{DASH}{run[-1]}" if len(run) >= SPAN else ", ".join(run) for run in runs
    )


def render(root: Path = ROOT) -> str:
    """The index as it follows from the rule files."""
    skills = root / SKILLS
    order = re.findall(
        r"^\| `(aquarium-[\w-]+)` \|",
        (skills / MAIN / "SKILL.md").read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    table, sections = list(HEAD), []
    files = 0
    for skill in order:
        for path in sorted((skills / skill / "references").glob("rules-*.md")):
            files += 1
            text = path.read_text(encoding="utf-8")
            title = re.search(r"^# (.+?) \((\w+)\)$", text, re.MULTILINE)
            if title is None:
                raise ValueError(f"{path}: no title '# <name> (<prefix>)'")
            rules = re.findall(
                r"^## ([A-Z]{2,3}-\d\d) (.+)$", _CODE_BLOCK.sub("", text), re.MULTILINE
            )
            intro = " ".join(text.split("\n\n")[1:3]).replace("\n", " ")
            load = re.search(r"Load (?:this file|it) (.+?)\.(?: |$)", intro)
            link = path.name if skill == MAIN else f"../../{skill}/references/{path.name}"
            span = spans([rule for rule, _ in rules])
            table.append(
                f"| `{skill}` | [{path.name}]({link}) | {title.group(2)} | {span} | "
                f"{load.group(1) if load else ''} |"
            )
            sections += [
                "",
                f"## {title.group(1)} ({title.group(2)}) {DASH} `{skill}`, [{path.name}]({link})",
                "",
                "| ID | Rule |",
                "| --- | --- |",
            ]
            sections += [f"| {rule} | {name} |" for rule, name in rules]
    total = sum(1 for line in sections if re.match(r"^\| [A-Z]{2,3}-\d\d ", line))
    table += ["", f"Total: {total} rules in {files} files of {len(order)} skills.", *sections]
    return "\n".join(table) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write the index, or with --check only compare it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the index is out of date")
    args = parser.parse_args(argv)
    index = ROOT / INDEX
    wanted = render(ROOT)
    if args.check:
        if not index.is_file() or index.read_text(encoding="utf-8") != wanted:
            sys.stderr.write(f"{INDEX} is out of date: run scripts/maintain/rule_index.py\n")
            return 1
        return 0
    index.write_text(wanted, encoding="utf-8")
    total = next(line for line in wanted.splitlines() if line.startswith("Total: "))
    sys.stdout.write(f"{INDEX} written. {total}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
