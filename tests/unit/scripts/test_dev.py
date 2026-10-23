"""scripts/dev loads the toolchain before a build and lets the update run without it (REL-02)."""

import os
import shutil
import subprocess
from pathlib import Path

from conftest import ROOT

FETCH = "#!/bin/sh\necho 'update_toolchain: 0 loaded, 1 failed' >&2\nexit 1\n"
DOCKER = """#!/bin/sh
echo "$*" >>"$DOCKER_LOG"
case "$*" in *"config --images"*) echo dev-image ;; esac
"""


def _dev(tmp_path: Path, *args: str) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run a copy of scripts/dev with a failing fetch and a Docker that records its calls."""
    project, tools = tmp_path / "project", tmp_path / "bin"
    (project / "scripts").mkdir(parents=True)
    tools.mkdir()
    shutil.copy(ROOT / "scripts" / "dev", project / "scripts" / "dev")
    fetch = project / "scripts" / "update_toolchain"
    fetch.write_text(FETCH, encoding="utf-8")
    (tools / "docker").write_text(DOCKER, encoding="utf-8")
    for script in (fetch, tools / "docker"):
        script.chmod(0o755)
    log = tmp_path / "docker.log"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "AQUARIUM_DEV"))}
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
