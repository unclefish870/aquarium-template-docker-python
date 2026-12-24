#!/usr/bin/env python3
"""The page of a release of Aquarium, the same for every release and every release candidate.

`scripts/standards_release.py notes` writes it and lets no page pass that breaks one of these
points; `publish` checks the page of the draft once more. Nobody writes or changes a page by hand.

- The page has the parts of `_PARTS`, each once and in this order, under these names. Between the
  banner, the kind and the highlights stands nothing, and no sentence tells what Aquarium is: the
  README does. Only the subject of a commit is free there: nobody can change it any more.
- "What's Changed" has first the sections written by hand (`_WRITTEN`), then the groups of commits
  in the order of cliff.toml. No other heading exists.
- Every line of a group of commits names its account and its pull request:
  `- <change> by @<account> in [#<n>](<link>)`. The sections written by hand are free, and so is
  every section of the first release, which has no commits to group yet.
- Under "New Contributors", every line names the account and the pull request. An account may be
  a bot of GitHub (`@dependabot[bot]`).
- The page leaves no trace (scripts/maintain/traces.py).

    python3 scripts/maintain/check_release_notes.py NOTES_FILE
    python3 scripts/maintain/check_release_notes.py --tag v1.2.1   the notes on GitHub (gh)

The way of a release: maintaining/release.md.

Python 3.9 or newer, the standard library only.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]  # scripts/: the shared modules

from maintain import traces  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
_GROUP = re.compile(r'group = "<!-- \d+ -->([^"]+)"')
# The parts of the page in their order: a heading, or how a line of its own starts.
_PARTS = (
    "![Aquarium](",
    "**Release kind:** `",
    "## Highlights",
    "## What's Changed",
    "## New Contributors",
    "**Full Changelog:** ",
    "All versions: ",
    "## Updating an existing project",
    "## Attachments",
    "## Verify",
    "## Release checks",
)
# Only a release with a first contribution welcomes someone; the first release updates nothing.
_SOMETIMES = {"## New Contributors", "## Updating an existing project"}
_WRITTEN = ("Security", "Migration", "Code changes")
_FENCE = re.compile(r"^\s*(?:```|~~~)")
_INTRODUCTION = re.compile(r"\bAquarium is an?\b")
_FIRST = re.compile(r"^\*\*Release kind:\*\* `first`", re.MULTILINE)
_ACCOUNT = r"@[\w-]+(?:\[bot\])?"  # an account, or a bot of GitHub such as @dependabot[bot]
_PULL = r"\[#\d+\]\(https://github\.com/[^)]+/pull/\d+\)"
_CHANGE = re.compile(rf"^- .+ by {_ACCOUNT} in {_PULL}$")
_CONTRIBUTOR = re.compile(rf"^- {_ACCOUNT} made their first contribution in {_PULL}$")


def groups(cliff: Path = ROOT / "cliff.toml") -> list[str]:
    """The groups of commits git-cliff writes, in its order, and Other for the rest."""
    return [*_GROUP.findall(cliff.read_text(encoding="utf-8")), "Other"]


def _lines(notes: str) -> list[tuple[int, str]]:
    """The lines with their numbers, without the blocks of code and without the empty ones."""
    kept, code = [], False
    for number, line in enumerate(notes.splitlines(), 1):
        if _FENCE.match(line):
            code = not code
        elif not code and line.strip():
            kept.append((number, line))
    return kept


def _part(line: str) -> str | None:
    """The part of the page a line starts, an unknown heading as it stands, or None."""
    if re.match(r"##? ", line):
        return line.rstrip()
    return next((p for p in _PARTS if not p.startswith("## ") and line.startswith(p)), None)


def form_problems(notes: str, commit_groups: list[str]) -> list[str]:
    """Every place where the page differs from the form all releases have."""
    lines = _lines(notes)
    parts = [part for _, line in lines if (part := _part(line))]
    wanted = [part for part in _PARTS if part in parts or part not in _SOMETIMES]
    found = [f"unknown part: {part}" for part in parts if part not in _PARTS]
    found += [f"missing part: {part}" for part in wanted if part not in parts]
    if not found and parts != wanted:
        found.append(f"the parts of the page are not once and in this order: {', '.join(wanted)}")
    if [_part(line) for _, line in lines[:3]] != list(_PARTS[:3]):
        found.append("the page does not start with the banner, the kind and the highlights alone")
    by_commit = [] if _FIRST.search(notes) else commit_groups  # the first one is written by hand
    headings, section, heading = [], "", ""
    for number, line in lines:
        if line.startswith("## "):
            section, heading = line, ""
        elif line.startswith("### "):
            heading = line[4:].strip()
            headings.append(heading)
            if section != "## What's Changed":
                found.append(f"line {number}: a heading outside What's Changed: {line}")
        of_commit = heading in by_commit and line.startswith("- ")
        if _INTRODUCTION.search(line) and not of_commit:
            found.append(f"line {number}: a release page never tells what Aquarium is: {line}")
    known = [*_WRITTEN, *commit_groups]
    if headings != [heading for heading in known if heading in headings]:
        found.append(
            f"What's Changed has {', '.join(headings)}, but only these headings exist, each once "
            f"and in this order: {', '.join(known)}"
        )
    return found


def problems(notes: str, commit_groups: list[str]) -> list[str]:
    """What breaks the form, every line without an account or pull request, and every trace."""
    found = form_problems(notes, commit_groups)
    if _FIRST.search(notes):
        commit_groups = []
    section = subsection = ""
    for number, line in _lines(notes):
        if line.startswith("## "):
            section, subsection = line[3:].strip(), ""
        elif line.startswith("### "):
            subsection = line[4:].strip()
        elif not line.startswith("- "):
            continue
        elif section == "What's Changed" and subsection in commit_groups:
            if not _CHANGE.match(line):
                found.append(f"line {number}: names no account or no pull request: {line}")
        elif section == "New Contributors" and not _CONTRIBUTOR.match(line):
            found.append(f"line {number}: names no account or no pull request: {line}")
    return found + [str(trace) for trace in traces.in_text(notes)]


def from_github(tag: str) -> str:
    """The notes of a release on GitHub, from `gh`; a failing or missing `gh` ends the script."""
    try:
        done = subprocess.run(  # noqa: S603 - gh with fixed arguments
            ["gh", "release", "view", tag, "--json", "body", "--jq", ".body"],  # noqa: S607 - gh from PATH
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise SystemExit(f"gh: {error.strerror or error}") from None
    if done.returncode != 0:
        raise SystemExit(f"gh release view {tag}: {done.stderr.strip()}")
    return done.stdout


def main(argv: list[str] | None = None) -> int:
    """Check the notes of a file or of a release on GitHub; name every problem; exit 1 on one."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("notes", nargs="?", type=Path, help="the notes as a file")
    parser.add_argument("--tag", help="the tag of a release on GitHub")
    args = parser.parse_args(argv)
    if args.tag:
        notes = from_github(args.tag)
    elif args.notes:
        try:
            notes = args.notes.read_text(encoding="utf-8")
        except OSError as error:
            raise SystemExit(f"{args.notes}: {error.strerror or error}") from None
    else:
        parser.error("either a notes file or --tag")
    found = problems(notes, groups())
    for problem in found:
        sys.stderr.write(f"release notes: {problem}\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
