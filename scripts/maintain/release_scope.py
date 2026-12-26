#!/usr/bin/env python3
"""The first step of a release: what it would hold, and what is still open.

It changes nothing but the remote branches and tags it fetches, and prints, the same way every
time:

- the pull requests merged on `main` since the last release tag (`vX.Y.Z`, no pre-release), by
  the type of their title (squash and merge makes one commit of each),
- whether the code of Aquarium Core changed since then: its files of config/build/blocks.toml,
  without what `scripts/update_standards apply` brings to a project itself,
- every open issue with its labels.

The owner then decides which open issues are done before the release.

    python3 scripts/maintain/release_scope.py

The way of a release: maintaining/release.md.

Python 3.11 or newer, the standard library only; `git` and `gh` signed in.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]  # scripts/: the shared modules

import commit_message  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "config/build/blocks.toml"
# What an update of the standards brings itself, as in scripts/standards_release.py (a test keeps
# both equal).
UPDATED_ALONE = (".agents/", ".claude/skills/", "chat/", "AGENTS.md")
OTHER = "other"
_RELEASE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
_TYPE = re.compile(rf"^({'|'.join(commit_message.TYPES)})(?:\([^)]*\))?!?: ")
_PULL = re.compile(r"\(#\d+\)$")


def run(command: list[str]) -> str:
    """The output of a command; a failing or missing command ends the script with its message."""
    try:
        done = subprocess.run(  # noqa: S603 - git and gh with fixed arguments
            command, cwd=ROOT, capture_output=True, text=True, check=False
        )
    except OSError as error:
        raise SystemExit(f"{command[0]}: {error.strerror or error}") from None
    if done.returncode != 0:
        raise SystemExit(f"{' '.join(command)}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip()


def last_release(sh: Callable[[list[str]], str]) -> str:
    """The newest release tag on `main`; a pre-release is none."""
    tags = sh(["git", "tag", "--list", "v*", "--merged", "origin/main"]).splitlines()
    releases = [found for found in map(_RELEASE.match, tags) if found]
    if not releases:
        raise SystemExit("release scope: no release tag vX.Y.Z on origin/main")
    return max(releases, key=lambda found: tuple(map(int, found.groups()))).group()


def by_type(subjects: list[str]) -> dict[str, list[str]]:
    """The subjects by their type, in the order of the types (GIT-08); no type goes last."""
    groups: dict[str, list[str]] = {kind: [] for kind in (*commit_message.TYPES, OTHER)}
    for subject in subjects:
        found = _TYPE.match(subject)
        groups[found.group(1) if found else OTHER].append(subject)
    return {kind: listed for kind, listed in groups.items() if listed}


def core_paths(blocks: str) -> list[str]:
    """The files of Aquarium Core in the text of blocks.toml, as pathspecs.

    They are those of core, the building blocks, the UI languages, the parts and the variants.
    """
    manifest = tomllib.loads(blocks)
    owners = [manifest["core"]]
    for kind in ("block", "language", "part", "variant"):
        owners += manifest.get(kind, {}).values()
    globs = [f":(glob){glob}" for owner in owners for glob in owner.get("files", [])]
    return globs + [f":(exclude){path}" for path in UPDATED_ALONE]


def scope(sh: Callable[[list[str]], str]) -> list[str]:
    """What the release would hold and every open issue, line by line."""
    sh(["git", "fetch", "--quiet", "origin"])
    release = last_release(sh)
    since = f"{release}..origin/main"
    subjects = sh(["git", "log", "--first-parent", "--format=%s", since]).splitlines()
    pulls = sum(1 for subject in subjects if _PULL.search(subject))
    others = len(subjects) - pulls  # a commit without the number of a pull request
    merged = _count(pulls, "pull request") + (f", {_count(others, 'other commit')}" * bool(others))
    lines = [f"Merged on main since {release}: {merged}"]
    for kind, listed in by_type(subjects).items():
        lines += [f"  {kind} ({len(listed)})", *(f"    {subject}" for subject in listed)]
    # From origin/main too: the checkout may be another branch or behind.
    paths = core_paths(sh(["git", "show", f"origin/main:{MANIFEST}"]))
    core = sh(["git", "diff", "--name-only", since, "--", *paths]).splitlines()
    changed = f"changed ({_count(len(core), 'file')})" if core else "unchanged"
    lines.append(f"Code of Aquarium Core: {changed}")
    asked = ["gh", "issue", "list", "--state", "open", "--limit", "1000"]
    issues = json.loads(sh([*asked, "--json", "number,title,labels"]))
    lines.append(f"Open issues: {len(issues)}")
    for issue in sorted(issues, key=lambda issue: int(issue["number"])):
        labels = ", ".join(sorted(label["name"] for label in issue["labels"])) or "no label"
        lines.append(f"  #{issue['number']} {issue['title']} [{labels}]")
    return lines


def _count(number: int, what: str) -> str:
    return f"{number} {what}{'' if number == 1 else 's'}"


def main(argv: list[str] | None = None) -> int:
    """Print the scope."""
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    sys.stdout.write("\n".join(scope(run)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
