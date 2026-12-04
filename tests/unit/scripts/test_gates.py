"""Unit tests for the parts of scripts/gates that decide what a run tests and records (QUA-14)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import blocks

GATES = blocks.ROOT / "scripts" / "gates"
# Git without the user's or the system's settings, so that only what a test sets counts.
GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def _function(name: str) -> str:
    """The source of the shell function `name` in scripts/gates."""
    found = re.search(rf"^{name}\(\) {{.*?^}}$", GATES.read_text(encoding="utf-8"), re.M | re.S)
    assert found, name
    return found.group(0)


def _bash(script: str, *args: str, cwd: Path, env: dict[str, str]) -> str:
    """The output of `script` in bash with the options of scripts/gates; fails on its error."""
    done = subprocess.run(  # noqa: S603 - bash with a fixed script, a list without shell
        [shutil.which("bash") or "bash", "-c", f"set -euo pipefail\n{script}", "gates", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603 - git with fixed arguments
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=repo,
        env=GIT_ENV,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def test_changed_since_lists_a_moved_file_under_its_old_and_its_new_path(tmp_path: Path) -> None:
    """QUA-14: a file of Aquarium Core moved elsewhere still counts as a change of it."""
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "diff.renames", "true")
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "kernel.py").write_text("value = 1\n" * 20, encoding="utf-8")
    _git(tmp_path, "add", "--all")
    (tmp_path / "green").write_text(_git(tmp_path, "write-tree") + "\n", encoding="utf-8")
    _git(tmp_path, "mv", "core/kernel.py", "project.py")
    tree = _git(tmp_path, "write-tree")
    script = f'{_function("changed_since")}\nchanged_since "$1" "$2"'

    assert _bash(script, "green", tree, cwd=tmp_path, env=GIT_ENV).split() == [
        "core/kernel.py",
        "project.py",
    ]
    assert _bash(script, "never-recorded", tree, cwd=tmp_path, env=GIT_ENV) == "*\n"
    (tmp_path / "unknown").write_text("0" * 40 + "\n", encoding="utf-8")
    assert _bash(script, "unknown", tree, cwd=tmp_path, env=GIT_ENV) == "*\n"


# changed_since answers with $CHANGED; scripts/core_changed.py reads it and ends with $STATUS.
_STUBS = """
changed_since() { printf '%s' "$CHANGED"; }
python3() { cat >/dev/null; return "$STATUS"; }
"""


@pytest.mark.parametrize(
    ("depth", "changed", "status", "left_out"),
    [
        ("standard", "src/app/kernel/errors.py\n", 0, False),  # Aquarium Core changed
        ("standard", "src/app/modules/invoices/bill.py\n", 1, True),  # only the project changed
        ("short", "src/app/modules/invoices/bill.py\n", 1, True),
        ("standard", "", 0, True),  # nothing changed since Core's last green run
        ("standard", "src/app/kernel/errors.py\n", 2, False),  # core_changed.py failed
        ("standard", "src/app/kernel/errors.py\n", 127, False),  # no python3
        ("thorough", "src/app/modules/invoices/bill.py\n", 1, False),  # thorough runs everything
    ],
)
def test_core_tests_are_left_out_only_when_core_changed_answers_unchanged(
    tmp_path: Path, depth: str, changed: str, status: int, left_out: bool
) -> None:
    """QUA-14: only the answer 1 leaves Aquarium Core's tests out; a failure never does."""
    script = (
        f"{_function('core_tests_needed')}\n{_STUBS}\n"
        "if core_tests_needed tree; then echo run\n"
        'else echo "left out $AQUARIUM_PROJECT_TESTS_ONLY"; fi'
    )
    env = {key: value for key, value in os.environ.items() if key != "AQUARIUM_PROJECT_TESTS_ONLY"}
    env |= {"DEPTH": depth, "CORE_GREEN": "core-green", "CHANGED": changed, "STATUS": str(status)}

    output = _bash(script, cwd=tmp_path, env=env).splitlines()

    assert output[-1] == ("left out 1" if left_out else "run")
    assert any("core_changed.py failed" in line for line in output) == (status not in {0, 1})


@pytest.mark.parametrize("changed", ["", "src/app/modules/invoices/bill.py\n"])
def test_core_tests_run_when_the_changes_since_cores_last_green_run_are_unknown(
    tmp_path: Path, changed: str
) -> None:
    """QUA-14: a list of changes that failed (a damaged Git, no memory) never leaves them out."""
    script = (
        f"{_function('core_tests_needed')}\n{_STUBS}\n"
        'changed_since() { printf "%s" "$CHANGED"; return 128; }\n'
        "if core_tests_needed tree; then echo run\n"
        'else echo "left out $AQUARIUM_PROJECT_TESTS_ONLY"; fi'
    )
    env = {key: value for key, value in os.environ.items() if key != "AQUARIUM_PROJECT_TESTS_ONLY"}
    env |= {"DEPTH": "standard", "CORE_GREEN": "core-green", "CHANGED": changed, "STATUS": "1"}

    output = _bash(script, cwd=tmp_path, env=env).splitlines()

    assert output == [
        "== the changes since Aquarium Core's last green run are unknown: its tests run (QUA-14)",
        "run",
    ]


def test_only_a_green_full_records_the_last_green_state_of_aquarium_core() -> None:
    """QUA-14: `check` runs a selection, so only a `full` that ran Core's tests records it."""
    gates = GATES.read_text(encoding="utf-8")
    cases = gates.split("\ncase ${1:-} in\n", 1)[1]
    branches = dict(re.findall(r"^  ([a-z-]+)\)(.*?);;$", cases, re.M | re.S))

    assert "CORE_GREEN" not in _function("check_code")
    recorded = 'if ((core_ran)); then record "$CORE_GREEN.pending" "$tree"; fi'
    assert recorded in _function("full_code")
    assert [name for name, body in branches.items() if "commit_core_green" in body] == ["full"]
    assert [name for name, body in branches.items() if "CORE_GREEN" in body] == ["record-core"]
