#!/usr/bin/env python3
"""The notes of a release of Aquarium, before they go on the release page.

`scripts/standards_release.py notes` writes them where `gh` is signed in, never in the dev
container: there it falls back to Git names and short hashes without a word. This check finds that.

- Under "What's Changed", every line of a group of commits (the groups of cliff.toml, and Other)
  names its account and its pull request: `- <change> by @<account> in [#<n>](<link>)`. The
  sections written by hand, such as Code changes and Migration, are free, and so is every section
  of the first release, which has no commits to group yet.
- Under "New Contributors", every line names the account and the pull request. An account may be
  a bot of GitHub (`@dependabot[bot]`).
- The notes have their kind and the section "What's Changed": an empty file is no release.
- The notes leave no trace (scripts/maintain/traces.py).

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
_FIRST = re.compile(r"^\*\*Release kind:\*\* `first`", re.MULTILINE)
_ACCOUNT = r"@[\w-]+(?:\[bot\])?"  # an account, or a bot of GitHub such as @dependabot[bot]
_PULL = r"\[#\d+\]\(https://github\.com/[^)]+/pull/\d+\)"
_CHANGE = re.compile(rf"^- .+ by {_ACCOUNT} in {_PULL}$")
_CONTRIBUTOR = re.compile(rf"^- {_ACCOUNT} made their first contribution in {_PULL}$")
_KIND = re.compile(r"^\*\*Release kind:\*\* `[a-z-]+`", re.MULTILINE)
_CHANGES = re.compile(r"^## What's Changed$", re.MULTILINE)


def groups(cliff: Path = ROOT / "cliff.toml") -> set[str]:
    """The groups of commits git-cliff writes, and Other for the rest."""
    return set(_GROUP.findall(cliff.read_text(encoding="utf-8"))) | {"Other"}


def problems(notes: str, commit_groups: set[str]) -> list[str]:
    """Every line that names no account or no pull request, a missing part, and every trace."""
    found = []
    if not _KIND.search(notes) or not _CHANGES.search(notes):
        found.append("the notes have no '**Release kind:**' or no '## What's Changed'")
    if _FIRST.search(notes):
        commit_groups = set()
    section = subsection = ""
    for number, line in enumerate(notes.splitlines(), 1):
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
