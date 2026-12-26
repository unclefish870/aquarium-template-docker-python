#!/usr/bin/env python3
"""The lock before a push: what goes to Aquarium's repository was green here first.

MAINTAINING.md allows a push only after the fast gates and the tests of what changed were green
here; everything else runs on GitHub. The `pre-push` hook runs this check for every ref of a push,
and guard_command.py runs it before a command that starts a run without a push.

It refuses:

- a branch whose tree is neither the one `check_push.py ready` last found green nor the one
  `scripts/gates check`, `verify` or `full` did (`.git/aquarium/push-green` and `green`);
- a release branch without the proof of release_proof.py for exactly this tree;
- `main`, always: it only takes the squash merge of a pull request;
- a tag that is not `vX.Y.Z` or `vX.Y.Z-rc.N`, or whose commit is not on `main` with a green run
  there; and the deletion of a tag, which goes through `gh` and the maintainer's yes;
- a push that starts tests while a run is going on GitHub.

It lets through the deletion of a branch, the files staged under `refs/toolchain/`, and
unfinished work: a commit whose body has a line that begins with `Unfinished:`, on a branch
without an open pull request that is no release branch. Such a push starts no tests.

When GitHub does not answer or something is unclear, it refuses. A push to another repository
than Aquarium's own (a fork, a copy on a disk) is not its business. A lock is never bypassed; one
that is wrong is fixed by a pull request.

    python3 scripts/maintain/check_push.py ready [TEST ...]    the fast gates and these tests
    python3 scripts/maintain/check_push.py push ADDRESS    the hook: Git's lines on stdin
    python3 scripts/maintain/check_push.py run [BRANCH]    before a pull request, a run by hand

Python 3.9 or newer, the standard library only; `gh` signed in.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]  # scripts/: the shared modules

from maintain import session_start  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SECONDS = 20  # the most one call of git or gh takes
NO_TESTS = 5  # how pytest ends when it found none
RELEASE = re.compile(r"release-(\d+\.\d+\.\d+(?:-rc\.[1-9]\d*)?)")
RELEASE_BRANCH = re.compile(r"release-\d")  # with any mistake in its version too
TAG = re.compile(r"v\d+\.\d+\.\d+(?:-rc\.[1-9]\d*)?")
UNFINISHED = re.compile(r"^Unfinished:", re.MULTILINE)
GOING = frozenset({"in_progress", "queued", "waiting", "pending", "requested"})
_NOTHING = re.compile(r"0+")  # the object of a ref that is deleted or not there yet


class RefusedError(Exception):
    """Why something does not go out, and what brings it there."""


def output(*command: str) -> str:
    """What git or gh answers, in this repository; anything else than a clean answer refuses."""
    # A hook inherits GIT_DIR and the like from the push; they would lead Git somewhere else.
    clean = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    shown = " ".join(command[:3])
    try:
        done = subprocess.run(  # noqa: S603 - git and gh, a list without shell
            command,
            cwd=ROOT,
            env=clean,
            capture_output=True,
            text=True,
            timeout=SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RefusedError(f"`{shown}` did not answer ({error}); try again when it does") from None
    if done.returncode != 0:
        raise RefusedError(f"`{shown}` failed: {done.stderr.strip()[:300]}")
    return done.stdout.strip()


def recorded(name: str) -> str:
    """The tree `.git/aquarium/<name>` holds, or "" without one."""
    path = Path(
        output("git", "rev-parse", "--path-format=absolute", "--git-path", f"aquarium/{name}")
    )
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def is_template(address: str) -> bool:
    """Whether `address` is Aquarium's own repository, under any name of the host (SSH alias)."""
    own = session_start.own_template().lower()
    parts = re.split(r"[/:]", address.strip().rstrip("/").lower())
    named = "/".join(parts[-2:])
    return bool(own) and (named[: -len(".git")] if named.endswith(".git") else named) == own


def _tests(event: str, branch: str) -> bool:
    """Whether a run tests something, by what started it.

    A push to a branch only plans in the template and ends after seconds; the tests come with its
    pull request. `dynamic` are GitHub's own runs (CodeQL, Dependabot).
    """
    if event == "push":
        return branch == "main" or bool(TAG.fullmatch(branch))
    return event != "dynamic"


def no_run_going(repository: str) -> None:
    """Refuses while tests run on GitHub: a second run beside them costs the account."""
    fields = "status,workflowName,headBranch,event"
    listed = output("gh", "run", "list", "-R", repository, "--limit", "100", "--json", fields)
    going = [
        f"{run['workflowName']} on {run['headBranch']}"
        for run in json.loads(listed)
        if run["status"] in GOING and _tests(run["event"], run["headBranch"])
    ]
    if going:
        raise RefusedError(
            f"a run is going on GitHub ({', '.join(going)}); wait for its end, never cancel it"
        )


def has_open_pull_request(repository: str, branch: str) -> bool:
    """Whether `branch` has an open pull request, so that a push to it starts the tests."""
    query = ("--head", branch, "--state", "open", "--json", "number")
    return bool(json.loads(output("gh", "pr", "list", "-R", repository, *query)))


def green_here(branch: str, commit: str) -> None:
    """Refuses a state that was not green on this computer; a release needs its proof too."""
    tree = output("git", "rev-parse", f"{commit}^{{tree}}")
    if tree not in (recorded("push-green"), recorded("green")):
        raise RefusedError(
            f"{branch} ({commit[:8]}) was not green here. Commit everything that belongs to it, "
            "then run `python3 scripts/maintain/check_push.py ready TEST ...` with the test files "
            "of what changed"
        )
    if RELEASE_BRANCH.match(branch) and recorded("release-green") != tree:
        named = RELEASE.fullmatch(branch)
        version = named.group(1) if named else "X.Y.Z"
        raise RefusedError(
            f"{branch} ({commit[:8]}) has no proof of its release. Run `python3 "
            f"scripts/maintain/release_proof.py {version} [PROJECT]` with its test project"
        )


def check_branch(repository: str, branch: str, commit: str) -> str:
    """Refuses a push of `commit` to `branch`, or says why unfinished work goes through."""
    if branch == "main":
        raise RefusedError("main takes no push, only the squash merge of a pull request")
    unfinished = not RELEASE_BRANCH.match(branch) and UNFINISHED.search(
        output("git", "log", "-1", "--format=%b", commit)
    )
    if unfinished and not has_open_pull_request(repository, branch):
        return f"unfinished work on {branch}, without a pull request: it starts no tests"
    green_here(branch, commit)
    if has_open_pull_request(repository, branch):
        no_run_going(repository)
    return ""


def check_tag(repository: str, tag: str, commit: str) -> None:
    """Refuses a tag that is no release or stands on a commit without a green run on `main`."""
    if not TAG.fullmatch(tag):
        raise RefusedError(f"the tag {tag} has not the form vX.Y.Z or vX.Y.Z-rc.N")
    commit = output("git", "rev-parse", f"{commit}^{{commit}}")
    if output("git", "branch", "--remotes", "--contains", commit, "--list", "origin/main") == "":
        raise RefusedError(f"{tag} ({commit[:8]}) is not on origin/main; `git fetch origin` first")
    where = ("--commit", commit, "--branch", "main", "--workflow", "ci.yml")
    listed = output("gh", "run", "list", "-R", repository, *where, "--json", "conclusion,event")
    if not any(
        run["event"] == "push" and run["conclusion"] == "success" for run in json.loads(listed)
    ):
        raise RefusedError(f"the run on main for {commit[:8]}, the commit of {tag}, is not green")
    no_run_going(repository)


def check_ref(repository: str, ref: str, commit: str) -> str:
    """Refuses one ref of a push, or gives what to say about it."""
    deleted = bool(_NOTHING.fullmatch(commit))
    if ref.startswith("refs/toolchain/"):  # files staged for the CI: no run, no branch
        return ""
    if ref.startswith("refs/heads/"):
        branch = ref[len("refs/heads/") :]
        if deleted and branch != "main":
            return ""
        return check_branch(repository, branch, commit)
    if ref.startswith("refs/tags/"):
        tag = ref[len("refs/tags/") :]
        if deleted:
            raise RefusedError(
                f"the tag {tag} is deleted only with the maintainer's yes, through `gh release "
                "delete --cleanup-tag`"
            )
        check_tag(repository, tag, commit)
        return ""
    raise RefusedError(f"{ref} is neither a branch nor a tag nor a staged file")


def check_push(address: str, lines: str) -> list[str]:
    """Checks the lines Git gives a `pre-push` hook: local ref and object, remote ref and object."""
    if not is_template(address):
        return []
    repository = session_start.own_template()
    said = []
    for line in filter(None, lines.splitlines()):
        fields = line.split()
        if len(fields) != 4:  # noqa: PLR2004 - what githooks(5) promises
            raise RefusedError(f"Git gave a line this check does not know: {line!r}")
        said.append(check_ref(repository, fields[2], fields[1]))
    return [text for text in said if text]


def check_run(branch: str = "") -> None:
    """Refuses a new pull request or a run by hand for `branch`, the current one without a name.

    GitHub tests what it has: the state of the branch there, or the one here that `gh` pushes.
    `main` may be tested by hand again when exactly its state is green here.
    """
    if not is_template(output("git", "remote", "get-url", "origin")):
        return
    branch = branch or output("git", "branch", "--show-current")
    if not branch:
        raise RefusedError("no branch is checked out")
    on_github = output("git", "ls-remote", "origin", f"refs/heads/{branch}")
    here = output("git", "for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}")
    commit = on_github.split()[0] if on_github else here
    if not commit:
        raise RefusedError(f"there is no branch {branch}")
    if here and here != commit and branch != "main":
        raise RefusedError(f"{branch} differs from its state on GitHub: push it first")
    green_here(branch, commit)
    no_run_going(session_start.own_template())


def ready(tests: list[str]) -> None:
    """Runs the fast gates and the given tests on what is committed, and records it as green."""
    if output("git", "status", "--porcelain"):
        raise RefusedError("something is not committed; commit everything that belongs to it")
    tree = output("git", "rev-parse", "HEAD^{tree}")
    commands = [["scripts/gates", "fast"]]
    if tests:  # those that need the machine for themselves come after the others
        for how in (("-n", "auto", "-m", "not serial"), ("-m", "serial")):
            commands.append(["scripts/dev", "pytest", "-q", *how, *tests])
    ended = []
    for command in commands:
        ended.append(subprocess.run(command, cwd=ROOT, check=False).returncode)  # noqa: S603 - this repository's checks
        if ended[-1] not in ((0,) if len(ended) == 1 else (0, NO_TESTS)):
            raise RefusedError(f"`{' '.join(command)}` is not green")
    if tests and 0 not in ended[1:]:
        raise RefusedError(f"there is no test in {' '.join(tests)}")
    if output("git", "status", "--porcelain") or output("git", "rev-parse", "HEAD^{tree}") != tree:
        raise RefusedError("the files changed during the checks; commit them and run it again")
    where = ("rev-parse", "--path-format=absolute", "--git-path", "aquarium/push-green")
    path = Path(output("git", *where))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{tree}\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    """Checks a push or a run, or gets a branch ready; 1 with the reason when it is refused."""
    try:
        if len(argv) == 2 and argv[0] == "push":  # noqa: PLR2004 - the command and its argument
            for text in check_push(argv[1], sys.stdin.read()):
                sys.stderr.write(f"push check: {text}\n")
        elif argv and argv[0] == "run" and len(argv) <= 2:  # noqa: PLR2004
            check_run(*argv[1:])
        elif argv and argv[0] == "ready":
            ready(argv[1:])
        else:
            sys.stderr.write(
                "usage: check_push.py ready [TEST ...] | push ADDRESS | run [BRANCH]\n"
            )
            return 2
    except RefusedError as reason:
        sys.stderr.write(f"push check: refused: {reason}.\n")
    except (ValueError, KeyError, TypeError, OSError) as error:
        sys.stderr.write(f"push check: refused: GitHub or Git gave no clear answer ({error!r}).\n")
    else:
        return 0
    sys.stderr.write("push check: never bypass it (MAINTAINING.md, Locks).\n")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
