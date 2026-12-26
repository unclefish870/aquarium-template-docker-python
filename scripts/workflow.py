#!/usr/bin/env python3
"""The steps of the GitHub workflows, as one script that runs the same on a computer (REL-06).

A workflow file only calls this script: every step of more than two lines is a command here, so a
failure of the CI is reproduced and fixed locally, with the variables the step sets. It runs on the
runner itself, outside the dev container, with Python's standard library only.

    plan       the plan of `ci.yml`: what runs, in which parts, on which architectures (stdout)
    status     whether the required `CI status` is green, from the results of the jobs
    disk [WHO] frees a GitHub-hosted runner's disk when it is short, refuses less than 12 GiB
    images     the names of the dev and the app image (GITHUB_OUTPUT)
    green      records the merge-base as the green tree of `scripts/gates check`
    core-green records the last green run on main as Aquarium Core's green state (QUA-14)
    check      runs one part of `scripts/gates check`
    mutation   runs mutation testing: the template's shards or a project's changed files (QUA-11)
    logs DIR   gathers what a failed job leaves behind: containers, the system, the failed tests
    terminal   opens a terminal on the runner for the one who started the run by hand (tmate)

and of `release.yml` (REL-07, REL-08), which runs this script of its own commit, not the tag's, so
that an older tag is released by the steps of the workflow that releases it:

    release-plan   checks the tag and the versions, and plans the release (stdout)
    release-notes  writes the release notes of the tag from CHANGELOG.md to RUNNER_TEMP
    release-core-green
                   the tree of the last green run on main, for the gates of the release
    export         saves the image as a loadable archive and its SPDX SBOM to RUNNER_TEMP
    digest         keeps the digest of the image pushed for an architecture

The job that publishes runs no code of the repository (SEC-11): its few lines stay in the
workflow. The gates of a release run none of these steps after they check out the tag: whatever
they need of this script, the job that validates the tag has worked out before, so the tag's code
never runs beside this script in a job that can write to the cache of the default branch.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.request
from collections.abc import Callable
from pathlib import Path

# Any (QUA-02): the answers of GitHub's API as json reads them.
from typing import Any

_GIB = 1024**3
_NO_COMMIT = "0" * 40
_RUNNERS = {
    "x86_64": {"arch": "x86_64", "runner": "ubuntu-24.04", "platform": "linux/amd64"},
    "aarch64": {"arch": "aarch64", "runner": "ubuntu-24.04-arm", "platform": "linux/arm64"},
}
# What the dev image is built from, as globs: a change of any builds it anew (the cache's scope).
_IMAGE_INPUTS = (
    "Dockerfile",
    "config/build/targets.toml",
    "uv.lock",
    "frontend/package-lock.json",
    "frontend/.npmrc",
    "src/native/scratchvfs.c",
    "config/build/patches/*.patch",
)
# The template's whole mutation suite in shards side by side (MAINTAINING.md).
_MUTATION_SHARDS = [
    "python-1/12",
    "python-2/12",
    "python-3/12",
    "python-4/12",
    "python-5/12",
    "python-6/12",
    "python-7/12",
    "python-8/12",
    "python-9/12",
    "python-10/12",
    "python-11/12",
    "python-12/12",
    "frontend-1/6",
    "frontend-2/6",
    "frontend-3/6",
    "frontend-4/6",
    "frontend-5/6",
    "frontend-6/6",
]
# The parts of `check` after a merge to the template: everything, so also what a branch left out as
# its change could not reach it (QUA-14); ten parts on each architecture (MAINTAINING.md).
_MERGE_PARTS = (
    "static",
    "unit-1/2",
    "unit-2/2",
    "int-1/3",
    "int-2/3",
    "int-3/3",
    "heavy",
    "serial",
    "image-app",
    "image-gateways",
)
# ... and on x86-64 alone the copies of the program without some of its parts (tests/template/) and
# the audits: what they check does not depend on the architecture. GitHub runs 20 jobs at once;
# these start as soon as the short ones ended.
_MERGE_PARTS_ONCE = ("pruned-1/3", "pruned-2/3", "pruned-3/3", "audits")
# The test packages of a project (QUA-14, config/build/gates.toml).
_PACKAGES = ("light", "standard", "heavy", "complete")
# The preinstalled tools of GitHub's runners that no job uses: removed when the disk is short.
_UNUSED_TOOLS = ("/usr/share/dotnet", "/usr/local/lib/android", "/opt/ghc", "/usr/local/.ghcup")
# How long the terminal of a failed job stays open, and the file that closes it sooner.
TERMINAL_SECONDS = 15 * 60
TERMINAL_DONE = Path("/tmp/continue")  # noqa: S108 - the runner's own, as its users know it


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _warn(text: str) -> None:
    sys.stderr.write(text + "\n")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _git(*args: str) -> str:
    """What git prints, or nothing when it fails: a step goes on without the answer."""
    done = subprocess.run(  # noqa: S603 - fixed git calls
        ["git", *args],  # noqa: S607 - git from PATH
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def _is_ancestor(commit: str, head: str = "HEAD") -> bool:
    done = subprocess.run(  # noqa: S603 - a fixed git call
        ["git", "merge-base", "--is-ancestor", commit, head],  # noqa: S607 - git from PATH
        capture_output=True,
        check=False,
    )
    return done.returncode == 0


def _output(name: str, value: str) -> None:
    """A step's output: to GITHUB_OUTPUT on GitHub, to stdout on a computer."""
    target = _env("GITHUB_OUTPUT")
    if target:
        with Path(target).open("a", encoding="utf-8") as out:
            out.write(f"{name}={value}\n")
    else:
        _say(f"{name}={value}")


def _record_tree(commit: str, name: str) -> None:
    """Writes the tree of `commit` to `.git/aquarium/<name>`, where `scripts/gates` reads it."""
    path = Path(_git("rev-parse", "--git-path", f"aquarium/{name}"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_git("rev-parse", f"{commit}^{{tree}}") + "\n", encoding="utf-8")


def _flag(value: bool) -> str:
    return "true" if value else "false"


# ---------------------------------------------------------------------------------------------
# plan


def _is_release_pr(event_name: str, pr_head: str, repo: str) -> bool:
    """A pull request from a branch `release-X.Y.Z` of the repository itself, never of a fork.

    A release candidate (`release-X.Y.Z-rc.N`) is none: it runs the short check like every pull
    request, and the long run belongs to the release alone (maintaining/release.md).
    """
    return (
        event_name == "pull_request"
        and pr_head == repo
        and re.fullmatch(r"release-\d+\.\d+\.\d+", _env("PR_HEAD_REF")) is not None
    )


def _mode(is_template: bool, is_release_pr: bool, ref: str) -> str:
    """`check`, `verify` or `full`, as chosen by hand or as the event asks for (QUA-14).

    The template runs `full` for the pull request of a release, never for that of a release
    candidate, and `check` else. A project runs `verify` on main, where a milestone ends, and
    `full` on its version tags.
    """
    chosen = _env("INPUT_MODE", "auto") or "auto"
    if chosen in {"check", "verify", "full"}:
        return chosen
    if is_template:
        return "full" if is_release_pr else "check"
    if ref.startswith("refs/tags/"):
        return "full"
    return "verify" if ref == "refs/heads/main" else "check"


def _profile() -> str:
    raw = _env("VAR_PROFILE").strip().lower()
    if raw in {"private", "public"}:
        return raw
    return "private" if _env("IS_PRIVATE") == "true" else "public"


def _check_parts(
    *, short_check: bool, merge: bool, profile: str, is_template: bool
) -> tuple[str, ...]:
    """The parts of `check` side by side (REL-06).

    The public profile runs parts of about the same time; the private profile keeps one job, as
    every job costs its own minutes for setting up (REL-10). Only the template has the tests of
    the pruned program (`tests/template/`), which the setup step removes. A pull request to the
    template runs the short check on both architectures: the fast gates without their tests and
    slices of the unit tests; after a merge it runs `_MERGE_PARTS` (MAINTAINING.md).
    """
    if short_check:
        unit_slices = 3
        return ("static", *(f"unit-{k}/{unit_slices}" for k in range(1, unit_slices + 1)))
    if merge:
        return _MERGE_PARTS
    if profile == "private":
        return ("whole",)
    if is_template:
        return ("unit", "integration", "pruned", "image")
    return ("unit", "integration", "image")


def _lock_hash() -> str:
    digest = hashlib.sha256()
    for rel in _IMAGE_INPUTS:
        for path in sorted(Path().glob(rel)):
            digest.update(path.as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _last_green_on_main(repo: str) -> str:
    """The last commit of main with a green CI run, or nothing when GitHub cannot say."""
    query = [
        "gh", "api", "-X", "GET", f"repos/{repo}/actions/workflows/ci.yml/runs",
        "-f", "branch=main", "-f", "event=push", "-f", "status=success", "-f", "per_page=1",
        "--jq", '.workflow_runs[0].head_sha // ""',
    ]  # fmt: skip
    try:
        return subprocess.check_output(query, text=True).strip()  # noqa: S603 - GitHub's API
    except (OSError, subprocess.CalledProcessError):
        return ""


def plan() -> int:
    """Prints the plan's outputs, one `name=value` per line, from the run's variables.

    The template's three stages (MAINTAINING.md): every pull request the short check; a push to
    main, after a merge, `check` over everything; the pull request of a
    release `X.Y.Z` of the repository itself, never of a release candidate, `full` and the whole
    mutation suite. Other pushes run nothing there.
    """
    targets = tomllib.loads(Path("config/build/targets.toml").read_text(encoding="utf-8"))
    arches = list(targets["toolchain"]["architectures"])
    chosen = [_RUNNERS[a] for a in arches if a in _RUNNERS]
    if not chosen:
        raise SystemExit(f"Unsupported [toolchain].architectures: {arches}")

    ref, event_name = _env("REF"), _env("EVENT_NAME")
    pr_head, repo = _env("PR_HEAD_REPO"), _env("REPO_FULL_NAME")
    is_template = Path(".github/workflows/standards-release.yml").is_file()
    is_main_push = event_name == "push" and ref == "refs/heads/main"
    run = (not is_template) or event_name in {"workflow_dispatch", "pull_request"} or is_main_push
    gates_toml = Path("config/build/gates.toml")
    gates = tomllib.loads(gates_toml.read_text(encoding="utf-8")) if gates_toml.is_file() else {}
    mode = _mode(is_template, _is_release_pr(event_name, pr_head, repo), ref)
    profile = _profile()

    short_check = is_template and mode == "check" and not is_main_push
    input_package = _env("INPUT_PACKAGE", "auto") or "auto"
    if input_package in _PACKAGES:
        package = input_package
    else:
        package = "light" if short_check else str(gates.get("package", "standard"))

    if mode == "check" and profile == "private" and not short_check:
        pr_chosen = [r for r in chosen if r["arch"] == "x86_64"] or chosen[:1]
    else:
        pr_chosen = chosen
    full_parts = ("checks", "tests", "browser", "image")
    full_matrix = [{**entry, "part": part} for entry in pr_chosen for part in full_parts]
    merge = is_template and is_main_push
    parts = _check_parts(
        short_check=short_check,
        merge=merge,
        profile=profile,
        is_template=is_template,
    )
    check_matrix = [{**entry, "part": part} for entry in pr_chosen for part in parts]

    one_arch = next((r for r in pr_chosen if r["arch"] == "x86_64"), pr_chosen[0])
    if merge:
        check_matrix += [{**one_arch, "part": part} for part in _MERGE_PARTS_ONCE]
    # A project mutates only the changed files, and only when its package has it (QUA-11); the
    # whole suite in shards runs only for the template itself, in its release pull request and by
    # hand, never after a merge.
    mutation_all = run and is_template and mode == "full"
    keeps = package in {"heavy", "complete"}
    mutation_enabled = run and (mutation_all or (not is_template and keeps))
    # Aquarium Core's tests are left out while it has not changed since the last green run on main
    # (QUA-14); without one, scripts/gates compares with the setup commit.
    green_sha = _last_green_on_main(repo) if run and not is_template else ""

    outputs = {
        "run": _flag(run),
        "green_sha": green_sha,
        "mutation_enabled": _flag(mutation_enabled),
        "mode": mode,
        "template": _flag(is_template),
        "package": package,
        "profile": profile,
        "lock_hash": _lock_hash(),
        "arch_matrix": json.dumps(pr_chosen),
        "check_matrix": json.dumps(check_matrix),
        "full_matrix": json.dumps(full_matrix),
        "mutation_runner": one_arch["runner"],
        "mutation_arch": one_arch["arch"],
        "mutation_all": _flag(mutation_all),
        "mutation_matrix": json.dumps(_MUTATION_SHARDS if mutation_all else ["all"]),
        "can_write_cache": _flag(event_name != "pull_request" or pr_head == repo),
    }
    for name, value in outputs.items():
        _say(f"{name}={value}")
    return 0


# ---------------------------------------------------------------------------------------------
# status

_JOBS = ("PLAN", "PREPARE", "CHECK", "FULL", "MUTATION", "MUTATION_SCORE")


def status() -> int:
    """0 when every job the plan required passed, or a newer run replaced this canceled one."""
    results = {job: _env(f"{job}_RESULT") for job in _JOBS}
    _say(
        " ".join(f"{job.lower()}={result}" for job, result in results.items())
        + f" run={_env('RUN')} mode={_env('MODE')}"
        + f" mutation_enabled={_env('MUTATION_ENABLED')} mutation_all={_env('MUTATION_ALL')}"
    )
    if results["PLAN"] == "success" and _env("RUN") == "false":
        _say("Template repository: a push runs nothing; its pull request runs the CI")
        return 0
    # A failed job makes the run red, whatever was canceled beside it.
    if "failure" in results.values():
        _warn("A required CI job failed")
        return 1
    if any(result.startswith("cancel") for result in results.values()):
        return 0 if _replaced() else 1
    required = (
        ("PLAN", True, "Required CI job"),
        ("PREPARE", True, "Required CI job"),
        ("MUTATION", _env("MUTATION_ENABLED") == "true", "Mutation testing job"),
        ("MUTATION_SCORE", _env("MUTATION_ALL") == "true", "Mutation scores job"),
        ("FULL", _env("MODE") in {"verify", "full"}, "Verify or full gates job"),
        ("CHECK", _env("MODE") == "check", "Check gates job"),
    )
    for job, needed, name in required:
        if needed and results[job] != "success":
            _warn(f"{name} did not succeed ({results[job]})")
            return 1
    return 0


def _gh(*args: str) -> Any:  # Any (QUA-02): an answer of GitHub's API
    answer = subprocess.check_output(["gh", "api", *args], text=True)  # noqa: S603, S607 - gh
    return json.loads(answer)


def _replaced() -> bool:
    """Whether a newer run of the concurrency group replaced this canceled run.

    A run canceled by hand or after its time limit is red, and so is one on main or a tag, which
    no run cancels, one from a deleted fork, and one whose time of cancellation GitHub does not
    name.
    """
    ref = _env("REF")
    if ref == "refs/heads/main" or ref.startswith("refs/tags/"):
        _warn(
            "CI run canceled on main or a tag, where no newer run cancels one:"
            " by hand or after its time limit"
        )
        return False
    refused, newer = _newer_runs(_env("GH_REPO"), int(_env("RUN_ID")))
    if refused:
        _warn(refused)
        return False
    if not newer:
        _warn("CI run canceled and not replaced by a newer run: nothing was proven")
        return False
    _say(f"CI run canceled because run {newer[0]['id']} of {newer[0]['branch']} replaced it")
    return True


def _newer_runs(repo: str, run_id: int) -> tuple[str, list[dict[str, Any]]]:
    """Why nothing can show a newer run, or the newer runs of the group that replace this one.

    Only a run of the same branch and repository, started after this attempt and before the jobs
    were canceled, on another commit or, in a project, the other event on the same one counts.
    """
    run = _gh(f"repos/{repo}/actions/runs/{run_id}")
    jobs = _gh(f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100")["jobs"]
    times = [
        job["completed_at"]
        for job in jobs
        if (job.get("conclusion") or "").startswith("cancel") and job.get("completed_at")
    ]
    nothing_shows = "nothing shows a newer run replaced it"
    if not times:
        return f"CI run canceled, and GitHub names no time it was: {nothing_shows}", []
    source = (run.get("head_repository") or {}).get("full_name")
    if not source:
        return f"CI run canceled, and GitHub names no repository it came from: {nothing_shows}", []
    # In the template a push runs nothing and has a group of its own: only a run of the same event
    # replaces one. In a project a push and the pull request of its branch share one group, so
    # either replaces the other.
    template = _env("TEMPLATE") == "true"
    event = ["-f", f"event={run['event']}"] if template else []
    runs = _gh(
        "-X", "GET", f"repos/{repo}/actions/workflows/ci.yml/runs",
        "-f", f"branch={run['head_branch']}", *event, "-f", "per_page=50",
    )["workflow_runs"]  # fmt: skip
    # A run started again by hand is canceled only by a run that came after this attempt started.
    since = ""
    if run.get("run_attempt", 1) > 1:
        since = run.get("run_started_at") or ""
        if not since:
            return (
                "CI run started again and canceled, and GitHub names no time this attempt started",
                [],
            )
    canceled_at = min(times)
    newer = [
        {**other, "branch": run["head_branch"]}
        for other in runs
        if other["id"] > run_id
        and (other["event"] == run["event"] or not template)
        and (other.get("head_repository") or {}).get("full_name") == source
        and (other["head_sha"] != run["head_sha"] or other["event"] != run["event"])
        and since <= other["created_at"] <= canceled_at
    ]
    return "", newer


# ---------------------------------------------------------------------------------------------
# the steps of the jobs


def disk(who: str = "ci") -> int:
    """Frees the runner's disk below 20 GiB and refuses to go on with less than 12 GiB.

    Only a GitHub-hosted runner is cleared: a runner of the project's own, and a computer, keep
    what is installed on them.
    """
    free = shutil.disk_usage("/").free
    if _env("RUNNER_ENVIRONMENT") == "github-hosted" and free < 20 * _GIB:
        removal = ["sudo", "rm", "-rf", *_UNUSED_TOOLS]
        subprocess.run(removal, check=False)  # noqa: S603 - fixed folders of the runner
        free = shutil.disk_usage("/").free
    subprocess.run(["df", "-h", "/"], check=False)  # noqa: S607 - df from PATH
    if free < 12 * _GIB:
        _warn(f"{who}: less than 12 GiB free on / ({free // _GIB} GiB available)")
        return 1
    return 0


def images() -> int:
    """The names of the dev and the app image, as compose names them."""
    for name, args in (
        ("dev_image", ["-f", "compose.dev.yaml", "config", "--images", "dev"]),
        ("app_image", ["config", "--images", "app"]),
    ):
        image = subprocess.check_output(["docker", "compose", *args], text=True)  # noqa: S603, S607
        _output(name, image.strip())
    return 0


def _known(commit: str) -> bool:
    """A commit GitHub names, not the zeros of a branch that did not exist before."""
    return bool(commit) and commit != _NO_COMMIT


def green() -> int:
    """Records the merge-base as the green tree: what `scripts/gates check` compares with.

    On main itself, and on a tag of it, the merge-base is the commit checked: nothing would count
    as changed. There `check` tests everything, as the mutation job does.
    """
    event, ref = _env("EVENT_NAME"), _env("REF")
    pr_base, before = _env("PR_BASE_SHA"), _env("PUSH_BEFORE")
    base = ""
    if event == "pull_request" and pr_base:
        base = _git("merge-base", pr_base, "HEAD")
    elif ref == "refs/heads/main" or ref.startswith("refs/tags/"):
        base = ""
    elif event in {"push", "workflow_dispatch"}:
        if _git("rev-parse", "--verify", "origin/main"):
            base = _git("merge-base", "origin/main", "HEAD")
        elif _known(before):
            base = _git("merge-base", before, "HEAD")
    if base:
        _record_tree(base, "green")
        _say(f"Recorded merge-base {base} as green tree")
    return 0


def _core_green_sha() -> str:
    """The last green run on main, when it is in the history checked out."""
    green_sha = _env("GREEN_SHA")
    if green_sha and _is_ancestor(green_sha):
        _say(f"Aquarium Core's tests compare with {green_sha}, the last green run on main")
        return green_sha
    return ""


def core_green() -> int:
    """Records the last green run on main as Aquarium Core's green state (QUA-14).

    It is also the last green `verify`: the image gates then run only when the push reaches the
    image.
    """
    green_sha = _core_green_sha()
    if green_sha:
        _record_tree(green_sha, "core-green")
        _record_tree(green_sha, "verify-green")
    return 0


def release_core_green() -> int:
    """The tree `core-green` records, for the gates of a release to write without this script."""
    green_sha = _core_green_sha()
    _output("core_green_tree", _git("rev-parse", f"{green_sha}^{{tree}}") if green_sha else "")
    return 0


def _gates(*args: str) -> int:
    sys.stdout.flush()
    return subprocess.call(["scripts/gates", *args])  # noqa: S603, S607 - the project's gates


def check() -> int:
    """Runs one part of `scripts/gates check`; `whole` runs all of it in one job."""
    part, package = _env("PART"), _env("PACKAGE")
    return _gates("check", "--package", package, *([] if part == "whole" else ["--part", part]))


def mutation() -> int:
    """Runs mutation testing: a shard of the template's suite, or a project's changed files."""
    part = _env("PART")
    package = ("--package", _env("PACKAGE")) if _env("PACKAGE") else ()
    if _env("MUTATION_ALL") == "true":
        _output("artifact_name", "mutation-" + part.replace("/", "-"))
        return _gates("mutation", "--all", "--part", part)
    base = _mutation_base()
    if base:
        _record_tree(base, "mutation-green")
    return _gates("mutation", *package, *([] if part == "all" else ["--part", part]))


def _pushed_base(ref: str, before: str) -> str:
    """The base of a push: on main the commit before it, elsewhere the merge-base with main."""
    if ref == "refs/heads/main":
        if _known(before):
            return _git("merge-base", before, "HEAD")
        return _git("rev-parse", "HEAD~1") if _git("rev-parse", "--verify", "HEAD~1") else ""
    if _git("rev-parse", "--verify", "origin/main"):
        return _git("merge-base", "origin/main", "HEAD")
    return _git("merge-base", before, "HEAD") if _known(before) else ""


def _mutation_base() -> str:
    """The commit whose files count as unchanged: never before the setup commit (QUA-11)."""
    event, ref = _env("EVENT_NAME"), _env("REF")
    base = ""
    if event == "pull_request" and _env("PR_BASE_SHA"):
        base = _git("merge-base", _env("PR_BASE_SHA"), "HEAD")
    elif event == "workflow_dispatch":
        if ref != "refs/heads/main" and _git("rev-parse", "--verify", "origin/main"):
            base = _git("merge-base", "origin/main", "HEAD")
    elif event == "push":
        base = _pushed_base(ref, _env("PUSH_BEFORE"))
    green_sha = _env("GREEN_SHA")
    if not base and green_sha and _is_ancestor(green_sha):
        base = green_sha
    # What the setup step pruned is no change of the project.
    setup_commit = r"--grep=^chore\(setup\): set up .+ from Aquarium v"
    setup = _git("log", "-1", "--format=%H", "-E", setup_commit)
    if setup and (not base or _is_ancestor(base, setup)):
        base = setup
    return base


# ---------------------------------------------------------------------------------------------
# a failed job


def logs(target: Path) -> int:
    """Gathers what a failed job leaves behind into `target`, for an artifact of the run.

    The state of the runner, every container with its log, the kernel's messages (a process the
    kernel ended for its memory) and the tests that failed last. Never fails itself: what cannot
    be read is named in its file.
    """
    target.mkdir(parents=True, exist_ok=True)
    system = (
        ["uname", "-a"],
        ["nproc"],
        ["uptime"],
        ["free", "-m"],
        ["df", "-h"],
        ["git", "status", "--short"],
    )
    report = "".join(f"$ {' '.join(command)}\n{_read(command)}\n" for command in system)
    (target / "system.txt").write_text(report, encoding="utf-8")
    containers = _read(["docker", "ps", "-a", "--no-trunc"])
    (target / "docker-ps.txt").write_text(containers, encoding="utf-8")
    for line in _read(["docker", "ps", "-a", "--format", "{{.ID}} {{.Names}}"]).splitlines():
        container, _, name = line.partition(" ")
        if re.fullmatch(r"[0-9a-f]{6,64}", container) and re.fullmatch(r"[\w.-]*", name):
            log = _read(["docker", "logs", "--timestamps", "--tail", "5000", container])
            (target / f"container-{name or container}.log").write_text(log, encoding="utf-8")
    kernel = _read(["sudo", "-n", "dmesg", "--ctime"]).splitlines()[-500:]
    (target / "kernel.txt").write_text("\n".join(kernel) + "\n", encoding="utf-8")
    failed = Path(".pytest_cache/v/cache/lastfailed")
    if failed.is_file():
        shutil.copyfile(failed, target / "pytest-lastfailed.json")
    reports = Path("frontend/reports")
    if reports.is_dir():
        shutil.copytree(reports, target / "frontend-reports", dirs_exist_ok=True)
    _say(f"Gathered the logs of the failed job in {target}")
    return 0


def _read(command: list[str]) -> str:
    """What `command` prints, its errors included; what went wrong when it cannot run."""
    try:
        done = subprocess.run(  # noqa: S603 - fixed commands that read the runner's state
            command, capture_output=True, text=True, errors="replace", timeout=120, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"[{' '.join(command)}: {error}]\n"
    return done.stdout + done.stderr


def terminal() -> int:
    """Opens a terminal on the runner of a failed job, for the one who started the run by hand.

    tmate, from Ubuntu's packages, admits only the SSH keys of `GITHUB_ACTOR` on GitHub. The
    address appears in the log every 30 seconds; the terminal closes after `TERMINAL_SECONDS`,
    when its session ends, or when `/tmp/continue` exists on the runner (`touch /tmp/continue`).
    """
    actor = _env("GITHUB_ACTOR")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", actor):
        _warn(f"terminal: no account of GitHub in GITHUB_ACTOR ({actor!r})")
        return 1
    with urllib.request.urlopen(f"https://github.com/{actor}.keys", timeout=30) as answer:
        keys = answer.read().decode()
    if not keys.strip():
        _warn(f"terminal: {actor} has no SSH key on GitHub, so nobody could enter")
        return 1
    allowed = Path.home() / ".ssh" / "tmate_authorized_keys"
    allowed.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    allowed.write_text(keys, encoding="utf-8")
    allowed.chmod(0o600)
    _install_tmate()
    socket = "/tmp/tmate.sock"  # noqa: S108 - the runner's own
    tmate = ["tmate", "-S", socket]
    subprocess.run([*tmate, "-a", str(allowed), "new-session", "-d"], check=True)  # noqa: S603
    subprocess.run([*tmate, "wait", "tmate-ready"], check=True)  # noqa: S603
    shown = subprocess.check_output([*tmate, "display", "-p", "#{tmate_ssh}"], text=True)  # noqa: S603
    _keep_open(tmate, actor, shown.strip())
    subprocess.run([*tmate, "kill-server"], capture_output=True, check=False)  # noqa: S603
    return 0


def _install_tmate() -> None:
    install = ["sudo", "apt-get", "install", "-y", "-q", "tmate"]
    if subprocess.run(install, check=False).returncode != 0:  # noqa: S603 - Ubuntu's package
        subprocess.run(["sudo", "apt-get", "update", "-q"], check=True)  # noqa: S607
        subprocess.run(install, check=True)  # noqa: S603


def _keep_open(tmate: list[str], actor: str, address: str) -> None:
    ends = time.monotonic() + TERMINAL_SECONDS
    while time.monotonic() < ends and not TERMINAL_DONE.exists():
        alive = subprocess.run([*tmate, "has-session"], capture_output=True, check=False)  # noqa: S603
        if alive.returncode != 0:
            return
        left = int(ends - time.monotonic()) // 60
        _say(
            f"Terminal for {actor}: {address} ({left} minutes left; `touch /tmp/continue` ends it)"
        )
        time.sleep(30)


# ---------------------------------------------------------------------------------------------
# release.yml

_RUNNER_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def release_runner(variable: str, hosted: str) -> str | list[str]:
    """The runner of an architecture: GitHub-hosted, or the labels the repository variable names."""
    value = _env(variable).strip()
    if not value:
        return hosted
    try:
        labels = json.loads(value) if value.startswith("[") else [value]
    except ValueError:
        labels = None
    if not (
        isinstance(labels, list)
        and labels
        and all(isinstance(label, str) and _RUNNER_LABEL.fullmatch(label) for label in labels)
    ):
        raise SystemExit(
            f"release: {variable} is neither a runner label nor a JSON list of labels: {value!r}"
            " (REL-07)"
        )
    return labels[0] if len(labels) == 1 else labels


def _tag_commit(tag: str) -> str:
    """The commit of `tag`, which must be the commit checked out."""
    resolve = ["git", "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}"]
    commit = subprocess.check_output(resolve, text=True).strip()  # noqa: S603 - a fixed git call
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()  # noqa: S607
    if commit != head:
        raise SystemExit(f"release: checked out {head}, expected tag commit {commit}")
    return commit


def _latest(current: tuple[int, int, int], prerelease: bool) -> dict[str, bool]:
    """Which of the tags X.Y, X and latest move to `current`.

    Only to the highest stable version of their line: a later patch of an older line keeps them
    where they are (REL-08).
    """
    tags = subprocess.check_output(["git", "tag", "--list", "v*"], text=True).split()  # noqa: S607
    stable = [
        (int(m[1]), int(m[2]), int(m[3]))
        for tag in tags
        if (m := re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", tag))
    ]
    return {
        "latest": not prerelease and all(v <= current for v in stable),
        "major_latest": not prerelease and all(v <= current for v in stable if v[0] == current[0]),
        "minor_latest": not prerelease
        and all(v <= current for v in stable if v[:2] == current[:2]),
    }


def _ci_green_for(repo: str, commit: str, tag: str) -> bool:
    """Whether the CI ran green for the tag's push: then the gates are not run again."""
    query = [
        "gh", "api", "-X", "GET", f"repos/{repo}/actions/workflows/ci.yml/runs",
        "-f", f"head_sha={commit}", "-f", "event=push", "-f", "status=completed",
    ]  # fmt: skip
    try:
        runs = json.loads(subprocess.check_output(query, text=True)).get("workflow_runs", [])  # noqa: S603
    except Exception:  # no answer is no green run: the gates run
        return False
    return any(r.get("conclusion") == "success" and r.get("head_branch") == tag for r in runs)


def release_plan() -> int:
    """Checks the tag and the versions, and prints the release's outputs, one per line.

    The template never publishes with this workflow (`standards-release.yml` does); a dry run
    there checks and builds all the same.
    """
    tag = _env("TAG").strip()
    dry_run = _env("DRY_RUN", "false").lower() == "true"
    is_template = Path(".github/workflows/standards-release.yml").is_file()
    if not re.fullmatch(r"v\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?", tag):
        raise SystemExit(f"release: tag {tag!r} is not a valid SemVer tag (REL-08)")
    commit_sha = _tag_commit(tag)
    version = tag.removeprefix("v")
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?", version)
    if match is None:  # the tag's pattern above holds it
        raise SystemExit(f"release: tag {tag!r} is not a valid SemVer tag (REL-08)")
    major, minor, patch, stage, num = match.groups()
    prerelease = stage is not None
    pep440 = {"alpha": "a", "beta": "b", "rc": "rc"}
    expected = f"{major}.{minor}.{patch}" + (f"{pep440[stage]}{num}" if stage else "")
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    project_version = str(pyproject["project"]["version"])
    if project_version != expected:
        raise SystemExit(
            f"release: pyproject.toml version is {project_version!r}, expected {expected!r}"
            f" for {tag}"
        )

    targets = tomllib.loads(Path("config/build/targets.toml").read_text(encoding="utf-8"))
    arches = list(targets["toolchain"]["architectures"])
    runners = {
        "x86_64": {
            "arch": "x86_64",
            "runner": release_runner("RUNNER_X86_64", "ubuntu-24.04"),
            "platform": "linux/amd64",
        },
        "aarch64": {
            "arch": "aarch64",
            "runner": release_runner("RUNNER_AARCH64", "ubuntu-24.04-arm"),
            "platform": "linux/arm64",
        },
    }
    chosen = [runners[a] for a in arches if a in runners]
    if not chosen:
        raise SystemExit(f"release: unsupported [toolchain].architectures: {arches}")
    full_parts = ("checks", "tests", "browser", "image")
    full_matrix = [{**entry, "part": part} for entry in chosen for part in full_parts]
    latest = _latest((int(major), int(minor), int(patch)), prerelease)

    should_run = (not is_template) or dry_run
    publish = (not is_template) and (not dry_run)
    if is_template and not dry_run:
        _warn(
            "::notice::Template repository detected; skipping user release workflow"
            " (use standards-release.yml)."
        )
    repo = _env("GH_REPO")
    # A dry run, too, takes the green CI run of the tag instead of running the gates again.
    outputs = {
        "should_run": _flag(should_run),
        "publish": _flag(publish),
        "tag": tag,
        "commit_sha": commit_sha,
        "green_sha": _last_green_on_main(repo) if should_run else "",
        "latest": _flag(latest["latest"]),
        "major_latest": _flag(latest["major_latest"]),
        "minor_latest": _flag(latest["minor_latest"]),
        "version": version,
        "major": major,
        "minor": minor,
        "prerelease": _flag(prerelease),
        "program": str(pyproject["project"]["name"]),
        "image_name": repo.lower(),
        "lock_hash": _lock_hash(),
        "arch_matrix": json.dumps(chosen),
        "full_matrix": json.dumps(full_matrix),
        "gates_already_green": _flag(should_run and _ci_green_for(repo, commit_sha, tag)),
    }
    for name, value in outputs.items():
        _say(f"{name}={value}")
    return 0


_PRERELEASE_NOTE = (
    "> **Pre-release:** This version is a pre-release; commands, settings or behavior may still"
    " change before the final release."
)
_PRIVATE_NOTE = (
    "_Note: Artifact attestations are skipped because this repository is private (GitHub"
    " Free/Pro/Team plans support attestations for public repositories only)._"
)


def release_notes() -> int:
    """Writes the release notes of the tag from its section of CHANGELOG.md (REL-07, REL-08)."""
    version, tag, repo = _env("VERSION"), _env("TAG"), _env("REPO")
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    repo_meta = pyproject.get("tool", {}).get("app", {}).get("repository", {})
    description = repo_meta.get("description_en") or pyproject["project"].get("description", "")
    changelog = Path("CHANGELOG.md")
    if not changelog.is_file():
        raise SystemExit("release: CHANGELOG.md is missing (REL-07, REL-08)")
    heading = re.compile(r"^##\s+\[?v?(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)\]?")
    section_lines: list[str] = []
    inside = False
    for line in changelog.read_text(encoding="utf-8").splitlines(keepends=True):
        if found := heading.match(line):
            if inside:
                break
            inside = found.group(1) == version
            if inside:
                section_lines.append(line)
        elif inside:
            section_lines.append(line)
    section = "".join(section_lines).strip()
    if not section:
        raise SystemExit(f"release: CHANGELOG.md has no section for {version} (REL-07)")
    parts = [str(description).strip()] if str(description).strip() else []
    if _env("PRERELEASE") == "true":
        parts.append(_PRERELEASE_NOTE)
    parts.append(section)
    if _env("IS_PRIVATE") == "true":
        parts.append(_PRIVATE_NOTE)
    parts.append(f"All versions: [CHANGELOG.md](https://github.com/{repo}/blob/{tag}/CHANGELOG.md)")
    notes = Path(_env("RUNNER_TEMP")) / "release-notes.md"
    notes.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    return 0


def _run(*command: str) -> None:
    subprocess.run(command, check=True)  # noqa: S603 - the fixed steps of the export


def export() -> int:
    """Saves the release image as a loadable archive and writes its SPDX SBOM with syft.

    syft comes from the dev image of the same lock files.
    """
    program, tag, version = _env("PROGRAM"), _env("TAG"), _env("VERSION")
    image, arch, dev_image = _env("IMAGE_NAME"), _env("ARCH"), _env("DEV_IMAGE")
    temp = Path(_env("RUNNER_TEMP"))
    assets = temp / "release-assets"
    assets.mkdir(parents=True, exist_ok=True)
    label = "arm64" if arch == "aarch64" else "x86-64"
    archive = assets / f"{program}-{tag}-linux-{label}.tar"
    sbom = assets / f"{program}-{tag}-linux-{label}.spdx.json"
    _run("docker", "save", "-o", str(archive), f"ghcr.io/{image}:{version}")
    created = subprocess.check_output(["docker", "create", dev_image, "true"], text=True)  # noqa: S603, S607
    container = created.strip()
    _run("docker", "cp", f"{container}:/opt/tools/bin/syft", str(temp / "syft"))
    subprocess.run(["docker", "rm", container], capture_output=True, check=True)  # noqa: S603, S607
    (temp / "syft").chmod(0o755)
    _run(str(temp / "syft"), f"docker-archive:{archive}", "-o", f"spdx-json={sbom}")
    for made in (archive, sbom):
        if not made.is_file() or made.stat().st_size == 0:
            _warn(f"release: {made.name} is empty")
            return 1
    return 0


def digest() -> int:
    """Keeps the digest of the image pushed for the architecture, for the manifest list."""
    pushed, arch = _env("DIGEST"), _env("ARCH")
    if not pushed:
        _warn("release: pushed image digest is empty")
        return 1
    digests = Path(_env("RUNNER_TEMP")) / "release-assets" / "digests"
    digests.mkdir(parents=True, exist_ok=True)
    (digests / f"{arch}.digest").write_text(pushed + "\n", encoding="utf-8")
    return 0


_STEPS: dict[str, Callable[[], int]] = {
    "plan": plan,
    "status": status,
    "disk": disk,
    "images": images,
    "green": green,
    "core-green": core_green,
    "check": check,
    "mutation": mutation,
    "terminal": terminal,
    "release-plan": release_plan,
    "release-notes": release_notes,
    "release-core-green": release_core_green,
    "export": export,
    "digest": digest,
}


def main(argv: list[str] | None = None) -> int:
    """Runs the step named first; `logs` takes the folder to gather into."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in _STEPS:
        if name != "disk":
            commands.add_parser(name)
    commands.add_parser("disk").add_argument("who", nargs="?", default="ci")
    commands.add_parser("logs").add_argument("target", type=Path)
    args = parser.parse_args(argv)
    if args.command == "logs":
        return logs(args.target)
    if args.command == "disk":
        return disk(args.who)
    return _STEPS[args.command]()


if __name__ == "__main__":
    sys.exit(main())
