#!/usr/bin/env python3
"""Checks the rule files of the skills against their form and the outline of rule IDs (PRI-10).

For every file `.agents/skills/aquarium-*/references/rules-*.md`: its rule IDs ascend; every rule
has the parts of the rule form, **Rule.**, **Why.** and **Rejected alternatives.**, and an
**Applies when.** only when the rule does not always apply (never "Always."); every rule ID the
file names exists. For every prefix: the rules are exactly the IDs of
scripts/maintain/rule_outline.toml, each once. Examples in code blocks are not rules.

    scripts/dev python scripts/maintain/rule_form.py
"""

from __future__ import annotations

import re
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTLINE = Path(__file__).resolve().with_name("rule_outline.toml")
SKILLS = Path(".agents/skills")
FORM = ("**Rule.**", "**Why.**", "**Rejected alternatives.**")
_CODE_BLOCK = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
_HEADING = re.compile(r"^## ([A-Z]{2,3}-\d\d) ", re.MULTILINE)
_REFERENCE = re.compile(r"\b([A-Z]{2,3}-\d\d)\b")


def outline(path: Path = OUTLINE) -> dict[str, list[str]]:
    """The rule IDs of every prefix, as the outline names them."""
    rules = tomllib.loads(path.read_text(encoding="utf-8"))["rules"]
    found = {}
    for prefix, numbers in rules.items():
        listed = range(1, numbers + 1) if isinstance(numbers, int) else numbers
        found[prefix] = [f"{prefix}-{number:02d}" for number in listed]
    return found


def file_problems(text: str, known: set[str]) -> tuple[list[str], list[str]]:
    """The rule IDs of one rule file and what breaks the form in it."""
    prose = _CODE_BLOCK.sub("", text)
    ids = _HEADING.findall(prose)
    problems = []
    if ids != sorted(ids):
        problems.append(f"the rule IDs do not ascend: {', '.join(ids)}")
    for block in re.split(r"^## ", prose, flags=re.MULTILINE)[1:]:
        rule = block.split()[0]
        problems += [f"{rule}: {part} is missing" for part in FORM if part not in block]
        if "**Applies when.** Always.\n" in block + "\n":
            problems.append(f"{rule}: 'Applies when. Always.' instead of leaving it out")
    unknown = sorted(set(_REFERENCE.findall(prose)) - known)
    if unknown:
        problems.append(f"names rule IDs that do not exist: {', '.join(unknown)}")
    return ids, problems


def prefix_problems(want: dict[str, list[str]], have: dict[str, list[str]]) -> list[str]:
    """Every prefix whose rules are not exactly the IDs of the outline, each once."""
    problems = []
    for prefix in sorted(set(want) | set(have)):
        wanted, got = want.get(prefix, []), have.get(prefix, [])
        if sorted(wanted) != sorted(got):
            missing = ", ".join(sorted(set(wanted) - set(got))) or "none"
            extra = ", ".join(sorted(set(got) - set(wanted))) or "none"
            problems.append(f"{prefix}: missing {missing}; not in the outline {extra}")
        twice = sorted({rule for rule in got if got.count(rule) > 1})
        if twice:
            problems.append(f"{prefix}: more than once {', '.join(twice)}")
    return problems


def check(root: Path = ROOT, outline_path: Path = OUTLINE) -> tuple[list[str], list[str]]:
    """A line per rule file, and every problem of the rule files; none means they are right."""
    want = outline(outline_path)
    known = {rule for rules in want.values() for rule in rules}
    have: dict[str, list[str]] = defaultdict(list)
    report, problems = [], []
    for path in sorted((root / SKILLS).glob("aquarium-*/references/rules-*.md")):
        text = path.read_text(encoding="utf-8")
        ids, found = file_problems(text, known)
        for rule in ids:
            have[rule.split("-")[0]].append(rule)
        name = f"{path.parent.parent.name}/{path.name}"
        lines = text.count("\n")
        report.append(f"{name:52} {len(ids):3} rules {lines:4} lines  {'OK' if not found else ''}")
        problems += [f"{name}: {problem}" for problem in found]
    return report, problems + prefix_problems(want, have)


def main() -> int:
    """Print a line per rule file and every problem; exit 1 when there is one."""
    report, problems = check(ROOT, OUTLINE)
    sys.stdout.write("\n".join(report) + "\n")
    for problem in problems:
        sys.stderr.write(f"{problem}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
