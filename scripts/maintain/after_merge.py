#!/usr/bin/env python3
"""After the merge of a pull request: main up to date, the merged branch gone.

It checks first and changes nothing until every check passes:

- the working tree is clean,
- the pull request of the branch is merged by squash and merge (one parent commit on `main`,
  carrying the clickable `(#<n>)` pull request number),
- the squashed commit is in `origin/main` after the fetch,
- the local branch tip, if the local branch still exists, matches the pull request's merged head
  commit (no unmerged local commits; an already-deleted local branch after
  `gh pr merge <n> --squash --delete-branch` is accepted),
- the local `main` has no commit that `origin/main` lacks, so it can move there,
- with --remote, the branch on GitHub holds no commit beyond the merged pull request head.

Then it switches to `main`, moves it to `origin/main` (fast-forward only) and deletes the verified
local branch if it is still there. A branch that is still on GitHub stays there unless --remote
deletes it too; GitHub deletes the head branch of a merged pull request by itself when the
repository is set so (and `gh pr merge <n> --squash --delete-branch` deletes it as well).

Last it names every issue of someone else that the pull request fixed (`Closes #<n>`) and that has
no answer of a maintainer since the merge: it gets a short reply with thanks, what was fixed and
the release it ships with, and is closed.

    python3 scripts/maintain/after_merge.py --pr <n> [--remote]   after gh pr merge --delete-branch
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

SQUASH_PARENTS = 1  # a squash merge leaves one parent on main; a merge commit has two
MAINTAINERS = {"admin", "maintain", "write"}  # the permissions of a maintainer (MAINTAINING.md)


def run(command: list[str]) -> str:
    """The output of a command; a failing or missing command ends the script with its message."""
    try:
        done = subprocess.run(  # noqa: S603 - git and gh with fixed arguments
            command, capture_output=True, text=True, check=False
        )
    except OSError as error:
        raise SystemExit(f"{command[0]}: {error.strerror or error}") from None
    if done.returncode != 0:
        raise SystemExit(f"{' '.join(command)}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip()


def on_github(branch: str, sh: Callable[[list[str]], str]) -> str:
    """The last commit of `branch` on GitHub, exactly that name; "" when it is not there."""
    listed = sh(["git", "ls-remote", "--heads", "origin", f"refs/heads/{branch}"])
    for line in listed.splitlines():
        commit, _, ref = line.partition("\t")
        if ref == f"refs/heads/{branch}":
            return commit
    return ""


def local_tip(branch: str, sh: Callable[[list[str]], str]) -> str:
    """The last commit of local `branch`, exact name match; "" when it is already gone."""
    listed = sh(
        ["git", "for-each-ref", "--format=%(objectname)\t%(refname)", f"refs/heads/{branch}"]
    )
    for line in listed.splitlines():
        commit, _, ref = line.partition("\t")
        if ref == f"refs/heads/{branch}":
            return commit
    return ""


def _in_main(commit: str, sh: Callable[[list[str]], str]) -> bool:
    return sh(["git", "branch", "--remotes", "--contains", commit, "--list", "origin/main"]) != ""


def _invalid_branch(name: str) -> bool:
    return name in ("main", "HEAD", "") or name.startswith("-")


def checks(ref: str, sh: Callable[[list[str]], str], *, remote: bool = False) -> list[str]:
    """What stands against cleaning up after the merge of `ref` (branch or PR number)."""
    if _invalid_branch(ref):
        return [f"name the merged branch or --pr <n>: the current one is '{ref or 'none'}'"]
    if sh(["git", "status", "--porcelain"]):
        return ["the working tree has changes: commit or put them aside first"]
    view = json.loads(
        sh(["gh", "pr", "view", ref, "--json", "state,number,mergeCommit,headRefOid,headRefName"])
    )
    branch = str(view.get("headRefName") or ref)
    if _invalid_branch(branch):
        return [f"pull request #{view['number']} names an invalid head branch '{branch}'"]
    if view["state"] != "MERGED":
        return [
            f"pull request #{view['number']} of {branch} is {view['state'].lower()}, not merged"
        ]
    merge = str((view.get("mergeCommit") or {}).get("oid") or "")
    pr_head = str(view["headRefOid"])
    sh(["git", "fetch", "--prune", "origin"])
    parents = sh(["git", "rev-list", "--parents", "-n", "1", merge]).split()[1:] if merge else []
    found = []
    if len(parents) != SQUASH_PARENTS:
        found.append(f"#{view['number']} was not merged by squash and merge ({merge[:7]})")
    if not merge or not _in_main(merge, sh):
        found.append(f"the squash commit of #{view['number']} ({merge[:7]}) is not in origin/main")
    tip = local_tip(branch, sh)
    if tip and tip != pr_head and not _in_main(tip, sh):
        found.append(
            f"the last commit of {branch} ({tip[:7]}) differs from merged PR head ({pr_head[:7]})"
        )
    ahead = sh(["git", "rev-list", "--count", "origin/main..refs/heads/main"])
    if ahead not in ("", "0"):
        found.append(f"main has {ahead} commit(s) that origin/main lacks: it cannot move there")
    remote_tip = on_github(branch, sh) if remote else ""
    if remote_tip and remote_tip != pr_head and not _in_main(remote_tip, sh):
        found.append(
            f"{branch} on GitHub ({remote_tip[:7]}) differs from merged PR head "
            f"({pr_head[:7]}): it stays there"
        )
    return found


CLOSED_BY = (
    "query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name)"
    "{nameWithOwner pullRequest(number:$number){closingIssuesReferences(first:50)"
    "{nodes{number repository{nameWithOwner}}}}}}"
)
# Only the issues of this repository: `Closes other/repo#7` names an issue somewhere else.
OWN_ISSUES = (
    ".data.repository as $repo | $repo.pullRequest.closingIssuesReferences.nodes[]"
    " | select(.repository.nameWithOwner == $repo.nameWithOwner) | .number"
)
# Every comment, page by page, one line each: when it was written and by whom (a deleted account
# has no user).
COMMENTS = '.[] | [.created_at, (.user.login // "")] | @tsv'


def replies_due(ref: str, sh: Callable[[list[str]], str]) -> list[str]:
    """The issues of other people the merged pull request fixed that still wait for their reply.

    Someone else is anyone without write access: the rights on GitHub decide (MAINTAINING.md).
    """
    view = json.loads(sh(["gh", "pr", "view", ref, "--json", "number,mergedAt"]))
    rights: dict[str, bool] = {}

    def maintainer(login: str) -> bool:
        if not login:  # a deleted account
            return False
        if login not in rights:
            permission = sh(
                [
                    "gh",
                    "api",
                    f"repos/{{owner}}/{{repo}}/collaborators/{login}/permission",
                    "--jq",
                    ".permission",
                ]
            )
            rights[login] = permission in MAINTAINERS
        return rights[login]

    closed = sh(
        [
            "gh",
            "api",
            "graphql",
            "-F",
            "owner={owner}",
            "-F",
            "name={repo}",
            "-F",
            f"number={view['number']}",
            "-f",
            f"query={CLOSED_BY}",
            "--jq",
            OWN_ISSUES,
        ]
    )
    due = []
    for number in closed.split():
        issue = json.loads(sh(["gh", "api", f"repos/{{owner}}/{{repo}}/issues/{number}"]))
        author = (issue.get("user") or {}).get("login") or ""
        if maintainer(author):
            continue
        comments = sh(
            [
                "gh",
                "api",
                "--paginate",
                f"repos/{{owner}}/{{repo}}/issues/{number}/comments?per_page=100",
                "--jq",
                COMMENTS,
            ]
        )
        written = (line.partition("\t") for line in comments.splitlines())
        if any(at >= view["mergedAt"] and maintainer(login) for at, _, login in written):
            continue
        close = ", then close it" if issue["state"] == "open" else ""
        due.append(
            f"issue #{number} of @{author or 'ghost'} is fixed by #{view['number']}: thank them,"
            f" say what was fixed and the release it ships with{close} (MAINTAINING.md)"
        )
    return due


def clean_up(branch: str, remote: bool, sh: Callable[[list[str]], str]) -> list[str]:
    """Bring main up to date and delete the merged branch; what was done, line by line."""
    sh(["git", "switch", "--quiet", "main"])
    sh(["git", "merge", "--ff-only", "--quiet", "origin/main"])
    head, upstream = sh(["git", "rev-parse", "HEAD"]), sh(["git", "rev-parse", "origin/main"])
    if head != upstream:
        raise SystemExit(f"main is at {head[:7]}, origin/main at {upstream[:7]}: not moved")
    done = [f"main at {head[:7]}, the same as origin/main"]
    # `checks()` verified that the branch tip (if still present) equals the squashed PR's head and
    # the squash commit is in `origin/main`; `git branch -d` does not treat squashes as ancestors.
    if local_tip(branch, sh):
        sh(["git", "branch", "-D", "--", branch])
        done.append(f"local branch {branch} deleted")
    else:
        done.append(f"local branch {branch} already deleted")
    still = on_github(branch, sh)
    if still and remote:
        sh(["git", "push", "--quiet", "--delete", "origin", f"refs/heads/{branch}"])
        done.append(f"branch {branch} deleted on GitHub")
    elif still:
        done.append(f"branch {branch} is still on GitHub; --remote deletes it")
    return done


def _resolve_target(args: argparse.Namespace, sh: Callable[[list[str]], str]) -> str:
    if args.branch and args.pr is not None:
        raise SystemExit("after merge: give either a branch name or --pr, not both")
    if args.pr is not None:
        if args.pr <= 0:
            raise SystemExit("after merge: --pr must be a positive pull request number")
        return str(args.pr)
    return str(args.branch or sh(["git", "branch", "--show-current"]))


def main(argv: list[str] | None = None) -> int:
    """Check, then clean up; name what stands against it or what was done."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("branch", nargs="?", help="the merged branch; the current one by default")
    parser.add_argument(
        "--pr",
        type=int,
        default=None,
        help="the merged pull request number (works even after gh pr merge --delete-branch)",
    )
    parser.add_argument("--remote", action="store_true", help="also delete it on GitHub")
    args = parser.parse_args(argv)
    ref = _resolve_target(args, run)
    found = checks(ref, run, remote=args.remote)
    for problem in found:
        sys.stderr.write(f"after merge: {problem}\n")
    if found:
        return 1
    due = replies_due(ref, run)
    branch = (
        str(json.loads(run(["gh", "pr", "view", ref, "--json", "headRefName"]))["headRefName"])
        if args.pr is not None
        else ref
    )
    sys.stdout.write("\n".join(clean_up(branch, args.remote, run)) + "\n")
    for reply in due:
        sys.stdout.write(f"reply due: {reply}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
