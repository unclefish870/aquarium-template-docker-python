#!/usr/bin/env python3
"""Checks whether changed paths touch Aquarium Core and lists project coverage paths (QUA-14).

Reads changed repository paths from standard input (one per line, `*` for all) and exits 0 if any
path belongs to Aquarium Core (`core`, a building block or a UI language in
`config/build/blocks.toml`), 1 if none does, and 2 when it fails: only 1 lets the gates leave out
Aquarium Core's tests. The Markdown, the registers and the generated files in `NOT_COUNTED`, which
nearly every step of a project changes, do not count as a change of Aquarium Core.

With `--base` and `--tree` (Git trees), the files in `BY_CONTENT` count only when Aquarium Core's
part of them changed: a lock file when anything of a package locked before changed or it left, and
a register when more than the project's own entries changed (see each function). Without them, or
when a file cannot be read, such a file counts as a change. A path counts as Aquarium Core's when
`blocks.toml` gives it to Aquarium Core before or after the change.

On 1, prints the tests of Aquarium Core that run anyway, one per line: those `TARGETED` names
for a changed path that counts (QUA-14).

With `--project-coverage-include`, prints the comma-separated `coverage report --include` patterns
for the project's own business modules (`src/app/modules/<name>/{domain,application}/*` whose owner
is not Aquarium Core), for each layer that holds Python code.

Delegates ownership matching to `scripts/prune.py` so gates, prune and tests agree (PRI-13).
"""

from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
import tomllib
from collections.abc import Callable, Iterable
from pathlib import Path, PurePosixPath

# Any (QUA-02): blocks.toml and the registers as tomllib, json and yaml read them.
from typing import Any, TextIO

import prune

ROOT = Path(__file__).resolve().parents[1]
# Files of Aquarium Core whose change alone leaves its tests out: Markdown, pure registers, which a
# new command, text or file of a project changes, the project's choice of how its gates test, the
# headings of its documentation languages, the files generate_docs.py writes from the catalog and
# those licenses.py writes from the locks. The
# unit, contract and structural tests of the fast gate and the license audit, which always run,
# check them against the code and the locks.
NOT_COUNTED = (
    "docs/*.md",
    "AGENTS.md",
    "src/app/catalog/commands.py",
    "config/frontend/i18n/*.json",
    "config/build/gates.toml",
    "config/build/doc_headings.toml",
    "docs/openapi.json",
    "frontend/src/api/generated.ts",
    "THIRD_PARTY_NOTICES.md",
    "reference/seed/reference.tinydb",  # aquarium:variant reef
)
# The tests of Aquarium Core that a change of these paths runs even while Core is unchanged: the
# pages of the project pass the checks of every page (CSP, axe, labels; UI-03, UI-07).
PAGE_TESTS = ("tests/browser/test_interface.py", "tests/browser/test_accessibility.py")
TARGETED: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("frontend/src/**", PAGE_TESTS),
    ("tests/support/project_pages.py", PAGE_TESTS),
)
# The lists of pyproject.toml a project adds to: an entry may come, none of Aquarium Core's may go
# or change; a list that was not there may come whole. `*` stands for every key at that level, a
# new one too (a dependency group of the project). Not among them: `tool.uv.sources`, which can
# take a package of Aquarium Core from elsewhere at the same version, and deptry's DEP001, which
# hides a missing package. The mypy overrides of the project's modules and of other packages are
# its own (`_own_overrides`).
PYPROJECT_GROWING = (
    ("project", "dependencies"),
    ("dependency-groups", "*"),
    ("tool", "vulture", "ignore_names"),
    ("tool", "typos", "default", "extend-words"),
    ("tool", "typos", "default", "extend-identifiers"),
    ("tool", "typos", "files", "extend-exclude"),
    ("tool", "deptry", "per_rule_ignores", "DEP002"),
    ("tool", "deptry", "per_rule_ignores", "DEP003"),
    ("tool", "deptry", "per_rule_ignores", "DEP004"),
)
# The values of pyproject.toml that are the project's own.
PYPROJECT_OWN = (("project", "version"), ("project", "description"))
# The import-linter contract every module of the program is listed in (ARC-04).
INDEPENDENT = "modules are independent"
# The groups of settings.xml, sections of app_config.yaml and modules of data_map.toml that belong
# to Aquarium Core without a module folder of that name: a project module of such a name never owns
# them. The unit tests check that every other one in the template is a module of Aquarium Core.
CORE_SECTIONS = frozenset(
    {
        "cache",
        "config",
        "data",
        "external_db",  # aquarium:block external-db
        "external_paths",
        "kernel",
        "log",
        "mcp",
        "notifications",
        "schema_version",
        "tools",
        "ui",
        "web",
    }
)
# The files a project fills whose entries in facts_in_code.toml are its own (DAT-15), except the
# exceptions of Aquarium Core among them, which name its own record.
PROJECT_FACTS = frozenset(
    {
        "src/app/catalog/commands.py",
        "src/app/entrypoints/cli/render_project.py",
        "src/app/platform/reference/models.py",
        "src/app/wiring.py",
    }
)
CORE_RECORDS = "docs/decisions/"
# The flags npm sets on a package by who needs it: a new package of the project may change them
# on one of Aquarium Core's, which still gets the same files.
NPM_FLAGS = frozenset({"dev", "optional", "devOptional", "peer"})
# The owners of the files; which of its parts count: `_manifest`.
MANIFEST = "config/build/blocks.toml"


def _not_counted(path: str) -> bool:
    return any(PurePosixPath(path).full_match(glob) for glob in NOT_COUNTED)


def any_core_changed(
    manifest: dict[str, Any], lines: Iterable[str], before: dict[str, Any] | None = None
) -> bool:
    """Whether a path in `lines` is `*`, or owned by Aquarium Core and not in `NOT_COUNTED`.

    With `before`, the owners before the change: a path that was Aquarium Core's still counts,
    whatever `blocks.toml` says of it now.
    """
    manifests = [manifest] if before is None else [manifest, before]
    for raw in lines:
        path = raw.strip()
        if not path:
            continue
        if path == "*":
            return True
        if _not_counted(path):
            continue
        if any(prune.is_core_owned(owners, path) for owners in manifests):
            return True
    return False


def targeted_tests(lines: Iterable[str]) -> list[str]:
    """The tests of Aquarium Core that `TARGETED` names for the changed paths, each once.

    A path of `NOT_COUNTED` names none: the client that `generate_docs.py` writes for a new
    command is no page of the project.
    """
    found: list[str] = []
    for raw in lines:
        if not raw.strip() or _not_counted(raw.strip()):
            continue
        path = PurePosixPath(raw.strip())
        for glob, tests in TARGETED:
            if path.full_match(glob):
                found += [test for test in tests if test not in found]
    return found


# ---- by content: what of a file is Aquarium Core's -------------------------------------------


def project_modules(manifest: dict[str, Any]) -> set[str]:
    """The names of the business modules the project owns (`[project]`, BLK-03).

    Never one of Aquarium Core's: neither a name of `CORE_SECTIONS` nor a module folder that
    belongs to Aquarium Core, whose groups and sections stay its own.
    """
    globs = prune.manifest_owners(manifest).get("project", [])
    names: set[str] = set()
    for glob in globs:
        parts = PurePosixPath(glob).parts
        if len(parts) > 4 and parts[:3] == ("src", "app", "modules") and "*" not in parts[3]:  # noqa: PLR2004
            names.add(parts[3])
    return {
        name
        for name in names - CORE_SECTIONS
        if not prune.is_core_owned(manifest, f"src/app/modules/{name}/__init__.py")
    }


def _uv_lock(text: str) -> dict[str, Any]:
    """uv.lock as its settings and its packages: every entry of a package, by its name.

    Without the project itself (`source = { virtual = "." }`): its version is the project's, and
    what it depends on pyproject.toml says. Without `exclude-newer-package`, the exceptions to the
    waiting time a new package may need: what they let in shows in the packages.
    """
    lock = tomllib.loads(text)
    packages: dict[str, list[Any]] = {}
    for package in lock.pop("package", []):
        if package.get("source") != {"virtual": "."}:
            packages.setdefault(str(package["name"]), []).append(package)
    lock.get("options", {}).pop("exclude-newer-package", None)
    return {"lock": lock, "packages": packages}


def _npm_lock(text: str) -> dict[str, Any]:
    """package-lock.json as its settings and its packages, by their place in node_modules.

    Without the project's own name and version, the root entry (package.json, which counts by
    itself) and the flags of `NPM_FLAGS`.
    """
    lock = json.loads(text)
    packages = lock.pop("packages", {})
    for key in ("name", "version"):
        lock.pop(key, None)
    return {
        "lock": lock,
        "packages": {
            place: {key: value for key, value in entry.items() if key not in NPM_FLAGS}
            for place, entry in packages.items()
            if place
        },
    }


def _only_added(before: object, after: object) -> bool:
    """Whether `after` holds everything of `before` unchanged, and perhaps more."""
    if isinstance(before, list) and isinstance(after, list):
        return all(item in after for item in before)
    if isinstance(before, dict) and isinstance(after, dict):
        return all(key in after and after[key] == value for key, value in before.items())
    return False


def _grown(before: Any, after: Any, path: tuple[str, ...]) -> None:
    """Sets each list or table at `path` in `after` back to `before` when it only grew.

    A list or table at the end of `path` that only `after` has goes too: the project started it.
    """
    if not path or not (isinstance(before, dict) and isinstance(after, dict)):
        return
    head, rest = path[0], path[1:]
    for key in list(after) if head == "*" else [head]:
        if key not in after:
            continue
        if key not in before:
            if not rest and isinstance(after[key], (list, dict)):
                del after[key]
            continue
        if rest:
            _grown(before[key], after[key], rest)
        elif _only_added(before[key], after[key]):
            after[key] = copy.deepcopy(before[key])


def _of_the_project(override: dict[str, Any], own: set[str]) -> bool:
    """Whether a mypy override names only the project's modules or packages outside the program."""
    modules = override.get("module", [])
    names = [modules] if isinstance(modules, str) else list(modules)
    return bool(names) and all(
        (name != "app" and not name.startswith("app."))
        or any(
            name == f"app.modules.{mine}" or name.startswith(f"app.modules.{mine}.") for mine in own
        )
        for name in names
    )


def _own_overrides(old: dict[str, Any], new: dict[str, Any], own: set[str]) -> None:
    """Sets the mypy overrides of `new` back to `old` when only overrides of the project came."""
    before = old.get("tool", {}).get("mypy", {}).get("overrides", [])
    after = new.get("tool", {}).get("mypy", {}).get("overrides")
    if not isinstance(after, list) or not all(item in after for item in before):
        return
    if all(_of_the_project(item, own) for item in after if item not in before):
        if "overrides" in old.get("tool", {}).get("mypy", {}):
            new["tool"]["mypy"]["overrides"] = copy.deepcopy(before)
        else:
            del new["tool"]["mypy"]["overrides"]


def _core_pyproject(
    before: dict[str, Any], after: dict[str, Any], own: set[str] | None = None
) -> tuple[Any, Any]:
    """Both sides of pyproject.toml without what the project adds to its lists or owns."""
    old, new = copy.deepcopy(before), copy.deepcopy(after)
    for path in PYPROJECT_GROWING:
        _grown(old, new, path)
    _own_overrides(old, new, own or set())
    for *parents, key in PYPROJECT_OWN:
        for side in (old, new):
            table = side
            for parent in parents:
                table = table.get(parent, {}) if isinstance(table, dict) else {}
            if isinstance(table, dict):
                table.pop(key, None)
    contracts = [
        (o, n)
        for o in old.get("tool", {}).get("importlinter", {}).get("contracts", [])
        for n in new.get("tool", {}).get("importlinter", {}).get("contracts", [])
        if str(o.get("name", "")).startswith(INDEPENDENT) and o.get("name") == n.get("name")
    ]
    for o, n in contracts:
        if _only_added(o.get("modules", []), n.get("modules", [])):
            n["modules"] = copy.deepcopy(o.get("modules", []))
    return old, new


def _settings_groups(text: str, own: set[str]) -> list[str]:
    """settings.xml as a list of canonical groups and attributes, without the project's groups."""
    from defusedxml import ElementTree  # type: ignore[import-untyped]  # noqa: PLC0415 - ships no types; in the dev container

    root = ElementTree.fromstring(text.encode("utf-8"))
    kept = [str(sorted(root.attrib.items()))]
    for child in root:
        if child.tag.endswith("group") and child.get("name") in own:
            continue
        for element in child.iter():
            if isinstance(element.tag, str):
                kept.append(
                    f"{element.tag}{sorted(element.attrib.items())}{(element.text or '').strip()}"
                )
    return kept


def _data_places(text: str, own: set[str]) -> dict[str, Any]:
    """data_map.toml without the places of the project's modules."""
    data_map = tomllib.loads(text)
    data_map["place"] = [
        place for place in data_map.get("place", []) if place.get("module") not in own
    ]
    return data_map


def _facts(text: str, own: set[str]) -> dict[str, Any]:
    """facts_in_code.toml without the entries of the project's modules and of the files it fills."""
    facts = tomllib.loads(text)
    folders = tuple(f"src/app/modules/{name}/" for name in own)
    facts["fact"] = [
        fact
        for fact in facts.get("fact", [])
        if str(fact.get("adr")).startswith(CORE_RECORDS)
        or not (str(fact.get("path")).startswith(folders) or fact.get("path") in PROJECT_FACTS)
    ]
    return facts


def _manifest(text: str, _own: set[str]) -> dict[str, Any]:
    """blocks.toml without the files of the project, which grow with each of its modules."""
    manifest = tomllib.loads(text)
    manifest.get("project", {}).pop("files", None)
    return manifest


def _app_config(text: str, own: set[str]) -> dict[str, Any]:
    """app_config.yaml without the sections of the project's modules and its external paths."""
    import yaml  # noqa: PLC0415 - in the dev container, where gates runs

    config = yaml.safe_load(text) or {}
    return {
        key: value for key, value in config.items() if key not in own and key != "external_paths"
    }


def _lock_changed(read: Callable[[str], dict[str, Any]]) -> Callable[[str, str, set[str]], bool]:
    """A lock file changes Aquarium Core when anything of a package locked before changed.

    Its version, source, files or dependencies, or it left, or a setting of the lock file.
    """

    def changed(before: str, after: str, _own: set[str]) -> bool:
        old, new = read(before), read(after)
        return old["lock"] != new["lock"] or not _only_added(old["packages"], new["packages"])

    return changed


def _view_changed(view: Callable[[str, set[str]], object]) -> Callable[[str, str, set[str]], bool]:
    """A register changes Aquarium Core when its view without the project's part changed."""

    def changed(before: str, after: str, own: set[str]) -> bool:
        return view(before, own) != view(after, own)

    return changed


def _pyproject_changed(before: str, after: str, own: set[str]) -> bool:
    old, new = _core_pyproject(tomllib.loads(before), tomllib.loads(after), own)
    return bool(old != new)


def _package_changed(before: str, after: str, _own: set[str]) -> bool:
    """package.json changes Aquarium Core beyond the packages the project adds.

    The project's name and version are its own; a package of Aquarium Core that changed or left,
    a script or an override counts.
    """
    old, new = json.loads(before), json.loads(after)
    for side in (old, new):
        side.pop("name", None)
        side.pop("version", None)
    for key in ("dependencies", "devDependencies"):
        if key in old and key in new and _only_added(old[key], new[key]):
            new[key] = old[key]
    return bool(old != new)


BY_CONTENT: dict[str, Callable[[str, str, set[str]], bool]] = {
    "uv.lock": _lock_changed(_uv_lock),
    "frontend/package-lock.json": _lock_changed(_npm_lock),
    "frontend/package.json": _package_changed,
    "pyproject.toml": _pyproject_changed,
    MANIFEST: _view_changed(_manifest),
    "config/settings/settings.xml": _view_changed(_settings_groups),
    "config/build/data_map.toml": _view_changed(_data_places),
    "config/build/facts_in_code.toml": _view_changed(_facts),
    "config/backend/app_config.yaml": _view_changed(_app_config),
}


def git_text(root: Path, tree: str, path: str) -> str | None:
    """The file `path` in the Git tree `tree`, or None when it is not there."""
    shown = subprocess.run(  # noqa: S603 - fixed git command on a tree of this repository
        ["git", "cat-file", "-p", f"{tree}:{path}"],  # noqa: S607 - git from PATH
        cwd=root,
        capture_output=True,
        check=False,
    )
    return shown.stdout.decode("utf-8") if shown.returncode == 0 else None


def counted_paths(
    manifest: dict[str, Any],
    lines: Iterable[str],
    read: Callable[[str], tuple[str | None, str | None]],
) -> list[str]:
    """The changed paths, without the files of `BY_CONTENT` whose Core part stayed the same.

    `read(path)` gives the file before and after; a file missing on one side, or one that cannot
    be read, stays in the list and so counts.
    """
    own = project_modules(manifest)
    kept: list[str] = []
    for raw in lines:
        path = raw.strip()
        if path in BY_CONTENT:
            before, after = read(path)
            if (
                before is not None
                and after is not None
                and not BY_CONTENT[path](before, after, own)
            ):
                continue
        kept.append(raw)
    return kept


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
    parser.add_argument("--base", default="", help="the Git tree of Aquarium Core's last green run")
    parser.add_argument("--tree", default="", help="the Git tree under test")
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
        lines = stream.read().splitlines()
        before = None
        if args.base and args.tree:
            base, tree = args.base, args.tree
            lines = counted_paths(
                manifest,
                lines,
                lambda path: (git_text(args.root, base, path), git_text(args.root, tree, path)),
            )
            # The owners before the change: a file blocks.toml took from Aquarium Core still counts.
            if (text := git_text(args.root, base, MANIFEST)) is None:
                raise ValueError(f"{MANIFEST} is not in the tree {base}")
            before = tomllib.loads(text)
        changed = any_core_changed(manifest, lines, before)
        if not changed:
            sys.stdout.writelines(f"{test}\n" for test in targeted_tests(lines))
    except Exception as error:  # any failure must not read as "unchanged" (1)
        sys.stderr.write(f"core_changed.py: {type(error).__name__}: {error}\n")
        return 2
    return 0 if changed else 1


if __name__ == "__main__":
    raise SystemExit(main())
