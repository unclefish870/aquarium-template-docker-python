#!/usr/bin/env python3
"""After the merge of a pull request: main up to date, the merged branch gone.

It checks first and changes nothing until every check passes:

- the working tree is clean,
- the pull request of the branch is merged, by a merge commit (two parents; never a squash or a
  rebase, which would lose the commits of the steps),
- the branch's last commit is in `origin/main` after the fetch.

Then it switches to `main`, moves it to `origin/main` (fast-forward only) and deletes the local
branch with `git branch -d`, which refuses a branch that is not merged. A branch that is still on
GitHub stays there unless --remote deletes it too; GitHub deletes the head branch of a merged
pull request by itself when the repository is set so.

    python3 scripts/maintain/after_merge.py [BRANCH] [--remote]   the current branch by default

The way of a piece of work to its merge: MAINTAINING.md.

Python 3.9 or newer, the standard library only; `git` and `gh` signed in.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable

MERGE_PARENTS = 2  # a merge commit; a squash or a rebase leaves one


def run(command: list[str]) -> str:
    """The output of a command; a failing command ends the script with its message."""
    done = subprocess.run(  # noqa: S603 - git and gh with fixed arguments
        command, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        raise SystemExit(f"{' '.join(command)}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip()


def checks(branch: str, sh: Callable[[list[str]], str]) -> list[str]:
    """What stands against cleaning up after the merge of `branch`; empty when nothing does."""
    if branch in ("main", "HEAD", ""):
        return [f"name the merged branch: the current one is '{branch or 'none'}'"]
    if sh(["git", "status", "--porcelain"]):
        return ["the working tree has changes: commit or put them aside first"]
    view = json.loads(sh(["gh", "pr", "view", branch, "--json", "state,number,mergeCommit"]))
    if view["state"] != "MERGED":
        return [
            f"pull request #{view['number']} of {branch} is {view['state'].lower()}, not merged"
        ]
    merge = view["mergeCommit"]["oid"]
    sh(["git", "fetch", "--prune", "origin"])
    parents = sh(["git", "rev-list", "--parents", "-n", "1", merge]).split()[1:]
    found = []
    if len(parents) != MERGE_PARENTS:
        found.append(f"#{view['number']} was not merged by a merge commit ({merge[:7]})")
    tip = sh(["git", "rev-parse", f"refs/heads/{branch}"])
    if sh(["git", "branch", "--remotes", "--contains", tip, "--list", "origin/main"]) == "":
        found.append(f"the last commit of {branch} ({tip[:7]}) is not in origin/main")
    return found


def clean_up(branch: str, remote: bool, sh: Callable[[list[str]], str]) -> list[str]:
    """Bring main up to date and delete the merged branch; what was done, line by line."""
    sh(["git", "switch", "--quiet", "main"])
    sh(["git", "merge", "--ff-only", "--quiet", "origin/main"])
    done = [f"main at {sh(['git', 'rev-parse', '--short', 'HEAD'])}, the same as origin/main"]
    sh(["git", "branch", "-d", branch])
    done.append(f"local branch {branch} deleted")
    on_github = sh(["git", "ls-remote", "--heads", "origin", branch])
    if on_github and remote:
        sh(["git", "push", "--quiet", "origin", "--delete", branch])
        done.append(f"branch {branch} deleted on GitHub")
    elif on_github:
        done.append(f"branch {branch} is still on GitHub; --remote deletes it")
    return done


def main(argv: list[str] | None = None) -> int:
    """Check, then clean up; name what stands against it or what was done."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("branch", nargs="?", help="the merged branch; the current one by default")
    parser.add_argument("--remote", action="store_true", help="also delete it on GitHub")
    args = parser.parse_args(argv)
    branch = args.branch or run(["git", "branch", "--show-current"])
    found = checks(branch, run)
    for problem in found:
        sys.stderr.write(f"after merge: {problem}\n")
    if found:
        return 1
    sys.stdout.write("\n".join(clean_up(branch, args.remote, run)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
