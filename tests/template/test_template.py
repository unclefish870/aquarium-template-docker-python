"""Checks of the template itself, not of a project made from it (QUA-14).

Every combination of pruned blocks stays valid, and no file leaves a trace of how the template is
made (scripts/maintain/traces.py). The setup step removes this folder (SET-04).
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
from maintain import traces

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts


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


def test_the_template_keeps_no_component_against_its_license() -> None:
    """The template meets every duty of its licenses: no user decision of PRI-08 is shipped.

    A project may keep one (`[[user_decision]]`); the template never does (LIC-02).
    """
    policy = tomllib.loads((ROOT / "config/build/licenses.toml").read_text(encoding="utf-8"))
    assert "user_decision" not in policy


# The files of others and lock files keep their words; the German translations and the German
# headings of a project's documents are German on purpose.
_FOREIGN = (
    "toolchain/",
    "frontend/package-lock.json",
    "uv.lock",
    "config/build/targets.toml",
    "THIRD_PARTY_NOTICES.md",
    "config/build/bundled_runtime.toml",
    "reference/seed/",
    "docs/reference/",
)
_GERMAN_ON_PURPOSE = re.compile(
    r"(?:^|/)[\w-]+\.de\.md$|^config/frontend/i18n/de\.json$"
    r"|^scripts/setup\.py$"  # the German headings of a project's documents
)


def _traces(kinds: tuple[str, ...], skip: Callable[[str], bool]) -> list[str]:
    """The traces of these kinds in every file of the repository, as `<file>:<line>: <kind>`."""
    checks = {kind: traces.FILE_KINDS[kind] for kind in kinds}
    found = []
    for name in files():
        if name.startswith(_FOREIGN) or skip(name):
            continue
        try:
            lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:  # images, archives
            continue
        found += [f"{name}:{trace}" for trace in traces.in_lines(lines, checks)]
    return found


def test_no_file_names_a_decision_of_the_templates_makers() -> None:
    """Decision and session numbers belong to the template's own records, not to a project."""
    assert _traces(("decision number", "session number"), lambda _name: False) == []


def test_no_file_tells_how_the_template_came_about() -> None:
    """Everything reads as the finished Aquarium; licenses and lock files of others are left out."""
    assert _traces(("how it came about",), lambda _name: False) == []


def test_no_english_file_holds_german_prose() -> None:
    """English texts are English (DOC-15): German only in translations and German headings."""
    assert _traces(("German prose",), lambda name: bool(_GERMAN_ON_PURPOSE.search(name))) == []


def test_the_template_tests_itself_with_the_package_complete() -> None:
    """QUA-14: the template runs the stress tests of Aquarium Core; a project starts at standard."""
    gates = tomllib.loads((ROOT / "config/build/gates.toml").read_text(encoding="utf-8"))
    assert gates["package"] == "complete"
