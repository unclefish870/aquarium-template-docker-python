"""Checks of the template itself, not of a project made from it (QUA-14).

Every combination of pruned blocks stays valid, and no file names a decision of the template's
makers. The setup step removes this folder (SET-04).
"""

import ast
import json
import re
import shutil
import subprocess
import tomllib
from collections.abc import Callable
from importlib.metadata import packages_distributions
from pathlib import Path

import pytest
import yaml

from blocks import BLOCKS, ROOT, files, pruned, with_dependents


def _modules_that_go(blocks: set[str]) -> set[str]:
    """The import names of the packages only these blocks need; pruning removes them (BLK-03)."""
    owners = [
        BLOCKS["core"],
        *(block for name, block in BLOCKS["block"].items() if name not in blocks),
    ]
    kept = {
        package
        for owner in owners
        for key in ("requirements", "requirements_dev")
        for package in owner.get(key, [])
    }
    gone = {
        package for name in blocks for package in BLOCKS["block"][name].get("requirements", [])
    } - kept
    return {
        module
        for module, distributions in packages_distributions().items()
        if {distribution.lower().replace("_", "-") for distribution in distributions} & gone
    }


def _imports(root: Path) -> set[str]:
    """The top-level modules every Python file of the copy imports."""
    found: set[str] = set()
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return found


PRUNINGS = sorted({tuple(sorted(with_dependents({name, "example"}))) for name in BLOCKS["block"]})


@pytest.mark.parametrize("blocks", PRUNINGS, ids="+".join)
def test_a_pruned_repository_stays_valid(tmp_path: Path, blocks: tuple[str, ...]) -> None:
    """BLK-05 ahead of scripts/prune: removing blocks, `example` as every project does, leaves
    valid files, no unused import, no import of a package that goes with them, and only known
    events (QUA-13)."""
    root = pruned(tmp_path, set(blocks))
    assert not _imports(root) & _modules_that_go(set(blocks))
    checks: dict[str, Callable[[str], object]] = {
        ".py": ast.parse,
        ".yaml": lambda text: list(yaml.compose_all(text)),  # Compose has tags of its own
        ".toml": tomllib.loads,
        ".json": json.loads,
    }
    for path in sorted(root.rglob("*")):
        check = checks.get(path.suffix)
        if check is not None and path.is_file():
            try:
                check(path.read_text(encoding="utf-8"))
            except Exception as error:
                pytest.fail(f"{path.relative_to(root)}: {error}")
    flakes = subprocess.run(  # noqa: S603 - the dev container's ruff, a list without shell
        [
            shutil.which("ruff") or "ruff",
            "check",
            "--no-cache",
            "--select",
            "F",
            "src",
            "tests",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert flakes.returncode == 0, flakes.stdout
    events = {
        target.id.lower()
        for node in ast.walk(ast.parse((root / "src/app/kernel/events.py").read_text()))
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    config = yaml.safe_load((root / "config/backend/app_config.yaml").read_text())
    assert set(config["notifications"]["events"]) <= events


# Lint rules (`noqa: E731`, `"E501"` in pyproject.toml) look like decision numbers.
_LINT_CODE = re.compile(r"noqa: [A-Z0-9, ]*\bE\d{3}\b|\"E\d{3}\"")


def test_the_template_keeps_no_component_against_its_license() -> None:
    """The template meets every duty of its licenses: no user decision of PRI-08 is shipped.

    A project may keep one (`[[user_decision]]`); the template never does (LIC-02).
    """
    policy = tomllib.loads((ROOT / "config/build/licenses.toml").read_text(encoding="utf-8"))
    assert "user_decision" not in policy


def test_no_file_names_a_decision_of_the_templates_makers() -> None:
    """Decision numbers (an E and digits) belong to the template's own records, not to a project."""
    found = []
    for name in files():
        if name.startswith(
            ("toolchain/", "frontend/package-lock.json", "config/build/targets.toml")
        ):
            continue
        try:
            lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:  # images, archives
            continue
        found += [
            f"{name}:{number}"
            for number, line in enumerate(lines, 1)
            if re.search(r"\bE\d{2,3}\b", _LINT_CODE.sub("", line))
        ]
    assert found == []


# How the template came about stays with its makers: no "inspired by" or "formerly", no
# milestone of their own build (MW8, M10 S5, S0a, C4t). The plans of a project write their
# steps with a hyphen (M1-S1), which stays.
_ORIGIN = re.compile(
    r"\binspired\b|\bformerly\b|\bwas renamed\b|\bused to be called\b"
    r"|\bMW\d{1,2}[a-d]?\b|\bM\d{1,2} S\d{1,2}[a-d]?\b|\bS0[ab]\b|\bC[45][abdst]\d?\b",
    re.IGNORECASE,
)
_FOREIGN: tuple[str, ...] = (
    "toolchain/",
    "frontend/package-lock.json",
    "uv.lock",
    "config/build/targets.toml",
)
_FOREIGN += ("THIRD_PARTY_NOTICES.md", "config/build/bundled_runtime.toml", "reference/seed/")
_FOREIGN += ("docs/reference/", "tests/template/test_template.py")  # this file names the patterns


def test_no_file_tells_how_the_template_came_about() -> None:
    """Everything reads as the finished Aquarium; licenses and lock files of others are left out."""
    found = []
    for name in files():
        if name.startswith(_FOREIGN):
            continue
        try:
            lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:  # images, archives
            continue
        found += [f"{name}:{n}" for n, line in enumerate(lines, 1) if _ORIGIN.search(line)]
    assert found == []


def test_the_check_for_how_it_came_about_finds_each_kind() -> None:
    hits = ["Inspired by", "formerly X", "was renamed", "MW8b", "M10 S5", "S0a", "C4t"]
    misses = ["M1-S1-AC1", "<renamed from=", "the C4 model", "MW", "S0"]
    assert all(_ORIGIN.search(text) for text in hits)
    assert not any(_ORIGIN.search(text) for text in misses)


def test_the_template_tests_itself_at_the_depth_thorough() -> None:
    """QUA-14: the template runs the stress tests of Aquarium Core; a project starts at standard."""
    gates = tomllib.loads((ROOT / "config/build/gates.toml").read_text(encoding="utf-8"))
    assert gates["depth"] == "thorough"
