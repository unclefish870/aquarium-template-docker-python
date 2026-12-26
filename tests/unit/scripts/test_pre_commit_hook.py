"""The pre-commit hook keeps the changes that are not staged safe while the hooks run (QUA-14).

pre-commit sets them aside as a patch and puts them back after; the patch lies in the Git folder,
which the dev container sees, so that a container stopped hard leaves it on the host.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import blocks

ROOT = blocks.ROOT
GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

# pre-commit as it runs in the container: the changes that are not staged go into a patch and the
# files back to what is staged; a run that ends puts them back, a container stopped hard does not.
PRE_COMMIT = """#!/bin/sh
echo "$PRE_COMMIT_HOME" > "$HOME_SEEN"
patch="$PRE_COMMIT_HOME/patch2-$$"
git diff --binary > "$patch"
git checkout -- .
[ "$STOPPED" = 1 ] && exit 137
git apply "$patch"
exit "$STATUS"
"""


def _git(project: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603 - git with fixed arguments
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=project,
        env=GIT_ENV,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def _project(tmp_path: Path) -> Path:
    """A repository with the hook, a committed file and a change of it that is not staged."""
    project = tmp_path / "project"
    (project / "scripts" / "hooks").mkdir(parents=True)
    shutil.copy(ROOT / "scripts/hooks/pre-commit", project / "scripts/hooks/pre-commit")
    (project / "scripts" / "dev").write_text(PRE_COMMIT, encoding="utf-8")
    (project / "scripts" / "dev").chmod(0o755)
    _git(project, "init", "-q")
    _git(project, "config", "user.name", "Test")
    _git(project, "config", "user.email", "test@example.org")
    (project / "notes.txt").write_text("staged\n", encoding="utf-8")
    _git(project, "add", "--all")
    _git(project, "commit", "-q", "-m", "chore: start")
    (project / "notes.txt").write_text("staged\nnot staged yet\n", encoding="utf-8")
    return project


def _hook(project: Path, *, stopped: bool, status: int = 0) -> subprocess.CompletedProcess[str]:
    env = GIT_ENV | {
        "HOME_SEEN": str(project.parent / "home-seen"),
        "STOPPED": "1" if stopped else "0",
        "STATUS": str(status),
    }
    return subprocess.run(  # noqa: S603 - the copied hook, a list without shell
        [shutil.which("bash") or "bash", "scripts/hooks/pre-commit"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("status", [0, 1])
def test_a_run_that_ends_puts_the_changes_back_and_its_patch_goes(
    tmp_path: Path, status: int
) -> None:
    project = _project(tmp_path)
    patches = project / ".git" / "aquarium" / "pre-commit"
    patches.mkdir(parents=True)
    (patches / "patch1-1").write_text("of an earlier run that was stopped\n", encoding="utf-8")

    done = _hook(project, stopped=False, status=status)

    assert done.returncode == status
    seen = (project.parent / "home-seen").read_text(encoding="utf-8").strip()
    assert Path(seen) == patches.resolve()
    assert (project / "notes.txt").read_text(encoding="utf-8") == "staged\nnot staged yet\n"
    assert sorted(path.name for path in patches.iterdir()) == ["patch1-1"]


def test_a_container_stopped_hard_leaves_the_patch_and_the_hook_names_it(tmp_path: Path) -> None:
    project = _project(tmp_path)

    done = _hook(project, stopped=True)

    assert done.returncode == 137
    assert (project / "notes.txt").read_text(encoding="utf-8") == "staged\n"
    (patch,) = (project / ".git" / "aquarium" / "pre-commit").glob("patch*")
    assert f"git apply {patch}" in done.stderr
    _git(project, "apply", str(patch))
    assert (project / "notes.txt").read_text(encoding="utf-8") == "staged\nnot staged yet\n"


# Docker as scripts/dev calls it: the image is there, and a run shows its arguments.
DOCKER = """#!/bin/sh
case "$*" in
  *"config --images dev"*) echo aquarium-dev ;;
  "image inspect"*) exit 0 ;;
  *" run "*) printf '%s\\n' "$@" ;;
esac
"""


@pytest.mark.parametrize("where", ["inside", "outside", "unset"])
def test_scripts_dev_gives_the_container_the_folder_of_the_patches(
    tmp_path: Path, where: str
) -> None:
    """Inside the project the folder is below /app; outside (a worktree's shared Git folder) at its
    own path, which scripts/dev mounts."""
    project = tmp_path / "project"
    (project / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts/dev", project / "scripts/dev")
    (project / "scripts" / "update_toolchain").write_text("#!/bin/sh\n", encoding="utf-8")
    (project / "scripts" / "update_toolchain").chmod(0o755)
    _git(project, "init", "-q")
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "docker").write_text(DOCKER, encoding="utf-8")
    (tools / "docker").chmod(0o755)
    folder = {
        "inside": project / ".git" / "aquarium" / "pre-commit",
        "outside": tmp_path / "common" / "aquarium" / "pre-commit",
        "unset": None,
    }[where]
    env = {
        k: v for k, v in GIT_ENV.items() if k not in {"AQUARIUM_DEV_CONTAINER", "PRE_COMMIT_HOME"}
    }
    env["PATH"] = f"{tools}{os.pathsep}{os.environ['PATH']}"
    if folder is not None:
        folder.mkdir(parents=True)
        env["PRE_COMMIT_HOME"] = str(folder)

    done = subprocess.run(  # noqa: S603 - the copied script, a list without shell
        [shutil.which("bash") or "bash", "scripts/dev", "--no-build", "true"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )

    given = [line for line in done.stdout.splitlines() if line.startswith("PRE_COMMIT_HOME=")]
    expected = {
        "inside": ["PRE_COMMIT_HOME=/app/.git/aquarium/pre-commit"],
        "outside": [f"PRE_COMMIT_HOME={folder.resolve() if folder else ''}"],
        "unset": [],
    }[where]
    assert given == expected


@pytest.mark.texts
def test_the_tests_a_commit_runs_see_neither_its_index_nor_its_hook(tmp_path: Path) -> None:
    """A commit's hooks run the tests with `GIT_INDEX_FILE` of the project and the variables of
    scripts/hooks/pre-commit (scripts/dev passes them on); tests/conftest.py removes them, else
    `git add` in a throwaway repository writes into that index and scripts/dev in a test passes the
    hook's folder on."""
    index = tmp_path / "index-of-the-commit"
    env = GIT_ENV | {
        "GIT_INDEX_FILE": str(index),
        "PRE_COMMIT_HOME": str(ROOT / ".git" / "aquarium" / "pre-commit"),
        "AQUARIUM_COMMIT": "amend",
    }
    tests = [
        "tests/unit/scripts/test_pre_commit_hook.py::"
        "test_a_container_stopped_hard_leaves_the_patch_and_the_hook_names_it",
        "tests/unit/scripts/test_dev.py::"
        "test_a_call_beside_one_that_writes_gits_configuration_goes_on",
    ]
    options = ["-q", "-p", "no:randomly", "-p", "no:cacheprovider", "--no-cov"]

    done = subprocess.run(  # noqa: S603 - pytest of this suite, a list without shell
        [sys.executable, "-m", "pytest", *tests, *options],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == 0, done.stdout + done.stderr
    assert "2 passed" in done.stdout
    assert not index.exists()
