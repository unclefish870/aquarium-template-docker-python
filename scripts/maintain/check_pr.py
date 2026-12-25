#!/usr/bin/env python3
"""A pull request to Aquarium: its title, its description and its branch.

- The title has the form of a commit subject (GIT-08), on one line. A release has its own pull
  request: the branch `release-X.Y.Z` and the title `chore(release): prepare vX.Y.Z` belong
  together.
- The description has the sections `## What and why`, `## Changes` and `## Checks`, each once, in
  this order and none empty; more sections may follow. The hints of the pull request template
  (`.github/pull_request_template.md`, HTML comments) count as nothing. The checks are those
  that matter, as a list: the gates and the tests that prove the change, never a line that names
  only a check that reads texts (the README's tests, American English, spelling). A line that
  names such a check together with the test that proves a change to it counts.
- As soon as `variants/` holds more than one variant, the section `## Variants` has a line for each
  one, `- Reef: changed, …` or `- Cove: not affected, …`, both with words behind the comma. A title
  with the name of a variant as its scope is for a change of that variant alone.
- The branch name says what is done, in lowercase words with hyphens; never a milestone or step
  of a plan (`m3-…`, `…-s1b`, `mw<n><letter>`), never `main`. A milestone stands first or beside
  a step; a bare `s3` or `m1` elsewhere is a word (`fix-s3-backup`, `fix-m1-build`).
- Title, description and branch leave no trace (scripts/maintain/traces.py).

    python3 scripts/maintain/check_pr.py --pr 33                                  ask GitHub (gh)
    python3 scripts/maintain/check_pr.py --title T --branch B --body-file FILE    before it exists

The rules for pull requests: MAINTAINING.md and CONTRIBUTING.md.

Python 3.9 or newer, the standard library only; with --pr, `gh` signed in.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]  # scripts/: the shared modules

import commit_message  # noqa: E402
from maintain import traces  # noqa: E402

SECTIONS = ("## What and why", "## Changes", "## Checks")
_BRANCH = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_RELEASE_BRANCH = re.compile(r"^release-(\d+\.\d+\.\d+(?:-[a-z0-9.]+)?)$")
_RELEASE_TITLE = re.compile(r"^chore\(release\): prepare v(\d+\.\d+\.\d+(?:-[a-z0-9.]+)?)$")
# The parts of a branch name that name a milestone or a step of a plan: a step with its letter
# (`s1b`) and a lettered milestone (`mw<n><letter>`) always; a milestone (`m3`) first or
# beside a step; a bare step (`s2`) beside a milestone.
_STEP = re.compile(r"^(?:s\d+[a-z]|mw\d+[a-z]?)$")
_MILESTONE = re.compile(r"^m\d+[a-z]?\d?$")
_BARE_STEP = re.compile(r"^s\d+$")
_VARIANTS = Path(__file__).resolve().parents[2] / "variants"
_VARIANT_LINE = re.compile(r"^[-*] (\w+): (changed|not affected), \S")
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_TEXT_ONLY_CHECK = re.compile(
    r"\breadme\b.*?\btests?\b|\S*test_readme\S*|\bamerican english\b|\bspelling\b|\btypos\b",
    re.IGNORECASE,
)
# What else a line of the checks names: a test, a test file or a gate.
_PROVING_CHECK = re.compile(
    r"\btests?/\S+|\btest_\w+|\bscripts/gates\b|\bgates (?:fast|check|full)\b"
)


def title_problems(title: str, branch: str) -> list[str]:
    """What breaks the form of the title, or its tie to a release branch."""
    if "\n" in title.strip():
        return ["title: one line, the form of a commit subject"]
    found = [f"title: {problem}" for problem in commit_message.problems(title)]
    if title.startswith(("Merge ", 'Revert "', "fixup! ", "squash! ", "amend! ")):
        found.append("title: '<type>(<scope>): <subject>', not the subject of a merge or a fixup")
    branch_release = _RELEASE_BRANCH.match(branch)
    title_release = _RELEASE_TITLE.match(title)
    if branch_release and not title_release:
        version = branch_release.group(1)
        found.append(f"title: a release branch has the title 'chore(release): prepare v{version}'")
    if title_release and not (branch_release and branch_release.group(1) == title_release.group(1)):
        found.append(f"branch: a release has the branch 'release-{title_release.group(1)}'")
    return found


def branch_problems(branch: str) -> list[str]:
    """What breaks the name of the branch."""
    if branch == "main":
        return ["branch: a pull request comes from a branch of its own, never from main"]
    if _RELEASE_BRANCH.match(branch):
        return []
    if not _BRANCH.match(branch):
        return ["branch: lowercase words with hyphens, saying what is done"]
    parts = branch.split("-")
    milestone = bool(_MILESTONE.match(parts[0])) or any(map(_STEP.match, parts))
    steps = [
        part
        for index, part in enumerate(parts)
        if _STEP.match(part)
        or (_MILESTONE.match(part) and (index == 0 or milestone))
        or (_BARE_STEP.match(part) and any(map(_MILESTONE.match, parts)))
    ]
    if steps:
        return [f"branch: names a milestone or a step of a plan ({', '.join(steps)})"]
    return []


def _sections(body: str) -> tuple[dict[str, list[str]], list[str]]:
    """The lines of every second-level section, by its heading; and the headings found twice."""
    found: dict[str, list[str]] = {}
    twice: list[str] = []
    current = None
    fence = False
    for line in body.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        if not fence and line.startswith("## "):
            current = line.strip()
            if current in found:
                twice.append(current)
            found.setdefault(current, [])
        elif current is not None:
            found[current].append(line)
    return found, twice


def body_problems(body: str) -> list[str]:
    """What breaks the sections of the description."""
    sections, twice = _sections(_COMMENT.sub("", body))
    headings = [heading for heading in sections if heading in SECTIONS]
    found = [f"description: {heading} comes twice" for heading in twice if heading in SECTIONS]
    missing = [heading for heading in SECTIONS if heading not in sections]
    if missing:
        found.append(f"description: missing sections: {', '.join(missing)}")
    elif headings != list(SECTIONS):
        found.append(f"description: the sections come in the order {', '.join(SECTIONS)}")
    for heading in SECTIONS:
        if heading in sections and not any(line.strip() for line in sections[heading]):
            found.append(f"description: {heading} is empty")
    checks = [line for line in sections.get(SECTIONS[2], []) if line.strip()]
    # A list: every line an item, or the indented rest of one.
    if checks and not all(line.startswith(("- ", "* ", " ")) for line in checks):
        found.append(f"description: {SECTIONS[2]} is a list, one check per line")
    found += [
        f"description: a check that only reads texts: {line.strip()}"
        for line in checks
        if _TEXT_ONLY_CHECK.search(line)
        and not _PROVING_CHECK.search(_TEXT_ONLY_CHECK.sub(" ", line))
    ]
    return found


def variant_names() -> list[str]:
    """The variants of Aquarium: the folders below `variants/`."""
    return sorted(path.parent.name for path in _VARIANTS.glob("*/src"))


def variant_problems(title: str, body: str, variants: list[str]) -> list[str]:
    """What the section `## Variants` leaves open; one variant alone has none to speak of."""
    if len(variants) < 2:  # noqa: PLR2004 - a second one
        return []
    sections, _ = _sections(_COMMENT.sub("", body))
    said = {
        match[1].lower(): match[2]
        for line in sections.get("## Variants", [])
        if (match := _VARIANT_LINE.match(line))
    }
    found = [
        f"description: ## Variants says nothing about {name.capitalize()}: "
        f"'- {name.capitalize()}: changed, …' or '- {name.capitalize()}: not affected, …'"
        for name in variants
        if name not in said
    ]
    scope = re.match(r"\w+\((\w+)\)", title)
    if scope and scope[1] in variants:
        others = [name for name in variants if name != scope[1] and said.get(name) == "changed"]
        found += [f"title: the scope {scope[1]}, but {name} changes too" for name in others]
    return found


def problems(title: str, branch: str, body: str, variants: list[str] | None = None) -> list[str]:
    """Everything that breaks the rules of a pull request; empty when it is right."""
    found = title_problems(title, branch) + branch_problems(branch) + body_problems(body)
    found += variant_problems(title, body, variant_names() if variants is None else variants)
    found += [f"title: {trace}" for trace in traces.in_lines([title])]
    found += [f"branch: {trace}" for trace in traces.in_lines([branch.replace("-", " ")])]
    found += [f"description: {trace}" for trace in traces.in_text(body)]
    return found


def from_github(number: str) -> tuple[str, str, str]:
    """Title, branch and description of a pull request, from `gh`; a failing `gh` ends it."""
    try:
        done = subprocess.run(  # noqa: S603 - gh with fixed arguments
            ["gh", "pr", "view", number, "--json", "title,headRefName,body"],  # noqa: S607 - gh from PATH
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise SystemExit(f"gh: {error.strerror or error}") from None
    if done.returncode != 0:
        raise SystemExit(f"gh pr view {number}: {done.stderr.strip()}")
    view = json.loads(done.stdout)
    return view["title"], view["headRefName"], view["body"]


def main(argv: list[str] | None = None) -> int:
    """Check a pull request on GitHub or one to come; name every problem; exit 1 on one."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pr", help="the number of a pull request on GitHub")
    parser.add_argument("--title")
    parser.add_argument("--branch")
    parser.add_argument("--body-file", type=Path)
    args = parser.parse_args(argv)
    if args.pr:
        title, branch, body = from_github(args.pr)
    elif None not in (args.title, args.branch, args.body_file):
        title, branch = args.title, args.branch
        try:
            body = args.body_file.read_text(encoding="utf-8")
        except OSError as error:
            raise SystemExit(f"{args.body_file}: {error.strerror or error}") from None
    else:
        parser.error("either --pr, or --title, --branch and --body-file")
    found = problems(title, branch, body)
    for problem in found:
        sys.stderr.write(f"pull request: {problem}\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
