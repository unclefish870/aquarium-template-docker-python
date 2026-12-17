"""A hook of one's own in .git/hooks runs after the project's hook (GIT-04, docs/development.md).

core.hooksPath points to scripts/hooks, so Git leaves .git/hooks alone; each of the project's hooks
hands over to one there with its name, executable, after its own check: it can add a check, never
skip one.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from blocks import ROOT

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
# A hook of one's own: it notes its arguments and what came on standard input, and ends as told.
PERSONAL = """#!/bin/sh
{{ echo "args: $*"; cat; }} > "$(dirname "$0")/../../ran-{name}"
exit {status}
"""


def _project(tmp_path: Path, *hooks: str) -> Path:
    project = tmp_path / "project"
    (project / "scripts" / "hooks").mkdir(parents=True)
    for name in hooks:
        shutil.copy(ROOT / "scripts/hooks" / name, project / "scripts/hooks" / name)
    shutil.copy(ROOT / "scripts/commit_message.py", project / "scripts/commit_message.py")
    subprocess.run(["git", "init", "-q"], cwd=project, env=ENV, check=True)  # noqa: S607 - git from PATH
    return project


def _personal(project: Path, name: str, status: int = 0) -> None:
    hook = project / ".git" / "hooks" / name
    hook.write_text(PERSONAL.format(name=name, status=status), encoding="utf-8")
    hook.chmod(0o755)


def _run(
    project: Path, hook: str, *args: str, stdin: str = "", **env: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - the copied hook, a list without shell
        [shutil.which("bash") or "bash", f"scripts/hooks/{hook}", *args],
        cwd=project,
        env={**ENV, **env},
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


def _ran(project: Path, name: str) -> str | None:
    note = project / f"ran-{name}"
    return note.read_text(encoding="utf-8") if note.exists() else None


@pytest.mark.parametrize("status", [0, 3])
def test_pre_push_hands_over_with_arguments_and_standard_input(tmp_path: Path, status: int) -> None:
    project = _project(tmp_path, "pre-push")
    line = "refs/heads/a 1111 refs/heads/a 0000\n"
    assert _run(project, "pre-push", "origin", "https://example.org", stdin=line).returncode == 0
    _personal(project, "pre-push", status)
    done = _run(project, "pre-push", "origin", "https://example.org", stdin=line)
    assert done.returncode == status
    assert _ran(project, "pre-push") == f"args: origin https://example.org\n{line}"


def test_commit_msg_hands_over_only_after_a_message_in_form(tmp_path: Path) -> None:
    project = _project(tmp_path, "commit-msg")
    _personal(project, "commit-msg")
    message = project / ".git" / "COMMIT_EDITMSG"
    message.write_text("feat: Added it.\n", encoding="utf-8")
    assert _run(project, "commit-msg", ".git/COMMIT_EDITMSG").returncode == 1
    assert _ran(project, "commit-msg") is None
    message.write_text("feat: add it\n", encoding="utf-8")
    assert _run(project, "commit-msg", ".git/COMMIT_EDITMSG").returncode == 0
    assert _ran(project, "commit-msg") == "args: .git/COMMIT_EDITMSG\n"


@pytest.mark.parametrize("gates", [0, 1])
def test_pre_commit_hands_over_only_after_green_gates(tmp_path: Path, gates: int) -> None:
    project = _project(tmp_path, "pre-commit")
    (project / "scripts" / "dev").write_text(f"#!/bin/sh\nexit {gates}\n", encoding="utf-8")
    (project / "scripts" / "dev").chmod(0o755)
    _personal(project, "pre-commit")
    done = _run(project, "pre-commit")
    assert done.returncode == gates
    assert (_ran(project, "pre-commit") is not None) == (gates == 0)
