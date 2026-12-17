"""REL-06, QUA-11, QUA-14: what the plan job of the CI runs, in the template and in a project."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / ".github/workflows/ci.yml"

pytestmark = pytest.mark.skipif(not CI.is_file(), reason="the project has no GitHub CI (REL-11)")

REPO = "owner/project"


def _plan_script() -> str:
    steps = yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["plan"]["steps"]
    run = next(step["run"] for step in steps if step.get("id") == "plan")
    body = run.split("<<'PY'", 1)[1].split("\n", 1)[1]
    return textwrap.dedent(body.rsplit("\nPY", 1)[0])


def _plan(tmp_path: Path, *, template: bool, **case: str) -> dict[str, str]:
    work = tmp_path / "repo"
    (work / "config/build").mkdir(parents=True)
    (work / ".github/workflows").mkdir(parents=True)
    (work / "config/build/targets.toml").write_text(
        '[toolchain]\narchitectures = ["x86_64", "aarch64"]\n', encoding="utf-8"
    )
    (work / "config/build/gates.toml").write_text(
        'depth = "thorough"\nmutation = "changed"\n', encoding="utf-8"
    )
    if template:
        (work / ".github/workflows/standards-release.yml").write_text("name: x\n", encoding="utf-8")
    env = {
        "PATH": str(
            Path(sys.executable).parent
        ),  # no `gh`: a project's lookup of its last green run gives up
        "EVENT_NAME": case["event"],
        "REF": case["ref"],
        "INPUT_MODE": case.get("mode", "auto"),
        "INPUT_DEPTH": "",
        "VAR_PROFILE": "",
        "IS_PRIVATE": case.get("private", "false"),
        "PR_HEAD_REPO": case.get("head_repo", ""),
        "PR_HEAD_REF": case.get("head_ref", ""),
        "REPO_FULL_NAME": REPO,
    }
    out = subprocess.run(  # noqa: S603 - the plan script of ci.yml on a temporary tree
        [sys.executable, "-c", _plan_script()],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    shutil.rmtree(work)
    return dict(line.split("=", 1) for line in out.splitlines())


def _summary(plan: dict[str, str]) -> tuple[str, str, str, str]:
    return plan["run"], plan["mode"], plan["mutation_enabled"], plan["mutation_all"]


@pytest.mark.parametrize(
    ("case", "kwargs", "expected"),
    [
        (
            "template push to a branch",
            {"event": "push", "ref": "refs/heads/fix-x"},
            ("false", "check", "false", "false"),
        ),
        (
            "template push to main",
            {"event": "push", "ref": "refs/heads/main"},
            ("false", "check", "false", "false"),
        ),
        (
            "template tag",
            {"event": "push", "ref": "refs/tags/v1.3.0"},
            ("false", "check", "false", "false"),
        ),
        (
            "template pull request",
            {
                "event": "pull_request",
                "ref": "refs/pull/7/merge",
                "head_ref": "fix-x",
                "head_repo": REPO,
            },
            ("true", "check", "true", "false"),
        ),
        (
            "template release pull request",
            {
                "event": "pull_request",
                "ref": "refs/pull/8/merge",
                "head_ref": "release-1.3.0",
                "head_repo": REPO,
            },
            ("true", "full", "true", "true"),
        ),
        (
            "template pre-release pull request",
            {
                "event": "pull_request",
                "ref": "refs/pull/8/merge",
                "head_ref": "release-1.3.0-rc.1",
                "head_repo": REPO,
            },
            ("true", "full", "true", "true"),
        ),
        (
            "release branch of a fork",
            {
                "event": "pull_request",
                "ref": "refs/pull/9/merge",
                "head_ref": "release-1.3.0",
                "head_repo": "a/fork",
            },
            ("true", "check", "true", "false"),
        ),
        (
            "branch that only starts like a release",
            {
                "event": "pull_request",
                "ref": "refs/pull/9/merge",
                "head_ref": "release-notes",
                "head_repo": REPO,
            },
            ("true", "check", "true", "false"),
        ),
        (
            "template full by hand",
            {"event": "workflow_dispatch", "ref": "refs/heads/main", "mode": "full"},
            ("true", "full", "true", "true"),
        ),
        (
            "template check by hand",
            {"event": "workflow_dispatch", "ref": "refs/heads/fix-x", "mode": "check"},
            ("true", "check", "true", "false"),
        ),
    ],
)
def test_template_checks_every_pull_request_and_runs_everything_for_a_release(
    tmp_path: Path, case: str, kwargs: dict[str, str], expected: tuple[str, str, str, str]
) -> None:
    assert _summary(_plan(tmp_path, template=True, **kwargs)) == expected, case


@pytest.mark.parametrize(
    ("case", "kwargs", "expected"),
    [
        (
            "project push to a branch",
            {"event": "push", "ref": "refs/heads/fix-x"},
            ("true", "check", "true", "false"),
        ),
        (
            "project push to main",
            {"event": "push", "ref": "refs/heads/main"},
            ("true", "full", "true", "false"),
        ),
        (
            "project tag",
            {"event": "push", "ref": "refs/tags/v0.2.0"},
            ("true", "full", "true", "false"),
        ),
        (
            "project pull request",
            {
                "event": "pull_request",
                "ref": "refs/pull/3/merge",
                "head_ref": "fix-x",
                "head_repo": REPO,
            },
            ("true", "check", "true", "false"),
        ),
        (
            "project branch named like a release",
            {
                "event": "pull_request",
                "ref": "refs/pull/4/merge",
                "head_ref": "release-0.2.0",
                "head_repo": REPO,
            },
            ("true", "check", "true", "false"),
        ),
    ],
)
def test_a_project_runs_its_ci_on_every_push_and_never_the_whole_mutation_suite(
    tmp_path: Path, case: str, kwargs: dict[str, str], expected: tuple[str, str, str, str]
) -> None:
    assert _summary(_plan(tmp_path, template=False, **kwargs)) == expected, case


def test_a_run_that_tests_nothing_never_carries_the_name_of_the_required_check() -> None:
    status = yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["status"]
    assert (
        status["name"]
        == "${{ needs.plan.outputs.run == 'false' && 'CI status (not run)' || 'CI status' }}"
    )


@pytest.mark.parametrize(
    ("private", "expected"),
    [
        (
            "false",
            [
                (arch, part)
                for arch in ("x86_64", "aarch64")
                for part in ("unit", "integration", "pruned", "image")
            ],
        ),
        ("true", [("x86_64", "whole")]),
    ],
)
def test_check_runs_its_four_parts_side_by_side_only_in_the_public_profile(
    tmp_path: Path, private: str, expected: list[tuple[str, str]]
) -> None:
    plan = _plan(
        tmp_path,
        template=False,
        event="pull_request",
        ref="refs/pull/3/merge",
        head_ref="fix-x",
        head_repo=REPO,
        private=private,
    )
    assert [(job["arch"], job["part"]) for job in json.loads(plan["check_matrix"])] == expected


def test_a_push_in_the_template_never_cancels_the_run_of_its_pull_request() -> None:
    group = yaml.safe_load(CI.read_text(encoding="utf-8"))["concurrency"]["group"]
    assert "github.event.repository.is_template && github.event_name == 'push' && 'push-'" in group
