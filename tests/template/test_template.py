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
