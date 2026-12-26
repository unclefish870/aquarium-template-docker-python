"""Rules about the repository itself (QUA-13): blocks, paths, pointer and rule files, parity."""

import ast
import functools
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter
from pathlib import Path, PurePosixPath

# Any (QUA-02): TOML, YAML and JSON as they are read.
from typing import Any

import pytest
import yaml

import chat_package
import current_state
import prune
import setup as setup_script
import workflow
from app.bootstrap import Bootstrap
from app.catalog.commands import COMMANDS
from app.entrypoints.application import StartOptions
from app.kernel.paths import AppPaths
from app.platform.i18n import load_texts
from blocks import (
    BLOCKS,
    ROOT,
    TEMPLATE,
    files,
    goes_with,
    in_app,
    owner,
    owners,
    placed,
    sources,
    text,
    with_dependents,
)
from documents import GENERATED, LANGUAGES, PART_HEADINGS, WORKING_LANGUAGE

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

SKILLS = ROOT / ".agents" / "skills"
MAIN_SKILL = SKILLS / "aquarium-main"
# Tools of the package; no skill is named after one, skills are named by area or purpose (STK-02).
TOOL_NAMES = frozenset(
    {
        "apprise",
        "biome",
        "bootstrap",
        "bootstrapvuenext",
        "colada",
        "compose",
        "croniter",
        "diskcache",  # aquarium:part rack-cache
        "django",
        "docker",
        "echarts",
        "granian",
        "htmx",
        "httpx",
        "hypothesis",
        "lucide",
        "mutmut",
        "mypy",
        "npm",
        "pinia",
        "playwright",
        "pytest",
        "python",
        "ruff",
        "sqlalchemy",
        "sqlite",
        "stryker",
        "tabler",
        "tinydb",  # aquarium:variant reef
        "typescript",
        "uv",
        "vite",
        "vitest",
        "vue",
    }
)
# The licenses `scripts/setup` writes, word for word as their authors wrote them (LIC-01).
LICENSE_TEXTS = ".agents/skills/aquarium-main/assets/templates/licenses/"
# The notices and inventories with the license texts of shipped components word for word (LIC-05).
SHIPPED_LICENSE_TEXTS = (
    "THIRD_PARTY_NOTICES.md",
    "config/build/bundled_runtime.toml",
    "reference/seed/reference.tinydb",  # aquarium:variant reef
)
# The variants of the family in the order they are named in; the template has the first ones.
FAMILY = ("cove", "reef", "atoll")
POINTER = (
    "# Project instructions\n\n"
    "This project follows AGENTS.md in the repository root. "
    "Read and follow it before doing anything else.\n"
    "Do not add rules here.\n"
)


def test_every_file_has_exactly_one_owner() -> None:
    by_owner = owners()
    for name in files():
        matches = [one for one, globs in by_owner.items() if prune.matches_any(name, globs)]
        if any(one.startswith(("variant.", "part.")) for one in matches):
            # Where a file of a variant or a part lies in a project, a glob of the core may reach.
            matches = [one for one in matches if one != "core"]
        assert len(matches) == 1, f"{name}: {matches or 'no owner'} (BLK-03)"


def test_every_glob_matches_a_file() -> None:
    paths = [PurePosixPath(name) for name in files()]
    for one, globs in owners().items():
        for glob in globs:
            assert any(path.full_match(glob) for path in paths), f"{one}: {glob} matches nothing"


def test_block_markers_are_balanced_and_name_real_blocks() -> None:
    for name in files():
        content = text(name)
        if content is not None:
            _check_markers(name, content)


# A line that is nothing but a marker of the template, or ends with one, in any kind of comment.
_TEMPLATE_LINE = re.compile(r"(?:^\W*|(?:#|//|/\*|--)\s*)aquarium:(?:(?:begin|end) )?template\W*$")


def test_only_documents_and_the_gates_mark_what_only_the_template_has() -> None:
    """SET-04: Markdown in `docs/`, the switch in `AGENTS.md` and the parts of `scripts/gates`.

    In a form that scripts/prune.py knows: any other one would stay in every project.
    """
    marked: set[str] = set()
    unknown: list[str] = []
    for name in files():
        for number, line in enumerate((text(name) or "").splitlines(), 1):
            if any(tag == prune.TEMPLATE_MARKER for _action, tag in prune.markers_in(line)):
                marked.add(name)
            elif _TEMPLATE_LINE.search(line):
                unknown.append(f"{name}:{number}: {line.strip()}")
    assert unknown == []
    others = {"AGENTS.md", "scripts/gates"}
    assert sorted(name for name in marked - others if not name.startswith("docs/")) == []
    # The setup removed them in a project; the template marks at least these outside any block
    # (SET-11), and a copy without a block lost what that block's lines carried.
    least = {"docs/installation.md", "docs/faq.md", *others}
    assert (least if TEMPLATE else set()) <= marked
    assert TEMPLATE or not marked


_SHELL_FUNCTION = re.compile(r"^([a-z_][a-z0-9_]*)\(\) \{", re.MULTILINE)


def test_no_shell_script_calls_a_function_its_pruned_copy_lost() -> None:
    """QUA-13: a shell function inside a block is called only inside that block (BLK-03).

    The setup step removes the block's lines; a call left outside would fail in the project with
    "command not found", where no test of the template runs the script. What stays is whole: bash
    reads it without an error.
    """
    lost: list[str] = []
    for name in files():
        content = text(name)
        if content is None or not content.startswith("#!/usr/bin/env bash"):
            continue
        defined = set(_SHELL_FUNCTION.findall(content))
        for action, tag in prune.markers_in(content):
            if action != "begin":
                continue
            pruned = prune.without_markers(content, {tag})
            read = subprocess.run(
                ["bash", "-n"],  # noqa: S607 - bash from PATH reads the script and runs nothing
                input=pruned,
                capture_output=True,
                text=True,
                check=False,
            )
            if read.returncode != 0:
                lost.append(f"{name}: broken without {tag[0]} {tag[1]}: {read.stderr[:200]}")
            kept = set(_SHELL_FUNCTION.findall(pruned))
            code = "\n".join(line.split("#", 1)[0] for line in pruned.splitlines())
            lost.extend(
                f"{name}: {function} without {tag[0]} {tag[1]}"
                for function in sorted(defined - kept)
                if re.search(rf"(?<![\w-]){function}(?![\w-])", code)
            )
    assert sorted(set(lost)) == []


def test_core_files_name_blocks_only_on_marked_lines() -> None:
    """QUA-13: removing a block or a part leaves no orphan in the files that stay (BLK-03).

    An identifier may stand only on a line that goes with its owner: marked for it, for a block that
    requires it, or in a file of either, or on one no project keeps. The files of the blocks count
    too for a part. In a project the parts of its variant belong to it for good, without a mark.
    """
    kinds = {"core": {"block"}}
    if not prune.is_settled(ROOT):
        owners_with_parts = ("block", "variant", "project")
        kinds = {"core": {"block", "part"}, **{kind: {"part"} for kind in owners_with_parts}}
    # Texts, which prune removes by their prefixes, and the rule files, which describe every block
    # and stay unchanged in every project (PRI-06).
    elsewhere = ("config/frontend/i18n/", ".agents/skills/aquarium-", "chat/")
    # Generated, or the register itself. What else prune keeps by lists of its own may name a part,
    # never a block.
    registers = {"docs/cli.md", "docs/openapi.json", "frontend/src/api/generated.ts"}
    registers |= {"config/build/blocks.toml"}
    identifiers = {
        (kind, name): (goes_with(kind, name), entry.get("identifiers", []))
        for kind in ("block", "part")
        for name, entry in BLOCKS.get(kind, {}).items()
    }
    wrong: list[str] = []
    for name in files():
        content = text(name)
        kind, _, owned_by = (owner(name) or "").partition(".")
        if content is None or name in registers or name.startswith(elsewhere):
            continue
        if name == "pyproject.toml":  # the packages of a part go by its list `requirements`
            content = re.sub(r'(?m)^ +"[\w-]+==[^"]+",$', "", content)
        due = [
            (which, tags, names)
            for which, (tags, names) in identifiers.items()
            if which[0] in kinds.get(kind, ()) and (kind, owned_by) not in tags
            if which[0] == "block" or name not in prune.SKIP_ORPHAN_FILES
        ]
        for number, line, marked in _lines_with_markers(content):
            wrong += [
                f"{name}:{number}: {identifier} ({which[1]}), marked {sorted(marked)}"
                for which, tags, names in due
                if not marked & {*tags, prune.TEMPLATE_MARKER}
                for identifier in names
                if identifier in line
            ]
    assert wrong == []


def _lines_with_markers(text: str) -> list[tuple[int, str, set[tuple[str, str]]]]:
    """Every line with the blocks and parts it is marked for."""
    lines: list[tuple[int, str, set[tuple[str, str]]]] = []
    regions: list[tuple[str, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        markers = prune.markers_in(line)
        for action, tag in markers:
            if action == "begin":
                regions.append(tag)
            elif action == "end":
                regions.remove(tag)
        if all(action == "line" for action, _ in markers):
            lines.append((number, line, {*regions, *prune.line_tags(line)}))
    return lines


def _blocks_of(part: dict[str, Any]) -> set[str]:
    """The block of a part, and those that go with it."""
    blocks = with_dependents(set(part.get("requires", [])))
    return {f"block.{block}" for block in blocks}


def test_the_lines_of_a_part_stand_in_the_lines_of_its_block() -> None:
    """A project that leaves the block out would keep them otherwise: its parts are not marked.

    The same holds for a line of a program without the part, `aquarium:without <part> <line>`,
    which counts only as a whole comment.
    """
    parts = BLOCKS.get("part", {})
    without = re.compile(r"aquarium:without [\w-]")
    wrong = []
    for name in files():
        content = text(name)
        if content is None or "aquarium:" not in content:
            continue
        for number, line, marked in _lines_with_markers(content):
            named = {which for kind, which in marked if kind == "part"}
            if without.search(line):
                named.add(prune.instead_of(line) or "?")
            around = {".".join(tag) for tag in marked} | {owner(name)}
            wrong += [
                f"{name}:{number}: {one}: {line.strip()}"
                for one in named
                if one not in parts or ((blocks := _blocks_of(parts[one])) and not blocks & around)
            ]
    assert wrong == []


def test_what_only_some_variants_have_names_variants_of_the_family() -> None:
    """`variants` in blocks.toml: a misspelled name would take the part from every program."""
    blocks, parts = BLOCKS.get("block", {}), BLOCKS.get("part", {})
    for name, entry in [*blocks.items(), *parts.items()]:
        # All of them would say what holds without the key.
        if "variants" in entry or name in parts:
            assert 0 < len(entry["variants"]) < len(FAMILY), name
            assert entry["variants"] == [one for one in FAMILY if one in entry["variants"]], name
    assert set(BLOCKS.get("variant", {})) <= set(FAMILY)
    for name, part in parts.items():
        about = part["about"]
        assert len(about) > 30 and about[0].isupper() and about.endswith("."), name
        assert part["identifiers"], name
        assert set(part.get("requires", [])) <= set(blocks), name


# What may stand in a region: what a block's lines lack in some variants, and a block in a part.
_NESTED = {("block", "part"), ("block", "variant"), ("part", "block")}


def _check_markers(name: str, text: str) -> None:
    open_tag: tuple[str, str] | None = None
    known = {
        "block": set(BLOCKS.get("block", {})),
        "language": set(BLOCKS.get("language", {})),
        "pointer": set(BLOCKS.get("pointer", {})),
        "part": set(BLOCKS.get("part", {})),
        # The parts that speak only about the template have no name (SET-04).
        "template": {""},
        # The lines that only the folder of the variants needs are marked `layout`.
        "variant": {*BLOCKS.get("variant", {}), prune.LAYOUT_MARKER[1]},
    }
    outer: tuple[str, str] | None = None
    for number, line in enumerate(text.splitlines(), 1):
        for action, (kind, target) in prune.markers_in(line):
            place = f"{name}:{number}"
            assert target in known[kind], f"{place}: unknown {kind} {target}"
            if action == "begin":
                nested = open_tag is not None and (open_tag[0], kind) in _NESTED
                assert open_tag is None or nested, f"{place}: nested {kind} {target}"
                outer, open_tag = open_tag, (kind, target)
            elif action == "end":
                assert open_tag == (kind, target), f"{place}: end without begin"
                outer, open_tag = None, outer
    assert open_tag is None, f"{name}: {open_tag} not closed"


def test_the_npm_packages_of_the_blocks_are_those_of_package_json() -> None:
    """Every direct npm package belongs to the core, a block or an optional language."""
    package = ROOT / "frontend" / "package.json"
    entries = [
        BLOCKS["core"],
        *([BLOCKS["project"]] if "project" in BLOCKS else []),
        *BLOCKS.get("block", {}).values(),
        *BLOCKS.get("language", {}).values(),
    ]
    listed = [name for owner in entries for name in owner.get("npm", [])]
    assert len(listed) == len(set(listed))
    declared = json.loads(package.read_text(encoding="utf-8")) if package.is_file() else {}
    direct = {*declared.get("dependencies", {}), *declared.get("devDependencies", {})}
    assert set(listed) == direct


def _lock_packages() -> tuple[set[str], set[str]]:
    """All runtime and dev packages reachable in uv.lock from pyproject.toml's direct pins."""

    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    graph = {p["name"]: {d["name"] for d in p.get("dependencies", [])} for p in lock["package"]}

    def reach(roots: set[str]) -> set[str]:
        seen, waiting = set(), list(roots)
        while waiting:
            name = waiting.pop()
            if name not in seen and name in graph:
                seen.add(name)
                waiting += graph[name]
        return seen

    rt = {
        prune.normalize_package(pin.split("==")[0]) for pin in pyproject["project"]["dependencies"]
    }
    dev = {
        prune.normalize_package(pin.split("==")[0])
        for pin in pyproject.get("dependency-groups", {}).get("dev", [])
    }
    return reach(rt), reach(dev)


def test_the_python_packages_of_the_blocks_are_those_of_uv_lock() -> None:
    """BLK-03: every runtime and dev package in uv.lock belongs to core, a block or template."""
    rt_lock, dev_lock = _lock_packages()
    entries = [
        BLOCKS["core"],
        *([BLOCKS["project"]] if "project" in BLOCKS else []),
        *BLOCKS.get("block", {}).values(),
        *BLOCKS.get("part", {}).values(),
        *BLOCKS.get("variant", {}).values(),
    ]
    listed_rt = {pkg for owner in entries for pkg in owner.get("requirements", [])}
    dev_owners = [*entries, *([BLOCKS["template_only"]] if "template_only" in BLOCKS else [])]
    listed_dev = {pkg for owner in dev_owners for pkg in owner.get("requirements_dev", [])}
    # uvicorn is listed for external-access, yet kept out of uv.lock by override-dependencies.
    assert rt_lock == listed_rt - {"uvicorn"}
    assert dev_lock == listed_dev


def test_the_toolchain_entries_of_the_blocks_are_those_of_targets_toml() -> None:
    """BLK-03: every tool, Debian group/runtime package and wheel in targets.toml has an owner."""
    targets = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    entries = [
        BLOCKS["core"],
        *([BLOCKS["project"]] if "project" in BLOCKS else []),
        *BLOCKS.get("block", {}).values(),
        *BLOCKS.get("part", {}).values(),
        *BLOCKS.get("variant", {}).values(),
    ]
    listed = {item for owner in entries for item in owner.get("toolchain", [])}
    expected = set(targets.get("tools", {}))
    debian = targets.get("debian_packages", {})
    expected |= set(debian.get("runtime", []))
    expected |= {k for k, v in debian.items() if k != "runtime" and isinstance(v, list)}
    expected |= {
        e["tool"] for e in targets.get("file", []) if e.get("kind") not in {"source", "sbom"}
    }
    assert listed == expected


def test_no_file_becomes_empty_after_pruning_any_block() -> None:
    """BLK-03: a shared file never turns empty when a block's markers leave; prune deletes it."""

    removed = {
        (kind, name) for kind in ("block", "language", "part") for name in BLOCKS.get(kind, {})
    }
    core_globs = BLOCKS["core"].get("files", [])
    emptied = []
    for name in files():
        if not any(PurePosixPath(name).full_match(glob) for glob in core_globs):
            continue
        content = text(name)
        if content is None or not content.strip():
            continue
        if not prune.without_markers(content, removed).strip():
            emptied.append(name)
    assert emptied == []


def test_new_versions_wait_five_days_and_come_from_one_index() -> None:
    """CTR-05: uv and npm take only versions 5 days old or older, each from its one registry."""
    uv = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["uv"]
    assert uv["exclude-newer"] == "5 days"
    assert uv["no-build"] is True
    assert not {"index", "index-url", "extra-index-url", "find-links"} & uv.keys()
    assert 'exclude-newer-span = "P5D"' in (ROOT / "uv.lock").read_text(encoding="utf-8")
    lines = (ROOT / "frontend" / ".npmrc").read_text(encoding="utf-8").splitlines()
    npmrc = dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))
    assert npmrc["min-release-age"] == "5"
    assert npmrc["ignore-scripts"] == "true"
    assert not [key for key in npmrc if key.endswith("registry")]


def test_the_debian_snapshot_is_the_only_source_and_stops_the_build_when_it_fails() -> None:
    """CTR-05: apt reads only the snapshot, and an index it cannot load ends the build."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    fetch = dockerfile.split("FROM ${BASE_IMAGE} AS system", 1)[0]
    assert "rm -f /etc/apt/sources.list /etc/apt/sources.list.d/*" in fetch
    assert re.findall(r"URIs: (\S+)", fetch) == [
        "http://snapshot.debian.org/archive/debian/$snapshot",
        "http://snapshot.debian.org/archive/debian-security/$snapshot",
    ]
    assert "apt-get update -qq --error-on=any" in fetch


def test_the_image_labels_say_what_pyproject_toml_says() -> None:
    """DOC-08, CLI-11: one source for the image's labels, pointing an agent to the commands."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    # A project kept in local Git only has no repository, and the labels name none (SET-10).
    name = project["project"]["name"]
    repository = project["project"].get("urls", {}).get("Repository", "")
    about = project["tool"]["app"]["repository"]
    expected = {
        "org.opencontainers.image.title": name,
        "org.opencontainers.image.description": about["description_en"],
        "org.opencontainers.image.version": project["project"]["version"],
        "org.opencontainers.image.licenses": project["project"]["license"],
        "org.opencontainers.image.source": repository,
        "org.opencontainers.image.url": about["homepage"] or repository,
        "org.opencontainers.image.documentation": (
            f"{repository}#for-ai-agents-and-scripts" if repository else ""
        ),
        "aquarium.commands": f"{name} --help --json",
        "aquarium.cli-reference": f"{repository}/blob/main/docs/cli.md" if repository else "",
        "aquarium.llms": "/llms.txt",
        "aquarium.api": "/api/openapi.json",  # aquarium:block external-access
        "aquarium.mcp": f"{name} mcp --profile read",  # aquarium:block external-access
    }
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    runtime = dockerfile.split("FROM system AS runtime", 1)[1]
    labels = re.findall(r'^\s*(?:LABEL\s+)?([\w.-]+)="([^"]*)"', runtime, re.MULTILINE)
    assert dict(labels) == expected
    assert len(labels) == len(expected)
    assert "LABEL" not in dockerfile.split("FROM system AS runtime", 1)[0]


def _dockerignore_regex(pattern: str) -> re.Pattern[str]:
    """One .dockerignore pattern as a regular expression for a relative path."""
    out = ""
    rest = pattern.strip("/")
    while rest:
        if rest.startswith("**/"):
            out, rest = out + "(?:.*/)?", rest[3:]
        elif rest.startswith("**"):
            out, rest = out + ".*", rest[2:]
        elif rest[0] == "*":
            out, rest = out + "[^/]*", rest[1:]
        elif rest[0] == "?":
            out, rest = out + "[^/]", rest[1:]
        else:
            out, rest = out + re.escape(rest[0]), rest[1:]
    return re.compile(out)


def _in_build_context(path: str, rules: list[tuple[bool, re.Pattern[str]]]) -> bool:
    """Whether .dockerignore lets a file into the build context; the last matching rule wins."""
    parts = path.split("/")
    prefixes = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
    sent = True
    for keep, regex in rules:
        if any(regex.fullmatch(prefix) for prefix in prefixes):
            sent = keep
    return sent


def test_every_build_context_source_of_the_dockerfile_passes_dockerignore() -> None:
    """SEC-10: .dockerignore admits every file the Dockerfile takes from the build context."""
    rules = []
    for raw in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines():
        pattern = raw.strip()
        if pattern and not pattern.startswith("#"):
            rules.append((pattern.startswith("!"), _dockerignore_regex(pattern.removeprefix("!"))))
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    sources = []
    for spec in re.findall(r"--mount=type=bind,(\S+)", dockerfile):
        options = dict(item.split("=", 1) for item in spec.split(",") if "=" in item)
        if "from" not in options:
            sources.append(options["source"])
    for line in re.findall(r"^COPY (.+)$", dockerfile, re.MULTILINE):
        words = [word for word in line.split() if not word.startswith("--")]
        if "--from=" not in line:
            sources += words[:-1]
    tracked = files()
    assert sources
    for source in sources:
        folder = source.rstrip("/") + "/"
        under = [name for name in tracked if name == source or name.startswith(folder)]
        assert under, f"{source} is not in the repository"
        assert any(_in_build_context(name, rules) for name in under), (
            f"{source}: .dockerignore keeps it out of the build context"
        )


def test_block_text_prefixes_exist() -> None:
    keys = set(load_texts(ROOT / "config" / "frontend" / "i18n")["en"])
    named = [
        entry for kind in ("block", "language", "part") for entry in BLOCKS.get(kind, {}).items()
    ]
    for name, block in named:
        for prefix in block.get("texts", []):
            assert any(key == prefix or key.startswith(f"{prefix}.") for key in keys), name


BLOCK_KINDS = ("asked", "by need", "reference")


def test_every_block_says_how_it_is_chosen_and_explains_itself_in_one_sentence() -> None:
    """BLK-02, BLK-03: the kind of the rule's table, and the sentence the block is offered with."""
    rule = (SKILLS / "aquarium-architecture" / "references" / "rules-blocks.md").read_text(
        encoding="utf-8"
    )
    table = rule.split("\n## BLK-02 ")[1].split("\n## ")[0]
    kinds = {
        cells[1].strip("`"): cells[3]
        for cells in ([cell.strip() for cell in line.split("|")] for line in table.splitlines())
        if len(cells) > 4 and cells[1].startswith("`")
    }
    assert set(kinds.values()) == {"asked", "by need"}
    for name, block in BLOCKS.get("block", {}).items():
        assert block.get("kind") in BLOCK_KINDS, name
        assert block["kind"] == kinds.get(name, "reference"), name
        about = block.get("about", "")
        assert len(about) > 30 and about[0].isupper() and about.endswith("."), name
        assert about.count(". ") == 0, name


def test_no_code_imports_the_playground() -> None:
    for name in files():
        if not name.endswith(".py"):
            continue
        for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
            modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            assert not any(module.split(".")[0] == "playground" for module in modules), name


MODULES = sorted(
    path for path in (ROOT / "src/app/modules").iterdir() if (path / "__init__.py").exists()
)
PURE = [
    ROOT / "src/app/kernel",
    *(module / layer for module in MODULES for layer in ("domain", "application")),
]


@pytest.mark.parametrize("folder", PURE, ids=lambda folder: str(folder.relative_to(ROOT)))
def test_kernel_domain_and_application_use_only_the_standard_library(folder: Path) -> None:
    """ARC-05; which program packages they may import is checked by import-linter."""
    for path in sorted(folder.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            for name in names:
                top = name.split(".")[0]
                assert top == "app" or top in sys.stdlib_module_names, f"{path}: {name}"


def test_django_only_in_adapters_the_platform_and_the_entry_points() -> None:
    """ARC-05, DAT-03: the program's data goes through Django's ORM below the ports; the kernel,
    the modules' domain and application layers, the catalog and the composition root never
    import Django or SQLAlchemy."""
    found = []
    for path in sources():
        relative = PurePosixPath(in_app(path))
        allowed = relative.parts[0] in {"platform", "entrypoints"} or (
            relative.parts[0] == "modules" and relative.parts[2:3] == ("adapters",)
        )
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            if not allowed and any(n.split(".")[0] in {"django", "sqlalchemy"} for n in names):
                found.append(str(relative))
    assert found == []


# The gateway and the adapters `modules/*/adapters/sql_*.py` never use Django; the gateway itself is
# wired by bootstrap.py and used by adapters only (DAT-13, ARC-05). Where its packages may be
# imported checks test_data_worlds.py.
_GATEWAY_FOLDER: tuple[str, ...] = ()
_GATEWAY_FOLDER = ("platform/gateways/relational_gateway/",)  # aquarium:block external-db
_GATEWAY_MODULE: tuple[str, ...] = ()
_GATEWAY_MODULE = ("app.platform.gateways.relational_gateway",)  # aquarium:block external-db


def _relational_gateway_findings(relative: str, names: set[str]) -> list[str]:
    """What a file below src/app imports against the relational database gateway's bounds."""
    tops = {name.split(".")[0] for name in names}
    adapter = PurePosixPath(relative).full_match("modules/*/adapters/*.py")
    sql_adapter = PurePosixPath(relative).full_match("modules/*/adapters/sql_*.py")
    in_gateway = relative.startswith(_GATEWAY_FOLDER)
    found = []
    if (sql_adapter or in_gateway) and "django" in tops:
        found.append(f"{relative}: django")
    gateway = (
        {name for name in names if name.startswith(_GATEWAY_MODULE)} if _GATEWAY_MODULE else set()
    )
    if gateway and not (
        adapter or in_gateway or relative in {"bootstrap.py", "project_parts.py", "wiring.py"}
    ):
        found.append(f"{relative}: {sorted(gateway)}")
    return found


def _absolute_imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.add(node.module or "")
    return names


def test_the_relational_gateway_stays_in_its_place() -> None:
    found = [
        finding
        for path in sources()
        for finding in _relational_gateway_findings(in_app(path), _absolute_imports(path))
    ]
    assert found == []


def test_the_relational_gateway_check_finds_each_breach() -> None:
    assert (
        _relational_gateway_findings("modules/example/adapters/sql_runs.py", {"sqlalchemy.orm"})
        == []
    )
    assert _relational_gateway_findings("modules/example/adapters/sql_runs.py", {"django.db"})
    # aquarium:begin block external-db
    assert (
        _relational_gateway_findings(
            "platform/gateways/relational_gateway/model.py", {"sqlalchemy"}
        )
        == []
    )
    assert _relational_gateway_findings("platform/gateways/relational_gateway/model.py", {"django"})
    assert _relational_gateway_findings(
        "entrypoints/web/views.py", {"app.platform.gateways.relational_gateway.health"}
    )
    for wiring in ("bootstrap.py", "wiring.py"):  # a foreign database of the project (DAT-13)
        assert (
            _relational_gateway_findings(
                wiring, {"app.platform.gateways.relational_gateway.health"}
            )
            == []
        )
    assert (
        _relational_gateway_findings(
            "modules/system/adapters/x.py", {"app.platform.gateways.relational_gateway"}
        )
        == []
    )
    # aquarium:end block external-db


def test_every_module_is_in_the_independence_contract() -> None:
    """ARC-04: a new module is bound by the contracts from its first file."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    contracts = pyproject["tool"]["importlinter"]["contracts"]
    independent = next(c["modules"] for c in contracts if c["type"] == "independence")
    assert sorted(independent) == [f"app.modules.{module.name}" for module in MODULES]


# Every way of the standard library to replace or start a process without `subprocess`.
_OS_STARTS = (
    "execl", "execle", "execlp", "execlpe", "execv", "execve", "execvp", "execvpe",
    "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve", "spawnvp", "spawnvpe",
    "startfile",
)  # fmt: skip


def _calls_and_imports(path: Path) -> list[str]:
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module or "")
        elif isinstance(node, ast.Call):
            function = node.func
            if isinstance(function, ast.Name):
                names.append(function.id)
            elif isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name):
                names.append(f"{function.value.id}.{function.attr}")
    return names


@pytest.mark.parametrize(
    ("allowed", "names"),
    [
        # CLI-06: one module writes user output; ruff's T201 does not see print(..., file=...).
        ({"src/app/entrypoints/cli/output.py"}, {"print"}),
        # FMT-12: each parser only in its loader module.
        ({"src/app/platform/files.py"}, {"yaml", "tomllib", "json.loads", "json.load"}),
        (
            {"src/app/platform/settings_definition.py"},
            {"defusedxml", "defusedxml.ElementTree", "xmlschema"},
        ),
        # SEC-02: an external program is called by the tool runner alone. The others start the
        # program itself: a job's process, the children of `serve`, the probe of the volume, the
        # command line's child and its core, the watcher's database probe, the build of the
        # reference database for a start without Django.
        (
            {
                "src/app/platform/tools.py",
                "src/app/modules/jobs/adapters/child_processes.py",
                "variants/reef/src/app/entrypoints/web/supervisor.py",
                "src/app/entrypoints/web/serve.py",
                "src/app/platform/volumes.py",
                "src/app/entrypoints/cli/parent.py",
                "src/app/entrypoints/watcher.py",
                "src/app/platform/reference/__init__.py",
            },
            {"subprocess", "pty", "os.system", "os.popen", "os.posix_spawn", "os.posix_spawnp"}
            | {f"os.{call}" for call in _OS_STARTS},
        ),
    ],
)
def test_output_parsers_and_tool_calls_stay_in_their_module(
    allowed: set[str], names: set[str]
) -> None:
    for path in sources():
        relative = str(path.relative_to(ROOT))
        found = names & set(_calls_and_imports(path))
        assert relative in allowed or not found, f"{relative}: {sorted(found)}"


@pytest.mark.parametrize(
    ("package", "allowed"),
    [
        # CLI-12: colors come in at one place; foreign text is escaped there, never read as markup.
        ("rich", {"src/app/entrypoints/cli/output.py"}),
        # CLI-09: the line editing of the shell.
        (
            "prompt_toolkit",
            {"src/app/entrypoints/shell/prompt.py", "src/app/entrypoints/shell/shell.py"},
        ),
        # STK-02: every retry is logged the program's way, never with the arguments of the call.
        ("stamina", {"src/app/platform/retries.py"}),
    ],
)
def test_a_package_with_a_place_of_its_own_is_imported_only_there(
    package: str, allowed: set[str]
) -> None:
    found = []
    for path in sources():
        relative = path.relative_to(ROOT).as_posix()
        names = _absolute_imports(path)
        if relative not in allowed and any(name.split(".")[0] == package for name in names):
            found.append(relative)
    assert found == []


# SEC-05, BAK-07: secrets kept in the database are encrypted only through `platform/sealed.py`
# (`Sealer`), and backup archives only in the backup encryption module. No module writes a second
# AES-GCM or Fernet wrapper of its own.
_ENCRYPTION_PLACES = {
    "src/app/platform/sealed.py",
    "src/app/platform/encryption.py",  # aquarium:block backup-encryption
}
_CIPHER_MODULES = ("cryptography.hazmat.primitives.ciphers", "cryptography.fernet")
_CIPHER_NAMES = frozenset(
    {"AESGCM", "AESCCM", "AESOCB3", "AESGCMSIV", "ChaCha20Poly1305", "Fernet"}
)


def _cipher_findings(relative: str, source: str) -> list[str]:
    """Symmetric cipher imports or uses outside the platform's own encryption modules."""
    if relative in _ENCRYPTION_PLACES:
        return []
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [
                f"{relative}:{node.lineno}: {alias.name}"
                for alias in node.names
                if any(
                    alias.name == mod or alias.name.startswith(f"{mod}.") for mod in _CIPHER_MODULES
                )
            ]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            module = node.module or ""
            if any(module == mod or module.startswith(f"{mod}.") for mod in _CIPHER_MODULES):
                found.append(f"{relative}:{node.lineno}: {module}")
            else:
                found += [
                    f"{relative}:{node.lineno}: {alias.name}"
                    for alias in node.names
                    if alias.name in _CIPHER_NAMES
                ]
        elif isinstance(node, ast.Name) and node.id in _CIPHER_NAMES:
            found.append(f"{relative}:{node.lineno}: {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in _CIPHER_NAMES:
            found.append(f"{relative}:{node.lineno}: {node.attr}")
    return found


def test_encryption_stays_in_sealed_and_backup_encryption() -> None:
    """SEC-05, BAK-07: AES-GCM and other symmetric ciphers live only in the platform modules."""
    assert [place for place in _ENCRYPTION_PLACES if not (ROOT / place).is_file()] == []
    found = [
        finding
        for path in sources()
        for finding in _cipher_findings(
            path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")
        )
    ]
    assert found == []


def test_the_encryption_check_finds_a_second_cipher() -> None:
    adapter = "src/app/modules/example/adapters/tokens.py"
    assert _cipher_findings(adapter, "from app.platform.sealed import Sealer\n") == []
    assert (
        _cipher_findings(
            "src/app/platform/sealed.py",
            "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n",
        )
        == []
    )
    assert (
        _cipher_findings(
            "src/app/platform/signing.py",
            "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey\n",
        )
        == []
    )
    for breach in (
        "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n",
        "import cryptography.hazmat.primitives.ciphers.aead\n",
        "from cryptography.hazmat.primitives.ciphers import Cipher\n",
        "from cryptography.fernet import Fernet\n",
        "cipher = aead.AESGCM(key)\n",
    ):
        assert _cipher_findings(adapter, breach), breach


def test_the_tool_runner_is_used_only_by_the_wrappers_of_the_tools() -> None:
    """SEC-02: a tool has one wrapper, an adapter behind a port of its module.

    Only an adapter of a module builds the arguments and reads the output of a tool; bootstrap.py
    hands it the runner, for the program's own modules through `ProjectParts`. Domain,
    application, entry points and the platform never call one.
    """
    runner = "app.platform.tools"
    found = []
    for path in sources():
        relative = path.relative_to(ROOT).as_posix()
        wrapper = relative.startswith("src/app/modules/") and "/adapters/" in relative
        if wrapper or relative in {
            "src/app/bootstrap.py",
            "src/app/project_parts.py",
            "src/app/platform/tools.py",
        }:
            continue
        found += [f"{relative}: {name}" for name in _absolute_imports(path) if name == runner]
    assert found == []


def _wrappers_without_description(source: str) -> list[str]:
    """The classes that take the tool runner and lack `name`, `path` or `facts` (DAT-07)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ClassDef):
            continue
        members = {item.name for item in node.body if isinstance(item, ast.FunctionDef)}
        takes_runner = False
        for item in ast.walk(node):
            if isinstance(item, ast.Assign | ast.AnnAssign):
                targets = item.targets if isinstance(item, ast.Assign) else [item.target]
                members |= {t.id for t in targets if isinstance(t, ast.Name)}
                members |= {
                    t.attr
                    for t in targets
                    if isinstance(t, ast.Attribute) and ast.unparse(t.value) == "self"
                }
            elif isinstance(item, ast.arg) and item.annotation is not None:
                takes_runner |= ast.unparse(item.annotation) == "ToolRunner"
        if takes_runner and not {"name", "path", "facts"} <= members:
            found.append(node.name)
    return found


def test_every_wrapper_describes_its_tool_for_the_tool_directory() -> None:
    """SEC-02, DAT-07: a wrapper names its tool, its path and what the tool says of itself.

    bootstrap.py adds each wrapper to the directory; the start records them, and a job checks its
    tools there before it starts.
    """
    found = []
    for path in sources("modules", "adapters/**/*.py"):
        source = path.read_text(encoding="utf-8")
        if "ToolRunner" in source:
            relative = path.relative_to(ROOT).as_posix()
            found += [f"{relative}: {name}" for name in _wrappers_without_description(source)]
    assert found == []


def test_the_wrapper_check_finds_a_wrapper_that_does_not_describe_its_tool() -> None:
    described = (
        "class A:\n    name = 'a'\n"
        "    def __init__(self, runner: ToolRunner) -> None:\n        self.path = P\n"
        "    def facts(self): ...\n"
    )
    assert _wrappers_without_description(described) == []
    assert _wrappers_without_description(described.replace("name = 'a'", "x = 'a'")) == ["A"]
    assert _wrappers_without_description(described.replace("self.path", "self.tool")) == ["A"]
    assert _wrappers_without_description(described.replace("def facts", "def version")) == ["A"]
    assert _wrappers_without_description("class B:\n    def __init__(self, n: int): ...\n") == []


def test_json_answers_only_from_the_api_whose_endpoints_all_have_a_schema() -> None:
    """UI-18: no JSON endpoint without a schema. Only the API answers JSON, its sign-in calls for
    the islands included; the integration test `test_every_json_endpoint_is_in_the_openapi_document`
    matches its addresses and the document. The workbench's data (UI-12) is one of them, though it
    answers only in development mode. With the block `external-access` the registration of an MCP
    client and the metadata answer as RFC 7591 and RFC 8414 say, as the toolkit's token does.
    """
    allowed = {
        "src/app/entrypoints/web/api.py",
        "src/app/entrypoints/web/api_answers.py",
        "src/app/entrypoints/web/sign_in.py",
        "src/app/entrypoints/web/transfer.py",
        "src/app/entrypoints/web/outside/clients.py",  # aquarium:block external-access
    }
    for path in sources():
        relative = str(path.relative_to(ROOT))
        assert relative in allowed or "JsonResponse" not in path.read_text(encoding="utf-8")


def test_django_renders_only_the_islands_the_error_pages_and_the_maintenance_page() -> None:
    """UI-03: everything else is the Vue app. `vue_app.html` stands in for the app's page before
    the first build; the workbench is a view of the app (UI-12)."""
    templates = ROOT / "src" / "app" / "entrypoints" / "web" / "templates" / "pages"
    found = sorted(str(path.relative_to(templates)) for path in templates.rglob("*.html"))
    assert found == [
        "base.html",
        "error.html",
        "island.html",
        "maintenance.html",
        "panel.html",
        "vue_app.html",
    ]


def test_there_are_exactly_the_template_s_islands() -> None:
    """UI-03: sign-in, setup and signed out, and with the block `external-access` the consent page
    of an MCP client; Django renders each, the bundle mounts each."""
    main = (ROOT / "frontend" / "src" / "islands" / "main.ts").read_text(encoding="utf-8")
    listed = main[main.index("export const ISLANDS") : main.index("};", main.index("ISLANDS"))]
    mounted = re.findall(r'^\s+"?([\w-]+)"?: \w+Island,(?: //.*)?$', listed, re.MULTILINE)
    web = ROOT / "src" / "app" / "entrypoints" / "web"
    rendered = [
        island
        for path in (web / "islands.py", web / "outside" / "consent.py")
        if path.exists()
        for island in re.findall(r'island_page\(request, "([\w-]+)"', path.read_text("utf-8"))
    ]
    assert sorted(mounted) == sorted(rendered)
    core = {"setup", "sign-in", "signed-out"}
    assert core <= set(mounted) <= core | {"consent"}


# CTR-13: the program's own data is on `/config`, the volume of external data is `/data`. The
# volume's former name and the shipped folder's former place must not come back: a path or a name
# of the old layout would point to the other volume and keep working, wrongly. The word is put
# together, so that this file is checked too.
_OLD = "stor" + "age"
_SHIPPED = "da" + "ta"
_OLD_LAYOUT = re.compile(
    rf"(?<![\w.~}}$/-])/{_OLD}(?![\w-])"  # the former path of the data volume
    # its names; django-oauth-toolkit's setting of how tokens are kept is no volume
    rf"|\b{_OLD}_(?!state\b)\w|\w_{_OLD}\b|(?<!TOKEN_){_OLD.upper()}|\.{_OLD}\b|[\"']{_OLD}[\"']"
    rf"|(?i:\b(?:the|a|an|empty|another|same|new|old|right) {_OLD}\b)"  # the volume in prose
    rf"|/app/{_SHIPPED}\b|(?<![\w/.-]){_SHIPPED}/(?:seed|README|migrations)"  # now reference/
)


def _old_layout(lines: list[str]) -> list[int]:
    return [number for number, line in enumerate(lines, 1) if _OLD_LAYOUT.search(line)]


def test_no_file_names_the_volumes_of_the_old_layout() -> None:
    """CTR-13: `/config` and `/data`; Playwright's `storage_state` and Tabler's docs are others'."""
    found = []
    for name in files():
        if name.startswith(
            (
                "toolchain/",
                "frontend/package-lock.json",
                "uv.lock",
                "docs/reference/",
                LICENSE_TEXTS,
                *SHIPPED_LICENSE_TEXTS,
            )
        ):
            continue
        content = text(name)
        if content is not None:
            found += [f"{name}:{number}" for number in _old_layout(content.splitlines())]
    assert found == []


def test_the_check_for_the_old_layout_finds_each_kind() -> None:
    lines = [
        f"-v x:/{_OLD}",
        f"paths.{_OLD} / 'a'",
        f"prepare_{_OLD}(folder)",
        f"Mount the {_OLD} there.",
        f"ACCEPT_NEW_{_OLD.upper()}",
        f"COPY {_SHIPPED}/ /app/{_SHIPPED}/",
        f"the seeds in {_SHIPPED}/seed/",
        f"context.{_OLD}_state(path=x)",  # Playwright's, allowed
        f"it costs {_OLD} and time",  # the plain word, allowed
        f"https://{_OLD}.googleapis.com/x",  # a host, allowed
    ]
    assert _old_layout(lines) == [1, 2, 3, 4, 5, 6, 7]


# ARC-08, ARC-14: the ways to the data outside are the gateways, one word in code, tests, rules and
# docs. A second word for them, in prose or in a name, would split the term in two. The word is put
# together, so that this file is checked too; ARM64 and arm64 are the architecture, not the word.
_SECOND = "ar" + "m"
_SECOND_WORD = re.compile(
    rf"(?i:(?<![A-Za-z0-9]){_SECOND}s?(?![A-Za-z0-9]))"  # a word or a part of a snake_case name
    rf"|[a-z0-9]{_SECOND.title()}(?![a-z])|\b{_SECOND.title()}(?=[A-Z])"  # in a CamelCase name
)


_RUNNER_LABEL = re.compile(rf"\bubuntu-\d+\.\d+-{_SECOND}\b")


def _second_word(lines: list[str]) -> list[int]:
    return [
        number
        for number, line in enumerate(lines, 1)
        if _SECOND_WORD.search(_RUNNER_LABEL.sub("", line))
    ]


def test_no_file_names_the_gateways_by_a_second_word() -> None:
    """ARC-08, ARC-14: the file gateway and the relational database gateway, nothing else."""
    found = []
    for name in files():
        if name.startswith(
            (
                "toolchain/",
                "frontend/package-lock.json",
                "uv.lock",
                "docs/reference/",
                LICENSE_TEXTS,
                *SHIPPED_LICENSE_TEXTS,
            )
        ):
            continue
        content = text(name)
        if content is not None:
            lines = content.splitlines()
            if name.endswith(".patch"):
                lines = _own_lines_of_a_patch(lines)
            found += [f"{name}:{number}" for number in _second_word(lines)]
    assert found == []


def test_the_check_for_a_second_word_finds_each_kind() -> None:
    lines = [
        f"through the file {_SECOND}",
        f"the {_SECOND}s outside",
        f"platform/file_{_SECOND}/",
        f"_DATABASE_{_SECOND.upper()} = ()",
        f"class {_SECOND.title()}:",
        f"made = Database{_SECOND.title()}(path)",
        f"{_SECOND.title()}Settings",
        f"linux/{_SECOND}64 and ARM64",  # the architecture, allowed
        f"the al{_SECOND} rings, a w{_SECOND} start",  # other words, allowed
    ]
    assert _second_word(lines) == [1, 2, 3, 4, 5, 6, 7]


# DAT-18: the levels of the cache are called by Halo, and "Halo" is always written out. Numbered
# levels would read as the CPU's caches, a short form as HTML's headings or HTTP/2, and the earlier
# names of the levels as other caches. The words are put together, so that this file is checked too.
_LEVEL_NAMES = [
    "sha" + "red",
    "pro" + "cess",
    "cham" + "ber",
]
_OLD_LEVEL = re.compile(
    rf"(?i:(?:{'|'.join(_LEVEL_NAMES)})[ _-]?cache)"  # prose, snake_case and CamelCase
    rf"|(?<![A-Za-z0-9_])[{'L' + 'H'}][123](?![A-Za-z0-9_])"  # a numbered level or a short form
)


def _old_level(lines: list[str]) -> list[int]:
    return [number for number, line in enumerate(lines, 1) if _OLD_LEVEL.search(line)]


def test_no_file_names_a_level_of_the_cache_but_by_halo() -> None:
    """DAT-18: the levels are Halo with their number, the first the blade cache."""
    found = []
    for name in files():
        if name.startswith(
            ("toolchain/", "frontend/package-lock.json", "uv.lock", "docs/reference/")
        ):
            continue
        content = text(name)
        if content is not None:
            found += [f"{name}:{number}" for number in _old_level(content.splitlines())]
    assert found == []


def test_the_check_for_an_old_level_name_finds_each_kind() -> None:
    shared, process, chamber = _LEVEL_NAMES
    lines = [
        f"the {shared} cache of the container",
        f"paths.{shared}_cache",
        f"class {shared.title()}Cache:",
        f"the {process} cache",
        f"the {chamber}-cache",
        "kept in " + "L" + "2",
        "Halo " + "H" + "1",
        f"each {process}'s own cache",  # not a name, allowed
        "Halo 1, the blade cache; Halo 3, the fleet cache",  # allowed
        "<h1>, h2 and HTTP/2",  # allowed
    ]
    assert _old_level(lines) == [1, 2, 3, 4, 5, 6, 7]


# CLI-12: the commands and messages are the Aquarium CLI's own; no text says where a word or a
# phrase comes from. The names of the systems are put together, so that this file is checked
# too. Unix and Linux stay: they name the structure of the commands and the sockets.
_SYSTEMS = [
    name.replace("·", "")
    for name in (
        "D·OS", "Ami·gaDOS", "Ami·ga", "Commo·dore", "C·64", "Apple I·I", "PD·P", "VA·X",
        "(?:Open)?VM·S", "TOPS-·20", "Digital Equipm·ent", "GW-BAS·IC", "ZX Spec·trum", "dBAS·E",
        "CP/·M",
    )
]  # fmt: skip
_CASED = [name.replace("·", "") for name in ("BAS·IC", "Clip·per", "JE·S")]
_ORIGIN = re.compile(
    rf"(?<![A-Za-z0-9])(?:(?i:{'|'.join(_SYSTEMS)})|{'|'.join(_CASED)})(?![A-Za-z0-9])"
)


def _origins(lines: list[str]) -> list[int]:
    return [number for number, line in enumerate(lines, 1) if _ORIGIN.search(line)]


def test_no_file_names_where_a_word_of_the_cli_comes_from() -> None:
    """CLI-12: the Aquarium CLI and the Aquarium tone, never the systems behind a word."""
    found = []
    for name in files():
        if name.startswith(
            ("toolchain/", "frontend/package-lock.json", "uv.lock", "docs/reference/")
        ):
            continue
        content = text(name)
        if content is not None:
            found += [f"{name}:{number}" for number in _origins(content.splitlines())]
    assert found == []


def test_the_check_for_where_a_word_comes_from_finds_each_kind() -> None:
    lines = [
        line.replace("·", "")
        for line in (
            "in the tone of MS-D·OS",
            "version_line(d·os=shown)",
            "as Ami·gaD·OS did",
            "on the C·64 and the PD·P-11",
            "BAS·IC had it",
            "OpenVM·S and va·x",
            "under CP/·M",
            "a Unix socket on Linux",  # the structure and the sockets, allowed
            "HTTP Basic auth, clipper paths, pados, sha c64f1e2",  # other words, allowed
        )
    ]
    assert _origins(lines) == [1, 2, 3, 4, 5, 6, 7]


# DOC-15: every English text is American English, the code with its names as much as the documents.
# The list holds British forms with their inflections; the words are put together, so that this file
# is checked too. Kept: the text of others word for word, the interfaces of other software, German.
def _words(listed: str) -> list[str]:
    return listed.split()


def _endings(words: list[str], endings: list[str]) -> set[str]:
    return {word + ending for word in words for ending in endings}


# Each British form is built from the American word, so that no British word stands in this file.
_BRITISH = (
    _endings(
        [
            word[:-2] + "our"
            for word in _words(
                "color behavior favor honor humor labor neighbor rumor flavor harbor vapor "
                "armor endeavor odor vigor savor parlor"
            )
        ],
        ["", "s", "ed", "ing", "less", "al", "ally", "able", "ite", "ites"],
    )
    | _endings(
        [word[:-2] + "r" for word in _words("center fiber theater liter caliber somber luster")],
        ["e", "es", "ed", "ing"],
    )
    | {
        word + "u" + ending
        for word in _words("catalog analog epilog monolog")
        for ending in ["e", "es", "ed", "ing"]
    }
    | {
        word.replace("nse", "n" + "ce")
        for word in _words("license licenses defense defenses offense offenses pretense")
    }
    | {
        word.replace("yz", "ys")
        for word in _words("analyze analyzed analyzes analyzing analyzer analyzers paralyze")
    }
    | _endings(
        [
            word + "l"
            for word in _words(
                "cancel label unlabel model travel signal level total fuel channel tunnel dial "
                "equal marvel panel rival counsel quarrel spiral initial marshal funnel jewel"
            )
        ],
        ["ed", "ing", "er", "ers"],
    )
    | _endings(
        [
            word[:-3] + "is"
            for word in _words(
                "organize recognize realize normalize optimize synchronize authorize initialize "
                "serialize prioritize customize minimize maximize summarize categorize emphasize "
                "utilize finalize specialize standardize localize visualize sanitize tokenize "
                "parametrize parameterize randomize memorize characterize materialize generalize "
                "centralize criticize apologize modernize stabilize neutralize capitalize legalize "
                "popularize harmonize mobilize symbolize theorize sympathize digitize rationalize "
                "familiarize energize externalize internalize modularize trivialize anonymize "
                "parallelize hypothesize synthesize virtualize canonicalize"
            )
        ],
        ["e", "ed", "es", "ing", "ation", "ations", "er", "ers", "able"],
    )
    | {
        word.replace("ll", "l", 1)
        for word in _words(
            "fulfill fulfills fulfillment enroll enrolls enrollment installment skillful willful"
        )
    }
    | {word.replace("ay", "ey") for word in _words("gray grays grayed")}
    | {word.replace("dgm", "dgem") for word in _words("judgment judgments acknowledgment")}
    | {word.replace("ifact", "efact") for word in _words("artifact artifacts")}
    | {word + "s" for word in _words("toward afterward math")}
    | {word.replace("ed", "t") for word in _words("learned")}
    | {
        "aging".replace("ag", "age"),
        "colorful".replace("lor", "lour"),
        "skeptical".replace("sk", "sc"),
        "cozy".replace("z", "s"),
        "maneuver".replace("euver", "oeuvre"),
        "while"[:-1] + "st",
        "among" + "st",
        "spelled".replace("led", "t"),
        "plow".replace("ow", "ough"),
        "mold".replace("o", "ou"),
        "program" + "me",
        "aluminum".replace("num", "nium"),
        "focused".replace("s", "ss"),
        "oriented".replace("ed", "ated"),
        "per" + " cent",
        "full" + " stop",
        "full" + " stops",
    }
)
_LONGEST_FIRST = sorted(_BRITISH, key=len, reverse=True)
_BRITISH_WORD = re.compile(
    rf"(?<![A-Za-z])(?i:({'|'.join(_LONGEST_FIRST)}))(?![a-z])"  # a word, or a name in capitals
    rf"|(?<=[a-z])({'|'.join(word.title() for word in _LONGEST_FIRST)})(?![a-z])"  # in camelCase
)
# The interfaces of other software and the file names others ship keep their spelling.
_OTHERS_SPELLING = re.compile(r"Cancel" r"ledError|\.cancel" r"led\(\)|LICEN" r"CE\*")
_OTHERS_TEXTS = (
    "LICENSE",
    "README.de.md",
    "BEFORE_YOU_START.de.md",
    "config/build/debian_runtime.toml",
    "src/app/entrypoints/web/static/vendor/",
    "src/app/entrypoints/web/static/build/",
)


@functools.cache
def _british_in(letters: str) -> tuple[str, ...]:
    return tuple(word for word in _BRITISH if word in letters)


def _british(lines: list[str]) -> list[str]:
    # The pattern tries every word at every letter; most files hold no such word at all, which their
    # different runs of letters say much faster.
    whole = "\n".join(lines).lower()
    here = {word for letters in set(re.findall("[a-z]+", whole)) for word in _british_in(letters)}
    here |= {phrase for phrase in _BRITISH if " " in phrase and phrase in whole}
    found = []
    for number, line in enumerate(lines, 1) if here else ():
        lower = line.lower()
        if not any(word in lower for word in here):
            continue
        own = _OTHERS_SPELLING.sub(lambda other: "_" * len(other[0]), line)
        found += [
            f"{number}: {match[0]}"
            for match in _BRITISH_WORD.finditer(own)
            # a name in capitals that goes on in capitals is a longer word
            if not (match[0].isupper() and own[match.end() : match.end() + 1].isupper())
        ]
    return found


# DOC-15: two habits of German writing in English: a space before the percent sign, and "own" right
# after an article instead of "custom" or a possessive. A remainder (`60 % 60`, `{n} % 2`) is not a
# percent sign. Translations keep their own rules: German and French put the space before it.
_GERMAN_HABIT = re.compile(
    r"[\d}][ \u00a0\u202f]%(?![}\w])(?![ ]+[\d($({])|\b(?:[Aa]n|[Tt]he)[ ]own\b"
)
_TRANSLATION = re.compile(
    r"config/frontend/i18n/(?!en\.json$)[\w-]+\.json$|(?:^|/)README\.[\w-]+\.md$"
)


# The documents written in the documentation languages (DOC-06): with several, one part per
# language; only the English part is English text.
_IN_DOC_LANGUAGES = re.compile(
    r"(?:docs/(?!reference/)(?:adr/)?[^/]+\.md|README\.md|CHANGELOG\.md|SECURITY\.md)$"
)
# The glossary (DOC-07): its tables have a column per language, only the English one is English.
_GLOSSARY = "docs/glossary.md"
# What is written in the working language (PLN-02): English text only when that is English.
_IN_WORKING_LANGUAGE = ("records/", "playground/")


def _english_lines(name: str, lines: list[str]) -> list[str] | None:
    """The English lines of a text, the parts in other languages blanked; `None` for no English.

    A translation is never English, the records and the playground only in an English working
    language. A document of the documentation languages without English is
    not English either; with several languages, each part runs from its `## <language>` heading,
    and the title and the notice above the parts name every language (DOC-06).
    """
    if _TRANSLATION.search(name):
        return None
    if name.startswith(_IN_WORKING_LANGUAGE):
        return lines if WORKING_LANGUAGE == "en" else None
    if name.endswith(".patch"):
        return _own_lines_of_a_patch(lines)
    if not _IN_DOC_LANGUAGES.match(name) or PurePosixPath(name).name in GENERATED:
        return lines
    if "en" not in LANGUAGES:
        return None
    parts = {f"## {heading}": language for language, heading in PART_HEADINGS.items()}
    english = not any(line.rstrip() in parts for line in lines)
    kept = []
    for line in lines:
        english = parts.get(line.rstrip(), "en" if english else "") == "en"
        kept.append(line if english else "")
    return _english_column(kept) if name == _GLOSSARY else kept


def _own_lines_of_a_patch(lines: list[str]) -> list[str]:
    """The head of a patch and the lines it adds; the others are the text of the package."""
    first = next((i for i, line in enumerate(lines) if line.startswith("--- ")), len(lines))
    return [line if i < first or line.startswith("+") else "" for i, line in enumerate(lines)]


def _english_column(lines: list[str]) -> list[str]:
    """The lines of the glossary with each table cut to its English column (DOC-07)."""
    kept = []
    column: int | None = None
    for line in lines:
        if not line.startswith("|"):
            column = None
            kept.append(line)
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if column is None:
            english = PART_HEADINGS["en"]
            column = cells.index(english) if english in cells else len(cells)
        kept.append(cells[column] if column < len(cells) else "")
    return kept


def _german_habits(lines: list[str]) -> list[str]:
    """The places where an English text follows a German habit, as `<line>: <text>`."""
    return [
        f"{number}: {match[0]}"
        for number, line in enumerate(lines, 1)
        for match in _GERMAN_HABIT.finditer(line)
    ]


def test_every_english_text_is_american() -> None:
    """DOC-15: American English in the code, its names and every English text."""
    found = []
    for name in files():
        if name.startswith(
            (
                "toolchain/",
                "frontend/package-lock.json",
                "uv.lock",
                "docs/reference/",
                LICENSE_TEXTS,
                *SHIPPED_LICENSE_TEXTS,
                *_OTHERS_TEXTS,
            )
        ):
            continue
        content = text(name)
        if content is not None and (lines := _english_lines(name, content.splitlines())):
            found += [f"{name}:{place}" for place in (*_british(lines), *_german_habits(lines))]
    assert found == []


def test_the_check_for_american_english_reads_the_own_lines_of_a_patch() -> None:
    word = "col" + "our"
    lines = [f"the {word}", "--- a/x.c", "+++ b/x.c", f" a {word}", f"-a {word}", f"+a {word}"]
    kept = _english_lines("config/build/patches/some-package-1.2.0.patch", lines) or []
    assert [i for i, line in enumerate(kept) if word in line] == [0, 5]


def test_the_check_for_american_english_reads_only_english(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Translations and the parts of other languages are no English text."""
    module = sys.modules[__name__]
    monkeypatch.setattr(module, "LANGUAGES", ["en", "fr"])
    monkeypatch.setattr(module, "WORKING_LANGUAGE", "en")
    british = "program" + "me"
    assert _english_lines("config/frontend/i18n/fr.json", [british]) is None
    assert _english_lines("README.fr.md", [british]) is None
    assert _english_lines("src/app/x.py", ["a"]) == ["a"]
    monkeypatch.setitem(PART_HEADINGS, "fr", "Fran\u00e7ais")
    # The title and the notice above the parts are in every language (DOC-06).
    lines = [
        f"# Guide \u00b7 Guide du {british}",
        f"> English first. Le texte anglais fait foi, 100 % ({british}).",
        "## English",
        "the color",
        "## Fran\u00e7ais",
        f"le {british}",
    ]
    english = ["", "", "## English", "the color", "", ""]
    assert _english_lines("docs/guide.md", lines) == english
    for name in ("README.md", "SECURITY.md", "docs/adr/0001-storage.md", "docs/adr/README.md"):
        assert _english_lines(name, lines) == english
    assert _english_lines("docs/guide.md", ["# Guide", "the color"]) == ["# Guide", "the color"]
    glossary = ["## English", "| English | Fran\u00e7ais |", "| --- | --- |"]
    glossary.append(f"| color | {british} |")
    assert _english_lines("docs/glossary.md", [*glossary, "", "the color"]) == [
        "## English",
        "English",
        "---",
        "color",
        "",
        "the color",
    ]
    assert _english_lines("CHANGELOG.md", ["## Fran\u00e7ais", "x", "## English", "y"]) == [
        "",
        "",
        "## English",
        "y",
    ]
    monkeypatch.setattr(module, "LANGUAGES", ["de"])
    assert _english_lines("docs/guide.md", [british.title()]) is None
    assert _english_lines("README.md", [british]) is None
    assert _english_lines("AGENTS.md", ["a"]) == ["a"]
    assert _english_lines("records/plan.md", [british]) == [british]
    monkeypatch.setattr(module, "WORKING_LANGUAGE", "de")
    assert _english_lines("records/plan.md", [british]) is None
    assert _english_lines("playground/x/README.md", [british]) is None
    assert _english_lines("src/app/x.py", ["a"]) == ["a"]


def test_the_check_for_british_spelling_finds_each_kind() -> None:
    lines = [
        "the col" + "our of a page",
        "def org" + "anise(self) -> None:",
        "a lic" + "ence per user",
        "useSign" + "allingTab()",
        "UPLOAD_CANC" + "ELLED = 1",
        "the color, organize, license, catalog, analyze, canceled",
        "asyncio.Cancel" + "ledError, future.cancel" + "led(), LICEN" + "CE*",
        "col" + "ourlessish, SIGN_IN_ENROLL",  # other words, allowed
        "no full" + " stop, and no full" + " stops at the end",
    ]
    assert _british(lines) == [
        "1: col" + "our",
        "2: org" + "anise",
        "3: lic" + "ence",
        "4: Sign" + "alling",
        "5: CANC" + "ELLED",
        "9: full" + " stop",
        "9: full" + " stops",
    ]


def test_the_check_for_german_habits_finds_each_kind() -> None:
    lines = [
        "at least 80" + " % of the changes",
        "pressure {pressure}" + " %",
        "an" + " own role, An" + " own modal",
        "the" + " own password",
        "at least 80% of them, {value}%, n % 7, {% if a %}, its own role, the program's own data",
        "seconds // 60" + " % 60, x = 7" + " % 3, $(( ${n}" + " % 2 ))",
        "`${a}" + " % ${b}`, {a}" + " % {b}",
        "at least 80" + "\u00a0% of the changes",
    ]
    assert _german_habits(lines) == [
        "1: 0" + " %",
        "2: }" + " %",
        "3: an" + " own",
        "3: An" + " own",
        "4: the" + " own",
        "8: 0" + "\u00a0%",
    ]
    assert _TRANSLATION.search("config/frontend/i18n/fr.json")
    assert _TRANSLATION.search("README.fr.md")
    assert not _TRANSLATION.search("config/frontend/i18n/en.json")
    assert not _TRANSLATION.search("README.md")


# QUA-03: a shell script or C source is read in a terminal and a diff; lines past 120 wrap.
SHELL_MOST = 120
_SHEBANG = re.compile(r"#!\s*/\S*(?:env\s+)?(?:bash|sh)\b")


def _too_long(content: str) -> list[int]:
    """The lines of a shell script or C source longer than SHELL_MOST characters."""
    return [n for n, line in enumerate(content.splitlines(), 1) if len(line) > SHELL_MOST]


def test_no_line_of_a_shell_script_or_c_source_is_longer_than_120_characters() -> None:
    """QUA-03: every `.sh` and `.c` file and every file whose first line starts `sh` or `bash`."""
    found = []
    for name in files():
        content = text(name)
        if content is not None and (name.endswith((".sh", ".c")) or _SHEBANG.match(content)):
            found += [f"{name}:{number}" for number in _too_long(content)]
    assert found == []


def test_the_check_for_long_shell_lines_finds_each_kind() -> None:
    assert _SHEBANG.match("#!/usr/bin/env bash\n") and _SHEBANG.match("#!/bin/sh -e\n")
    assert not _SHEBANG.match("#!/usr/bin/env python3\n")
    assert _too_long("x" * 120 + "\n" + "y" * 121 + "\n  " + "z" * 119) == [2, 3]


def test_the_test_package_is_one_the_gates_know() -> None:
    """QUA-14: gates.toml names one of the four packages, and scripts/gates reads it."""
    chosen = tomllib.loads((ROOT / "config/build/gates.toml").read_text(encoding="utf-8"))
    assert list(chosen) == ["package"]
    assert chosen["package"] in {"light", "standard", "heavy", "complete"}
    gates = (ROOT / "scripts/gates").read_text(encoding="utf-8")
    assert "config/build/gates.toml" in gates
    assert "^(light|standard|heavy|complete)$" in gates


def test_gates_evaluate_core_green_with_every_package_of_a_project() -> None:
    """QUA-14: an unchanged Aquarium Core is skipped with every package; not in the template."""
    gates = (ROOT / "scripts/gates").read_text(encoding="utf-8")
    assert "aquarium/core-green" in gates
    assert "AQUARIUM_PROJECT_TESTS_ONLY=1" in gates
    assert "scripts/core_changed.py" in gates
    helper = gates.split("core_tests_needed() {", 1)[1].split("\n}", 1)[0]
    template = "[[ $PACKAGE == complete && -d tests/template ]] && return 0"
    assert helper.index(template) < helper.index('changed_since "$CORE_GREEN"')


# What mutmut copies into mutants/ on its own besides source_paths and also_copy.
MUTMUT_COPIES = ("tests/", "test/", "setup.cfg", "pyproject.toml", "uv.lock", "poetry.lock")


def _loop_texts(tree: ast.AST) -> dict[int, dict[str, list[str]]]:
    """Per node in the body of a loop over texts (`for rel in ("a.toml", "docs/b.md")`): the
    loop's variable and its texts."""
    scopes: dict[int, dict[str, list[str]]] = {}
    for loop in ast.walk(tree):
        if not (
            isinstance(loop, ast.For)
            and isinstance(loop.target, ast.Name)
            and isinstance(loop.iter, ast.Tuple | ast.List)
        ):
            continue
        texts = [
            item.value
            for item in loop.iter.elts
            if isinstance(item, ast.Constant) and isinstance(item.value, str)
        ]
        if len(texts) < len(loop.iter.elts):
            continue
        for statement in loop.body:
            for node in ast.walk(statement):
                scopes.setdefault(id(node), {})[loop.target.id] = texts
    return scopes


def _paths_read_through_root(source: str) -> set[str]:
    """The paths a test writes as `ROOT / "a" / "b/c"`: the strings after ROOT, in a row, and a
    loop variable over texts in their place (`for rel in ("a", "b"): ROOT / rel`)."""
    found = set()
    tree = ast.parse(source)
    scopes = _loop_texts(tree)
    for node in ast.walk(tree):
        loops = scopes.get(id(node), {})
        parts: list[ast.expr] = []
        left: ast.expr | ast.AST = node
        while isinstance(left, ast.BinOp) and isinstance(left.op, ast.Div):
            parts.insert(0, left.right)
            left = left.left
        root = (isinstance(left, ast.Name) and left.id == "ROOT") or (
            isinstance(left, ast.Attribute) and left.attr == "ROOT"
        )
        strings = []
        for part in parts if root else []:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                strings.append(part.value)
                continue
            if isinstance(part, ast.Name) and part.id in loops:
                found |= {"/".join([*strings, text]) for text in loops[part.id]}
            break
        if strings:
            found.add("/".join(strings))
    return found


def _not_copied(read: set[str], copied: list[str], tracked: list[str]) -> list[str]:
    """The tracked paths of `read` that are no entry of `copied`, inside none, around none."""
    places = [PurePosixPath(name.rstrip("/")) for name in copied]
    missing = []
    for name in sorted(read):
        path = PurePosixPath(name)
        if not any(file == name or file.startswith(f"{name}/") for file in tracked):
            continue  # made by a tool (frontend/node_modules) or missing on purpose
        if not any(
            path == place or place in path.parents or path in place.parents for place in places
        ):
            missing.append(name)
    return missing


def test_mutmut_copies_every_file_its_tests_read() -> None:
    """QUA-11: mutmut runs the unit and contract tests in a copy, mutants/; a file they read that
    the copy lacks fails the run before the first mutant. Every path a test of that selection reads
    through ROOT is in source_paths, in also_copy or among the files mutmut copies on its own."""
    mutmut = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mutmut"]
    copied = [*mutmut["source_paths"], *mutmut["also_copy"], *MUTMUT_COPIES]
    selection = mutmut["pytest_add_cli_args_test_selection"]
    folders = tuple(f"{folder.rstrip('/')}/" for folder in selection)
    tracked = files()
    read: set[str] = set()
    for name in tracked:
        if name.startswith(folders) and name.endswith(".py"):
            read |= _paths_read_through_root((ROOT / name).read_text(encoding="utf-8"))
    assert _not_copied(read, copied, tracked) == [], "add them to also_copy in pyproject.toml"


def test_the_check_for_what_mutmut_copies_finds_each_kind() -> None:
    read = _paths_read_through_root(
        'a = ROOT / "chat/core.md"\nb = blocks.ROOT / "frontend" / "build" / name / "x"\n'
        'c = ROOT / "gone.toml"\nd = ROOT / "docs" / "cli.md"\ne = ROOT / "config"\n'
        'f = OTHER / "docs"\n'
        'for rel in ("uv.lock", "docs/installation.md"):\n    g = ROOT / rel\n'
        'for seed in ["reference/a.csv"]:\n    h = tmp / seed\nh = ROOT / seed\n'
        'for other in (name, "x"):\n    i = ROOT / other\n'
    )
    assert read == {
        "chat/core.md",
        "frontend/build",
        "frontend",
        "gone.toml",
        "docs/cli.md",
        "docs",
        "config",
        "uv.lock",
        "docs/installation.md",
    }
    tracked = ["chat/core.md", "config/build/gates.toml", "docs/cli.md", "frontend/build/tokens.ts"]
    copied = ["config/", "frontend/build/", "docs/cli.md"]
    assert _not_copied(read, copied, tracked) == ["chat/core.md"]
    assert _not_copied(read, [*copied, "chat/"], tracked) == []


def test_no_two_paths_differ_only_in_case() -> None:
    paths = {
        str(parent)
        for name in files()
        for parent in (PurePosixPath(name), *PurePosixPath(name).parents)
    }
    counts = Counter(path.casefold() for path in paths)
    assert [path for path in paths if counts[path.casefold()] > 1] == []


_SNAKE = re.compile(r"_{0,2}[a-z0-9]+(?:_[a-z0-9]+)*_{0,2}")
_KEBAB = re.compile(r"_?[a-z0-9]+(?:-[a-z0-9]+)*")
_PASCAL = re.compile(r"[A-Z][A-Za-z0-9]*")
_PATCH = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*-[0-9][0-9a-z.-]*\.patch")
_FRONTEND = ("frontend/src/", "frontend/tests/", "frontend/build/")


def _stem(path: PurePosixPath) -> str:
    """The name without its endings: `ComboBox.test.ts` → `ComboBox`."""
    return path.name.split(".")[0]


_DEPENDABOT_TEMPLATE = ".agents/skills/aquarium-main/assets/templates/dependabot.yml"


def _is_config_name(name: str) -> bool:
    path = PurePosixPath(name)
    if name.startswith("config/build/patches/"):
        return bool(_PATCH.fullmatch(path.name))
    pattern = _KEBAB if name.startswith("config/frontend/") else _SNAKE
    return bool(pattern.fullmatch(_stem(path)))


def _name_findings(names: list[str]) -> list[str]:
    """Names that break the spelling of their place: Python `snake_case`; in the frontend components
    `PascalCase`, their tests by the component, everything else `kebab-case` (a Sass partial with
    `_`); `config/` `snake_case`, its frontend part `kebab-case`, a patch like the archive it
    changes; YAML `.yaml`, `.yml` only where
    GitHub and Aider expect it and in the template setup copies to GitHub's place."""
    found = []
    for name in names:
        path = PurePosixPath(name)
        stem = _stem(path)
        if path.name.startswith("."):
            continue
        if path.suffix == ".yml":
            ok = name.startswith(".github/") or name == _DEPENDABOT_TEMPLATE
        elif path.suffix == ".py":
            ok = bool(_SNAKE.fullmatch(path.stem))
        elif name.startswith(_FRONTEND) and path.suffix == ".vue":
            ok = bool(_PASCAL.fullmatch(stem))
        elif name.startswith(_FRONTEND):
            test_of_component = path.name.endswith(".test.ts") and bool(_PASCAL.fullmatch(stem))
            ok = test_of_component or bool(_KEBAB.fullmatch(stem))
        elif name.startswith("config/"):
            ok = _is_config_name(name)
        else:
            continue
        if not ok:
            found.append(name)
    return found


def test_every_file_name_is_spelled_as_its_place_spells_names() -> None:
    assert _name_findings(files()) == []


def test_the_spelling_check_finds_each_kind() -> None:
    names = [
        "src/app/jobQueue.py",
        "frontend/src/app/jobActions.ts",
        "frontend/src/app/views/job-view.vue",
        "frontend/tests/app/combo_box.test.ts",
        "config/build/audit-exceptions.toml",
        "config/frontend/ui_texts.json",
        "config/build/patches/some-package.patch",
        "compose.dev.yml",
        # right
        "src/app/__main__.py",
        "frontend/src/app/job-actions.ts",
        "frontend/src/styles/_forms.scss",
        "frontend/src/app/views/JobView.vue",
        "frontend/tests/app/ComboBox.test.ts",
        "config/build/audit_exceptions.toml",
        "config/frontend/ui.json",
        "config/build/patches/some-package-1.2.0.patch",
        "config/build/patches/some.package-2.0.0-beta.2.patch",
        "config/build/patches/some_package-5.patch",
        ".github/workflows/ci.yml",
        ".aider.conf.yml",
    ]
    assert _name_findings(names) == names[:8]


def _unmirrored(folders: list[str], sources: set[str]) -> list[str]:
    """Folders of the unit tests without their source folder: `tests/unit/<path>` tests
    `src/app/<path>`, `tests/unit/scripts` the scripts."""
    return [folder for folder in folders if folder != "scripts" and folder not in sources]


def test_the_unit_tests_mirror_the_source() -> None:
    """A test of `src/app/<path>/x.py` lies in `tests/unit/<path>/` (QUA-13), so it is found by its
    source."""
    unit = PurePosixPath("tests/unit")
    folders = sorted(
        {
            str(PurePosixPath(name).parent.relative_to(unit))
            for name in map(placed, files())
            if PurePosixPath(name).is_relative_to(unit)
        }
    )
    sources = {
        str(PurePosixPath(name).parent.relative_to("src/app"))
        for name in map(placed, files())
        if name.startswith("src/app/")
    }
    sources |= {str(parent) for source in list(sources) for parent in PurePosixPath(source).parents}
    assert _unmirrored(folders, sources) == []


def test_the_mirror_check_finds_a_folder_without_its_source() -> None:
    sources = {"entrypoints", "entrypoints/web", "modules", "modules/accounts"}
    folders = [
        "entrypoints/web",
        "modules/accounts",
        "scripts",
        "web",
        "outside",
        "modules/connections",
    ]
    assert _unmirrored(folders, sources) == ["web", "outside", "modules/connections"]


@pytest.mark.parametrize(
    ("pointer", "name", "extra"),
    [
        ("claude", "CLAUDE.md", "\n@AGENTS.md\n"),
        ("gemini", "GEMINI.md", "\n@AGENTS.md\n"),
        ("qwen", "QWEN.md", "\n@AGENTS.md\n"),
        ("copilot", ".github/copilot-instructions.md", ""),
    ],
)
def test_pointer_files_contain_only_the_pointer(pointer: str, name: str, extra: str) -> None:
    if pointer not in BLOCKS.get("pointer", {}):
        assert not (ROOT / name).exists()
        return
    assert (ROOT / name).read_text(encoding="utf-8") == POINTER + extra


def _parse_path_hint(path: Path, tool: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Checks one path hint's frontmatter and thin body; returns `(globs, skills)`."""
    content = path.read_text(encoding="utf-8")
    head_raw = _head(path)
    meta = yaml.safe_load(head_raw.strip().strip("-"))
    assert isinstance(meta, dict), path
    if tool == "claude":
        assert list(meta.keys()) == ["paths"], path
        assert isinstance(meta["paths"], list) and meta["paths"], path
        globs = tuple(str(item) for item in meta["paths"])
    elif tool == "copilot":
        assert list(meta.keys()) == ["applyTo"], path
        globs = tuple(part.strip() for part in str(meta["applyTo"]).split(",") if part.strip())
    else:
        assert list(meta.keys()) == ["description", "globs", "alwaysApply"], path
        assert isinstance(meta["description"], str) and meta["description"].strip(), path
        assert meta["alwaysApply"] is False, path
        globs = tuple(part.strip() for part in str(meta["globs"]).split(",") if part.strip())
    assert globs, path
    body = content.removeprefix(head_raw)
    stem = path.name.removesuffix(".instructions.md") if tool == "copilot" else path.stem
    skill_matches = re.findall(
        r"^- `\.agents/skills/(aquarium-[\w-]+)/SKILL\.md`$", body, re.MULTILINE
    )
    assert skill_matches, path
    expected_lines = "\n".join(f"- `.agents/skills/{skill}/SKILL.md`" for skill in skill_matches)
    assert body == (
        f"\n# {stem} (path hint)\n\n"
        "Before editing files matched by these paths, read and follow:\n\n"
        f"{expected_lines}\n\n"
        "Do not add rules here.\n"
    ), path
    return globs, tuple(skill_matches)


def test_path_hints_point_only_to_existing_skills_and_agree_across_tools() -> None:
    """DOC-12, SET-05: every path hint points only to existing Aquarium skills with no rule text."""
    specs = (
        ("claude", ROOT / ".claude" / "rules", ".md"),
        ("copilot", ROOT / ".github" / "instructions", ".instructions.md"),
        ("cursor", ROOT / ".cursor" / "rules", ".mdc"),
    )
    present_skills = {skill.name for skill in _skills()}
    by_tool: dict[str, dict[str, tuple[tuple[str, ...], tuple[str, ...]]]] = {}
    for tool, folder, suffix in specs:
        if tool not in BLOCKS.get("pointer", {}):
            if folder.is_dir():
                assert not [p for p in folder.iterdir() if p.name.startswith("aquarium-")], tool
            continue
        found = sorted(
            p for p in folder.iterdir() if p.is_file() and p.name.startswith("aquarium-")
        )
        assert found, tool
        entries: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}
        for path in found:
            assert path.name.endswith(suffix), path
            area = path.name.removesuffix(suffix)
            globs, skills = _parse_path_hint(path, tool)
            assert set(skills) <= present_skills, f"{path}: missing skill(s)"
            entries[area] = (globs, skills)
        by_tool[tool] = entries
    if len(by_tool) > 1:
        first = next(iter(by_tool.values()))
        for tool, entries in by_tool.items():
            assert entries == first, f"path hints drifted for {tool}"


def test_agent_hooks_and_settings_are_valid_and_protect_secrets() -> None:
    """SET-05, SEC-06: post-edit hooks invoke agent_format.py; Claude settings protect secrets."""
    assert (ROOT / "scripts" / "agent_format.py").is_file()
    agy = json.loads((ROOT / ".agents" / "hooks.json").read_text(encoding="utf-8"))
    agy_hooks = agy["aquarium-format"]["PostToolUse"]
    assert any(
        "agent_format.py antigravity" in handler["command"]
        for group in agy_hooks
        for handler in group["hooks"]
    )

    claude_settings = ROOT / ".claude" / "settings.json"
    if "claude" in BLOCKS.get("pointer", {}):
        claude = json.loads(claude_settings.read_text(encoding="utf-8"))
        deny = set(claude["permissions"]["deny"])
        assert {
            "Read(.env)",
            "Edit(.env)",
            "Write(.env)",
            "Read(.secrets/**)",
            "Edit(.secrets/**)",
            "Write(.secrets/**)",
        } <= deny
        assert not any(".env*" in rule for rule in deny)
        # The deny rules reach only Claude's file tools: `git diff --no-index` would show a secret
        # and `git log --output` write any file, so no Git command is allowed without asking.
        assert not [rule for rule in claude["permissions"]["allow"] if rule.startswith("Bash(git")]
        assert any(
            "agent_format.py" in handler["command"]
            for group in claude["hooks"]["PostToolUse"]
            for handler in group["hooks"]
        )
    else:
        assert not claude_settings.exists()

    gemini_settings = ROOT / ".gemini" / "settings.json"
    if "gemini" in BLOCKS.get("pointer", {}):
        gemini = json.loads(gemini_settings.read_text(encoding="utf-8"))
        assert any(
            "agent_format.py" in handler["command"] and handler["timeout"] >= 1000
            for group in gemini["hooks"]["AfterTool"]
            for handler in group["hooks"]
        )
    else:
        assert not gemini_settings.exists()


# Python 3.9's standard library has none of these; the host's python3 may be a 3.9 (macOS).
_NOT_IN_3_9 = {
    "tomllib",
    "itertools.pairwise",
    "enum.StrEnum",
    "datetime.UTC",
    *(
        f"typing.{name}"
        for name in (
            *("TypeAlias", "ParamSpec", "Concatenate", "TypeGuard", "Self", "Never"),
            *("LiteralString", "assert_never", "reveal_type", "Required", "NotRequired"),
            *("Unpack", "TypeVarTuple", "dataclass_transform", "override"),
        )
    ),
}


def _evaluated_unions(tree: ast.AST) -> list[int]:
    """The lines of each `|` outside annotations, which Python evaluates when it runs them."""
    annotations: set[int] = set()
    for node in ast.walk(tree):
        found: list[ast.expr | None] = []
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            arguments = node.args
            every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
            every += [argument for argument in (arguments.vararg, arguments.kwarg) if argument]
            found = [node.returns, *(argument.annotation for argument in every)]
        elif isinstance(node, ast.AnnAssign):
            found = [node.annotation]
        annotations |= {id(inner) for expr in found if expr for inner in ast.walk(expr)}
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)
        if id(node) not in annotations
    ]


def _newer_than_3_9(tree: ast.AST) -> list[str]:
    """What of the standard library or of the calls the script uses that Python 3.9 lacks."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names if alias.name in _NOT_IN_3_9]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = {f"{node.module}.{alias.name}" for alias in node.names}
            found += sorted(names & _NOT_IN_3_9) + [node.module] * (node.module in _NOT_IN_3_9)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            keywords = {keyword.arg for keyword in node.keywords}
            if node.func.id == "zip" and "strict" in keywords:
                found.append("zip(strict=)")
            if node.func.id == "dataclass" and keywords & {"slots", "kw_only"}:
                found.append("dataclass(slots=, kw_only=)")
    return found


def test_the_scripts_for_the_hosts_python3_run_on_python_3_9() -> None:
    """QUA-03, CTR-01: the scripts ruff checks as py39 parse and run on Python 3.9.

    Ruff checks their syntax and style for 3.9, not what Python evaluates when it runs: `X | None`
    outside an annotation fails on 3.9, and so does a module or a call 3.9 does not know.
    """
    versions = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    targets = versions["tool"]["ruff"]["per-file-target-version"]
    scripts = sorted(name for name, version in targets.items() if version == "py39")
    assert "scripts/agent_format.py" in scripts
    for name in scripts:
        tree = ast.parse((ROOT / name).read_text(encoding="utf-8"), feature_version=(3, 9))
        future = [node for node in tree.body if isinstance(node, ast.ImportFrom)]
        assert any(node.module == "__future__" for node in future), name  # annotations unevaluated
        assert _evaluated_unions(tree) == [], name
        assert _newer_than_3_9(tree) == [], name


def test_the_check_for_python_3_9_finds_each_kind() -> None:
    tree = ast.parse(
        "import tomllib\nfrom typing import Optional, Self\n"
        "def f(a: int | None) -> str | None: ...\nx: int | None = None\n"
        "Alias = dict[str, str] | None\nzip(a, b, strict=True)\n"
        "@dataclass(slots=True)\nclass C: ..."
    )
    assert _evaluated_unions(tree) == [5]
    assert _newer_than_3_9(tree) == [
        "tomllib",
        "typing.Self",
        "zip(strict=)",
        "dataclass(slots=, kw_only=)",
    ]


def test_devcontainer_includes_all_stack_extensions() -> None:
    """CTR-11: the dev container configures Python, Ruff, mypy, Vue, Biome and TOML extensions."""
    devcontainer = json.loads(
        (ROOT / ".devcontainer" / "devcontainer.json").read_text(encoding="utf-8")
    )
    vscode = devcontainer["customizations"]["vscode"]
    assert {
        "ms-python.python",
        "charliermarsh.ruff",
        "ms-python.mypy-type-checker",
        "Vue.volar",
        "biomejs.biome",
        "tamasfe.even-better-toml",
    } <= set(vscode["extensions"])
    assert vscode["settings"]["python.defaultInterpreterPath"] == "/opt/python/bin/python3"
    assert vscode["settings"]["biome.lsp.bin"] == "/opt/tools/bin/biome"


def test_the_dev_container_writes_with_the_host_users_id() -> None:
    """CTR-11: files written to the mounted source keep their owner. scripts/dev runs the container
    with the host user's ID; an editor works in it as `dev`, user 1000 of the image, whose ID it
    sets to the host user's; without either, the container runs as 1000."""
    script = (ROOT / "scripts" / "dev").read_text(encoding="utf-8")
    assert "AQUARIUM_UID=$(id -u)\nAQUARIUM_GID=$(id -g)\n" in script
    dev = yaml.safe_load((ROOT / "compose.dev.yaml").read_text(encoding="utf-8"))["services"]["dev"]
    assert dev["user"] == "${AQUARIUM_UID:-1000}:${AQUARIUM_GID:-1000}"
    assert dev["environment"]["HOME"] == "/home/dev"
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^useradd --uid 1000 .*--home-dir /home/dev .*dev$", dockerfile, re.MULTILINE)
    devcontainer = json.loads(
        (ROOT / ".devcontainer" / "devcontainer.json").read_text(encoding="utf-8")
    )
    assert (devcontainer["remoteUser"], devcontainer["updateRemoteUserUID"]) == ("dev", True)


def test_the_aider_pointer_only_reads_the_instructions() -> None:
    if "aider" not in BLOCKS.get("pointer", {}):
        assert not (ROOT / ".aider.conf.yml").exists()
        return
    lines = (ROOT / ".aider.conf.yml").read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if not line.startswith("#")] == [
        "read:",
        "  - AGENTS.md",
        "  - .agents/skills/aquarium-main/SKILL.md",
    ]


def _skills() -> list[Path]:
    return sorted(path for path in SKILLS.iterdir() if path.name.startswith("aquarium-"))


def _head(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return text[: text.index("\n---\n", 4) + 5]


def test_every_skill_has_one_pointer_for_claude() -> None:
    """DOC-12: a pointer in `.claude/skills/` is its skill's head and one reference, no more."""
    pointers = ROOT / ".claude" / "skills"
    if "claude" not in BLOCKS.get("pointer", {}):
        assert not pointers.exists()
        return
    assert sorted(path.name for path in pointers.iterdir()) == [skill.name for skill in _skills()]
    for skill in _skills():
        pointer = pointers / skill.name / "SKILL.md"
        assert sorted(path.name for path in pointer.parent.iterdir()) == ["SKILL.md"], skill.name
        assert _head(pointer) == _head(skill / "SKILL.md"), skill.name
        body = pointer.read_text(encoding="utf-8").removeprefix(_head(pointer))
        assert body == (
            f"\n# {skill.name} (pointer)\n\n"
            f"The skill `{skill.name}` lives in `.agents/skills/{skill.name}/`. "
            f"Read `.agents/skills/{skill.name}/SKILL.md` now and follow it,\n"
            "including the files it names.\n\n"
            "Do not add rules here.\n"
        ), skill.name


def test_every_skill_names_its_area_and_says_when_to_use_it() -> None:
    """Skills are named by area or purpose, never by tool; the description says when, when not."""
    targets = tomllib.loads(
        (ROOT / "config" / "build" / "targets.toml").read_text(encoding="utf-8")
    )
    version = targets["standards"]["version"]
    for skill in _skills():
        head = yaml.safe_load(_head(skill / "SKILL.md").strip().strip("-"))
        assert head["name"] == skill.name
        words = set(skill.name.removeprefix("aquarium-").split("-"))
        assert not words & TOOL_NAMES, skill.name
        assert " Use when: " in head["description"], skill.name
        assert " Not for: " in head["description"], skill.name
        # The Agent Skills format allows 1024 characters; tools may cut or refuse longer ones.
        assert len(head["description"]) <= 1024, skill.name
        assert head["metadata"]["version"] == version, skill.name


def _map_of_skills() -> list[tuple[str, str]]:
    """The rows of the main skill's map: each skill and what it is for."""
    text = (MAIN_SKILL / "SKILL.md").read_text(encoding="utf-8")
    return re.findall(r"^\| `(aquarium-[\w-]+)` \| ([^|]+) \| [^|]+ \|$", text, re.MULTILINE)


def _skills_of_pruned_blocks() -> set[str]:
    """The skills the map gives to a block this project pruned: their folders went with it."""
    return {
        name
        for name, purpose in _map_of_skills()
        if (block := re.search(r"only with the block `([\w-]+)`", purpose))
        and block.group(1) not in BLOCKS.get("block", {})
    }


def test_the_main_skill_maps_every_skill() -> None:
    """The main skill names every skill with its trigger, also for tools that load no skills.

    A block's own skill goes with the block; its row stays, since the skills never change in a
    project (PRI-06), and names the block.
    """
    mapped = [name for name, _ in _map_of_skills()]
    assert mapped[0] == MAIN_SKILL.name
    gone = _skills_of_pruned_blocks()
    assert sorted(set(mapped) - gone) == [skill.name for skill in _skills()]
    assert not any((SKILLS / name).exists() for name in gone)


def test_a_block_s_skill_belongs_to_its_block() -> None:
    """A skill the map gives to a block is that block's files, and its block's alone (BLK-03)."""
    for name, purpose in _map_of_skills():
        if block := re.search(r"only with the block `([\w-]+)`", purpose):
            owned = prune.block_skills(BLOCKS, {block.group(1)})
            assert name in owned or block.group(1) not in BLOCKS.get("block", {}), name


def test_every_rule_lives_in_exactly_one_skill() -> None:
    """PRI-13: a rule has one source; the index of the main skill names every rule.

    The rules of a pruned block's skill stay in the index and are gone with the skill.
    """
    ids: list[str] = []
    for path in sorted(SKILLS.glob("aquarium-*/references/rules-*.md")):
        prose = re.sub(
            r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.MULTILINE | re.DOTALL
        )
        ids += re.findall(r"^## ([A-Z]{2,3}-\d\d) ", prose, re.MULTILINE)
    assert len(ids) == len(set(ids))
    index = (MAIN_SKILL / "references" / "index.md").read_text(encoding="utf-8")
    gone = _skills_of_pruned_blocks()
    listed = [
        rule
        for section in re.split(r"^(?=## )", index, flags=re.MULTILINE)
        if not any(f"`{name}`" in section.split("\n", 1)[0] for name in gone)
        for rule in re.findall(r"^\| ([A-Z]{2,3}-\d\d) \|", section, re.MULTILINE)
    ]
    assert sorted(listed) == sorted(ids)


def test_the_rule_files_match_their_checksums() -> None:
    """PRI-06: projects loosen rules by ADR, never by editing the skill files."""
    for skill in _skills():
        listed = {}
        for line in (skill / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            digest, name = line.split("  ", 1)
            listed[name] = digest
        present = {
            str(path.relative_to(skill))
            for path in skill.rglob("*")
            if path.is_file() and path.name != "SHA256SUMS"
        }
        assert set(listed) == present, skill.name
        for name, digest in listed.items():
            assert hashlib.sha256((skill / name).read_bytes()).hexdigest() == digest, name


def test_the_rules_block_in_agents_md_is_the_skills_summary() -> None:
    def block(path: Path) -> str:
        text = path.read_text(encoding="utf-8")
        return text.split("<!-- aquarium:begin rules-summary ", 1)[1].split("<!-- aquarium:end", 1)[
            0
        ]

    assert block(ROOT / "AGENTS.md") == block(MAIN_SKILL / "SKILL.md")


def test_agents_md_current_state_has_the_required_fields() -> None:
    """DOC-11, GIT-12: AGENTS.md keeps the project-owned Current state section with all fields."""

    assert current_state.validate_file(ROOT / "AGENTS.md") == []


def test_chat_core_instruction_fits_limit_and_covers_skills_and_mandatory_items() -> None:
    """DOC-13: chat/core.md stays within 8,000 chars and covers every skill, bundle and PLN-05."""
    core = (ROOT / chat_package.CORE_PATH).read_text(encoding="utf-8")
    assert len(core) <= chat_package.CORE_MAX_CHARS
    targets = tomllib.loads((ROOT / chat_package.TARGETS_PATH).read_text(encoding="utf-8"))
    version = targets["standards"]["version"]
    assert f"Aquarium v{version}" in core
    for bundle in chat_package.BUNDLES:
        assert bundle.filename in core, bundle.filename
    for skill in _skills():
        assert f"`{skill.name}`" in core, skill.name
    always, applicable = setup_script.mandatory_items(ROOT)
    for key in (*always, *applicable):
        assert f"`{key}`" in core, key
    for heading in ("Precedence", "Question Technique", "Start round", "Completion gate"):
        assert heading in core, heading


def test_chat_knowledge_files_match_generator_and_hold_every_rule_once() -> None:
    """DOC-13: generated chat/knowledge-*.md match the skills and stay under platform file caps."""
    assert len(chat_package.BUNDLES) <= 4
    assert chat_package.check_chat_package(ROOT) == []
    readme = (ROOT / chat_package.README_PATH).read_text(encoding="utf-8")
    assert "core.md" in readme
    for bundle in chat_package.BUNDLES:
        assert bundle.filename in readme, bundle.filename


def test_every_command_has_its_use_case_and_every_use_case_its_command(tmp_path: Path) -> None:
    """Parity (CLI-01): the CLI reaches every use case; nothing is wired without a command."""
    for name in ("config", "data"):
        (tmp_path / name).mkdir()
    paths = AppPaths(ROOT, tmp_path / "config", tmp_path / "data", tmp_path / "secrets")
    app = Bootstrap(paths, {}).start(StartOptions(None, 30))
    assert set(app.actions) == {command.key for command in COMMANDS if not command.session}
    assert set(app.sessions) == {command.key for command in COMMANDS if command.session}


_POOLS = {"ThreadPoolExecutor", "concurrent.futures.ThreadPoolExecutor"}


def _thread_uses(tree: ast.Module) -> list[tuple[int, str]]:
    """Where a module starts a thread or derives one: `threading.Thread(...)`, a subclass.

    A thread pool too: `ThreadPoolExecutor(...)`, or a subclass without its own
    `prepare_context`, the hook that closes its threads' connections (platform/parallel.py).
    """
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and ast.unparse(node.func) in {"threading.Thread", "Thread"}:
            found.append((node.lineno, "threading.Thread(...)"))
        if isinstance(node, ast.Call) and ast.unparse(node.func) in _POOLS:
            found.append((node.lineno, "ThreadPoolExecutor(...)"))
        if isinstance(node, ast.ClassDef):
            bases = {ast.unparse(base) for base in node.bases}
            if bases & {"threading.Thread", "Thread"}:
                found.append((node.lineno, f"class {node.name}(threading.Thread)"))
            if bases & _POOLS and not any(
                isinstance(item, ast.FunctionDef) and item.name == "prepare_context"
                for item in node.body
            ):
                found.append((node.lineno, f"{node.name} keeps the threads' connections open"))
            if "ProgramThread" in bases and any(
                isinstance(item, ast.FunctionDef) and item.name == "run" for item in node.body
            ):
                found.append((node.lineno, f"{node.name}.run skips closing; use work"))
    return found


def test_every_thread_closes_its_database_connections() -> None:
    """DAT-11, DAT-14: a thread is a `ProgramThread`, or its line says it uses no database."""
    helper = ROOT / "src/app/kernel/threads.py"
    found = []
    for path in sources():
        if path == helper:
            continue
        source = path.read_text(encoding="utf-8")
        lines = source.splitlines()
        for number, use in _thread_uses(ast.parse(source)):
            if "# no database" not in lines[number - 1]:
                found.append(f"{path.relative_to(ROOT)}:{number}: {use}")
    assert found == []


def test_the_thread_check_finds_a_plain_thread_and_a_skipped_closing() -> None:
    source = (
        "import threading\n"
        "t = threading.Thread(target=print)\n"
        "class A(threading.Thread): ...\n"
        "class B(ProgramThread):\n"
        "    def run(self): ...\n"
        "pool = ThreadPoolExecutor(4)\n"
        "class C(ThreadPoolExecutor): ...\n"
        "class D(ThreadPoolExecutor):\n"
        "    def prepare_context(cls, initializer, initargs): ...\n"
    )
    assert sorted(line for line, _ in _thread_uses(ast.parse(source))) == [2, 3, 4, 6, 7]


# The columns that hold one of a few words.
_STATUS_COLUMNS = frozenset({"status", "state", "level", "way", "scope", "stream"})
# Number columns without limits, with the reason.
_UNBOUNDED = {
    ("audit", "exit_code"): "an exit code; a signal's is negative",
    ("job", "exit_code"): "an exit code; a signal's is negative",
    ("job_attempt", "exit_code"): "an exit code; a signal's is negative",
    ("job_item", "exit_code"): "an exit code; a signal's is negative",
}


def test_every_status_number_and_yes_no_column_has_its_limits() -> None:
    """DAT-14: Django's tables are no `STRICT` tables; their limits are constraints (B1)."""
    from databases import schema_copy  # noqa: PLC0415 - only this test

    schema_copy(Path(tempfile.mkdtemp()) / "core.sqlite")  # sets Django up, migrated
    from django.apps import apps  # noqa: PLC0415 - set up above
    from django.db import models  # noqa: PLC0415 - set up above

    positive = (models.PositiveIntegerField, models.PositiveBigIntegerField)
    missing = []
    for model in apps.get_models():
        if not model.__module__.startswith("app."):
            continue
        table = model._meta.db_table
        named = {constraint.name for constraint in model._meta.constraints}
        for field in model._meta.concrete_fields:
            if field.primary_key or field.is_relation or isinstance(field, positive):
                continue
            needs = isinstance(field, models.BooleanField | models.IntegerField | models.FloatField)
            if not (needs or field.column in _STATUS_COLUMNS):
                continue
            if f"{table}_{field.column}" not in named and (table, field.column) not in _UNBOUNDED:
                missing.append(f"{table}.{field.column}")
    assert missing == []


# Files that may make a table outside the migrations: only the marker of a restore that the database
# cannot hold in one transaction, gone again once the restore ends (BAK-04).
_MAKES_TABLES = tuple(f"src/app/{folder}replacing.py" for folder in _GATEWAY_FOLDER)


def test_no_table_is_created_outside_the_migrations() -> None:
    """DAT-04: the schema comes from Django's migrations alone; the reference database's SQL
    stays until it moves (B3)."""
    found = []
    for path in sources():
        if "migrations" in path.parts or str(path.relative_to(ROOT)) in _MAKES_TABLES:
            continue
        if re.search(r"CREATE\s+(TABLE|INDEX)", path.read_text(encoding="utf-8"), re.IGNORECASE):
            found.append(str(path.relative_to(ROOT)))
    assert found == []


# The only file of the browser that imports tus-js-client, and the only module of the server that
# takes or gives files over HTTP (module `transfer`).
_UPLOAD_CLIENT = "frontend/src/transfer/upload.ts"
_TRANSFER_VIEWS = "src/app/entrypoints/web/transfer.py"
_TUS_IMPORT = re.compile(r"""(?:from|import\(?)\s*["']tus-js-client["']""")
_FILE_WAYS = re.compile(r"\b(?:FileResponse|StreamingHttpResponse|request\.FILES|UploadedFile)\b")


def test_tus_js_client_is_imported_only_by_the_upload_composable() -> None:
    importing = [
        name
        for name in files()
        if name.startswith("frontend/src/")
        and name.endswith((".ts", ".vue"))
        and _TUS_IMPORT.search(text(name) or "")
    ]
    assert importing == [_UPLOAD_CLIENT]


def test_files_come_in_and_go_out_only_through_transfer() -> None:
    """Every upload and download is a purpose of `transfer`, never an endpoint of its own."""
    found = [
        f"{name}:{number}"
        for name in files()
        if placed(name).startswith("src/") and name.endswith(".py") and name != _TRANSFER_VIEWS
        for number, line in enumerate((text(name) or "").splitlines(), 1)
        if _FILE_WAYS.search(line)
    ]
    assert found == []
    assert _FILE_WAYS.search(text(_TRANSFER_VIEWS) or "")  # the check finds what it looks for


def test_the_browser_sends_pieces_as_large_as_the_server_takes() -> None:
    """`PIECE_MB` of upload.ts is `transfer.chunk_mb`: a larger piece would get 413."""
    config = yaml.safe_load((ROOT / "config/backend/app_config.yaml").read_text(encoding="utf-8"))
    found = re.search(r"export const PIECE_MB = (\d+);", text(_UPLOAD_CLIENT) or "")
    assert found is not None
    assert int(found.group(1)) == config["transfer"]["chunk_mb"]


_SELF_PROVIDED_FIELDS = 7
# The markers after a row, for what not every program has.
_MARKERS = re.compile(r"\s*<!-- aquarium:.*-->\s*$")


def _self_provided_rows(doc_text: str) -> dict[str, list[str]]:
    """Rows of `### Self-provided packages` in docs/build.md, keyed by package name."""
    if "### Self-provided packages" not in doc_text:
        return {}
    part = doc_text.split("### Self-provided packages", 1)[1].split("\n##", 1)[0]
    rows: dict[str, list[str]] = {}
    for line in part.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in _MARKERS.sub("", line).strip("|").split("|")]
        match = re.match(r"`([a-z0-9][a-z0-9._-]*)`\s+\S+", cells[0])
        if match:
            rows[match.group(1)] = cells
    return rows


def _check_self_provided_entry(
    pkg: str,
    entry: dict[str, Any],
    licenses: set[str],
    sources: dict[str, Any],
    row: list[str] | None,
) -> list[str]:
    problems: list[str] = []
    if entry.get("from") != "release":
        problems.append(f"{pkg}: must come from release")
    reason = str(entry.get("reason", "")).strip()
    if not reason or "docs/build.md" not in reason:
        problems.append(f"{pkg}: missing reason pointing to docs/build.md")
    if pkg not in licenses:
        problems.append(f"{pkg}: missing license file in targets.toml")
    expected_path = f"toolchain/wheels/{entry['name']}"
    if sources.get(pkg) != {"path": expected_path}:
        problems.append(f"{pkg}: [tool.uv.sources] must point to {expected_path}")
    if row is None or len(row) != _SELF_PROVIDED_FIELDS or not all(row):
        problems.append(f"{pkg}: incomplete row in docs/build.md")
    elif entry["sha256"] not in row[1]:
        problems.append(f"{pkg}: SHA-256 mismatch in docs/build.md")
    return problems


# aquarium:begin variant reef
def _check_patched_extension(
    version: str, upstream: str, entries: list[dict[str, Any]], rows: dict[str, list[str]]
) -> list[str]:
    """STK-08: the one package built from its archive and a patch, and its row in build.md."""
    name = "sqlite-multiwriter"
    patch = f"config/build/patches/{name}-{upstream}.patch"
    row = rows.get(name, [])
    archive = next((e for e in entries if e["name"] == f"{name}-{upstream}.tar.gz"), None)
    problems = [] if (ROOT / patch).is_file() else [f"{name}: {patch} is missing"]
    if archive is None or archive.get("from") != "release":
        problems.append(f"{name}: no archive of {upstream} from the release")
    elif patch not in archive.get("reason", ""):
        problems.append(f"{name}: the archive's reason in targets.toml does not name {patch}")
    if len(row) != _SELF_PROVIDED_FIELDS or not all(row):
        return [*problems, f"{name}: incomplete row in docs/build.md"]
    if version not in row[0] or patch not in row[2]:
        problems.append(f"{name}: the row names another version or patch")
    if archive is not None and archive["sha256"] not in row[1]:
        problems.append(f"{name}: SHA-256 mismatch in docs/build.md")
    return problems


# aquarium:end variant reef


def _self_provided_problems(
    targets: dict[str, Any], pyproject: dict[str, Any], doc_text: str
) -> list[str]:
    """Every mismatch between self-provided wheels in targets.toml, pyproject.toml and build.md."""
    entries: list[dict[str, Any]] = list(targets.get("file", []))
    wheels = {e["tool"]: e for e in entries if e.get("kind") == "wheel"}
    licenses = {
        e["tool"] for e in entries if e.get("kind") == "license" and e.get("from") == "release"
    }
    sources: dict[str, Any] = pyproject.get("tool", {}).get("uv", {}).get("sources", {})
    rows = _self_provided_rows(doc_text)
    problems: list[str] = []
    known = set(wheels)
    # aquarium:begin variant reef
    patched = str(targets.get("sqlite_multiwriter", {}).get("version", ""))
    upstream, _, label = patched.partition("+patched.")
    if label:
        known.add("sqlite-multiwriter")
        problems += _check_patched_extension(patched, upstream, entries, rows)
    # aquarium:end variant reef
    problems += [f"undocumented or extra row: {name}" for name in sorted(rows.keys() - known)]
    for pkg, entry in sorted(wheels.items()):
        problems += _check_self_provided_entry(pkg, entry, licenses, sources, rows.get(pkg))
    return problems


def test_every_self_provided_package_is_documented_with_its_reason() -> None:
    """REL-03: targets.toml, pyproject.toml and docs/build.md agree on self-provided packages."""
    targets = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    doc_text = (ROOT / "docs/build.md").read_text(encoding="utf-8")
    assert _self_provided_problems(targets, pyproject, doc_text) == []


def test_the_self_provided_check_finds_missing_reasons_and_entries() -> None:
    wheel = {
        "name": "pkg-1.0.0-py3-none-any.whl",
        "kind": "wheel",
        "tool": "pkg",
        "sha256": "a" * 64,
        "from": "release",
        "reason": "Alpha package (docs/build.md)",
    }
    lic = {"name": "pkg-1.0.0.LICENSE", "kind": "license", "tool": "pkg", "from": "release"}
    pyproject: dict[str, Any] = {
        "tool": {
            "uv": {"sources": {"pkg": {"path": "toolchain/wheels/pkg-1.0.0-py3-none-any.whl"}}}
        }
    }
    digest = "a" * 64
    doc = (
        "### Self-provided packages\n\n"
        "| Package | Origin & SHA-256 | Reason | License | Glue | Date | Exit |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        f"| `pkg` 1.0.0 | https://example.org · {digest} | Ground 2 | MIT | `src/a.py` | 2026-11-28"
        " | Stable |\n"
    )
    assert _self_provided_problems({"file": [wheel, lic]}, pyproject, doc) == []
    assert _self_provided_problems({"file": [{**wheel, "reason": ""}, lic]}, pyproject, doc)
    assert _self_provided_problems({"file": [wheel]}, pyproject, doc)
    assert _self_provided_problems({"file": [wheel, lic]}, {"tool": {"uv": {}}}, doc)
    assert _self_provided_problems({"file": [wheel, lic]}, pyproject, "")


# aquarium:begin variant reef
def test_the_self_provided_check_finds_a_patched_package_that_does_not_fit() -> None:
    """STK-08: the version, the patch, the archive and the row belong together."""
    targets = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    doc_text = (ROOT / "docs/build.md").read_text(encoding="utf-8")
    extension = targets["sqlite_multiwriter"]
    upstream, _, label = extension["version"].partition("+patched.")
    if not label:
        pytest.skip("the extension is built as its archive has it")
    without = {**targets, "sqlite_multiwriter": {**extension, "version": upstream}}
    assert _self_provided_problems(without, pyproject, doc_text) == [
        "undocumented or extra row: sqlite-multiwriter"
    ]
    for version in ("0.0.1+patched.1", f"{upstream}+patched.99"):
        other = {**targets, "sqlite_multiwriter": {**extension, "version": version}}
        assert _self_provided_problems(other, pyproject, doc_text)
    silent = [{k: v for k, v in entry.items() if k != "reason"} for entry in targets["file"]]
    found = _check_patched_extension(
        extension["version"], upstream, silent, _self_provided_rows(doc_text)
    )
    assert [problem for problem in found if "reason" in problem] == found != []
    row = next(line for line in doc_text.splitlines() if line.startswith("| `sqlite-multiwriter`"))
    assert _self_provided_problems(targets, pyproject, doc_text.replace(row, ""))


# aquarium:end variant reef


# A time limit chosen by a condition between two fixed numbers of minutes:
# `${{ <condition> && 150 || 60 }}`.
_CHOSEN_TIMEOUT = re.compile(r"\$\{\{ [^}]+ && [1-9][0-9]* \|\| [1-9][0-9]* \}\}")


def _job_security_problems(workflow: str, job_id: str, job: dict[str, Any]) -> list[str]:
    """Every SEC-11 violation inside one workflow job."""
    problems: list[str] = []
    if not job.get("name"):
        problems.append(f"{workflow}/{job_id}: missing job name")
    timeout = job.get("timeout-minutes")
    if not isinstance(timeout, int) and not _CHOSEN_TIMEOUT.fullmatch(str(timeout)):
        problems.append(f"{workflow}/{job_id}: missing integer timeout-minutes")
    if "permissions" not in job:
        problems.append(f"{workflow}/{job_id}: missing explicit job permissions")
    steps = job.get("steps", [])
    if job.get("permissions", {}).get("contents") == "write" and any(
        str(s.get("uses", "")).startswith("actions/checkout@") for s in steps
    ):
        problems.append(f"{workflow}/{job_id}: contents:write job must not check out code")
    for step in steps:
        if "${{" in str(step.get("run", "")):
            problems.append(f"{workflow}/{job_id}/{step.get('name')}: expression inside run")
        uses = str(step.get("uses") or "")
        if uses and not re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", uses):
            problems.append(f"{workflow}/{job_id}: unpinned action {uses}")
        if (
            uses.startswith("actions/checkout@")
            and step.get("with", {}).get("persist-credentials") is not False
        ):
            problems.append(f"{workflow}/{job_id}: checkout missing persist-credentials: false")
    return problems


def _workflow_security_problems(path: Path) -> list[str]:
    """Every SEC-11 baseline violation in a GitHub Actions workflow."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    problems: list[str] = []
    if data.get("permissions") != {}:
        problems.append(f"{path.name}: top-level permissions must be {{}}")
    if "concurrency" not in data:
        problems.append(f"{path.name}: missing top-level concurrency")
    for job_id, job in data.get("jobs", {}).items():
        problems.extend(_job_security_problems(path.name, job_id, job))
    return problems


def test_every_github_workflow_meets_the_security_baseline() -> None:
    """SEC-11: permissions {}, concurrency, timeouts, SHA pins, persist-credentials, no run expr."""
    workflows_dir = ROOT / ".github/workflows"
    if not workflows_dir.is_dir():
        return
    workflows = sorted(workflows_dir.glob("*.yml"))
    problems = [p for wf in workflows for p in _workflow_security_problems(wf)]
    assert problems == []


def test_ci_and_release_workflows_keep_their_contracts() -> None:
    """REL-06, REL-07: CI has no path filters and a status job; release skips template repo."""
    ci_path = ROOT / ".github/workflows/ci.yml"
    if ci_path.is_file():
        ci = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
        triggers = ci.get("on", ci.get(True))
        assert "push" in triggers
        assert "pull_request" in triggers
        assert "workflow_dispatch" in triggers
        for trigger in ("push", "pull_request"):
            cfg = triggers[trigger] or {}
            assert "paths" not in cfg
            assert "paths-ignore" not in cfg
        assert "status" in ci["jobs"]
        assert ci["jobs"]["status"].get("if") == "always()"
        # Template-repo guard: every job but plan and status waits for the plan's decision to run.
        assert ".github/workflows/standards-release.yml" in ci_path.read_text(encoding="utf-8")
        for job_id, job in ci["jobs"].items():
            if job_id not in {"plan", "status"}:
                assert "needs.plan.outputs.run == 'true'" in str(job.get("if", "")), job_id

    rel_path = ROOT / ".github/workflows/release.yml"
    if rel_path.is_file():
        rel_text = rel_path.read_text(encoding="utf-8")
        rel = yaml.safe_load(rel_text)
        triggers = rel.get("on", rel.get(True))
        assert set(triggers) == {"workflow_dispatch"}
        inputs = triggers["workflow_dispatch"]["inputs"]
        assert "tag" in inputs
        assert "dry_run" in inputs
        # Template-repo guard: never publishes when standards-release.yml is present.
        assert ".github/workflows/standards-release.yml" in rel_text
        assert "checkout" not in str(rel["jobs"]["publish"])
        # A project's release runs no mutation testing (QUA-11): the CI mutated the changed files.
        assert "gates mutation" not in rel_text
        # Runners of the project's own only for the gates and the build; validating the tag
        # and publishing stay on GitHub-hosted runners, and only a GitHub-hosted runner is
        # cleared (REL-07).
        assert rel["jobs"]["validate"]["runs-on"] == "ubuntu-24.04"
        assert rel["jobs"]["publish"]["runs-on"] == "ubuntu-24.04"
        for job in ("gates", "build"):
            assert rel["jobs"][job]["runs-on"] == "${{ matrix.runner }}"
        assert "${{ vars.RELEASE_RUNNER_X86_64 }}" in rel_text
        assert "${{ vars.RELEASE_RUNNER_AARCH64 }}" in rel_text
        assert (
            "sudo rm -rf" not in rel_text
        )  # scripts/workflow.py disk clears GitHub's runners only
        _check_release_runner()


def _check_release_runner() -> None:
    """The runner variable of release.yml: empty is GitHub-hosted, else one label or a list."""
    runner = workflow.release_runner
    good = {
        "": "hosted",
        "release-x64": "release-x64",
        '["solo"]': "solo",
        '["self-hosted", "linux", "arm64"]': ["self-hosted", "linux", "arm64"],
    }
    bad = ("[]", '["a b"]', "[1]", '{"x": 1}', "two words", '["ok", "$(x)"]', "[not json")
    variable = "AQUARIUM_TEST_RELEASE_RUNNER"
    try:
        for value, expected in good.items():
            os.environ[variable] = value
            assert runner(variable, "hosted") == expected, value
        for value in bad:
            os.environ[variable] = value
            with pytest.raises(SystemExit, match="REL-07"):
                runner(variable, "hosted")
    finally:
        os.environ.pop(variable, None)


def test_dependabot_covers_every_ecosystem_with_cooldown_and_groups() -> None:
    """REL-02, CTR-05: Dependabot covers the packages and actions with >= 5-day cooldown and groups.

    The template keeps the file among the setup's templates; `scripts/setup apply` writes it to
    `.github/` of a project on GitHub. Images follow `targets.toml`, not Dependabot.
    """
    dep_path = ROOT / ".github/dependabot.yml"
    if not dep_path.is_file():
        dep_path = ROOT / ".agents/skills/aquarium-main/assets/templates/dependabot.yml"
    data = yaml.safe_load(dep_path.read_text(encoding="utf-8"))
    updates = data.get("updates", [])
    by_eco = {u["package-ecosystem"]: u for u in updates}
    expected = {"uv", "npm", "github-actions"}
    assert set(by_eco) == expected
    assert by_eco["npm"].get("directory") == "/frontend"
    for eco in expected:
        entry = by_eco[eco]
        assert entry.get("cooldown", {}).get("default-days", 0) >= 5, eco
        assert entry.get("groups"), eco


def test_no_test_reads_the_shipped_reference_database_without_building_it() -> None:
    """DAT-09, QUA-09: tests get `reference/reference.sqlite` via `databases.reference_database`.

    The file is built from its seeds and never committed; a test that reads it straight from `ROOT`
    passes locally on an old file and fails on a fresh checkout when it runs first in random order.
    """
    direct = re.compile(r'ROOT\s*/\s*["\']reference["\']\s*/\s*["\']reference\.sqlite["\']')
    offenders = [
        name
        for name in files()
        if placed(name).startswith("tests/")
        and name.endswith(".py")
        and name != "tests/support/databases.py"
        and (content := text(name)) is not None
        and direct.search(content)
    ]
    assert offenders == []
