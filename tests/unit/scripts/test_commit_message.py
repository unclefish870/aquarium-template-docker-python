"""GIT-08: the commit-msg hook checks the form of a message, not what it says."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import commit_message

ROOT = Path(commit_message.__file__).resolve().parents[1]

GOOD = """\
fix(db): prevent lock timeouts under concurrent writes

Retry transient lock errors so that bursts of writes from several
workers no longer fail; see https://example.org/a/very/long/link/that/is/allowed/to/be/long

Refs: M4-S1, M4-S1-AC2
# Please enter the commit message for your changes.
# ------------------------ >8 ------------------------
diff --git a/a.py b/a.py with a line far longer than seventy-two characters, below the scissors
"""


@pytest.mark.parametrize(
    "message",
    [
        GOOD,
        "chore(deps): pin runtime packages\n\nRefs: M3-S2\n",
        "feat(api)!: require an explicit schema version\n",
        "docs: name the gates\n\n",
        "Merge milestone M2: invoices\n",
        "fixup! fix(db): prevent lock timeouts\n",
        'Revert "feat(api): require an explicit schema version"\n\nThis reverts commit 1a2b3c4.\n',
    ],
)
def test_a_message_in_the_form_of_git_08_passes(message: str) -> None:
    assert commit_message.problems(message) == []


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        ("", "empty"),
        ("# only a comment\n", "empty"),
        ("fixed issue\n", "is not '<type>(<scope>): <subject>'"),
        ("feature: add an export\n", "is not '<type>(<scope>): <subject>'"),
        ("feat(API): add an export\n", "is not '<type>(<scope>): <subject>'"),
        ("feat: Added new endpoint\n", "starts in lowercase"),
        ("fix: keep the last row.\n", "does not end with a period"),
        ("feat: " + "x" * 67 + "\n", "73 characters, at most 72"),
        ("fix: keep the last row\nThe reader dropped it.\n", "blank line"),
        ("fix: keep the last row\n\n" + "y" * 73 + "\n", "line 3 has 73 characters"),
    ],
)
def test_a_message_against_git_08_is_refused_with_the_reason(message: str, problem: str) -> None:
    assert any(problem in found for found in commit_message.problems(message))


def test_the_hook_names_each_problem_and_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    message = tmp_path / "COMMIT_EDITMSG"
    message.write_text("feat: Added new endpoint.\n", encoding="utf-8")
    assert commit_message.main(["commit-msg", str(message)]) == 1
    err = capsys.readouterr().err
    assert "starts in lowercase" in err and "period" in err and "(GIT-08)" in err
    message.write_text("feat: add an export\n", encoding="utf-8")
    assert commit_message.main(["commit-msg", str(message)]) == 0


def _hook_project(tmp_path: Path, message: str) -> Path:
    """A project with the hook, the script, a scripts/dev that only says how it was called."""
    project = tmp_path / "project"
    (project / "scripts" / "hooks").mkdir(parents=True)
    for name in ("scripts/hooks/commit-msg", "scripts/commit_message.py"):
        shutil.copy(ROOT / name, project / name)
    (project / "scripts" / "dev").write_text('#!/bin/sh\necho "dev $*"\n', encoding="utf-8")
    (project / "scripts" / "dev").chmod(0o755)
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", "init", "-q"], cwd=project, env=env, check=True)  # noqa: S607 - git from PATH
    (project / ".git" / "COMMIT_EDITMSG").write_text(message, encoding="utf-8")
    return project


def _commit_msg(project: Path, python3: str | None) -> subprocess.CompletedProcess[str]:
    """The hook as Git runs it, with `python3` on the PATH as given: None for none."""
    tools = project.parent / "tools"
    tools.mkdir()
    for name in ("git", "dirname", "basename"):
        (tools / name).symlink_to(shutil.which(name) or name)
    if python3 is not None:
        (tools / "python3").write_text(python3, encoding="utf-8")
        (tools / "python3").chmod(0o755)
    return subprocess.run(  # noqa: S603 - the copied hook, a list without shell
        [shutil.which("bash") or "bash", "scripts/hooks/commit-msg", ".git/COMMIT_EDITMSG"],
        cwd=project,
        env={"PATH": str(tools), "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(project.parent)},
        capture_output=True,
        text=True,
        check=False,
    )


CURRENT = f'#!/bin/sh\nexec "{sys.executable}" "$@"\n'
OLD = "#!/bin/sh\nexit 1\n"  # a python3 older than 3.9 answers the version check with 1


def test_the_hook_checks_with_the_hosts_python3_of_3_9_or_newer(tmp_path: Path) -> None:
    """GIT-08: the host's python3 checks the message; the dev container is not needed."""
    done = _commit_msg(_hook_project(tmp_path / "good", "feat: add an export\n"), CURRENT)
    assert (done.returncode, done.stdout) == (0, "")
    done = _commit_msg(_hook_project(tmp_path / "bad", "feat: Added an export.\n"), CURRENT)
    assert done.returncode == 1
    assert "starts in lowercase" in done.stderr
    assert "dev " not in done.stdout


@pytest.mark.parametrize("python3", [None, OLD])
def test_the_hook_checks_in_the_dev_container_without_such_a_python3(
    tmp_path: Path, python3: str | None
) -> None:
    """CTR-01: without a python3 of 3.9 or newer on the host the dev container checks it."""
    done = _commit_msg(_hook_project(tmp_path, "feat: add an export\n"), python3)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == "dev python3 scripts/commit_message.py .git/COMMIT_EDITMSG\n"
