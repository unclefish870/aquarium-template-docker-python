"""REL-06, REL-07: the steps of the GitHub workflows, as `scripts/workflow.py` runs them."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

import blocks
import workflow

WORKFLOWS = blocks.ROOT / ".github" / "workflows"
GIB = 1024**3


def _checks_out(job: dict[str, Any]) -> bool:
    steps = job.get("steps", [])
    return any(str(step.get("uses", "")).startswith("actions/checkout@") for step in steps)


def test_no_step_of_a_workflow_holds_more_than_two_lines_of_logic() -> None:
    """The logic of a step is a command of `scripts/workflow.py` or another script, never YAML:
    a failure of the CI is reproduced and fixed locally. Only a job that runs no code of the
    repository, such as the one that publishes a release (SEC-11), keeps its lines."""
    if not WORKFLOWS.is_dir():
        pytest.skip("no GitHub workflows here (REL-11)")
    long = [
        f"{path.name}: {job_id}: {step.get('name')}"
        for path in sorted(WORKFLOWS.glob("*.yml"))
        for job_id, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items()
        if _checks_out(job)
        for step in job.get("steps", [])
        if step.get("run", "").strip().count("\n") > 1
    ]
    assert long == []


def test_every_command_a_workflow_calls_is_one_the_script_has() -> None:
    if not WORKFLOWS.is_dir():
        pytest.skip("no GitHub workflows here (REL-11)")
    called = {
        command
        for path in WORKFLOWS.glob("*.yml")
        for command in re.findall(r'workflow\.py"? ([a-z-]+)', path.read_text(encoding="utf-8"))
    }
    assert called
    for command in called:
        with pytest.raises(SystemExit) as shown:
            workflow.main([command, "--help"])
        assert shown.value.code == 0


def _needs_the_repository(step: dict[str, Any]) -> bool:
    return (
        "scripts/workflow.py" in step.get("run", "")
        or step.get("with", {}).get("path") == "ci-logs"
    )


def _waits_for_the_checkout(job: dict[str, Any], condition: str) -> bool:
    checkouts = [step.get("id") for step in job["steps"] if _checks_out({"steps": [step]})]
    return checkouts[:1] == ["checkout"] and "steps.checkout.outcome == 'success'" in condition


def test_a_step_after_a_failure_runs_the_script_only_when_the_checkout_brought_it() -> None:
    """When GitHub cannot be reached, the checkout fails and the repository is missing: the steps
    that gather and upload the logs or open a terminal then stay quiet instead of adding a second
    error that hides the first."""
    if not WORKFLOWS.is_dir():
        pytest.skip("no GitHub workflows here (REL-11)")
    after_failure = re.compile(r"always\(\)|failure\(\)|!\s*success\(\)")
    loose = [
        f"{path.name}: {job_id}: {step.get('name')}"
        for path in sorted(WORKFLOWS.glob("*.yml"))
        for job_id, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items()
        for step in job.get("steps", [])
        if _needs_the_repository(step)
        and after_failure.search(str(step.get("if", "")))
        and not _waits_for_the_checkout(job, str(step["if"]))
    ]
    assert loose == []


def test_the_release_runs_the_steps_of_its_own_commit_outside_the_tag() -> None:
    """An older tag is released by the steps of the workflow that releases it (REL-07)."""
    path = WORKFLOWS / "release.yml"
    if not path.is_file():
        pytest.skip("no release workflow here (REL-11)")
    jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]
    for job_id, job in jobs.items():
        runs = " ".join(step.get("run", "") for step in job["steps"])
        if not _checks_out(job):
            assert "workflow.py" not in runs, job_id
            continue
        names = [step.get("name") for step in job["steps"]]
        own = names.index("Check out the release steps of this workflow's own commit")
        assert names[own + 1] == "Keep the release steps outside the checked-out tag", job_id
        fetched = job["steps"][own]["with"]
        assert (fetched["ref"], fetched["sparse-checkout"]) == (
            "${{ github.sha }}",
            "scripts/workflow.py",
        )
        assert "scripts/workflow.py" not in runs.replace(".release-steps/scripts/workflow.py", "")


def test_the_release_gates_run_no_step_of_the_script_beside_the_tag() -> None:
    """A job that checks out the tag runs the script and frees the disk before the tag; one that
    may only read runs none of its steps after the tag, so the tag's code and the script never meet
    where the cache of the default branch could be written (CodeQL actions/cache-poisoning)."""
    path = WORKFLOWS / "release.yml"
    if not path.is_file():
        pytest.skip("no release workflow here (REL-11)")
    tag_ref = "${{ needs.validate.outputs.commit_sha }}"
    jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]
    checked = []
    for job_id, job in jobs.items():
        refs = [step.get("with", {}).get("ref") for step in job["steps"]]
        if tag_ref not in refs:
            continue
        checked.append(job_id)
        tag = refs.index(tag_ref)
        names = [step.get("name") for step in job["steps"]]
        before = names[:tag]
        assert before[-3:] == [
            "Check out the release steps of this workflow's own commit",
            "Keep the release steps outside the checked-out tag",
            "Free runner disk space and check available space",
        ], job_id
        writes = any(str(level).endswith("write") for level in job["permissions"].values())
        after = [step.get("run", "") for step in job["steps"][tag + 1 :]]
        if not writes:
            assert [run for run in after if "workflow.py" in run] == [], job_id
    assert checked == ["gates", "build"]


@pytest.mark.texts
def test_the_release_gates_record_core_green_as_the_ci_does(
    repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The job that validates the tag finds the tree, the gates write it with git alone."""
    path = WORKFLOWS / "release.yml"
    if not path.is_file():
        pytest.skip("no release workflow here (REL-11)")
    jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]
    record = next(
        step
        for step in jobs["gates"]["steps"]
        if step.get("name") == "Record the last green run on main as Aquarium Core's green state"
    )
    assert record["if"] == "needs.validate.outputs.core_green_tree != ''"
    assert record["env"] == {"TREE": "${{ needs.validate.outputs.core_green_tree }}"}
    outputs = tmp_path / "outputs"
    monkeypatch.setenv("GITHUB_OUTPUT", str(outputs))

    def tree_of(green_sha: str) -> str:
        outputs.write_text("", encoding="utf-8")
        monkeypatch.setenv("GREEN_SHA", green_sha)
        assert workflow.main(["release-core-green"]) == 0
        return outputs.read_text(encoding="utf-8").removeprefix("core_green_tree=").strip()

    assert tree_of("1" * 40) == ""
    tree = tree_of(_git(repo, "rev-parse", "main"))
    workflow.main(["core-green"])
    assert tree == _recorded(repo, "core-green") == _tree(repo, "main")
    shutil.rmtree(repo / ".git" / "aquarium")
    subprocess.run(  # noqa: S603 - the step's own line, on a temporary repository
        ["bash", "-e", "-c", record["run"]],  # noqa: S607 - bash from PATH
        env={**os.environ, "TREE": tree},
        check=True,
    )
    assert _recorded(repo, "core-green") == _tree(repo, "main")


def test_the_ci_runs_the_steps_of_its_own_commit() -> None:
    path = WORKFLOWS / "ci.yml"
    if not path.is_file():
        pytest.skip("no CI here (REL-11)")
    assert "RUNNER_TEMP/workflow.py" not in path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------------------------
# a repository of commits, as the steps find it


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(  # noqa: S603 - fixed git calls on a temporary repository
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _commit(repo: Path, message: str) -> str:
    _git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """main with three commits, the last one on origin/main, and a branch `fix-x` of two more."""
    work = tmp_path / "repo"
    work.mkdir()
    _git(work, "init", "-q", "-b", "main")
    for message in ("chore: start", "feat: one", "feat: two"):
        _commit(work, message)
    _git(work, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(work, "checkout", "-q", "-b", "fix-x")
    _commit(work, "fix: three")
    _commit(work, "fix: four")
    monkeypatch.chdir(work)
    for name in ("EVENT_NAME", "REF", "PR_BASE_SHA", "PUSH_BEFORE", "GREEN_SHA", "GITHUB_OUTPUT"):
        monkeypatch.delenv(name, raising=False)
    return work


def _recorded(repo: Path, name: str) -> str | None:
    path = repo / ".git" / "aquarium" / name
    return path.read_text(encoding="utf-8").strip() if path.is_file() else None


def _tree(repo: Path, commit: str) -> str:
    return _git(repo, "rev-parse", f"{commit}^{{tree}}")


class _Gates:
    """Stands in for `scripts/gates`: records its calls and answers `code`."""

    def __init__(self, code: int = 0) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.code = code

    def __call__(self, *args: str) -> int:
        self.calls.append(args)
        return self.code


@pytest.mark.texts
def test_green_records_the_merge_base_of_a_pull_request(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    main = _git(repo, "rev-parse", "main")
    monkeypatch.setenv("EVENT_NAME", "pull_request")
    monkeypatch.setenv("REF", "refs/pull/3/merge")
    monkeypatch.setenv("PR_BASE_SHA", main)
    assert workflow.main(["green"]) == 0
    assert _recorded(repo, "green") == _tree(repo, main)


@pytest.mark.texts
def test_green_on_main_records_nothing_and_a_push_its_merge_base_with_main(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EVENT_NAME", "push")
    monkeypatch.setenv("REF", "refs/heads/main")
    workflow.main(["green"])
    assert _recorded(repo, "green") is None
    monkeypatch.setenv("REF", "refs/heads/fix-x")
    workflow.main(["green"])
    assert _recorded(repo, "green") == _tree(repo, "main")


@pytest.mark.texts
def test_green_without_origin_main_takes_the_commit_before_the_push(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    before = _git(repo, "rev-parse", "HEAD~1")
    monkeypatch.setenv("EVENT_NAME", "push")
    monkeypatch.setenv("REF", "refs/heads/fix-x")
    monkeypatch.setenv("PUSH_BEFORE", "0" * 40)
    workflow.main(["green"])
    assert _recorded(repo, "green") is None  # a new branch: nothing before it
    monkeypatch.setenv("PUSH_BEFORE", before)
    workflow.main(["green"])
    assert _recorded(repo, "green") == _tree(repo, before)


@pytest.mark.texts
def test_core_green_records_only_a_commit_of_this_history(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GREEN_SHA", "1" * 40)
    workflow.main(["core-green"])
    assert _recorded(repo, "core-green") is None
    assert _recorded(repo, "verify-green") is None
    main = _git(repo, "rev-parse", "main")
    monkeypatch.setenv("GREEN_SHA", main)
    workflow.main(["core-green"])
    assert _recorded(repo, "core-green") == _tree(repo, main)
    assert _recorded(repo, "verify-green") == _tree(repo, main)


@pytest.mark.texts
@pytest.mark.parametrize(
    ("event", "ref", "base"),
    [
        ("pull_request", "refs/pull/3/merge", "main"),
        ("push", "refs/heads/fix-x", "main"),
        ("workflow_dispatch", "refs/heads/fix-x", "main"),
        ("workflow_dispatch", "refs/heads/main", None),
        ("push", "refs/heads/main", "before"),
    ],
)
def test_mutation_mutates_what_changed_since_its_base(
    repo: Path, monkeypatch: pytest.MonkeyPatch, event: str, ref: str, base: str | None
) -> None:
    commits = {"main": _git(repo, "rev-parse", "main"), "before": _git(repo, "rev-parse", "HEAD~1")}
    gates = _Gates()
    monkeypatch.setattr(workflow, "_gates", gates)
    monkeypatch.setenv("EVENT_NAME", event)
    monkeypatch.setenv("REF", ref)
    monkeypatch.setenv("PR_BASE_SHA", commits["main"])
    monkeypatch.setenv("PUSH_BEFORE", commits["before"])
    monkeypatch.setenv("PART", "all")
    assert workflow.main(["mutation"]) == 0
    assert gates.calls == [("mutation",)]
    assert _recorded(repo, "mutation-green") == (_tree(repo, commits[base]) if base else None)


@pytest.mark.texts
def test_mutation_on_main_without_the_commit_before_takes_its_parent(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(workflow, "_gates", _Gates())
    monkeypatch.setenv("EVENT_NAME", "push")
    monkeypatch.setenv("REF", "refs/heads/main")
    monkeypatch.setenv("PUSH_BEFORE", "0" * 40)
    monkeypatch.setenv("PART", "all")
    workflow.main(["mutation"])
    assert _recorded(repo, "mutation-green") == _tree(repo, "HEAD~1")


@pytest.mark.texts
def test_mutation_never_counts_from_before_the_setup_commit(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What the setup step pruned is no change of the project (QUA-11)."""
    setup = _commit(repo, "chore(setup): set up demo from Aquarium v1.3.0")
    _commit(repo, "feat: five")
    gates = _Gates()
    monkeypatch.setattr(workflow, "_gates", gates)
    monkeypatch.setenv("EVENT_NAME", "push")
    monkeypatch.setenv("REF", "refs/heads/fix-x")
    monkeypatch.setenv("PART", "python-1/2")
    monkeypatch.setenv("PACKAGE", "heavy")
    workflow.main(["mutation"])
    assert _recorded(repo, "mutation-green") == _tree(repo, setup)
    assert gates.calls == [("mutation", "--package", "heavy", "--part", "python-1/2")]


@pytest.mark.texts
def test_mutation_falls_back_to_the_last_green_run_on_main(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    green = _git(repo, "rev-parse", "main~1")
    monkeypatch.setattr(workflow, "_gates", _Gates())
    monkeypatch.setenv("EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("REF", "refs/heads/main")
    monkeypatch.setenv("GREEN_SHA", green)
    monkeypatch.setenv("PART", "all")
    workflow.main(["mutation"])
    assert _recorded(repo, "mutation-green") == _tree(repo, green)


@pytest.mark.texts
def test_a_shard_of_the_template_names_its_report_and_mutates_its_part(
    repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    gates = _Gates(code=3)
    monkeypatch.setattr(workflow, "_gates", gates)
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("MUTATION_ALL", "true")
    monkeypatch.setenv("PART", "python-10/12")
    assert workflow.main(["mutation"]) == 3  # the gates' answer is the step's
    assert gates.calls == [("mutation", "--all", "--part", "python-10/12")]
    assert output.read_text(encoding="utf-8") == "artifact_name=mutation-python-10-12\n"
    assert _recorded(repo, "mutation-green") is None


@pytest.mark.parametrize(
    ("part", "args"),
    [
        ("whole", ("check", "--package", "heavy")),
        ("int-2/3", ("check", "--package", "heavy", "--part", "int-2/3")),
        ("image-app", ("check", "--package", "heavy", "--part", "image-app")),
        ("image-gateways", ("check", "--package", "heavy", "--part", "image-gateways")),
    ],
)
def test_check_runs_its_part_of_the_gates(
    monkeypatch: pytest.MonkeyPatch, part: str, args: tuple[str, ...]
) -> None:
    gates = _Gates(code=1)
    monkeypatch.setattr(workflow, "_gates", gates)
    monkeypatch.setenv("PART", part)
    monkeypatch.setenv("PACKAGE", "heavy")
    assert workflow.main(["check"]) == 1
    assert gates.calls == [args]


# ---------------------------------------------------------------------------------------------
# the runner


class _Runs:
    """Stands in for `subprocess.run`: records the commands, runs none."""

    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], **_kwargs: object) -> SimpleNamespace:
        self.commands.append(list(command))
        return SimpleNamespace(returncode=0, stdout="", stderr="")


def _free(monkeypatch: pytest.MonkeyPatch, *gib: int) -> _Runs:
    sizes = iter([size * GIB for size in gib])
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: SimpleNamespace(free=next(sizes)))
    runs = _Runs()
    monkeypatch.setattr(subprocess, "run", runs)
    return runs


def test_disk_frees_a_github_runner_and_refuses_less_than_12_gib(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "github-hosted")
    runs = _free(monkeypatch, 10, 11)
    assert workflow.main(["disk", "release"]) == 1
    assert runs.commands[0][:3] == ["sudo", "rm", "-rf"]
    assert "release: less than 12 GiB free on / (11 GiB available)" in capsys.readouterr().err


@pytest.mark.parametrize("environment", ["self-hosted", ""])
def test_disk_never_clears_a_runner_of_the_project_s_own_or_a_computer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], environment: str
) -> None:
    monkeypatch.setenv("RUNNER_ENVIRONMENT", environment)
    runs = _free(monkeypatch, 10)
    assert workflow.main(["disk"]) == 1
    assert runs.commands == [["df", "-h", "/"]]
    assert "ci: less than 12 GiB free on / (10 GiB available)" in capsys.readouterr().err


def test_disk_with_room_enough_removes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "github-hosted")
    runs = _free(monkeypatch, 30)
    assert workflow.main(["disk"]) == 0
    assert runs.commands == [["df", "-h", "/"]]


def test_images_names_both_images_as_step_outputs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    answers = {"dev": "demo-dev:local\n", "app": "demo:local\n"}
    monkeypatch.setattr(subprocess, "check_output", lambda command, **_kw: answers[command[-1]])
    assert workflow.main(["images"]) == 0
    assert output.read_text(encoding="utf-8") == "dev_image=demo-dev:local\napp_image=demo:local\n"


def test_the_logs_of_a_failed_job_are_gathered_whatever_the_runner_lacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without docker, sudo or git the job still gets its artifact, each gap named in its file."""
    monkeypatch.chdir(tmp_path)
    cache = tmp_path / ".pytest_cache/v/cache"
    cache.mkdir(parents=True)
    (cache / "lastfailed").write_text('{"tests/a.py::t": true}', encoding="utf-8")
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    target = tmp_path / "ci-logs"
    assert workflow.main(["logs", str(target)]) == 0
    assert sorted(p.name for p in target.iterdir()) == [
        "docker-ps.txt",
        "kernel.txt",
        "pytest-lastfailed.json",
        "system.txt",
    ]
    assert "[docker ps -a --no-trunc:" in (target / "docker-ps.txt").read_text(encoding="utf-8")
    assert "$ uname -a" in (target / "system.txt").read_text(encoding="utf-8")


def test_the_logs_hold_every_container_with_its_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    def read(command: list[str]) -> str:
        if command[:3] == ["docker", "ps", "-a"] and "--format" in command:
            return "0123abcd demo-db-1\nnot-an-id x\n4567cdef ../escape\n"
        if command[:2] == ["docker", "logs"]:
            return f"log of {command[-1]}\n"
        return ""

    monkeypatch.setattr(workflow, "_read", read)
    workflow.main(["logs", "ci-logs"])
    logs = tmp_path / "ci-logs"
    assert (logs / "container-demo-db-1.log").read_text(encoding="utf-8") == "log of 0123abcd\n"
    assert sorted(p.name for p in logs.glob("container-*")) == ["container-demo-db-1.log"]


@pytest.mark.parametrize("actor", ["", "a b", "-x", "x" * 40, "../x"])
def test_the_terminal_is_only_for_an_account_of_github(
    monkeypatch: pytest.MonkeyPatch, actor: str
) -> None:
    monkeypatch.setenv("GITHUB_ACTOR", actor)
    monkeypatch.setattr(urllib.request, "urlopen", pytest.fail)
    assert workflow.main(["terminal"]) == 1


class _Keys:
    """GitHub's answer to `https://github.com/<account>.keys`: no key."""

    def __enter__(self) -> _Keys:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return b"\n"


def test_the_terminal_needs_an_ssh_key_of_the_one_who_started_the_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    asked: list[str] = []

    def urlopen(url: str, **_kwargs: object) -> _Keys:
        asked.append(url)
        return _Keys()

    monkeypatch.setenv("GITHUB_ACTOR", "someone")
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(subprocess, "run", pytest.fail)
    assert workflow.main(["terminal"]) == 1
    assert asked == ["https://github.com/someone.keys"]
    assert "someone has no SSH key on GitHub" in capsys.readouterr().err


def test_a_step_output_on_a_computer_goes_to_stdout(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    monkeypatch.setenv("EVENT_NAME", "pull_request")
    monkeypatch.setenv("PART", "python-1/12")
    monkeypatch.setenv("MUTATION_ALL", "true")
    monkeypatch.setattr(workflow, "_gates", _Gates())
    workflow.main(["mutation"])
    assert capsys.readouterr().out == "artifact_name=mutation-python-1-12\n"


def test_the_script_runs_with_the_python_of_the_runner() -> None:
    """GitHub's runners have Python 3.12: the script runs without the dev container."""
    script = blocks.ROOT / "scripts" / "workflow.py"
    assert script.read_text(encoding="utf-8").startswith("#!/usr/bin/env python3\n")
    assert os.access(script, os.X_OK)
    targets = (blocks.ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"scripts/workflow.py" = "py312"' in targets


# ---------------------------------------------------------------------------------------------
# release.yml


def test_the_release_runner_is_github_hosted_or_the_labels_its_variable_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    good = {
        "": "hosted",
        "release-x64": "release-x64",
        '["solo"]': "solo",
        '["self-hosted", "linux", "arm64"]': ["self-hosted", "linux", "arm64"],
    }
    for value, expected in good.items():
        monkeypatch.setenv("RUNNER_X", value)
        assert workflow.release_runner("RUNNER_X", "hosted") == expected, value
    for value in ("[]", '["a b"]', "[1]", '{"x": 1}', "two words", '["ok", "$(x)"]', "[not json"):
        monkeypatch.setenv("RUNNER_X", value)
        with pytest.raises(SystemExit, match="REL-07"):
            workflow.release_runner("RUNNER_X", "hosted")


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project at its tag v1.2.1, with the tags v1.2.0, v1.3.0 and v2.0.0-rc.1 beside it."""
    work = tmp_path / "project"
    (work / "config/build").mkdir(parents=True)
    (work / "config/build/targets.toml").write_text(
        '[toolchain]\narchitectures = ["x86_64", "aarch64"]\n', encoding="utf-8"
    )
    (work / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "1.2.1"\ndescription = "A demo."\n', encoding="utf-8"
    )
    (work / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [1.2.1] - 2026-12-18\n\n- Fixed it.\n\n## [1.2.0]\n\n- Made it.\n",
        encoding="utf-8",
    )
    _git(work, "init", "-q", "-b", "main")
    _git(work, "add", ".")
    _commit(work, "feat: start")
    for tag in ("v1.2.0", "v1.3.0", "v2.0.0-rc.1", "v1.2.1"):
        _git(work, "tag", tag)
    monkeypatch.chdir(work)
    monkeypatch.setenv(
        "PATH", f"{tmp_path / 'no-gh'}:{os.environ['PATH']}".replace(":/usr/local/bin", "")
    )
    monkeypatch.setenv("GH_REPO", "Owner/Demo")
    monkeypatch.setenv("DRY_RUN", "false")
    for name in ("RUNNER_X86_64", "RUNNER_AARCH64"):
        monkeypatch.delenv(name, raising=False)
    return work


def _plan_of(capsys: pytest.CaptureFixture[str]) -> dict[str, str]:
    return dict(line.split("=", 1) for line in capsys.readouterr().out.splitlines())


@pytest.mark.texts
def test_a_patch_of_an_older_line_moves_no_tag_of_a_newer_one(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """REL-08: v1.2.1 after v1.3.0 moves 1.2, not 1 or latest; a pre-release counts for none."""
    monkeypatch.setattr(workflow, "_last_green_on_main", lambda _repo: "")
    monkeypatch.setattr(workflow, "_ci_green_for", lambda *_args: False)
    monkeypatch.setenv("TAG", "v1.2.1")
    assert workflow.main(["release-plan"]) == 0
    plan = _plan_of(capsys)
    assert (plan["latest"], plan["major_latest"], plan["minor_latest"]) == (
        "false",
        "false",
        "true",
    )
    assert (plan["should_run"], plan["publish"], plan["image_name"]) == (
        "true",
        "true",
        "owner/demo",
    )
    assert (plan["version"], plan["major"], plan["minor"], plan["prerelease"]) == (
        "1.2.1",
        "1",
        "2",
        "false",
    )
    assert (plan["program"], plan["gates_already_green"]) == ("demo", "false")
    assert [entry["part"] for entry in json.loads(plan["full_matrix"])] == [
        "checks", "tests", "browser", "image", "checks", "tests", "browser", "image",
    ]  # fmt: skip
    assert plan["commit_sha"] == _git(project, "rev-parse", "HEAD")


@pytest.mark.texts
@pytest.mark.parametrize(
    ("tag", "version", "message"),
    [
        ("v1.2", "1.2.1", "is not a valid SemVer tag"),
        ("v1.2.1-dev.1", "1.2.1", "is not a valid SemVer tag"),
        ("v1.2.1", "1.2.2", "pyproject.toml version is '1.2.2', expected '1.2.1'"),
    ],
)
def test_the_release_refuses_a_tag_that_is_no_release_of_the_project(
    project: Path, monkeypatch: pytest.MonkeyPatch, tag: str, version: str, message: str
) -> None:
    text = (project / "pyproject.toml").read_text(encoding="utf-8")
    (project / "pyproject.toml").write_text(text.replace("1.2.1", version), encoding="utf-8")
    monkeypatch.setenv("TAG", tag)
    with pytest.raises(SystemExit, match=re.escape(message)):
        workflow.main(["release-plan"])


@pytest.mark.texts
def test_the_release_needs_the_tag_checked_out(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit(project, "feat: later")
    monkeypatch.setenv("TAG", "v1.2.1")
    with pytest.raises(SystemExit, match="expected tag commit"):
        workflow.main(["release-plan"])


@pytest.mark.texts
def test_the_template_releases_nothing_with_the_projects_workflow(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / ".github/workflows").mkdir(parents=True)
    (project / ".github/workflows/standards-release.yml").write_text("name: x\n", encoding="utf-8")
    monkeypatch.setenv("TAG", "v1.2.1")
    workflow.main(["release-plan"])
    plan = _plan_of(capsys)
    assert (plan["should_run"], plan["publish"], plan["green_sha"]) == ("false", "false", "")


@pytest.mark.texts
@pytest.mark.usefixtures("project")
def test_the_release_notes_are_the_tag_s_section_of_the_changelog(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    for name, value in (("VERSION", "1.2.1"), ("TAG", "v1.2.1"), ("REPO", "owner/demo")):
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PRERELEASE", "true")
    monkeypatch.setenv("IS_PRIVATE", "true")
    assert workflow.main(["release-notes"]) == 0
    notes = (tmp_path / "release-notes.md").read_text(encoding="utf-8")
    assert notes.startswith("A demo.\n\n> **Pre-release:**")
    assert "## [1.2.1] - 2026-12-18\n\n- Fixed it.\n\n_Note: Artifact attestations" in notes
    assert "Made it" not in notes
    assert notes.endswith(
        "All versions: [CHANGELOG.md](https://github.com/owner/demo/blob/v1.2.1/CHANGELOG.md)\n"
    )
    monkeypatch.setenv("VERSION", "9.9.9")
    with pytest.raises(SystemExit, match=re.escape("no section for 9.9.9")):
        workflow.main(["release-notes"])


def test_the_digest_of_an_architecture_is_kept_and_never_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setenv("ARCH", "aarch64")
    monkeypatch.setenv("DIGEST", "")
    assert workflow.main(["digest"]) == 1
    monkeypatch.setenv("DIGEST", "sha256:abc")
    assert workflow.main(["digest"]) == 0
    kept = tmp_path / "release-assets/digests/aarch64.digest"
    assert kept.read_text(encoding="utf-8") == "sha256:abc\n"


def test_a_changed_patch_builds_the_dev_image_anew(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cached image with the old patch would hide the new one from every test."""
    monkeypatch.chdir(tmp_path)
    keys = [workflow._lock_hash()]
    patches = tmp_path / "config/build/patches"
    patches.mkdir(parents=True)
    for name, text in (("a-1.patch", "one"), ("a-1.patch", "two"), ("b-1.patch", "one")):
        (patches / name).write_text(text, encoding="utf-8")
        keys.append(workflow._lock_hash())
    assert len(set(keys)) == len(keys)
