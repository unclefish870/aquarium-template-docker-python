"""A commit message of Aquarium itself: its form, no traces (scripts/maintain/check_commit.py)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from blocks import ROOT
from maintain import check_commit

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

GOOD = """\
feat: add issue forms for bugs and wishes

Three forms ask for what is needed to act on a report.
# Please enter the commit message for your changes. Kommentare und mehr
# ------------------------ >8 ------------------------
diff below the scissors, und mehr
"""


def test_a_message_in_form_and_without_traces_passes() -> None:
    assert check_commit.problems(GOOD) == []


def test_unfinished_work_is_handed_over_in_the_form_of_every_commit() -> None:
    """MAINTAINING.md, Handing over unfinished work: the example named there passes."""
    subject = "feat(jobs): add the approval state to the job table"
    missing = "Unfinished: the page and its tests are missing."
    rules = " ".join((ROOT / "MAINTAINING.md").read_text(encoding="utf-8").split())
    assert (
        f'(`{subject}`, then a line that begins with `Unfinished:`, such as "{missing}")' in rules
    )
    assert check_commit.problems(f"{subject}\n\n{missing}\n") == []


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        ("feat: Added a form.\n", "(GIT-08)"),
        (
            "feat: add a form\n\nCo-" + "Authored-By: Cla" + "ude <a@example.org>\n",
            "line of an AI tool",
        ),
        ("feat: add a form\n\nWir haben " + "das gebaut.\n", "German"),
        ("feat: add a form for " + "E" + "1016\n", "decision number"),
        ("feat: add a form\n", "needs a body"),
        ("feat: add a form\n\n\n", "needs a body"),
    ],
)
def test_a_message_against_the_rules_is_refused_with_the_reason(message: str, problem: str) -> None:
    assert any(problem in found for found in check_commit.problems(message))


def test_the_check_names_each_problem_and_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    message = tmp_path / "COMMIT_EDITMSG"
    message.write_text("feat: Added it f" + "ür dich.\n", encoding="utf-8")
    assert check_commit.main(["check_commit", str(message)]) == 1
    err = capsys.readouterr().err
    assert "starts in lowercase" in err and "German" in err
    message.write_text(GOOD, encoding="utf-8")
    assert check_commit.main(["check_commit", str(message)]) == 0


@pytest.mark.parametrize(
    "message", ['Revert "feat: add a form"\n', "fixup! feat: add a form\n", "Merge branch 'x'\n"]
)
def test_a_message_git_writes_needs_no_body(message: str) -> None:
    assert check_commit.problems(message) == []


def test_a_message_file_that_is_missing_ends_with_a_message(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="COMMIT_EDITMSG"):
        check_commit.main(["check_commit", str(tmp_path / "COMMIT_EDITMSG")])


def test_the_check_needs_the_message_file(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        check_commit.main(["check_commit"])
    assert "MESSAGE_FILE" in capsys.readouterr().err


def _repository(tmp_path: Path, message: str) -> Path:
    """A repository with the hook, the form check and the maintenance tools."""
    project = tmp_path / "project"
    (project / "scripts" / "hooks").mkdir(parents=True)
    shutil.copy(ROOT / "scripts/hooks/commit-msg", project / "scripts/hooks/commit-msg")
    shutil.copy(ROOT / "scripts/commit_message.py", project / "scripts/commit_message.py")
    shutil.copytree(ROOT / "scripts/maintain", project / "scripts/maintain")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", "init", "-q"], cwd=project, env=env, check=True)  # noqa: S607 - git from PATH
    (project / ".git" / "COMMIT_EDITMSG").write_text(message, encoding="utf-8")
    return project


def _hook(project: Path) -> subprocess.CompletedProcess[str]:
    tools = project.parent / "tools"
    tools.mkdir()
    for name in ("git", "dirname", "basename"):
        (tools / name).symlink_to(shutil.which(name) or name)
    (tools / "python3").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    (tools / "python3").chmod(0o755)
    return subprocess.run(  # noqa: S603 - the copied hook, a list without shell
        [shutil.which("bash") or "bash", "scripts/hooks/commit-msg", ".git/COMMIT_EDITMSG"],
        cwd=project,
        env={"PATH": str(tools), "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(project.parent)},
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_hook_checks_the_traces_where_the_maintenance_tools_are(tmp_path: Path) -> None:
    done = _hook(_repository(tmp_path / "good", GOOD))
    assert (done.returncode, done.stderr) == (0, "")
    done = _hook(
        _repository(
            tmp_path / "bad", "feat: add it\n\nCo-" + "Authored-By: Cla" + "ude <a@b.org>\n"
        )
    )
    assert done.returncode == 1
    assert "line of an AI tool" in done.stderr
