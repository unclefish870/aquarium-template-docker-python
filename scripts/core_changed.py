#!/usr/bin/env python3
"""Checks whether changed paths touch Aquarium Core and lists project coverage paths (QUA-14).

Reads changed repository paths from standard input (one per line, `*` for all) and exits 0 if any
path belongs to Aquarium Core (`core`, a building block or a UI language in
`config/build/blocks.toml`), 1 if none does, and 2 when it fails: only 1 lets the gates leave out
Aquarium Core's tests. The Markdown and the registers in `NOT_COUNTED`, which nearly every step of
a project changes, do not count as a change of Aquarium Core.

With `--project-coverage-include`, prints the comma-separated `coverage report --include` patterns
for the project's own business modules (`src/app/modules/<name>/{domain,application}/*` whose owner
is not Aquarium Core), for each layer that holds Python code.

Delegates ownership matching to `scripts/prune.py` so gates, prune and tests agree (PRI-13).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

# Any (QUA-02): the manifest blocks.toml as tomllib reads it.
from typing import Any, TextIO

import prune

ROOT = Path(__file__).resolve().parents[1]
# Files of Aquarium Core whose change alone leaves its tests out: Markdown and pure registers, which
# a new command, text or file of a project changes, and the project's choice of how its gates test.
# The unit, contract and structural tests of the fast gate, which always run, check them against
# the code. bootstrap.py and the packages count.
NOT_COUNTED = (
    "docs/*.md",
    "AGENTS.md",
    "src/app/catalog/commands.py",
    "config/frontend/i18n/*.json",
    "config/build/blocks.toml",
    "config/build/gates.toml",
)


def any_core_changed(manifest: dict[str, Any], lines: Iterable[str]) -> bool:
    """Whether a path in `lines` is `*`, or owned by Aquarium Core and not in `NOT_COUNTED`."""
    for raw in lines:
        path = raw.strip()
        if not path:
            continue
        if path == "*":
            return True
        if any(PurePosixPath(path).full_match(glob) for glob in NOT_COUNTED):
            continue
        if prune.is_core_owned(manifest, path):
            return True
    return False


def project_coverage_includes(root: Path, manifest: dict[str, Any]) -> list[str]:
    """Coverage `--include` patterns for the project's own modules' domain and application.

    Only for a layer that holds Python code: a pattern that matches no file would make `coverage
    report` fail with "No data to report".
    """
    modules_dir = root / "src" / "app" / "modules"
    if not modules_dir.is_dir():
        return []
    patterns: list[str] = []
    for folder in sorted(modules_dir.iterdir()):
        if not (folder / "__init__.py").is_file():
            continue
        if prune.is_core_owned(manifest, f"src/app/modules/{folder.name}/__init__.py"):
            continue
        for layer in ("domain", "application"):
            if (folder / layer).is_dir() and any((folder / layer).rglob("*.py")):
                patterns.append(f"src/app/modules/{folder.name}/{layer}/*")
    return patterns


def main(
    argv: list[str] | None = None,
    *,
    root: Path = ROOT,
    stdin: TextIO | None = None,
) -> int:
    """CLI entry point for `scripts/core_changed.py`: 0 or 1 as above, 2 when it fails."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--root", type=Path, default=root, help="repository root")
    parser.add_argument(
        "--project-coverage-include",
        action="store_true",
        help="print comma-separated coverage include patterns for project modules",
    )
    args = parser.parse_args(argv)
    stream = sys.stdin if stdin is None else stdin
    try:
        manifest = prune.load_manifest(args.root)
        if args.project_coverage_include:
            includes = project_coverage_includes(args.root, manifest)
            if includes:
                sys.stdout.write(",".join(includes) + "\n")
            return 0
        changed = any_core_changed(manifest, stream.read().splitlines())
    except Exception as error:  # any failure must not read as "unchanged" (1)
        sys.stderr.write(f"core_changed.py: {type(error).__name__}: {error}\n")
        return 2
    return 0 if changed else 1


if __name__ == "__main__":
    raise SystemExit(main())
