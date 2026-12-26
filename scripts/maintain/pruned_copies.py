#!/usr/bin/env python3
"""Names the tests of the pruned copies a change can break, for `scripts/gates check` (QUA-14).

`tests/template/test_pruned_*.py` builds copies of the program without some of its blocks, without
German or without the parts only some variants have, and tests each (QUA-13). A copy is made from
the program by taking out marked lines and whole files, so a change is one of these, file by file:

- only lines the copy does not have changed: the copy is the same as before;
- only lines the copy has as well changed: the program's own tests ran them. What is left to break
  is a line that needs one of those taken out, in a file that has both: the copy's checks find it;
- both changed: the border between the two may have moved, so the copy's whole tests run.

What makes the copies themselves (`MACHINERY`) runs all of them; a new package or tool the checks of
what each copy keeps. Texts are left to the run after the merge, which tests every copy, as does
every release.

Reads the changed files from standard input, one per line (`*` for all), and prints the tests as
pytest takes them, one per line. `--base` and `--tree` are the Git trees before and after.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO  # Any (QUA-02): blocks.toml as tomllib reads it

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import prune  # noqa: E402 - scripts/ is on the path only now

ROOT = Path(__file__).resolve().parents[2]
_FOLDER = "tests/template"
OUTSIDE = f"{_FOLDER}/test_pruned_outside.py"
ENGLISH = f"{_FOLDER}/test_pruned_english.py"
FRONTEND = f"{_FOLDER}/test_pruned_frontend.py"
VARIANT = f"{_FOLDER}/test_pruned_variant.py"
# What makes a copy or decides what is in it.
MACHINERY = (
    "config/build/blocks.toml",
    "scripts/prune",
    "scripts/prune.py",
    "tests/support/blocks.py",
)
# The packages and tools a copy gives back.
NPM = ("frontend/package.json", "frontend/package-lock.json", "config/build/targets.toml")
PACKAGES = ("pyproject.toml", "uv.lock", *NPM)
# What the checks of the interface read: its type check, its linter and its own tests.
_INTERFACE = ("frontend/**", "config/frontend/**", "src/app/entrypoints/web/templates/**")
_TEXTS = ("**/*.md", "docs/**", "chat/**", ".agents/**", ".claude/**", ".cursor/**", ".github/**")

type Tag = tuple[str, str]
type Read = Callable[[str], tuple[str | None, str | None]]


@dataclass(frozen=True)
class Copy:
    """One copy: what it lacks, and its tests.

    Attributes:
        gone: The markers of what it lacks, as `prune.without_markers` takes them.
        checks: The tests that find a line of the copy that needs one it lacks.
        interface: Those that only a file of the interface can break ...
        backend: ... and those that only another file can.
        whole: The tests that run besides when the border moved.
        module: The file of these tests.
        packages: The files with packages and tools it is checked against.
        below: Only files below these folders count; empty for all.
    """

    gone: frozenset[Tag]
    checks: tuple[str, ...]
    whole: tuple[str, ...]
    module: str
    packages: tuple[str, ...]
    below: tuple[str, ...] = ()
    interface: tuple[str, ...] = ()
    backend: tuple[str, ...] = ()

    def checks_for(self, *, interface: bool, backend: bool) -> tuple[str, ...]:
        """The checks for a change of the interface, of the rest, or of both."""
        if not interface and not backend:
            return ()
        return (
            *self.checks,
            *(self.backend if backend else ()),
            *(self.interface if interface else ()),
        )

    @property
    def every(self) -> tuple[str, ...]:
        """Every test of the copy."""
        return (*self.checks_for(interface=True, backend=True), *self.whole)


def frontend_blocks(manifest: dict[str, Any]) -> list[str]:
    """The blocks with a part of the interface: npm packages or files below `frontend/`."""
    return sorted(
        name
        for name, block in manifest["block"].items()
        if block.get("npm") or any(glob.startswith("frontend/") for glob in block.get("files", []))
    )


def copies(manifest: dict[str, Any]) -> list[Copy]:
    """Every copy that `tests/template/test_pruned_*.py` builds."""

    def tags(blocks: set[str]) -> frozenset[Tag]:
        return frozenset(("block", name) for name in prune.with_dependents(manifest, blocks))

    outside = Copy(
        tags({"external-access", "example"}),
        (f"{OUTSIDE}::test_a_program_without_the_block_keeps_nothing_of_it",),
        (f"{OUTSIDE}::test_a_program_without_the_block_passes_its_own_tests",),
        OUTSIDE,
        PACKAGES,
    )
    english = Copy(
        tags({"example"}) | {("language", "de")},
        (f"{ENGLISH}::test_the_interface_of_an_english_only_program_stays_green",),
        (f"{ENGLISH}::test_the_python_code_of_an_english_only_program_stays_green",),
        ENGLISH,
        NPM,
    )
    parts = prune.lacking(manifest, "")  # what not every variant has
    variant = Copy(
        frozenset(parts.markers()) | tags({"example"}),
        (),
        (
            f"{VARIANT}::test_a_program_without_the_parts_passes_its_own_tests",
            f"{VARIANT}::test_a_program_without_the_parts_passes_its_integration_tests[1]",
            f"{VARIANT}::test_a_program_without_the_parts_passes_its_integration_tests[2]",
        ),
        VARIANT,
        PACKAGES,
        interface=(f"{VARIANT}::test_the_interface_of_a_program_without_the_parts_stays_green",),
        backend=(f"{VARIANT}::test_a_program_without_the_parts_passes_the_static_checks",),
    )
    interfaces = [
        Copy(
            tags({name}),
            (f"{FRONTEND}::test_a_frontend_without_the_block_builds[{name}]",),
            (),
            FRONTEND,
            NPM,
            ("frontend/", "config/frontend/"),
        )
        for name in frontend_blocks(manifest)
    ]
    return [outside, english, variant, *interfaces]


def _split(text: str | None, gone: frozenset[Tag]) -> tuple[str, bool, list[str]]:
    """What the copy has of a file, whether it lacks lines of it, and the lines it lacks."""
    if text is None:
        return "", False, []
    kept = prune.without_markers(text, set(gone))
    if kept == text:
        return kept, False, []
    rest = kept.splitlines()
    lacking: list[str] = []
    position = 0
    for line in text.splitlines():
        here = rest[position] if position < len(rest) else ""
        # a line that stands for one the copy lacks is there without its mark
        instead = ("part", prune.instead_of(line) or "") in gone and line.endswith(here.strip())
        if position < len(rest) and (here == line or instead):
            position += 1
        else:
            lacking.append(line)
    return kept, True, lacking


def _lacks_file(manifest: dict[str, Any], name: str, gone: frozenset[Tag]) -> bool:
    owner = prune.file_owner(manifest, name) or ""
    kind, _, which = owner.partition(".")
    return (kind, which) in gone


def due(
    copy: Copy, changed: Iterable[str], manifest: dict[str, Any], read: Read
) -> tuple[str, ...]:
    """The tests of one copy that the changed files can break.

    Args:
        copy: The copy.
        changed: The changed paths; `*` for all.
        manifest: `config/build/blocks.toml`.
        read: The text of a file before and after, `None` where there was or is none.
    """
    paths = list(changed)
    if "*" in paths or {*MACHINERY, copy.module}.intersection(paths):
        return copy.every
    of_packages = set(copy.packages).intersection(paths)
    interface = bool(of_packages.intersection(NPM))
    backend = bool(of_packages)
    lines_of_the_copy = border = False
    for path in paths:
        if prune.matches_any(path, _TEXTS) or not path.startswith(copy.below or ("",)):
            continue
        if _lacks_file(manifest, path, copy.gone):
            continue  # the copy never has it
        before, after = read(path)
        (had, marked_before, lacked), (has, marked_after, lacks) = (
            _split(before, copy.gone),
            _split(after, copy.gone),
        )
        border = border or lacked != lacks
        if had != has:
            lines_of_the_copy = True
            if marked_before or marked_after:
                of_interface = prune.matches_any(path, _INTERFACE)
                interface = interface or of_interface
                backend = backend or not of_interface
    if border and lines_of_the_copy:
        return copy.every
    return copy.checks_for(interface=interface, backend=backend)


def _git_text(root: Path, tree: str, path: str) -> str | None:
    """The file in a Git tree; `None` when it is not there."""
    done = subprocess.run(  # noqa: S603 - git with a tree and a path, a list without shell
        ["git", "show", f"{tree}:{path}"],  # noqa: S607 - git from PATH
        cwd=root,
        capture_output=True,
        check=False,
    )
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def main(argv: list[str] | None = None, *, root: Path = ROOT, stdin: TextIO | None = None) -> int:
    """Prints the tests that are due; without a base, every one."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--base", default="", help="the Git tree of the last green state")
    parser.add_argument("--tree", required=True, help="the Git tree under test")
    arguments = parser.parse_args(argv)
    changed = [name for name in (stdin or sys.stdin).read().splitlines() if name]
    manifest = prune.load_manifest(root)
    if not arguments.base:
        changed = ["*"]

    def read(path: str) -> tuple[str | None, str | None]:
        return _git_text(root, arguments.base, path), _git_text(root, arguments.tree, path)

    tests = [test for copy in copies(manifest) for test in due(copy, changed, manifest, read)]
    sys.stdout.writelines(f"{test}\n" for test in tests)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
