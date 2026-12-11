"""scripts/dev loads the toolchain before a build and lets the update run without it (REL-02).

It loads nothing while the Docker engine does not answer this user (CTR-01).

It activates the Git hooks (GIT-04) without getting in the way of a call beside it.
"""

import os
import shutil
import subprocess
from pathlib import Path

from conftest import ROOT

FETCH = """#!/bin/sh
echo fetch >>"$DOCKER_LOG"
echo 'update_toolchain: 0 loaded, 1 failed' >&2
exit 1
"""
DOCKER = """#!/bin/sh
echo "$*" >>"$DOCKER_LOG"
case "$*" in *"config --images"*) echo dev-image ;; esac
"""
# Git without the settings of this computer, as in a fresh clone.
GIT_ENV = {
    **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def _dev(
    tmp_path: Path, *args: str, docker: str = DOCKER
) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run a copy of scripts/dev with a failing fetch and a Docker that records its calls."""
    project, tools = tmp_path / "project", tmp_path / "bin"
    (project / "scripts").mkdir(parents=True)
    tools.mkdir()
    shutil.copy(ROOT / "scripts" / "dev", project / "scripts" / "dev")
    fetch = project / "scripts" / "update_toolchain"
    fetch.write_text(FETCH, encoding="utf-8")
    (tools / "docker").write_text(docker, encoding="utf-8")
    for script in (fetch, tools / "docker"):
        script.chmod(0o755)
    log = tmp_path / "docker.log"
    env = {k: v for k, v in GIT_ENV.items() if not k.startswith("AQUARIUM_DEV")}
    env |= {"PATH": f"{tools}:{env['PATH']}", "DOCKER_LOG": str(log)}
    done = subprocess.run(  # noqa: S603 - the copied script, a list without shell
        [str(project / "scripts" / "dev"), *args],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return done, log.read_text(encoding="utf-8") if log.exists() else ""


def test_a_failed_fetch_stops_a_build(tmp_path: Path) -> None:
    done, docker = _dev(tmp_path, "true")
    assert done.returncode != 0
    assert "build" not in docker
    assert " run " not in docker


def test_the_update_runs_although_files_in_no_release_are_missing(tmp_path: Path) -> None:
    done, docker = _dev(tmp_path, "--no-build", "python3", "scripts/toolchain.py", "update")
    assert done.returncode == 0, done.stderr
    assert "the update loads what is missing" in done.stderr
    assert "build" not in docker
    assert "run --rm -T dev python3 scripts/toolchain.py update" in docker


def _refusing(message: str) -> str:
    """A Docker whose client works and whose engine refuses with the message."""
    return f"""#!/bin/sh
echo "$*" >>"$DOCKER_LOG"
case "$*" in version*) echo '{message}' >&2; exit 1 ;; esac
"""


def test_a_user_without_access_to_the_engine_loads_nothing_and_learns_how_to_check(
    tmp_path: Path,
) -> None:
    refused = (
        "permission denied while trying to connect to the Docker daemon socket at "
        "unix:///var/run/docker.sock"
    )
    done, docker = _dev(tmp_path, "true", docker=_refusing(refused))
    assert done.returncode == 1
    assert "fetch" not in docker
    assert "build" not in docker
    assert "this user may not use it" in done.stderr
    assert "docker version" in done.stderr
    assert "root rights" in done.stderr
    assert "new session" in done.stderr


def test_an_engine_that_does_not_answer_stops_before_the_fetch(tmp_path: Path) -> None:
    done, docker = _dev(
        tmp_path, "true", docker=_refusing("Cannot connect to the Docker daemon. Is it running?")
    )
    assert done.returncode == 1
    assert "fetch" not in docker
    assert "does not answer" in done.stderr
    assert "Docker said: Cannot connect" in done.stderr


def _repository(tmp_path: Path) -> Path:
    """The project as a Git repository, before scripts/dev is copied into it."""
    project = tmp_path / "project"
    project.mkdir()
    _git(project, "init", "-q")
    return project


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


def test_the_first_call_activates_the_git_hooks(tmp_path: Path) -> None:
    project = _repository(tmp_path)
    done, _ = _dev(tmp_path, "--no-build", "true")
    assert done.returncode == 0, done.stderr
    assert _git(project, "config", "--get", "core.hooksPath") == "scripts/hooks\n"


def test_a_call_beside_one_that_writes_gits_configuration_goes_on(tmp_path: Path) -> None:
    # The hooks are active, and another call holds Git's lock on its configuration this moment.
    project = _repository(tmp_path)
    _git(project, "config", "core.hooksPath", "scripts/hooks")
    (project / ".git" / "config.lock").touch()
    done, docker = _dev(tmp_path, "--no-build", "true")
    assert done.returncode == 0, done.stderr
    assert "run --rm -T dev true" in docker
