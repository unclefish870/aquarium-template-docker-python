#!/usr/bin/env python3
"""Names the tests of a part of `scripts/gates check` that a change of tests can break (QUA-14).

Reads the changed files that the part can read from standard input, one per line, and prints:

- the test files to run, one per line, when only tests changed: a changed test module itself, and
  every one that uses a changed helper, directly or through another helper;
- `none` when none of them has a test of this part;
- `all` for everything else and whatever is not certain: any file outside the tests, `*`, a helper
  that `tests/conftest.py` uses, a file of the tests that none of them names.

A helper counts as used when a module imports it or names it in a text, so a file that a test
starts by its path counts too. Too many tests are only slow; one too few would be a gap.
"""

from __future__ import annotations

import argparse
import ast
import functools
import re
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import TextIO

ROOT = Path(__file__).resolve().parents[1]
ALL = "all"
NONE = "none"
CONFTEST = "conftest.py"
# The folders whose tests a part holds, and the marker they carry: `heavy`, `serial` or none.
PARTS: Mapping[str, tuple[tuple[str, ...], str]] = {
    "integration": (("integration",), ""),
    "programs": (("unit", "integration"), "heavy"),
    "browser": (("browser",), "heavy"),
    "serial": (("unit", "integration", "browser"), "serial"),
}
# The parts of the image gates that run test modules in the dev image, with the script that names
# them.
SCRIPTS: Mapping[str, str] = {
    "image-storage": "tests/e2e/storage",
    "image-database": "tests/e2e/database",
}
_COMMENT = re.compile(r"^\s*#.*$", re.MULTILINE)
_MODULE = re.compile(r"\btests/[\w./-]+\.py\b")
# A folder of helpers that a test names instead of the file in it.
_NO_NAME = {"tests", "support", "fakes", "unit", "contract", "integration", "structure", "browser"}


def test_folders(root: Path) -> list[Path]:
    """The folders of tests: the program's, and in the template those of its variants."""
    return [root / "tests", *sorted(root.glob("variants/*/tests"))]


def below_tests(name: str) -> tuple[str, ...]:
    """The parts of a path below its folder of tests, or nothing for a file that is no test's."""
    parts = PurePosixPath(name).parts
    if parts[:1] == ("variants",) and len(parts) > 3:  # noqa: PLR2004 - variant, tests and a file
        parts = parts[2:]
    return parts[1:] if parts[:1] == ("tests",) else ()


def is_module(name: str) -> bool:
    """Whether the path is a file of tests that pytest collects."""
    path = PurePosixPath(name)
    return bool(below_tests(name)) and path.name.startswith("test_") and path.suffix == ".py"


@functools.cache
def words(source: str) -> set[str]:
    """What a module can name another file by: its imports, and the names and paths in its texts.

    A text counts when it is one word (`"browsing"`, `"serving.py"`) or holds a path; prose and the
    description of a function use nothing.
    """
    tree = ast.parse(source)
    described = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            named = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            named = [node.module or "", *(alias.name for alias in node.names)]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in described:
                continue
            pieces = node.value.split()
            if len(pieces) == 1 or "/" in node.value:
                found |= {part for piece in pieces for part in re.split(r"[/:]", piece)}
            continue
        else:
            continue
        found |= {part for text in named for part in text.split(".")}
    return found


def sources(root: Path) -> dict[str, str]:
    """The text of every Python file of the tests, by its path in the repository."""
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for folder in test_folders(root)
        for path in sorted(folder.rglob("*.py"))
    }


def names_of(name: str) -> set[str]:
    """The words a test uses a file by: its name, without ending for a module, and its own folders.

    A test module is used by its name alone: nothing takes the folder it lies in as a whole.
    """
    path = PurePosixPath(name)
    if is_module(name):
        return {path.name, path.stem}
    folders = [part for part in below_tests(name)[:-1] if part not in _NO_NAME]
    return {path.name, *folders, *([path.stem] if path.suffix == ".py" else [])}


def uses(source: str, names: set[str]) -> bool:
    """Whether a file with this text uses one of the names.

    Only a text that holds one of them is taken apart, which most do not: a word stands in the text
    as it is, and a test looks for one that does not.
    """
    return any(name in source for name in names) and not names.isdisjoint(words(source))


def users(changed: str, known: Mapping[str, str]) -> set[str]:
    """Every file of the tests that uses `changed`, directly or through others, itself left out."""
    found: set[str] = set()
    waiting = [changed]
    while waiting:
        names = names_of(waiting.pop())
        open_ones = known.keys() - found - {changed}
        more = {one for one in open_ones if uses(known[one], names)}
        found |= more
        waiting += more
    return found


def reached(changed: Iterable[str], known: Mapping[str, str]) -> set[str] | None:
    """The test modules a change of these files reaches, or `None` for all of them."""
    modules: set[str] = set()
    for name in changed:
        if not below_tests(name) or PurePosixPath(name).name == CONFTEST:
            return None
        using = users(name, known)
        if any(PurePosixPath(one).name == CONFTEST for one in using):
            return None
        if is_module(name):
            modules.add(name)
        elif not using:
            return None
        modules |= {one for one in using if is_module(one)}
    return modules


def of_part(part: str, modules: Iterable[str], root: Path) -> list[str]:
    """Those of the modules that hold a test of the part; one that is gone holds none."""
    if part in SCRIPTS:
        script = root / SCRIPTS[part]
        source = script.read_text(encoding="utf-8") if script.is_file() else ""
        return sorted(set(_MODULE.findall(_COMMENT.sub("", source))).intersection(modules))
    folders, marker = PARTS[part]
    return sorted(
        name
        for name in modules
        if below_tests(name)[0] in folders
        and (root / name).is_file()
        and (not marker or f"mark.{marker}" in (root / name).read_text(encoding="utf-8"))
    )


def main(argv: list[str] | None = None, *, root: Path = ROOT, stdin: TextIO | None = None) -> int:
    """Prints `all`, `none` or the test files of the part."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("part", choices=sorted({*PARTS, *SCRIPTS}))
    part = parser.parse_args(argv).part
    changed = (sys.stdin if stdin is None else stdin).read().split("\n")
    modules = reached([name for name in changed if name], sources(root))
    chosen = [ALL] if modules is None else of_part(part, modules, root) or [NONE]
    sys.stdout.writelines(f"{line}\n" for line in chosen)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
