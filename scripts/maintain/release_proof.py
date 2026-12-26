#!/usr/bin/env python3
"""The proof for a release branch: what is checked before its push was green, on exactly this tree.

The pull request of a release starts the long run on GitHub, so `check_push.py` lets a release
branch out only with this proof. It is written to `.git/aquarium/release-green` when all of this
holds for the branch `release-VERSION`, with everything committed:

- one test project, updated from the last release to this version, with everything committed and
  green with a whole `scripts/gates full` after the last change of the branch that is not only
  text (`*.md`). A release whose files are those of its candidate, but for the version and texts,
  needs none: the candidate had it;
- the attachments rehearsed (`scripts/update_toolchain release vVERSION`, without `--confirm`)
  after that change too, all of them there and every checksum right;
- `standards_release.py check` and `check_push.py ready`, which this tool runs itself, are green.

    python3 scripts/maintain/release_proof.py VERSION [PROJECT]

A new commit on the branch needs a new proof. What comes before a release: maintaining/release.md.

Runs on the host, with Docker, Git and `gh`; Python 3.13 or newer, which
`scripts/standards_release.py` needs.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]  # scripts/: the shared modules

from maintain import probe_project, release_scope  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TARGETS = "config/build/targets.toml"
ATTACHMENTS = (
    "toolchain-x86-64.tar",
    "toolchain-arm64.tar",
    "sources.tar",
    "sbom.tar.zst",
    "toolchain.json",
)
_VERSION = re.compile(r"\d+\.\d+\.\d+(?:-rc\.[1-9]\d*)?")


class MissingError(Exception):
    """What the proof still needs."""


def git(folder: Path, *args: str) -> str:
    """What Git answers in `folder`; a failure is a missing part of the proof."""
    done = subprocess.run(  # noqa: S603 - git with fixed arguments
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=folder,
        env=probe_project._environment(),
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise MissingError(f"git {args[0]} in {folder}: {done.stderr.strip()[:300]}")
    return done.stdout.strip()


def _standards(targets: str) -> str:
    return str(tomllib.loads(targets).get("standards", {}).get("version", ""))


def last_change(root: Path) -> int:
    """When the branch last changed something else than text, in seconds; 0 when it never did."""
    others = ("--", ".", ":(exclude)*.md")
    return int(git(root, "log", "-1", "--format=%ct", "origin/main..HEAD", *others) or 0)


def first_version(project: Path) -> str:
    """The version of Aquarium the project began with."""
    commits = git(project, "log", "--reverse", "--format=%H", "--", TARGETS).splitlines()
    return _standards(git(project, "show", f"{commits[0]}:{TARGETS}")) if commits else ""


def check_project(project: Path, version: str, since: int) -> str:
    """The version a test project began with, once everything the proof asks of it holds."""
    if git(project, "status", "--porcelain"):
        raise MissingError(f"{project} has files that are not committed")
    has = _standards((project / TARGETS).read_text(encoding="utf-8"))
    if has != version:
        raise MissingError(f"{project} has Aquarium {has or 'without a version'}, not {version}")
    path = git(project, "rev-parse", "--path-format=absolute", "--git-path", "aquarium/full-green")
    green = Path(path)
    tree = git(project, "rev-parse", "HEAD^{tree}")
    if not green.is_file() or green.read_text(encoding="utf-8").strip() != tree:
        raise MissingError(f"{project} was not green with a whole `scripts/gates full`")
    if green.stat().st_mtime < since:
        raise MissingError(f"{project} was tested before the last change of the release branch")
    return first_version(project)


def same_as_candidate(root: Path, version: str) -> bool:
    """Whether a release differs from its last candidate only by its version and by texts."""
    tags = git(root, "tag", "--list", f"v{version}-rc.*", "--merged", "origin/main").splitlines()
    if not tags:
        return False
    tag = max(tags, key=lambda name: int(name.rpartition(".")[2]))
    candidate = tag.removeprefix("v")
    others = ("--", ".", ":(exclude)*.md", ":(exclude)*SHA256SUMS")
    for line in git(root, "diff", "--no-renames", "--raw", tag, "HEAD", *others).splitlines():
        fields, _, path = line.partition("\t")
        old_mode, new_mode, _, _, status = fields.removeprefix(":").split()
        if status != "M" or old_mode != new_mode:
            return False
        try:
            before = git(root, "show", f"{tag}:{path}")
        except UnicodeDecodeError:  # a picture or the like
            return False
        for written in (candidate, candidate.replace("-rc.", "rc")):  # the second as in pyproject
            before = before.replace(written, version)
        if before != git(root, "show", f"HEAD:{path}"):
            return False
    return True


def check_updated(root: Path, project: Path | None, version: str, since: int) -> None:
    """Refuses a release without the one test project it needs."""
    if project is None:
        if same_as_candidate(root, version):
            return
        raise MissingError("the test project that was updated from the last release")
    if Path(git(project, "rev-parse", "--show-toplevel")) == root:
        raise MissingError("the test project lies beside this repository, it is not this one")
    began = check_project(project, version, since)
    try:
        last = release_scope.last_release(lambda command: git(root, *command[1:]))
    except SystemExit as reason:
        raise MissingError(str(reason)) from None
    if began != last.removeprefix("v"):
        raise MissingError(f"{project} was not updated from the last release, {last[1:]}")


def check_attachments(folder: Path, version: str, since: int) -> None:
    """Refuses attachments that are missing, older than the branch or not what the list says."""
    sums = folder / "SHA256SUMS"
    if not sums.is_file():
        raise MissingError(f"no attachments: `scripts/update_toolchain release v{version}` first")
    if sums.stat().st_mtime < since:
        raise MissingError("the attachments are older than the last change of the release branch")
    listed = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        checksum, _, name = line.partition("  ")
        listed[name] = checksum
    wanted = {f"aquarium-v{version}-{name}" for name in ATTACHMENTS}
    if set(listed) != wanted:
        raise MissingError(f"SHA256SUMS does not name the attachments {', '.join(sorted(wanted))}")
    for name, checksum in listed.items():
        path = folder / name
        if not path.is_file():
            raise MissingError(f"the attachment {name} is not there")
        with path.open("rb") as content:
            if hashlib.file_digest(content, "sha256").hexdigest() != checksum:
                raise MissingError(f"the checksum of the attachment {name} is wrong")


def run_checks(root: Path, version: str) -> None:
    """Runs the checks of the release branch itself; the first red one ends it."""
    for command in (
        [sys.executable, "scripts/standards_release.py", "check", "--version", version],
        [sys.executable, "scripts/maintain/check_push.py", "ready"],
    ):
        _say(f"== {' '.join(command)}")
        if subprocess.run(command, cwd=root, check=False).returncode != 0:  # noqa: S603 - this repository's checks
            raise MissingError(f"`{' '.join(command)}` is not green")


def prove(root: Path, version: str, project: Path | None) -> None:
    """Checks everything and records the tree of the release branch."""
    record = Path(
        git(root, "rev-parse", "--path-format=absolute", "--git-path", "aquarium/release-green")
    )
    record.unlink(missing_ok=True)  # a proof that fails leaves no older one behind
    if not _VERSION.fullmatch(version):
        raise MissingError(f"{version} is no version X.Y.Z or X.Y.Z-rc.N")
    if git(root, "branch", "--show-current") != f"release-{version}":
        raise MissingError(f"the branch release-{version} is not checked out")
    if git(root, "status", "--porcelain"):
        raise MissingError("the release branch has files that are not committed")
    tree = git(root, "rev-parse", "HEAD^{tree}")
    since = last_change(root)
    check_updated(root, project, version, since)
    check_attachments(root / "toolchain" / ".release" / f"v{version}", version, since)
    run_checks(root, version)
    if git(root, "status", "--porcelain") or git(root, "rev-parse", "HEAD^{tree}") != tree:
        raise MissingError("the release branch changed during the checks")
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(f"{tree}\n", encoding="utf-8")


def _say(text: str) -> None:
    sys.stdout.write(f"{text}\n")
    sys.stdout.flush()


def main(argv: list[str] | None = None) -> int:
    """Prove a release branch; name what is missing and exit 1 without the proof."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version", help="the version of the release branch, X.Y.Z or X.Y.Z-rc.N")
    parser.add_argument("project", nargs="?", type=Path, help="the folder of its test project")
    args = parser.parse_args(argv)
    version = args.version.removeprefix("v")
    try:
        prove(ROOT, version, args.project)
    except (MissingError, OSError, ValueError) as reason:
        sys.stderr.write(f"release proof: missing: {reason}\n")
        return 1
    _say(f"release proof: v{version} has everything it needs; its branch may be pushed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
