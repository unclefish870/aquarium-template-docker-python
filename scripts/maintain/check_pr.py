#!/usr/bin/env python3
"""A pull request to Aquarium: its title, its description and its branch.

- The title has the form of a commit subject (GIT-08). A release has its own pull request: the
  branch `release-X.Y.Z` and the title `chore(release): prepare vX.Y.Z` belong together.
- The description has the sections `## What and why`, `## Changes` and `## Checks`, in this
  order and none empty; more sections may follow. The hints of the pull request template
  (`.github/pull_request_template.md`, HTML comments) count as nothing. The checks are those
  that matter, as a list: the gates and the tests that prove the change, never the ones that
  only read texts (the README's tests, American English, spelling).
- The branch name says what is done, in lowercase words with hyphens; never a milestone or step
  of a plan (`m3-…`, `…-s1b`), never `main`.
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
# A part of a branch name that is a milestone or a step of a plan: m, s or mw, a number, a letter.
_STEP = re.compile(r"^(?:m\d+[a-z]?\d?|s\d+[a-e]?|mw\d+[a-d]?)$")
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_TEXT_ONLY_CHECK = re.compile(
    r"\breadme\b.*\btests?\b|\btest_readme|\bamerican english\b|\bspelling\b|\btypos\b",
    re.IGNORECASE,
)


def title_problems(title: str, branch: str) -> list[str]:
    """What breaks the form of the title, or its tie to a release branch."""
    found = [f"title: {problem}" for problem in commit_message.problems(title)]
    if title.startswith(("Merge ", "fixup! ", "squash! ", "amend! ")):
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
    steps = [part for part in branch.split("-") if _STEP.match(part)]
    if steps:
        return [f"branch: names a milestone or a step of a plan ({', '.join(steps)})"]
    return []


def _sections(body: str) -> dict[str, list[str]]:
    """The lines of every second-level section, by its heading."""
    found: dict[str, list[str]] = {}
    current = None
    fence = False
    for line in body.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        if not fence and line.startswith("## "):
            current = line.strip()
            found[current] = []
        elif current is not None:
            found[current].append(line)
    return found


def body_problems(body: str) -> list[str]:
    """What breaks the sections of the description."""
    sections = _sections(_COMMENT.sub("", body))
    headings = [heading for heading in sections if heading in SECTIONS]
    found = []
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
    ]
    return found


def problems(title: str, branch: str, body: str) -> list[str]:
    """Everything that breaks the rules of a pull request; empty when it is right."""
    found = title_problems(title, branch) + branch_problems(branch) + body_problems(body)
    found += [f"title: {trace}" for trace in traces.in_lines([title])]
    found += [f"branch: {trace}" for trace in traces.in_lines([branch.replace("-", " ")])]
    found += [f"description: {trace}" for trace in traces.in_text(body)]
    return found


def from_github(number: str) -> tuple[str, str, str]:
    """Title, branch and description of a pull request, from `gh`."""
    done = subprocess.run(  # noqa: S603 - gh with fixed arguments
        ["gh", "pr", "view", number, "--json", "title,headRefName,body"],  # noqa: S607 - gh from PATH
        capture_output=True,
        text=True,
        check=True,
    )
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
    elif args.title and args.branch and args.body_file:
        title, branch = args.title, args.branch
        body = args.body_file.read_text(encoding="utf-8")
    else:
        parser.error("either --pr, or --title, --branch and --body-file")
    found = problems(title, branch, body)
    for problem in found:
        sys.stderr.write(f"pull request: {problem}\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
