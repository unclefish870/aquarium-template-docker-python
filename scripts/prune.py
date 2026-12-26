#!/usr/bin/env python3
"""Prunes and restores Aquarium building blocks (BLK-03, BLK-05, SET-03, SET-04, SET-05, SET-11).

With `--variant`, settles the program on one variant of the family (Cove, Reef, Atoll): the files
of `variants/<name>/` move to their place, and what `blocks.toml` gives to the others goes, the
parts and the blocks the chosen variant does not have among it. A part (`[part.<name>]`) is never
chosen: it comes and goes with the variant, or with the block it belongs to.

Reads config/build/blocks.toml and removes everything that belongs to the chosen blocks, optional
UI languages, unused AI pointer files or template-only parts: their own files, marked lines and
regions in shared files (deleting any non-empty file that becomes empty after markers go), i18n
text keys, Python packages in pyproject.toml, npm packages and keys in frontend/package.json, and
tool or runtime Debian package entries in config/build/targets.toml while keeping every source
package and SBOM entry (REL-04). `playground/` is never touched (PLN-20).

With `--restore`, brings a removed block back from the exact template version recorded in
`[standards]` of config/build/targets.toml (BLK-05), never mixing template versions.
"""

import argparse
import contextlib
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from glob import translate
from pathlib import Path, PurePosixPath

# Any (QUA-02): blocks.toml, package.json and the lock files as they are read.
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = Path("config/build/blocks.toml")
TARGETS_PATH = Path("config/build/targets.toml")
PYPROJECT_PATH = Path("pyproject.toml")
# The files of one variant alone, each below variants/<name>/ under the path it has in a project
# (docs/development.md); the setup step puts the chosen variant's at their place.
VARIANTS_DIR = "variants"
PACKAGE_JSON_PATH = Path("frontend/package.json")
I18N_DIR = Path("config/frontend/i18n")
CI_PATH = Path(".github/workflows/ci.yml")
# The concurrency of the template's CI, where a push runs nothing and so has a group of its own,
# and a project's, where a push and the pull request of its branch share one (REL-06). It goes
# with `standards-release.yml`, by which the plan knows the template: both are template-only.
_TEMPLATE_CONCURRENCY = re.compile(
    r"^# In the template, its forks included, a push runs nothing.*?\n(?=concurrency:\n)"
    r"|\$\{\{ github\.event_name == 'push' && 'push-' \|\| '' \}\}",
    re.MULTILINE | re.DOTALL,
)
_PROJECT_CONCURRENCY = (
    "# A push and the pull request of its branch share one group:"
    " the newer run replaces the older.\n"
)

# What every marker starts with: most files have none, and no search of their lines finds one.
_MARK = "aquarium:"
# Matches single-line and region markers for blocks, optional languages, pointer files, variants and
# the parts that not every variant has, and the nameless ones of the parts of a document that speak
# only about the template (SET-04). These stand only as a whole HTML comment, or in a script as a
# whole line of comment around a region, so that a text naming them is none.
MARKER = re.compile(
    r"aquarium:(begin|end) (block|language|pointer|part|variant) ([\w-]+)"
    r"|aquarium:(block|language|pointer|part|variant) ([\w-]+)"
    r"|<!-- aquarium:(begin|end) (template) -->"
    r"|<!-- aquarium:(template) -->"
    r"|(?m:^[ \t]*# aquarium:(begin|end) template[ \t]*$)"
)
# A line for the programs that lack a part, where they need another line in its place: a comment in
# the template, which a program without the part gets as a line of its own.
_INSTEAD = re.compile(
    r"^(?P<indent>[ \t]*)(?:#|//|--|<!--|/\*)[ \t]*aquarium:without (?P<part>[\w-]+)"
    r" ?(?P<line>.*?)[ \t]*(?:-->|\*/)?(?P<end>\n?)$"
)
# The `(kind, name)` pair of the template-only markers, which have no name.
TEMPLATE_MARKER = ("template", "")
# The `(kind, name)` pair of the lines that only the folder of the variants needs, such as the
# second source folder: they go when a variant is chosen, whichever it is.
LAYOUT_MARKER = ("variant", "layout")
# The page GitHub shows in the folder of a variant, in each language: the template's alone.
_VARIANT_README = re.compile(rf"{VARIANTS_DIR}/[^/]+/README(?:\.[\w-]+)?\.md")
# The variant of a project whose `[standards]` names none: before the variants there was only Reef.
FIRST_VARIANT = "reef"
# What scripts/generate_docs.py writes from the code at the end of the setup step (SET-13); the
# gates refuse an old one.
GENERATED_LATER = ("docs/cli.md", "docs/openapi.json", "frontend/src/api/generated.ts")
# Files skipped when walking a repository tree for markers or owned files.
_SKIP_DIRS = frozenset({".git", "playground", "toolchain", "node_modules", ".venv"})
_SKIP_MARKER_FILES = frozenset({"uv.lock", "frontend/package-lock.json"})
# The template's command in examples, where the project's command is meant (SET-10): `aquarium`
# followed by an option, a placeholder or a verb; never a path, a label, a key, a matcher or the
# stored prefix `aquarium sealed 1:` (platform/sealed.py).
_TEMPLATE_COMMAND = re.compile(r"(?<![\w./@-])aquarium(?! sealed )(?= (?:--|<|[a-z]+[ `'\"\n]))")
COMMAND_EXAMPLE_FILES: tuple[str, ...] = ("compose.yaml", "compose.dev.yaml", "docs/**/*.md")
# The register itself, what is written anew after pruning, and the inventories and archives of what
# the image holds, which name packages and texts of others: `scripts/licenses` lists a component
# only while the program has it, and an archived source stays until the next
# `scripts/update_toolchain update` (REL-04).
SKIP_ORPHAN_FILES = frozenset(
    {
        "config/build/debian_runtime.toml",
        "config/build/targets.toml",
        "reference/seed/reference.tinydb",  # aquarium:variant reef
        "docs/cli.md",
        "docs/openapi.json",
        "frontend/src/api/generated.ts",
        "config/build/blocks.toml",
        "THIRD_PARTY_NOTICES.md",
        "uv.lock",
    }
)
# The skills, Claude's pointer skills and the path-scoped hints of tools (DOC-12). A skill a block
# owns goes and comes with the block, and every pointer or path hint named after it goes with it
# (BLK-03).
SKILLS_DIR = PurePosixPath(".agents/skills")
SKILL_POINTERS_DIR = PurePosixPath(".claude/skills")
# The checksums of a skill's files, in its folder (PRI-06).
SKILL_SUMS = "SHA256SUMS"
PATH_HINT_PATTERNS: tuple[tuple[PurePosixPath, str], ...] = (
    (PurePosixPath(".claude/rules"), ".md"),
    (PurePosixPath(".github/instructions"), ".instructions.md"),
    (PurePosixPath(".cursor/rules"), ".mdc"),
)
# REL-04: source packages and SBOMs for distributed images are never removed by pruning.
_PROTECTED_KINDS = frozenset({"source", "sbom"})
_PIN = re.compile(r'^(\s*)"([\w.-]+)==[^"]*",?.*$')
_SOURCE_LINE = re.compile(r"^([\w.-]+)\s*=")
_ANCHOR_LINES = 3


@dataclass(frozen=True, slots=True)
class Selection:
    """What to remove or restore in one run."""

    blocks: frozenset[str] = frozenset()
    languages: frozenset[str] = frozenset()
    pointers: frozenset[str] = frozenset()
    template_only: bool = False
    # The variants to remove, every one but the chosen (`choose_variant`), and the parts that go:
    # those the chosen variant does not have, and those of a block that goes. Nobody chooses them.
    variants: frozenset[str] = frozenset()
    parts: frozenset[str] = frozenset()

    def markers(self) -> set[tuple[str, str]]:
        """The `(kind, name)` marker pairs covered by this selection."""
        return (
            {("block", name) for name in self.blocks}
            | {("language", name) for name in self.languages}
            | {("pointer", name) for name in self.pointers}
            | {("variant", name) for name in self.variants}
            | {("part", name) for name in self.parts}
            | ({TEMPLATE_MARKER} if self.template_only else set())
        )

    def sections(self) -> set[str]:
        """The TOML section headers of blocks.toml covered by this selection."""
        headers = {f"[block.{name}]" for name in self.blocks}
        headers |= {f"[language.{name}]" for name in self.languages}
        headers |= {f"[pointer.{name}]" for name in self.pointers}
        headers |= {f"[variant.{name}]" for name in self.variants}
        headers |= {f"[part.{name}]" for name in self.parts}
        if self.template_only:
            headers.add("[template_only]")
        return headers

    def is_empty(self) -> bool:
        """Whether nothing is selected."""
        return not (
            self.blocks
            or self.languages
            or self.pointers
            or self.template_only
            or self.variants
            or self.parts
        )


@dataclass(slots=True)
class PruneReport:
    """Summary of what a prune run removed or would remove."""

    blocks: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    pointers: list[str] = field(default_factory=list)
    template_only: bool = False
    removed_files: list[str] = field(default_factory=list)
    emptied_files: list[str] = field(default_factory=list)
    updated_files: list[str] = field(default_factory=list)
    orphans: list[str] = field(default_factory=list)


@dataclass(slots=True)
class RestoreReport:
    """Summary of what a restore run brought back or left for manual merging."""

    blocks: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    pointers: list[str] = field(default_factory=list)
    restored_files: list[str] = field(default_factory=list)
    updated_files: list[str] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)
    # Files with markers of a restored part whose own owner is still removed (BLK-05).
    kept_away: list[str] = field(default_factory=list)
    manual_hunks: list[str] = field(default_factory=list)


def normalize_package(name: str) -> str:
    """Normalizes a Python package name per PEP 503."""
    return re.sub(r"[-_.]+", "-", name).lower()


def load_manifest(root: Path) -> dict[str, Any]:
    """Loads config/build/blocks.toml below `root`."""
    return tomllib.loads((root / MANIFEST_PATH).read_text(encoding="utf-8"))


def manifest_owners(manifest: dict[str, Any]) -> dict[str, list[str]]:
    """File globs per owner: core, project, template-only, blocks, languages, and so on."""
    owners: dict[str, dict[str, Any]] = {"core": manifest["core"]}
    if "project" in manifest:
        owners["project"] = manifest["project"]
    if "template_only" in manifest:
        owners["template_only"] = manifest["template_only"]
    owners |= {f"block.{name}": block for name, block in manifest.get("block", {}).items()}
    owners |= {f"language.{name}": lang for name, lang in manifest.get("language", {}).items()}
    owners |= {f"pointer.{name}": pointer for name, pointer in manifest.get("pointer", {}).items()}
    owners |= {f"part.{name}": part for name, part in manifest.get("part", {}).items()}
    owners |= {f"variant.{name}": variant for name, variant in manifest.get("variant", {}).items()}
    return {name: list(entry.get("files", [])) for name, entry in owners.items()}


@functools.cache
def _any_glob(globs: tuple[str, ...]) -> re.Pattern[str]:
    patterns = (translate(one, recursive=True, include_hidden=True, seps="/") for one in globs)
    return re.compile("|".join(patterns) or r"(?!)")


def matches_any(name: str, globs: Iterable[str]) -> bool:
    """Whether the path `name` matches one of `globs`, as `PurePosixPath.full_match` does.

    One pattern for all of them: the files of the repository against every glob of `blocks.toml`
    are two million comparisons.
    """
    return _any_glob(tuple(globs)).match(name) is not None


def file_owner(manifest: dict[str, Any], name: str) -> str | None:
    """The owner of `name` in `blocks.toml` (`core`, `project`, `block.<x>`, ...), or `None`.

    A variant and a part come first: a file of theirs may lie below a glob of the core.
    """
    owners = manifest_owners(manifest)
    for owner_name in sorted(owners, key=lambda owner: not owner.startswith(("variant.", "part."))):
        if matches_any(name, owners[owner_name]):
            return owner_name
    return None


def is_core_owned(manifest: dict[str, Any], name: str) -> bool:
    """Whether `name` is Aquarium Core's: `core`, a block, a part, a UI language or a variant."""
    owner_name = file_owner(manifest, name)
    return owner_name is not None and (
        owner_name == "core" or owner_name.startswith(("block.", "language.", "part.", "variant."))
    )


def repo_files(root: Path) -> list[str]:
    """Every repository file below `root`, skipping `.git/`, `playground/` and build caches."""
    if (root / ".git").exists():
        listing = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],  # noqa: S607 - git from PATH
            cwd=root,
            capture_output=True,
            check=True,
        )
        names = listing.stdout.decode().split("\0")
        return sorted(
            name
            for name in names
            if name
            and (root / name).is_file()
            and not (root / name).is_symlink()
            and not _is_skipped(PurePosixPath(name))
        )
    found: list[str] = []
    for current, dirs, filenames in os.walk(root):
        rel = Path(current).relative_to(root)
        dirs[:] = sorted(d for d in dirs if not _is_skipped(PurePosixPath(*(rel / d).parts)))
        for filename in filenames:
            posix = PurePosixPath(*(rel / filename).parts)
            # A link is never followed: its target may lie outside the repository.
            if not _is_skipped(posix) and not (Path(current) / filename).is_symlink():
                found.append(posix.as_posix())
    return sorted(found)


def _is_skipped(path: PurePosixPath) -> bool:
    parts = path.parts
    if not parts or parts[0] in _SKIP_DIRS:
        return True
    return parts[:2] == ("frontend", "node_modules")


def placed(name: str) -> str:
    """The path of `name` once the setup step chose its variant: without `variants/<variant>/`."""
    parts = PurePosixPath(name).parts
    if len(parts) > 2 and parts[0] == VARIANTS_DIR:  # noqa: PLR2004 - the variant and a file
        return PurePosixPath(*parts[2:]).as_posix()
    return name


def source_folders(root: Path) -> list[Path]:
    """The folders of the program's Python sources: `src/`, in the template its variants' too."""
    return [root / "src", *sorted(root.glob(f"{VARIANTS_DIR}/*/src"))]


def read_text(path: Path) -> str | None:
    """Returns UTF-8 text of `path`, or `None` for binary files."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def with_dependents(manifest: dict[str, Any], pruned: set[str]) -> set[str]:
    """Expands `pruned` with every block whose `requires` can no longer be satisfied."""
    result = set(pruned)
    blocks: dict[str, dict[str, Any]] = manifest.get("block", {})
    while True:
        more = {
            name
            for name, block in blocks.items()
            if name not in result
            and any(
                all(alternative.strip() in result for alternative in req.split("|"))
                for req in block.get("requires", [])
            )
        }
        if not more:
            return result
        result |= more


def parts_of(manifest: dict[str, Any], blocks: Iterable[str]) -> set[str]:
    """The parts that come and go with one of `blocks`, the block their `requires` names."""
    chosen = set(blocks)
    return {
        name
        for name, part in manifest.get("part", {}).items()
        if chosen & set(part.get("requires", []))
    }


def lacking(manifest: dict[str, Any], variant: str) -> Selection:
    """The parts and blocks `variant` does not have, with the blocks and parts that need them.

    Every variant has what names no `variants` in `blocks.toml`.
    """

    def without(kind: str) -> set[str]:
        return {
            name
            for name, entry in manifest.get(kind, {}).items()
            if variant not in entry.get("variants", [variant])
        }

    blocks = with_dependents(manifest, without("block"))
    return Selection(
        blocks=frozenset(blocks), parts=frozenset(without("part") | parts_of(manifest, blocks))
    )


def _missing_requirements(
    blocks: dict[str, dict[str, Any]], result: set[str], present: set[str]
) -> set[str]:
    more: set[str] = set()
    for name in result:
        for req in blocks.get(name, {}).get("requires", []):
            alternatives = [alt.strip() for alt in req.split("|")]
            if not any(alt in present or alt in result for alt in alternatives):
                more.add(alternatives[0])
    return more


def with_requirements(manifest: dict[str, Any], wanted: set[str], present: set[str]) -> set[str]:
    """Expands `wanted` with missing blocks required to restore them."""
    result = set(wanted)
    blocks: dict[str, dict[str, Any]] = manifest.get("block", {})
    while more := _missing_requirements(blocks, result, present):
        result |= more
    return result


def with_command(content: str, command: str) -> str:
    """`content` with the project's `command` where an example shows the template's (SET-10)."""
    return _TEMPLATE_COMMAND.sub(command, content)


def _template_text(root: Path, template: Path, name: str) -> str | None:
    """The template's file `name` with the command of the project at `root` in its examples.

    The setup wrote it into the project's files, the labels of the `Dockerfile` among them; a
    restored part has it too (BLK-05). `None` for a binary file.
    """
    text = read_text(template / name)
    if text is None or not any(
        PurePosixPath(name).full_match(glob) for glob in (*COMMAND_EXAMPLE_FILES, "Dockerfile")
    ):
        return text
    project = tomllib.loads((root / PYPROJECT_PATH).read_text(encoding="utf-8"))["project"]
    return with_command(text, project["name"])


def without_markers(content: str, removed: set[tuple[str, str]]) -> str:
    """Removes every line or region marked for a `(kind, name)` pair in `removed`.

    A line may carry several single-line markers (a table row of a block that speaks only about
    the template); it goes when any of them is removed. A line `aquarium:without <part>` outside
    what goes becomes a line of the program when its part is removed.
    """
    if not removed or _MARK not in content:
        return content
    kept: list[str] = []
    inside: tuple[str, str] | None = None
    for line in content.splitlines(keepends=True):
        action, tag = _parse_marker(line)
        if inside is None and action == "begin" and tag in removed:
            inside = tag
        elif inside is not None:
            if action == "end" and tag == inside:
                inside = None
        elif action != "line" or not line_tags(line) & removed:
            instead = _INSTEAD.match(line)
            if instead is not None and ("part", instead["part"]) in removed:
                line = instead["indent"] + instead["line"] + instead["end"]  # noqa: PLW2901 - the line it stands for
            kept.append(line)
    return "".join(kept)


def instead_of(line: str) -> str | None:
    """The part without which `line` counts (`aquarium:without <part>`), `None` for any other."""
    found = _INSTEAD.match(line)
    return None if found is None else found["part"]


def _tag_of(found: re.Match[str]) -> tuple[str, tuple[str, str]]:
    if found.group(1):
        return found.group(1), (found.group(2), found.group(3))
    if found.group(4):
        return "line", (found.group(4), found.group(5))
    if action := found.group(6) or found.group(9):
        return action, TEMPLATE_MARKER
    return "line", TEMPLATE_MARKER


def _parse_marker(line: str) -> tuple[str | None, tuple[str, str] | None]:
    found = MARKER.search(line)
    if found is None:
        return None, None
    return _tag_of(found)


def markers_in(line: str) -> list[tuple[str, tuple[str, str]]]:
    """Every marker on `line` as `(action, (kind, name))`, action `begin`, `end` or `line`."""
    return [_tag_of(found) for found in MARKER.finditer(line)]


def line_tags(line: str) -> set[tuple[str, str]]:
    """The `(kind, name)` pairs of every single-line marker on `line`."""
    return {tag for action, tag in markers_in(line) if action == "line"}


def without_sections(manifest_text: str, headers: set[str]) -> str:
    """Returns blocks.toml without the named `[section]` blocks."""
    if not headers:
        return manifest_text
    kept: list[str] = []
    inside = False
    for line in manifest_text.splitlines(keepends=True):
        if line.startswith("["):
            inside = line.strip() in headers
        if not inside:
            kept.append(line)
    return "".join(kept).rstrip("\n") + "\n"


def _selected_entries(manifest: dict[str, Any], selection: Selection) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = [
        manifest["block"][name] for name in selection.blocks if name in manifest.get("block", {})
    ]
    entries += [
        manifest["language"][name]
        for name in selection.languages
        if name in manifest.get("language", {})
    ]
    entries += [
        manifest["pointer"][name]
        for name in selection.pointers
        if name in manifest.get("pointer", {})
    ]
    entries += [
        manifest["variant"][name]
        for name in selection.variants
        if name in manifest.get("variant", {})
    ]
    entries += [
        manifest["part"][name] for name in selection.parts if name in manifest.get("part", {})
    ]
    if selection.template_only and "template_only" in manifest:
        entries.append(manifest["template_only"])
    return entries


def block_skills(manifest: dict[str, Any], blocks: set[str] | frozenset[str]) -> set[str]:
    """The skill folders the named blocks own: a glob `.agents/skills/<name>/**` in their files."""
    return _skills_of(manifest.get("block", {}), blocks)


def _skills_of(entries: dict[str, Any], names: Iterable[str]) -> set[str]:
    owned: set[str] = set()
    for name in names:
        for glob in entries.get(name, {}).get("files", []):
            parts = PurePosixPath(glob).parts
            if parts[:2] == SKILLS_DIR.parts and len(parts) > 2 and "*" not in parts[2]:  # noqa: PLR2004 - the skill's folder follows the two parts
                owned.add(parts[2])
    return owned


def skill_of_pointer(name: str) -> str | None:
    """The skill whose pointer or path hint the file `name` belongs to, or `None`."""
    parts = PurePosixPath(name).parts
    if parts[:2] == SKILL_POINTERS_DIR.parts and len(parts) > 3:  # noqa: PLR2004 - folder and file follow
        return parts[2]
    for folder, suffix in PATH_HINT_PATTERNS:
        depth = len(folder.parts)
        if (
            len(parts) == depth + 1
            and parts[:depth] == folder.parts
            and parts[-1].startswith("aquarium-")
            and parts[-1].endswith(suffix)
        ):
            return parts[-1].removesuffix(suffix)
    return None


def _pointer_globs(skills: set[str]) -> list[str]:
    globs: list[str] = []
    for skill in sorted(skills):
        globs.append(f"{SKILL_POINTERS_DIR}/{skill}/**")
        globs.extend(f"{folder}/{skill}{suffix}" for folder, suffix in PATH_HINT_PATTERNS)
    return globs


def _remaining_entries(manifest: dict[str, Any], selection: Selection) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = [manifest["core"]]
    if "project" in manifest:
        entries.append(manifest["project"])
    entries += [
        entry for name, entry in manifest.get("block", {}).items() if name not in selection.blocks
    ]
    entries += [
        entry
        for name, entry in manifest.get("language", {}).items()
        if name not in selection.languages
    ]
    entries += [
        entry
        for name, entry in manifest.get("pointer", {}).items()
        if name not in selection.pointers
    ]
    entries += [
        entry
        for name, entry in manifest.get("variant", {}).items()
        if name not in selection.variants
    ]
    entries += [
        entry for name, entry in manifest.get("part", {}).items() if name not in selection.parts
    ]
    if not selection.template_only and "template_only" in manifest:
        entries.append(manifest["template_only"])
    return entries


def leaving(manifest: dict[str, Any], selection: Selection, key: str) -> set[str]:
    """Entries of `key` (`requirements`, `npm`, `toolchain`) that leave with `selection`."""
    keys = ("requirements", "requirements_dev") if key == "requirements" else (key,)
    kept = {
        item
        for owner in _remaining_entries(manifest, selection)
        for k in keys
        for item in owner.get(k, [])
    }
    gone = {
        item
        for owner in _selected_entries(manifest, selection)
        for k in keys
        for item in owner.get(k, [])
    }
    return gone - kept


def _leaving_python(
    manifest: dict[str, Any], selection: Selection
) -> tuple[set[str], set[str], set[str]]:
    """Returns `(gone_rt, gone_dev, move_to_dev)` with normalized Python package names."""
    remaining = _remaining_entries(manifest, selection)
    selected = _selected_entries(manifest, selection)
    kept_rt = {normalize_package(p) for owner in remaining for p in owner.get("requirements", [])}
    kept_dev = {
        normalize_package(p) for owner in remaining for p in owner.get("requirements_dev", [])
    }
    sel_rt = {normalize_package(p) for owner in selected for p in owner.get("requirements", [])}
    sel_dev = {
        normalize_package(p) for owner in selected for p in owner.get("requirements_dev", [])
    }
    gone_rt = sel_rt - kept_rt
    move_to_dev = gone_rt & kept_dev
    gone_dev = (sel_dev - kept_dev) - kept_rt
    return gone_rt, gone_dev, move_to_dev


def remove_i18n_prefixes(
    data: dict[str, Any], prefixes: list[str], current: str = ""
) -> dict[str, Any]:
    """Removes keys matching any dotted prefix in `prefixes` and prunes empty dicts."""
    if not prefixes:
        return data
    cleaned: dict[str, Any] = {}
    for key, value in data.items():
        dotted = f"{current}{key}"
        if any(dotted == p or dotted.startswith(f"{p}.") for p in prefixes):
            continue
        if isinstance(value, dict):
            nested = remove_i18n_prefixes(value, prefixes, f"{dotted}.")
            if nested:
                cleaned[key] = nested
        else:
            cleaned[key] = value
    return cleaned


@dataclass(frozen=True, slots=True)
class _PyprojectChanges:
    gone_rt: set[str]
    gone_dev: set[str]
    move_to_dev: set[str]

    @property
    def gone_all(self) -> set[str]:
        return (self.gone_rt - self.move_to_dev) | self.gone_dev


def _prune_pyproject_text(
    text: str, gone_rt: set[str], gone_dev: set[str], move_to_dev: set[str]
) -> str:
    """Removes pruned Python dependencies and uv sources from pyproject.toml text."""
    if not (gone_rt or gone_dev):
        return text
    changes = _PyprojectChanges(gone_rt, gone_dev, move_to_dev)
    moved_lines: list[str] = []
    lines = text.splitlines(keepends=True)
    result = _filter_pyproject_lines(lines, changes, moved_lines)
    if moved_lines:
        result = _insert_into_dev_group(result, moved_lines)
    return "".join(result)


def _filter_pyproject_lines(
    lines: list[str], changes: _PyprojectChanges, moved_lines: list[str]
) -> list[str]:
    section = ""
    in_list: str | None = None
    kept: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("["):
            section, in_list = stripped, None
        elif section == "[project]" and stripped.startswith("dependencies = ["):
            in_list = "rt"
        elif section == "[dependency-groups]" and stripped.startswith("dev = ["):
            in_list = "dev"
        elif in_list and stripped == "]":
            in_list = None
        if _drop_pyproject_line(line, section, in_list, changes, moved_lines):
            continue
        kept.append(line)
    return kept


def _drop_pyproject_line(
    line: str,
    section: str,
    in_list: str | None,
    changes: _PyprojectChanges,
    moved_lines: list[str],
) -> bool:
    if in_list in {"rt", "dev"} and (pin := _PIN.match(line)):
        pkg = normalize_package(pin.group(2))
        if in_list == "rt" and pkg in changes.gone_rt:
            if pkg in changes.move_to_dev:
                moved_lines.append(line)
            return True
        if in_list == "dev" and pkg in changes.gone_dev:
            return True
    return bool(
        section == "[tool.uv.sources]"
        and (src := _SOURCE_LINE.match(line.strip()))
        and normalize_package(src.group(1)) in changes.gone_all
    )


def _insert_into_dev_group(lines: list[str], moved_lines: list[str]) -> list[str]:
    existing_dev = {normalize_package(pin.group(2)) for line in lines if (pin := _PIN.match(line))}
    to_add = [
        line
        for line in moved_lines
        if (pin := _PIN.match(line)) and normalize_package(pin.group(2)) not in existing_dev
    ]
    if not to_add:
        return lines
    out: list[str] = []
    in_dev = False
    for line in lines:
        stripped = line.strip()
        if stripped == "[dependency-groups]":
            in_dev = True
        elif in_dev and stripped == "]":
            out.extend(to_add)
            in_dev = False
        out.append(line)
    return out


def _prune_package_json_text(text: str, gone_npm: set[str], gone_keys: set[str]) -> str:
    if not (gone_npm or gone_keys):
        return text
    manifest = json.loads(text)
    for group in ("dependencies", "devDependencies"):
        if group in manifest:
            manifest[group] = {k: v for k, v in manifest[group].items() if k not in gone_npm}
    for key in gone_keys:
        manifest.pop(key, None)
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


def template_settings(manifest: dict[str, Any]) -> dict[str, list[tuple[str, ...]]]:
    """The keys of the agents' settings files that only the template has, by file (SET-04)."""
    found: dict[str, list[tuple[str, ...]]] = {}
    for entry in manifest.get("template_only", {}).get("settings", []):
        found.setdefault(entry["file"], []).append(tuple(entry["key"]))
    return found


def _drop_key(settings: dict[str, Any], key: tuple[str, ...]) -> bool:
    """Removes `key` from `settings`, and every object it leaves empty; whether it was there."""
    parents = [settings]
    for part in key[:-1]:
        child = parents[-1].get(part)
        if not isinstance(child, dict):
            return False
        parents.append(child)
    if key[-1] not in parents[-1]:
        return False
    del parents[-1][key[-1]]
    for parent, part in zip(reversed(parents[:-1]), reversed(key[:-1]), strict=True):
        if parent[part]:
            break
        del parent[part]
    return True


def without_settings(text: str, keys: list[tuple[str, ...]]) -> str:
    """`text` of a JSON settings file without `keys`, each a path of object keys (SET-04).

    An object a removed key leaves empty goes with it, so no empty `"hooks": {}` stays behind.
    The text comes back unchanged when none of the keys is there.
    """
    settings = json.loads(text)
    removed = [_drop_key(settings, key) for key in keys]
    if not any(removed):
        return text
    return json.dumps(settings, indent=2, ensure_ascii=False) + "\n"


def _prune_targets_text(text: str, gone_tools: set[str], gone_packages: set[str]) -> str:
    """Removes pruned tool entries and runtime Debian packages from targets.toml (REL-04)."""
    if not (gone_tools or gone_packages):
        return text
    head, *blocks = re.split(r"(?m)^(?=\[\[file\]\]\n)", text)
    head = _prune_debian_packages(head, gone_tools)
    drop_tools = gone_tools | gone_packages
    kept_blocks: list[str] = []
    for block in blocks:
        entry = tomllib.loads(block)["file"][0]
        # REL-04: never remove source packages or SBOMs.
        if entry.get("kind") in _PROTECTED_KINDS or entry.get("tool") not in drop_tools:
            kept_blocks.append(block.rstrip("\n") + "\n\n")
    return (head + "".join(kept_blocks)).rstrip("\n") + "\n"


def _prune_debian_packages(head: str, gone_tools: set[str]) -> str:
    if not gone_tools or "[debian_packages]" not in head:
        return head
    lines = head.splitlines(keepends=True)
    out: list[str] = []
    in_debian = False
    skip_group = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("["):
            in_debian = stripped == "[debian_packages]"
            skip_group = False
        if in_debian and skip_group:
            if "]" in stripped:
                skip_group = False
            continue
        if in_debian and stripped.startswith("runtime = ["):
            out.append(_remove_from_inline_list(line, gone_tools))
            continue
        if (
            in_debian
            and (match := re.match(r"^([\w-]+)\s*=\s*\[", stripped))
            and match.group(1) in gone_tools
        ):
            skip_group = "]" not in stripped
            continue
        out.append(line)
    return "".join(out)


def _remove_from_inline_list(line: str, gone: set[str]) -> str:
    prefix, rest = line.split("[", 1)
    body, suffix = rest.rsplit("]", 1)
    items = [item.strip().strip('"') for item in body.split(",") if item.strip()]
    kept = [f'"{item}"' for item in items if item not in gone]
    return f"{prefix}[{', '.join(kept)}]{suffix}"


def _cleanup_empty_dirs(root: Path, paths: list[Path]) -> None:
    for path in paths:
        parent = path.parent
        while parent != root and parent.is_dir():
            if parent.name in _SKIP_DIRS:
                break
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent


# ---- the variants: Cove, Reef and Atoll (docs/development.md) --------------------------------


def variant_names(manifest: dict[str, Any]) -> list[str]:
    """The variants `blocks.toml` names: all in the template, its own one in a project."""
    return sorted(manifest.get("variant", {}))


def recorded_variant(root: Path) -> str:
    """The variant `[standards]` of targets.toml names, or an empty string."""
    targets = tomllib.loads((root / TARGETS_PATH).read_text(encoding="utf-8"))
    return str(targets.get("standards", {}).get("variant", ""))


def project_variant(root: Path) -> str:
    """The variant of a project; one from before the variants names none and is Reef."""
    return recorded_variant(root) or FIRST_VARIANT


def is_settled(root: Path) -> bool:
    """Whether the program below `root` is one variant already, its files at their place.

    A project may have a folder `variants/` of its own.
    """
    if not (root / VARIANTS_DIR).is_dir() or recorded_variant(root):
        return True
    known = variant_names(load_manifest(root))
    return not any((root / VARIANTS_DIR / name).is_dir() for name in known)


def _variant_moves(root: Path, variant: str) -> dict[str, str]:
    """The files of `variant` with the place each gets; its own README stays behind and goes.

    Raises:
        ValueError: A file lies at the place already; nothing was moved yet.
    """
    folder = f"{VARIANTS_DIR}/{variant}/"
    moves = {
        name: placed(name)
        for name in repo_files(root)
        if name.startswith(folder) and not _VARIANT_README.fullmatch(name)
    }
    if taken := sorted(place for place in moves.values() if (root / place).exists()):
        raise ValueError(f"shared files stand where the variant {variant} has its own: {taken}")
    return moves


def choose_variant(root: Path, variant: str) -> list[str]:
    """Makes the template's copy at `root` the one variant `variant`.

    Its files move from `variants/<variant>/` to their place, and the path goes from every text
    that names it. What `blocks.toml` gives to other variants goes: their own files, marked lines,
    texts, packages and tools, the parts and blocks this variant does not have (`lacking`), and the
    lines only the folder `variants/` needs. The parts it has are the program's like any other: only
    their markers go. The lock files and what is made from the code follow in the setup step. That
    nothing is left over is proven once, by the tests of the template (tests/template/). A second
    run changes nothing.

    Returns:
        The files it moved or changed, by their new place.

    Raises:
        ValueError: The variant is unknown, or the project is another one already.
    """
    known = variant_names(load_manifest(root))
    if is_settled(root):
        if (own := project_variant(root)) != variant:
            raise ValueError(f"the project is the variant {own} already, never {variant} as well")
        return []
    if variant not in known:
        raise ValueError(f"unknown variant {variant!r}; there is {', '.join(known)}")
    moves = _variant_moves(root, variant)
    for name, place in moves.items():
        target = root / place
        target.parent.mkdir(parents=True, exist_ok=True)
        (root / name).rename(target)
    manifest = load_manifest(root)
    others = replace(lacking(manifest, variant), variants=frozenset(known) - {variant})
    report = PruneReport()
    gone = _prune_files(root, manifest, others, report, dry_run=False)
    if not others.is_empty():
        _prune_structured_files(root, manifest, others, report, dry_run=False)
    _record_variant(root, variant)  # before the folder goes: without the line it would be Reef
    _remove_variants_folder(root, known)
    _cleanup_empty_dirs(root, gone)
    changed = [*moves.values(), *report.updated_files, *_place_paths(root, variant)]
    changed = list(dict.fromkeys([*changed, TARGETS_PATH.as_posix()]))
    tidy(root, changed)
    return [*changed, *_renew_skill_sums(root, changed)]


def skill_sums(skill: Path) -> str:
    """The `SHA256SUMS` of one skill folder, as it follows from its files (PRI-06).

    The format is the one `sha256sum` writes and `sha256sum -c` reads: the paths relative to the
    skill, in byte order.
    """
    names = sorted(
        (path.relative_to(skill).as_posix() for path in skill.rglob("*") if path.is_file()),
        key=lambda name: name.encode(),
    )
    lines = [
        f"{hashlib.sha256((skill / name).read_bytes()).hexdigest()}  {name}"
        for name in names
        if name != SKILL_SUMS
    ]
    return "\n".join(lines) + "\n"


def _renew_skill_sums(root: Path, changed: Iterable[str]) -> list[str]:
    """Writes the checksums of the skills whose files the variant changed; returns those files."""
    renewed = []
    for name in sorted({PurePosixPath(*PurePosixPath(name).parts[:3]) for name in changed}):
        sums = name / SKILL_SUMS
        if name.parent == SKILLS_DIR and (root / sums).is_file():
            (root / sums).write_text(skill_sums(root / name), encoding="utf-8")
            renewed.append(sums.as_posix())
    return renewed


def _record_variant(root: Path, variant: str) -> None:
    """Writes the variant into `[standards]` of targets.toml.

    Raises:
        ValueError: The file has no line `[standards]`.
    """
    targets = root / TARGETS_PATH
    before = targets.read_text(encoding="utf-8")
    header = re.compile(r"^\[standards\][ \t]*(?:#.*)?$", re.MULTILINE)
    after = header.sub(lambda line: f'{line.group()}\nvariant = "{variant}"', before, count=1)
    if after == before:
        raise ValueError(f"{TARGETS_PATH} has no line [standards] that could name the variant")
    targets.write_text(after, encoding="utf-8")


def _remove_variants_folder(root: Path, known: Iterable[str]) -> None:
    """Removes the folders of the variants and the files beside them, never a folder of others."""
    folder = root / VARIANTS_DIR
    for name in known:
        shutil.rmtree(folder / name, ignore_errors=True)
    for path in folder.iterdir():
        if path.is_file():
            path.unlink()
    with contextlib.suppress(OSError):  # not empty
        folder.rmdir()


def placed_text(text: str, variant: str) -> str:
    """`text` as the project of `variant` has it: every path at its place, no marker of its own.

    The parts it does not have are gone by then, so every marker of a part goes as well, and with
    it the lines for a program without that part.
    """
    marker = re.compile(
        r"[ \t]*(?:#|//|--|%%|<!--|/\*)[ \t]*aquarium:(?:(?:begin|end) )?"
        rf"(?:variant {variant}\b|part [\w-]+)[ \t]*(?:-->|\*/)?"
    )
    text = without_markers(text, {LAYOUT_MARKER}).replace(f"{VARIANTS_DIR}/{variant}/", "")
    if _MARK not in text:
        return text
    # A line that was the marker alone goes; the others keep what stands before it.
    lines = [line for line in text.splitlines(keepends=True) if instead_of(line) is None]
    bare = [(line, marker.sub("", line)) for line in lines]
    return "".join(left for line, left in bare if left == line or left.strip())


def _place_paths(root: Path, variant: str) -> list[str]:
    """Writes `placed_text` into every file it changes and returns their names."""
    changed: list[str] = []
    for name in repo_files(root):
        if name in _SKIP_MARKER_FILES or (before := read_text(root / name)) is None:
            continue
        if (after := placed_text(before, variant)) != before:
            (root / name).write_text(after, encoding="utf-8")
            changed.append(name)
    return changed


@contextlib.contextmanager
def as_variant(template: Path, variant: str) -> Iterator[Path]:
    """The template at `template` as the one variant `variant`, in a copy that goes afterward.

    A template from before the variants, or one that is settled, is that already.
    """
    if is_settled(template):
        yield template
        return
    with tempfile.TemporaryDirectory(prefix="aquarium-variant-") as temp:
        copy = copy_files(template, Path(temp) / "template")
        choose_variant(copy, variant)
        yield copy


def copy_files(template: Path, target: Path) -> Path:
    """Copies the repository's files, not what Git ignores, into `target` and returns it."""
    for name in repo_files(template):
        if (template / name).exists():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(template / name, target / name, follow_symlinks=False)
    return target


def _file_orphans(name: str, content: str, identifiers: list[tuple[str, str]]) -> list[str]:
    return [
        f"{name}:{number}: {identifier} ({block})"
        for number, line in enumerate(content.splitlines(), 1)
        for identifier, block in identifiers
        if identifier in line
    ]


def find_orphans(root: Path, manifest: dict[str, Any], gone: Selection) -> list[str]:
    """Finds leftover identifiers of the blocks and parts of `gone` in remaining files (SET-03).

    The files of Aquarium Core, its blocks included, and of the project, whose registers
    (`src/app/wiring.py`) carry marked parts too.
    """
    identifiers = [
        (identifier, name)
        for kind, names in (("block", gone.blocks), ("part", gone.parts))
        for name in sorted(names)
        for identifier in manifest.get(kind, {}).get(name, {}).get("identifiers", [])
    ]
    if not identifiers:
        return []
    found: list[str] = []
    for name in repo_files(root):
        if name in SKIP_ORPHAN_FILES or name.startswith(
            ("config/frontend/i18n/", ".agents/skills/aquarium-", "chat/")
        ):
            continue
        owner = file_owner(manifest, name) or ""
        if owner.partition(".")[0] not in {"core", "project", "block", "variant"} or (
            owner.removeprefix("block.") in gone.blocks
        ):
            continue
        content = read_text(root / name)
        here = [one for one in identifiers if one[0] in (content or "")]
        if content is not None and here:
            found.extend(_file_orphans(name, content, here))
    return found


def _validate_selection(manifest: dict[str, Any], selection: Selection) -> None:
    unknown_blocks = selection.blocks - set(manifest.get("block", {}))
    unknown_languages = selection.languages - set(manifest.get("language", {}))
    unknown_pointers = selection.pointers - set(manifest.get("pointer", {}))
    problems: list[str] = []
    if unknown_blocks:
        problems.append(f"unknown block(s): {', '.join(sorted(unknown_blocks))}")
    if unknown_languages:
        problems.append(f"unknown language(s): {', '.join(sorted(unknown_languages))}")
    if unknown_pointers:
        problems.append(f"unknown pointer(s): {', '.join(sorted(unknown_pointers))}")
    if problems:
        raise ValueError("; ".join(problems))


def prune_repository(
    root: Path,
    selection: Selection,
    *,
    dry_run: bool = False,
    relock: bool = True,
    regenerate_docs: bool = True,
) -> PruneReport:
    """Prunes `selection` from the repository at `root` and returns a report."""
    manifest = load_manifest(root)
    _validate_selection(manifest, selection)
    effective = Selection(
        blocks=frozenset(with_dependents(manifest, set(selection.blocks))),
        languages=selection.languages,
        pointers=selection.pointers,
        template_only=selection.template_only,
    )
    effective = replace(effective, parts=frozenset(parts_of(manifest, effective.blocks)))
    report = PruneReport(
        blocks=sorted(effective.blocks),
        languages=sorted(effective.languages),
        pointers=sorted(effective.pointers),
        template_only=effective.template_only,
    )
    if effective.is_empty():
        return report

    deleted_paths = _prune_files(root, manifest, effective, report, dry_run=dry_run)
    _prune_structured_files(root, manifest, effective, report, dry_run=dry_run)
    if not dry_run:
        _cleanup_empty_dirs(root, deleted_paths)
        report.orphans = find_orphans(root, manifest, effective)
        tidy(root, report.updated_files)
        _post_prune_hooks(root, manifest, effective, relock=relock, regenerate_docs=regenerate_docs)
    return report


# The files the project's checks format (`.pre-commit-config.yaml`): ruff the Python files, Biome
# the CSS, JavaScript, TypeScript and JSON files its `biome.json` includes.
_RUFF_SUFFIXES = frozenset({".py", ".pyi"})
_BIOME_SUFFIXES = frozenset({".cjs", ".css", ".js", ".json", ".mjs", ".ts"})


# What tidy() asks of ruff: the imports in order, then the format.
_RUFF_COMMANDS = (("check", "--fix-only", "--select", "I"), ("format",))


def _ruff(root: Path) -> str | None:
    """ruff, when the project at `root` configures it and the dev container has it."""
    pyproject = root / "pyproject.toml"
    text = read_text(pyproject) if pyproject.is_file() else None
    return shutil.which("ruff") if "ruff" in tomllib.loads(text or "").get("tool", {}) else None


def _biome(root: Path) -> str | None:
    """Biome, when the project at `root` configures it and the dev container has it."""
    return shutil.which("biome") if (root / "biome.json").is_file() else None


def formatted(root: Path, name: str, text: str) -> str:
    """`text` as tidy() would leave it as the file `name` of the project at `root`."""
    suffix = PurePosixPath(name).suffix
    commands: list[list[str]] = []
    if suffix in _RUFF_SUFFIXES and (ruff := _ruff(root)):
        commands = [
            [ruff, *command, "--force-exclude", "--quiet", "--stdin-filename", name, "-"]
            for command in _RUFF_COMMANDS
        ]
    elif suffix in _BIOME_SUFFIXES and (biome := _biome(root)):
        commands = [[biome, "format", "--vcs-enabled=false", f"--stdin-file-path={name}"]]
    for command in commands:
        done = subprocess.run(  # noqa: S603 - the formatter with fixed arguments, text on stdin
            command, cwd=root, input=text, capture_output=True, text=True, check=False
        )
        if done.returncode == 0 and done.stdout:
            text = done.stdout
    return text


def tidy(root: Path, names: list[str]) -> None:
    """Formats changed files the way the project's checks expect them (SET-03, BLK-05).

    Removing or putting back marked lines can leave imports out of order, blank lines in a row or
    a list that fits one line; ruff and Biome put them right with the project's own configuration.
    Without a tool (outside the dev container) or its configuration the files stay as they are,
    and the fast gate names them.
    """
    files = [
        PurePosixPath(name)
        for name in names
        if (root / name).is_file() and not (root / name).is_symlink()
    ]
    python = [str(path) for path in files if path.suffix in _RUFF_SUFFIXES]
    if python and (ruff := _ruff(root)):
        for command in _RUFF_COMMANDS:
            subprocess.run(  # noqa: S603 - ruff with fixed arguments on the changed files
                [ruff, *command, "--no-cache", "--force-exclude", "--quiet", *python],
                cwd=root,
                check=False,
            )
    frontend = [str(path) for path in files if path.suffix in _BIOME_SUFFIXES]
    if frontend and (biome := _biome(root)):
        subprocess.run(  # noqa: S603 - Biome with fixed arguments on the changed files
            [
                biome,
                "format",
                "--write",
                "--vcs-enabled=false",
                "--no-errors-on-unmatched",
                *frontend,
            ],
            cwd=root,
            capture_output=True,
            check=False,
        )


def _prune_files(
    root: Path,
    manifest: dict[str, Any],
    effective: Selection,
    report: PruneReport,
    *,
    dry_run: bool,
) -> list[Path]:
    globs = [
        glob for owner in _selected_entries(manifest, effective) for glob in owner.get("files", [])
    ]
    # A pruned block's skill takes its pointer for Claude along, which the pointer's owner lists.
    globs += _pointer_globs(block_skills(manifest, effective.blocks))
    markers = effective.markers()
    deleted_paths: list[Path] = []
    for name in repo_files(root):
        path = root / name
        if matches_any(name, globs):
            report.removed_files.append(name)
            if not dry_run:
                path.unlink()
                deleted_paths.append(path)
            continue
        if name in _SKIP_MARKER_FILES or name == MANIFEST_PATH.as_posix():
            continue
        _prune_file_markers(path, name, markers, report, deleted_paths, dry_run=dry_run)
    return deleted_paths


def _prune_file_markers(  # noqa: PLR0913 - updates or removes one shared text file
    path: Path,
    name: str,
    markers: set[tuple[str, str]],
    report: PruneReport,
    deleted_paths: list[Path],
    *,
    dry_run: bool,
) -> None:
    content = read_text(path)
    if content is None:
        return
    updated = without_markers(content, markers)
    if updated == content:
        return
    if content.strip() and not updated.strip():
        report.emptied_files.append(name)
        if not dry_run:
            path.unlink()
            deleted_paths.append(path)
        return
    report.updated_files.append(name)
    if not dry_run:
        path.write_text(updated, encoding="utf-8")


def _prune_structured_files(
    root: Path,
    manifest: dict[str, Any],
    effective: Selection,
    report: PruneReport,
    *,
    dry_run: bool,
) -> None:
    prefixes = [
        prefix
        for owner in _selected_entries(manifest, effective)
        for prefix in owner.get("texts", [])
    ]
    if prefixes and (root / I18N_DIR).is_dir():
        for path in sorted((root / I18N_DIR).glob("*.json")):
            rel = path.relative_to(root).as_posix()
            if rel in report.removed_files or not path.exists():
                continue
            before = path.read_text(encoding="utf-8")
            after = (
                json.dumps(
                    remove_i18n_prefixes(json.loads(before), prefixes), indent=2, ensure_ascii=False
                )
                + "\n"
            )
            _record_write(path, rel, before, after, report, dry_run=dry_run)

    manifest_file = root / MANIFEST_PATH
    before_manifest = manifest_file.read_text(encoding="utf-8")
    after_manifest = without_sections(before_manifest, effective.sections())
    _record_write(
        manifest_file,
        MANIFEST_PATH.as_posix(),
        before_manifest,
        after_manifest,
        report,
        dry_run=dry_run,
    )

    gone_rt, gone_dev, move_to_dev = _leaving_python(manifest, effective)
    pyproject_file = root / PYPROJECT_PATH
    if pyproject_file.is_file():
        before_py = pyproject_file.read_text(encoding="utf-8")
        after_py = _prune_pyproject_text(before_py, gone_rt, gone_dev, move_to_dev)
        _record_write(
            pyproject_file, PYPROJECT_PATH.as_posix(), before_py, after_py, report, dry_run=dry_run
        )

    package_file = root / PACKAGE_JSON_PATH
    gone_npm = leaving(manifest, effective, "npm")
    gone_keys = {
        key
        for owner in _selected_entries(manifest, effective)
        for key in owner.get("package_keys", [])
    }
    if package_file.is_file():
        before_pkg = package_file.read_text(encoding="utf-8")
        after_pkg = _prune_package_json_text(before_pkg, gone_npm, gone_keys)
        _record_write(
            package_file,
            PACKAGE_JSON_PATH.as_posix(),
            before_pkg,
            after_pkg,
            report,
            dry_run=dry_run,
        )

    if effective.template_only:
        _prune_template_settings(root, manifest, report, dry_run=dry_run)

    targets_file = root / TARGETS_PATH
    gone_tools = leaving(manifest, effective, "toolchain")
    gone_packages = (gone_rt - move_to_dev) | gone_dev | gone_npm
    if targets_file.is_file():
        before_targets = targets_file.read_text(encoding="utf-8")
        after_targets = _prune_targets_text(before_targets, gone_tools, gone_packages)
        _record_write(
            targets_file,
            TARGETS_PATH.as_posix(),
            before_targets,
            after_targets,
            report,
            dry_run=dry_run,
        )


def _prune_template_settings(
    root: Path, manifest: dict[str, Any], report: PruneReport, *, dry_run: bool
) -> None:
    """Takes out what starts the template's own work: its CI concurrency and its settings keys."""
    names: dict[str, list[tuple[str, ...]] | None] = {
        CI_PATH.as_posix(): None,  # a project's concurrency (REL-06)
        **template_settings(manifest),
    }
    for name, keys in names.items():
        path = root / name
        if name in report.removed_files or not path.is_file():
            continue
        before = path.read_text(encoding="utf-8")
        after = project_ci(before) if keys is None else without_settings(before, keys)
        _record_write(path, name, before, after, report, dry_run=dry_run)


def project_ci(text: str) -> str:
    """The CI workflow `text` with the concurrency of a project (REL-06); a project's stays."""
    changed, count = _TEMPLATE_CONCURRENCY.subn(
        lambda found: _PROJECT_CONCURRENCY if found[0].startswith("#") else "", text
    )
    if count == 0 and "'push-'" not in text:
        return text  # a project's already
    if count != 2:  # noqa: PLR2004 - the comment and the expression
        raise ValueError(f"{CI_PATH}: the template's concurrency is not where the prune looks")
    return changed


def _record_write(  # noqa: PLR0913 - helper avoiding repeated write/track boilerplate
    path: Path, rel: str, before: str, after: str, report: PruneReport, *, dry_run: bool
) -> None:
    if after == before:
        return
    if rel not in report.updated_files:
        report.updated_files.append(rel)
    if not dry_run:
        path.write_text(after, encoding="utf-8")


def _post_prune_hooks(
    root: Path,
    manifest: dict[str, Any],
    effective: Selection,
    *,
    relock: bool,
    regenerate_docs: bool,
) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    if regenerate_docs and (root / "scripts" / "generate_docs.py").is_file():
        env_docs = env | {"PYTHONPATH": _python_path(root)}
        subprocess.run(
            [sys.executable, "scripts/generate_docs.py"], cwd=root, env=env_docs, check=True
        )
    if not relock:
        return
    gone_rt, gone_dev, _ = _leaving_python(manifest, effective)
    if (gone_rt or gone_dev) and (uv := shutil.which("uv")):
        run_with_offline_fallback([uv, "lock", "--offline"], [uv, "lock"], cwd=root, env=env)
    gone_npm = leaving(manifest, effective, "npm")
    if gone_npm and (root / PACKAGE_JSON_PATH).is_file() and (npm := shutil.which("npm")):
        base = [npm, "install", "--package-lock-only", "--ignore-scripts"]
        run_with_offline_fallback([*base, "--offline"], base, cwd=root / "frontend", env=env)


def _python_path(root: Path) -> str:
    return os.pathsep.join(map(str, [*source_folders(root), root / "scripts"]))


def run_with_offline_fallback(
    offline_cmd: list[str], online_cmd: list[str], *, cwd: Path, env: dict[str, str]
) -> None:
    """Runs `offline_cmd`; when it fails, `online_cmd`, which must succeed."""
    done = subprocess.run(  # noqa: S603 - fixed uv/npm command list, no shell
        offline_cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False
    )
    if done.returncode == 0:
        return
    subprocess.run(online_cmd, cwd=cwd, env=env, check=True)  # noqa: S603 - fixed uv/npm command


# --- Restore from the recorded template version (BLK-05) -------------------------------------


def _standards_version(root: Path) -> tuple[str, str]:
    targets = tomllib.loads((root / TARGETS_PATH).read_text(encoding="utf-8"))
    standards = targets["standards"]
    return str(standards["version"]), str(standards["repository"])


def _fetch_template_version(repository: str, version: str, dest: Path) -> Path:
    """Checks out tag `v<version>` of the template repository into `dest`."""
    tag = f"v{version}"
    url = repository if "://" in repository else f"https://github.com/{repository}.git"
    done = subprocess.run(  # noqa: S603 - fixed git clone of recorded template tag
        ["git", "clone", "--quiet", "--depth", "1", "--branch", tag, "--", url, str(dest)],  # noqa: S607 - git from PATH
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError(
            f"cannot fetch template tag {tag} from {url}: {done.stderr.strip() or 'clone failed'}\n"
            f"Provide a local checkout of template {tag} with --from <path>."
        )
    return dest


def restore_repository(  # noqa: PLR0913 - explicit keyword options matching prune_repository
    root: Path,
    selection: Selection,
    source: Path | None = None,
    *,
    dry_run: bool = False,
    relock: bool = True,
    regenerate_docs: bool = True,
) -> RestoreReport:
    """Restores removed blocks, languages or pointers from the recorded template version."""
    version, repository = _standards_version(root)
    with contextlib.ExitStack() as stack:
        if source is None:
            temp = Path(
                stack.enter_context(tempfile.TemporaryDirectory(prefix="aquarium-restore-"))
            )
            source = _fetch_template_version(repository, version, temp / "template")
        # A block may have files among those of the project's variant (docs/development.md).
        source = source.resolve()
        template = stack.enter_context(as_variant(source, project_variant(root)))
        _check_source(root, (template, source), version)
        return _restore_from_dir(
            root,
            template,
            selection,
            dry_run=dry_run,
            relock=relock,
            regenerate_docs=regenerate_docs,
        )


def _check_source(root: Path, forms: tuple[Path, ...], expected_version: str) -> None:
    """Refuses a source that is not the template version the project has (BLK-05).

    The version alone does not bind the source: between two releases the template keeps the same
    number. The skills' checksums do; the project keeps the skills unchanged (PRI-06). An update
    from before the variants wrote the skills as the template has them, not as the variant does.

    Args:
        root: The project.
        forms: The source in the forms the project may have its skills in.
        expected_version: The version the project records.

    Raises:
        ValueError: The version or the checksums of a skill differ.
    """
    source_version, _ = _standards_version(forms[0])
    if source_version != expected_version:
        raise ValueError(
            f"template version mismatch (BLK-05): project uses {expected_version}, "
            f"source has {source_version}"
        )
    for skill in sorted((root / SKILLS_DIR).glob(f"aquarium-*/{SKILL_SUMS}")):
        sums = skill.relative_to(root)
        if read_text(skill) not in {read_text(form / sums) for form in forms}:
            raise ValueError(
                f"the source is not template {expected_version} the project started from (BLK-05): "
                f"its {sums.as_posix()} differs"
            )


def _restore_from_dir(  # noqa: PLR0913 - internal helper for restore_repository
    root: Path,
    template: Path,
    selection: Selection,
    *,
    dry_run: bool,
    relock: bool,
    regenerate_docs: bool,
) -> RestoreReport:
    tpl_manifest = load_manifest(template)
    _validate_selection(tpl_manifest, selection)
    cur_manifest = load_manifest(root)
    present_blocks = set(cur_manifest.get("block", {}))
    needed_blocks = with_requirements(tpl_manifest, set(selection.blocks), present_blocks)
    missing_blocks = needed_blocks - present_blocks
    missing_languages = selection.languages - set(cur_manifest.get("language", {}))
    missing_pointers = selection.pointers - set(cur_manifest.get("pointer", {}))
    effective = Selection(
        blocks=frozenset(missing_blocks),
        languages=frozenset(missing_languages),
        pointers=frozenset(missing_pointers),
        # A part comes back with its block; the template here is the project's variant, so it holds
        # only parts this variant has.
        parts=frozenset(parts_of(tpl_manifest, missing_blocks)),
    )
    report = RestoreReport(
        blocks=sorted(effective.blocks),
        languages=sorted(effective.languages),
        pointers=sorted(effective.pointers),
    )
    if effective.is_empty():
        return report

    away = _still_away(cur_manifest, tpl_manifest, effective)
    _restore_owned_files(
        root,
        template,
        tpl_manifest,
        effective,
        report,
        blocks_after=present_blocks | effective.blocks,
        pointers_after=set(cur_manifest.get("pointer", {})) | effective.pointers,
        away=away,
        dry_run=dry_run,
    )
    _restore_manifest_sections(root, template, effective, report, dry_run=dry_run)
    present = _owners_after_restore(cur_manifest, tpl_manifest, effective)
    _restore_marked_regions(
        root,
        template,
        effective,
        report,
        present,
        away=away,
        dry_run=dry_run,
    )
    _restore_structured_files(root, template, tpl_manifest, effective, report, dry_run=dry_run)
    if not dry_run:
        if "template_only" not in cur_manifest:
            _drop_template_parts(
                root, [*report.restored_files, *report.updated_files], tpl_manifest
            )
        tidy(root, [*report.restored_files, *report.updated_files])
        _post_restore_hooks(
            root, tpl_manifest, effective, relock=relock, regenerate_docs=regenerate_docs
        )
    return report


def _drop_template_parts(root: Path, names: list[str], template: dict[str, Any]) -> None:
    """Removes what speaks only about the template from restored text (SET-04, BLK-05).

    A restored file or region comes from the template; a project whose setup removed the
    template's own parts keeps them away: the marked parts of its documents and the keys of the
    agents' settings that `template`, the template's manifest, lists.
    """
    settings = template_settings(template)
    for name in names:
        path = root / name
        if path.is_symlink() or not path.is_file():
            continue
        content = read_text(path)
        if content is None:
            continue
        updated = without_markers(content, {TEMPLATE_MARKER})
        if name in settings:
            updated = without_settings(updated, settings[name])
        if updated != content:
            path.write_text(updated, encoding="utf-8")


def _restore_owned_files(  # noqa: PLR0913 - mirrors prune file pass
    root: Path,
    template: Path,
    tpl_manifest: dict[str, Any],
    effective: Selection,
    report: RestoreReport,
    *,
    blocks_after: set[str],
    pointers_after: set[str],
    away: set[tuple[str, str]],
    dry_run: bool,
) -> None:
    """Puts the files of the restored parts back, without the lines of what is in `away`."""
    globs = [
        glob
        for owner in _selected_entries(tpl_manifest, effective)
        for glob in owner.get("files", [])
    ]
    # A skill's pointers and path hints stand only beside its skill: they come with a restored
    # block's skill for the pointers the project keeps, and never for a skill whose block stays
    # away.
    active_pointer_globs = [
        glob
        for name in pointers_after
        for glob in tpl_manifest.get("pointer", {}).get(name, {}).get("files", [])
    ]
    restored_skills = block_skills(tpl_manifest, effective.blocks)
    absent = block_skills(tpl_manifest, set(tpl_manifest.get("block", {})) - blocks_after)
    for name in repo_files(template):
        path = PurePosixPath(name)
        direct = any(path.full_match(glob) for glob in globs)
        skill_pointer = skill_of_pointer(name) in restored_skills and any(
            path.full_match(glob) for glob in active_pointer_globs
        )
        if not (direct or skill_pointer):
            continue
        if skill_of_pointer(name) in absent:
            continue
        target = root / name
        if target.exists():
            report.skipped_files.append(name)
            continue
        report.restored_files.append(name)
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(template / name, target, follow_symlinks=False)
            _as_the_project_has_it(root, template, name, away)


def _as_the_project_has_it(
    root: Path, template: Path, name: str, away: set[tuple[str, str]]
) -> None:
    """Takes the lines in `away` and the template's command out of a file just copied (BLK-05)."""
    target = root / name
    if target.is_symlink() or name in _SKIP_MARKER_FILES:
        return
    if (text := _template_text(root, template, name)) is None:
        return
    text = without_markers(text, away)
    if text != read_text(target):
        target.write_text(text, encoding="utf-8")


def _extract_sections(manifest_text: str, headers: set[str]) -> list[str]:
    found: list[str] = []
    current: list[str] = []
    capture = False
    for line in manifest_text.splitlines(keepends=True):
        if line.startswith("["):
            if capture and current:
                found.append("".join(current).rstrip("\n") + "\n")
            capture = line.strip() in headers
            current = [line] if capture else []
        elif capture:
            current.append(line)
    if capture and current:
        found.append("".join(current).rstrip("\n") + "\n")
    return found


def _restore_manifest_sections(
    root: Path,
    template: Path,
    effective: Selection,
    report: RestoreReport,
    *,
    dry_run: bool,
) -> None:
    sections = _extract_sections(
        (template / MANIFEST_PATH).read_text(encoding="utf-8"), effective.sections()
    )
    if not sections:
        return
    target = root / MANIFEST_PATH
    before = target.read_text(encoding="utf-8")
    after = before.rstrip("\n") + "\n\n" + "\n".join(sections)
    report.updated_files.append(MANIFEST_PATH.as_posix())
    if not dry_run:
        target.write_text(after, encoding="utf-8")


@dataclass(frozen=True, slots=True)
class _Hunk:
    tag: tuple[str, str]
    line_number: int
    before: tuple[str, ...]
    body: tuple[str, ...]
    after: tuple[str, ...]


def _extract_hunks(lines: list[str], wanted: set[tuple[str, str]]) -> list[_Hunk]:
    """Extracts marked regions and single lines for `wanted` with surrounding plain anchor lines."""
    hunks: list[_Hunk] = []
    index = 0
    while index < len(lines):
        action, tag = _parse_marker(lines[index])
        if action == "begin" and tag in wanted:
            end = _find_region_end(lines, index, tag)
            hunks.append(_make_hunk(lines, index, end + 1, tag))
            index = end + 1
        elif action == "line" and (tags := line_tags(lines[index]) & wanted):
            tag = min(tags)
            end = index + 1
            while end < len(lines) and tag in line_tags(lines[end]):
                end += 1
            hunks.append(_make_hunk(lines, index, end, tag))
            index = end
        else:
            index += 1
    return hunks


def _find_region_end(lines: list[str], start: int, tag: tuple[str, str]) -> int:
    for index in range(start + 1, len(lines)):
        if _parse_marker(lines[index]) == ("end", tag):
            return index
    return len(lines) - 1


def _plain_context(lines: list[str], start: int, step: int) -> tuple[str, ...]:
    """Collects up to `_ANCHOR_LINES` unmarked lines before or after a hunk."""
    found: list[str] = []
    index = start
    inside: tuple[str, str] | None = None
    while 0 <= index < len(lines) and len(found) < _ANCHOR_LINES:
        action, tag = _parse_marker(lines[index])
        if step < 0:
            if action == "end":
                inside = tag
            elif action == "begin" and tag == inside:
                inside = None
            elif inside is None and action is None:
                found.append(lines[index])
        elif action == "begin":
            inside = tag
        elif action == "end" and tag == inside:
            inside = None
        elif inside is None and action is None:
            found.append(lines[index])
        index += step
    return tuple(reversed(found)) if step < 0 else tuple(found)


def _make_hunk(lines: list[str], start: int, end: int, tag: tuple[str, str]) -> _Hunk:
    return _Hunk(
        tag=tag,
        line_number=start + 1,
        before=_plain_context(lines, start - 1, -1),
        body=tuple(lines[start:end]),
        after=_plain_context(lines, end, 1),
    )


def _apply_hunk(lines: list[str], hunk: _Hunk) -> list[str] | None:
    """Inserts `hunk.body` into `lines` at the unique matching context, or returns `None`."""
    body_text = "".join(hunk.body)
    if body_text in "".join(lines):
        return lines
    pos = _find_insertion_point(lines, hunk.before, hunk.after)
    if pos is None:
        return None
    return [*lines[:pos], *hunk.body, *lines[pos:]]


def _find_insertion_point(
    lines: list[str], before: tuple[str, ...], after: tuple[str, ...]
) -> int | None:
    # Try progressively smaller anchor windows (both sides, then before only, then after only).
    for b_len in range(len(before), -1, -1):
        for a_len in range(len(after), -1, -1):
            if b_len == 0 and a_len == 0:
                continue
            b_slice = before[len(before) - b_len :] if b_len else ()
            a_slice = after[:a_len] if a_len else ()
            matches = [
                pos
                for pos in range(len(lines) + 1)
                if (not b_slice or tuple(lines[pos - len(b_slice) : pos]) == b_slice)
                and (not a_slice or tuple(lines[pos : pos + len(a_slice)]) == a_slice)
            ]
            if len(matches) == 1:
                return matches[0]
    return None


def _owners_after_restore(
    current: dict[str, Any], template: dict[str, Any], effective: Selection
) -> list[dict[str, Any]]:
    """The manifest entries of the owners the project has once the restore is done."""
    blocks = set(current.get("block", {})) | effective.blocks
    languages = set(current.get("language", {})) | effective.languages
    pointers = set(current.get("pointer", {})) | effective.pointers
    parts = set(current.get("part", {})) | effective.parts
    entries = [template["core"]]
    entries += [entry for name, entry in template.get("block", {}).items() if name in blocks]
    entries += [entry for name, entry in template.get("language", {}).items() if name in languages]
    entries += [entry for name, entry in template.get("pointer", {}).items() if name in pointers]
    entries += [entry for name, entry in template.get("part", {}).items() if name in parts]
    if "template_only" in current and "template_only" in template:
        entries.append(template["template_only"])
    if "project" in current and "project" in template:
        entries.append(template["project"])
    return entries


def _still_away(
    current: dict[str, Any], template: dict[str, Any], effective: Selection
) -> set[tuple[str, str]]:
    """The markers of what the project still leaves out once the restore is done.

    The blocks and languages it removed and did not ask back, and the template's own parts once
    its setup removed them (SET-04): the restored text leaves them out, as the project's files do,
    so that it anchors where they were and brings back nothing of them.
    """
    blocks = set(current.get("block", {})) | effective.blocks
    languages = set(current.get("language", {})) | effective.languages
    away = {("block", name) for name in template.get("block", {}) if name not in blocks}
    away |= {("language", name) for name in template.get("language", {}) if name not in languages}
    if "template_only" not in current:
        away.add(TEMPLATE_MARKER)
    return away


def _restore_marked_regions(  # noqa: PLR0913 - mirrors the other restore passes
    root: Path,
    template: Path,
    effective: Selection,
    report: RestoreReport,
    present: list[dict[str, Any]],
    *,
    away: set[tuple[str, str]],
    dry_run: bool,
) -> None:
    """Puts the marked regions back; a missing file comes back whole only for a present owner.

    A file that removing markers emptied belongs to an owner the project keeps. A file that is
    missing because its own owner is still removed stays away (BLK-05). The template's text comes
    without the parts in `away`, like the project's. A file that is there gets the change between
    the template's file as pruning left it and with the parts asked for (`_merged`).
    """
    markers = effective.markers()
    if not markers:
        return
    for name in repo_files(template):
        if name in _SKIP_MARKER_FILES or name == MANIFEST_PATH.as_posix():
            continue
        raw = _template_text(root, template, name)
        if raw is None:
            continue
        tpl_text = without_markers(raw, away)
        hunks = _extract_hunks(tpl_text.splitlines(keepends=True), markers)
        if not hunks:
            continue
        target = root / name
        if not target.is_file():
            owned = any(
                PurePosixPath(name).full_match(glob)
                for entry in present
                for glob in entry.get("files", [])
            )
            if not owned:
                report.kept_away.append(name)
                continue
            report.restored_files.append(name)
            if not dry_run:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(tpl_text, encoding="utf-8")
                shutil.copymode(template / name, target)
            continue
        merged = _merged(root, name, without_markers(raw, away | markers), tpl_text)
        _update_file(target, name, merged, hunks, report, dry_run=dry_run)


def _update_file(  # noqa: PLR0913 - one file of the restore with its report
    target: Path,
    name: str,
    merged: str | None,
    hunks: list[_Hunk],
    report: RestoreReport,
    *,
    dry_run: bool,
) -> None:
    """Writes the merged text of a file, or places its hunks by the lines around them."""
    if merged is None:
        _apply_file_hunks(target, name, hunks, report, dry_run=dry_run)
    elif merged != target.read_text(encoding="utf-8"):
        report.updated_files.append(name)
        if not dry_run:
            target.write_text(merged, encoding="utf-8")


def _merged(root: Path, name: str, pruned_text: str, wanted_text: str) -> str | None:
    """The project's file `name` with the change from `pruned_text` to `wanted_text`, or `None`.

    Both texts are the template's file, formatted like the project's: as pruning left it, and
    with the parts to restore. `git merge-file` carries the change over to the project's file
    beside the project's own changes; when they overlap, or without Git, it is `None` and the
    marked regions find their place by the lines around them (`_apply_file_hunks`).
    """
    git = shutil.which("git")
    if git is None:
        return None
    with tempfile.TemporaryDirectory(prefix="aquarium-restore-") as folder:
        sides = []
        for side, text in (
            ("project", (root / name).read_text(encoding="utf-8")),
            ("pruned", formatted(root, name, pruned_text)),
            ("template", formatted(root, name, wanted_text)),
        ):
            path = Path(folder) / side
            path.write_text(text, encoding="utf-8")
            sides.append(str(path))
        done = subprocess.run(  # noqa: S603 - git merge-file with fixed arguments on own files
            [git, "merge-file", "-p", "--quiet", *sides],
            capture_output=True,
            text=True,
            check=False,
        )
    return done.stdout if done.returncode == 0 else None


def _apply_file_hunks(
    target: Path, name: str, hunks: list[_Hunk], report: RestoreReport, *, dry_run: bool
) -> None:
    original = target.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    for hunk in hunks:
        updated = _apply_hunk(lines, hunk)
        if updated is None:
            report.manual_hunks.append(f"{name}:{hunk.line_number} ({hunk.tag[0]} {hunk.tag[1]})")
        else:
            lines = updated
    merged = "".join(lines)
    if merged != original:
        if name not in report.updated_files:
            report.updated_files.append(name)
        if not dry_run:
            target.write_text(merged, encoding="utf-8")


def _merge_i18n_prefixes(
    current: dict[str, Any], template: dict[str, Any], prefixes: list[str], path: str = ""
) -> dict[str, Any]:
    merged = dict(current)
    for key, value in template.items():
        dotted = f"{path}{key}"
        matches = any(dotted == p or dotted.startswith(f"{p}.") for p in prefixes)
        if matches:
            merged[key] = value
        elif isinstance(value, dict) and any(p.startswith(f"{dotted}.") for p in prefixes):
            existing = merged.get(key)
            merged[key] = _merge_i18n_prefixes(
                existing if isinstance(existing, dict) else {}, value, prefixes, f"{dotted}."
            )
    # In the template's order, so that a restore puts every key back where it was (BLK-05).
    return _in_order_of(template, merged)


def _restore_structured_files(  # noqa: PLR0913 - mirrors _prune_structured_files
    root: Path,
    template: Path,
    tpl_manifest: dict[str, Any],
    effective: Selection,
    report: RestoreReport,
    *,
    dry_run: bool,
) -> None:
    prefixes = [
        prefix
        for owner in _selected_entries(tpl_manifest, effective)
        for prefix in owner.get("texts", [])
    ]
    if prefixes and (root / I18N_DIR).is_dir():
        for path in sorted((root / I18N_DIR).glob("*.json")):
            tpl_file = template / I18N_DIR / path.name
            if not tpl_file.is_file():
                continue
            before = path.read_text(encoding="utf-8")
            merged = _merge_i18n_prefixes(
                json.loads(before), json.loads(tpl_file.read_text(encoding="utf-8")), prefixes
            )
            after = json.dumps(merged, indent=2, ensure_ascii=False) + "\n"
            _record_restore_write(
                path, path.relative_to(root).as_posix(), before, after, report, dry_run=dry_run
            )

    _restore_pyproject(root, template, tpl_manifest, effective, report, dry_run=dry_run)
    _restore_package_json(root, template, tpl_manifest, effective, report, dry_run=dry_run)
    _restore_targets(root, template, tpl_manifest, effective, report, dry_run=dry_run)


def _record_restore_write(  # noqa: PLR0913 - avoids duplicated restore write tracking
    path: Path, rel: str, before: str, after: str, report: RestoreReport, *, dry_run: bool
) -> None:
    if after == before:
        return
    if rel not in report.updated_files:
        report.updated_files.append(rel)
    if not dry_run:
        path.write_text(after, encoding="utf-8")


@dataclass(frozen=True, slots=True)
class _PyprojectPins:
    rt: dict[str, str]
    dev: dict[str, str]
    sources: dict[str, str]


def _restore_pyproject(  # noqa: PLR0913 - restores Python pins from template pyproject.toml
    root: Path,
    template: Path,
    tpl_manifest: dict[str, Any],
    effective: Selection,
    report: RestoreReport,
    *,
    dry_run: bool,
) -> None:
    selected = _selected_entries(tpl_manifest, effective)
    need_rt = {normalize_package(p) for o in selected for p in o.get("requirements", [])}
    need_dev = {normalize_package(p) for o in selected for p in o.get("requirements_dev", [])}
    if not (need_rt or need_dev):
        return
    target = root / PYPROJECT_PATH
    before = target.read_text(encoding="utf-8")
    tpl_lines = (template / PYPROJECT_PATH).read_text(encoding="utf-8").splitlines(keepends=True)
    pins = _collect_pyproject_entries(tpl_lines)
    after = _merge_pyproject_entries(before, pins, need_rt, need_dev)
    _record_restore_write(target, PYPROJECT_PATH.as_posix(), before, after, report, dry_run=dry_run)


def _collect_pyproject_entries(lines: list[str]) -> _PyprojectPins:
    rt_pins: dict[str, str] = {}
    dev_pins: dict[str, str] = {}
    sources: dict[str, str] = {}
    section = ""
    in_list: str | None = None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("["):
            section, in_list = stripped, None
        elif section == "[project]" and stripped.startswith("dependencies = ["):
            in_list = "rt"
        elif section == "[dependency-groups]" and stripped.startswith("dev = ["):
            in_list = "dev"
        elif in_list and stripped == "]":
            in_list = None
        elif in_list == "rt" and (pin := _PIN.match(line)):
            rt_pins[normalize_package(pin.group(2))] = line
        elif in_list == "dev" and (pin := _PIN.match(line)):
            dev_pins[normalize_package(pin.group(2))] = line
        elif section == "[tool.uv.sources]" and (src := _SOURCE_LINE.match(stripped)):
            sources[normalize_package(src.group(1))] = line
    return _PyprojectPins(rt_pins, dev_pins, sources)


def _merge_pyproject_entries(
    text: str, pins: _PyprojectPins, need_rt: set[str], need_dev: set[str]
) -> str:
    cur = _collect_pyproject_entries(text.splitlines(keepends=True))
    add_rt = [pins.rt[pkg] for pkg in sorted(need_rt) if pkg in pins.rt and pkg not in cur.rt]
    add_dev = [pins.dev[pkg] for pkg in sorted(need_dev) if pkg in pins.dev and pkg not in cur.dev]
    add_src = [
        pins.sources[pkg]
        for pkg in sorted(need_rt | need_dev)
        if pkg in pins.sources and pkg not in cur.sources
    ]
    # A package that prune moved into the dev group goes back to the runtime alone (BLK-05).
    leave_dev = {
        pkg for pkg in need_rt if pkg in pins.rt and pkg in cur.dev and pkg not in pins.dev
    }
    out: list[str] = []
    section = ""
    in_list: str | None = None
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        pin = _PIN.match(line)
        if in_list == "dev" and pin and normalize_package(pin.group(2)) in leave_dev:
            continue
        if stripped.startswith("["):
            if section == "[tool.uv.sources]" and add_src:
                out.extend(add_src)
                add_src.clear()
            section, in_list = stripped, None
        elif section == "[project]" and stripped.startswith("dependencies = ["):
            in_list = "rt"
        elif section == "[dependency-groups]" and stripped.startswith("dev = ["):
            in_list = "dev"
        elif in_list == "rt" and stripped == "]":
            out.extend(add_rt)
            in_list = None
        elif in_list == "dev" and stripped == "]":
            out.extend(add_dev)
            in_list = None
        out.append(line)
    if section == "[tool.uv.sources]" and add_src:
        out.extend(add_src)
    return "".join(out)


def _in_order_of(template: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """The keys of `current` in the template's order, the project's own ones after them."""
    ordered = {key: current[key] for key in template if key in current}
    return ordered | {key: value for key, value in current.items() if key not in ordered}


def _restore_package_json(  # noqa: PLR0913 - restores npm packages and keys
    root: Path,
    template: Path,
    tpl_manifest: dict[str, Any],
    effective: Selection,
    report: RestoreReport,
    *,
    dry_run: bool,
) -> None:
    target = root / PACKAGE_JSON_PATH
    if not target.is_file():
        return
    selected = _selected_entries(tpl_manifest, effective)
    need_npm = {pkg for owner in selected for pkg in owner.get("npm", [])}
    need_keys = {key for owner in selected for key in owner.get("package_keys", [])}
    if not (need_npm or need_keys):
        return
    before = target.read_text(encoding="utf-8")
    current = json.loads(before)
    tpl_pkg = json.loads((template / PACKAGE_JSON_PATH).read_text(encoding="utf-8"))
    for group in ("dependencies", "devDependencies"):
        tpl_group = tpl_pkg.get(group, {})
        cur_group = current.setdefault(group, {})
        for pkg in sorted(need_npm):
            if pkg in tpl_group and pkg not in cur_group:
                cur_group[pkg] = tpl_group[pkg]
        current[group] = _in_order_of(tpl_group, cur_group)
    for key in sorted(need_keys):
        if key in tpl_pkg and key not in current:
            current[key] = tpl_pkg[key]
    after = json.dumps(_in_order_of(tpl_pkg, current), indent=2, ensure_ascii=False) + "\n"
    _record_restore_write(
        target, PACKAGE_JSON_PATH.as_posix(), before, after, report, dry_run=dry_run
    )


def _restore_targets(  # noqa: PLR0913 - restores targets.toml tool entries and runtime debs
    root: Path,
    template: Path,
    tpl_manifest: dict[str, Any],
    effective: Selection,
    report: RestoreReport,
    *,
    dry_run: bool,
) -> None:
    selected = _selected_entries(tpl_manifest, effective)
    need_tools = {item for owner in selected for item in owner.get("toolchain", [])}
    if not need_tools:
        return
    target = root / TARGETS_PATH
    before = target.read_text(encoding="utf-8")
    tpl_text = (template / TARGETS_PATH).read_text(encoding="utf-8")
    head, *cur_blocks = re.split(r"(?m)^(?=\[\[file\]\]\n)", before)
    tpl_head, *tpl_blocks = re.split(r"(?m)^(?=\[\[file\]\]\n)", tpl_text)
    head = _restore_debian_runtime(head, tpl_head, need_tools)
    existing = {
        (tomllib.loads(b)["file"][0]["name"], tomllib.loads(b)["file"][0]["arch"])
        for b in cur_blocks
    }
    added = [
        b.rstrip("\n") + "\n\n"
        for b in tpl_blocks
        if (entry := tomllib.loads(b)["file"][0]).get("tool") in need_tools
        and entry.get("kind") not in _PROTECTED_KINDS
        and (entry["name"], entry["arch"]) not in existing
    ]
    kept = [b.rstrip("\n") + "\n\n" for b in cur_blocks]
    after = (head + "".join(kept + added)).rstrip("\n") + "\n"
    _record_restore_write(target, TARGETS_PATH.as_posix(), before, after, report, dry_run=dry_run)


def _restore_debian_runtime(head: str, tpl_head: str, need_tools: set[str]) -> str:
    tpl_runtime = tomllib.loads(tpl_head).get("debian_packages", {}).get("runtime", [])
    wanted = [pkg for pkg in tpl_runtime if pkg in need_tools]
    if not wanted:
        return head
    lines = head.splitlines(keepends=True)
    in_debian = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("["):
            in_debian = stripped == "[debian_packages]"
        if in_debian and stripped.startswith("runtime = ["):
            prefix, rest = line.split("[", 1)
            body, suffix = rest.rsplit("]", 1)
            items = [item.strip().strip('"') for item in body.split(",") if item.strip()]
            items.extend(pkg for pkg in wanted if pkg not in items)
            quoted = ", ".join('"' + item + '"' for item in items)
            lines[index] = f"{prefix}[{quoted}]{suffix}"
            break
    return "".join(lines)


def _post_restore_hooks(
    root: Path,
    tpl_manifest: dict[str, Any],
    effective: Selection,
    *,
    relock: bool,
    regenerate_docs: bool,
) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    if regenerate_docs and (root / "scripts" / "generate_docs.py").is_file():
        env_docs = env | {"PYTHONPATH": _python_path(root)}
        subprocess.run(
            [sys.executable, "scripts/generate_docs.py"], cwd=root, env=env_docs, check=True
        )
    if not relock:
        return
    selected = _selected_entries(tpl_manifest, effective)
    if any(o.get("requirements") or o.get("requirements_dev") for o in selected) and (
        uv := shutil.which("uv")
    ):
        run_with_offline_fallback([uv, "lock", "--offline"], [uv, "lock"], cwd=root, env=env)
    if (
        any(o.get("npm") for o in selected)
        and (root / PACKAGE_JSON_PATH).is_file()
        and (npm := shutil.which("npm"))
    ):
        base = [npm, "install", "--package-lock-only", "--ignore-scripts"]
        run_with_offline_fallback([*base, "--offline"], base, cwd=root / "frontend", env=env)


# --- CLI -------------------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scripts/prune",
        description="Remove unused Aquarium building blocks, or restore them from the template.",
    )
    parser.add_argument("blocks", nargs="*", help="building block names from blocks.toml")
    parser.add_argument(
        "--restore", action="store_true", help="restore blocks from the recorded template version"
    )
    parser.add_argument(
        "--from", dest="source", type=Path, help="local template directory for --restore"
    )
    parser.add_argument(
        "--template-only", action="store_true", help="remove template-only files (SET-04)"
    )
    parser.add_argument(
        "--pointer",
        action="append",
        default=[],
        metavar="TOOL",
        help="remove (or with --restore, restore) an AI tool pointer (SET-05); repeatable",
    )
    parser.add_argument(
        "--without-language",
        action="append",
        default=[],
        metavar="LANG",
        help="remove (or with --restore, restore) an optional UI language, e.g. de (SET-11)",
    )
    parser.add_argument(
        "--variant", metavar="NAME", help="make this copy of the template one variant, e.g. reef"
    )
    parser.add_argument("--dry-run", action="store_true", help="show what would change only")
    parser.add_argument("--no-lock", action="store_true", help="skip uv lock and npm lock update")
    parser.add_argument(
        "--root", type=Path, default=ROOT, help="repository root (default: this repo)"
    )
    return parser


def _print_prune(report: PruneReport, *, dry_run: bool) -> None:
    verb = "Would prune" if dry_run else "Pruned"
    parts = [
        *(f"block {name}" for name in report.blocks),
        *(f"language {name}" for name in report.languages),
        *(f"pointer {name}" for name in report.pointers),
        *(["template-only"] if report.template_only else []),
    ]
    sys.stdout.write(f"{verb}: {', '.join(parts) or 'nothing'}\n")
    sys.stdout.write(
        f"  removed files: {len(report.removed_files)}, "
        f"emptied & deleted: {len(report.emptied_files)}, "
        f"updated files: {len(report.updated_files)}\n"
    )
    if report.orphans:
        sys.stderr.write("prune: leftover block identifiers found:\n")
        sys.stderr.writelines(f"  {item}\n" for item in report.orphans)


def _print_restore(report: RestoreReport, *, dry_run: bool) -> None:
    verb = "Would restore" if dry_run else "Restored"
    parts = [
        *(f"block {name}" for name in report.blocks),
        *(f"language {name}" for name in report.languages),
        *(f"pointer {name}" for name in report.pointers),
    ]
    sys.stdout.write(f"{verb}: {', '.join(parts) or 'nothing'}\n")
    sys.stdout.write(
        f"  restored files: {len(report.restored_files)}, "
        f"updated files: {len(report.updated_files)}, "
        f"already present: {len(report.skipped_files)}\n"
    )
    if report.kept_away:
        sys.stdout.write("  kept away, their own part is still removed:\n")
        sys.stdout.writelines(f"    {name}\n" for name in report.kept_away)
    if report.manual_hunks:
        sys.stderr.write("prune: apply these hunks by hand (project file diverged):\n")
        sys.stderr.writelines(f"  {item}\n" for item in report.manual_hunks)
    if not dry_run and (report.restored_files or report.updated_files):
        sys.stdout.write(
            "  next: scripts/update_toolchain update, for the packages that came back, "
            "scripts/licenses generate, then scripts/gates fast\n"
        )


def _usage_error(args: argparse.Namespace, selection: Selection) -> str:
    """Why these options do not go together, or an empty string."""
    if args.variant and (args.restore or args.dry_run):
        return "--variant goes with neither --restore nor --dry-run"
    if selection.is_empty() and not args.variant:
        return (
            "specify at least one block, --pointer, --without-language, --template-only or "
            "--variant"
        )
    if args.source is not None and not args.restore:
        return "--from names the template of --restore; add --restore"
    if args.restore and args.template_only:
        return "--template-only cannot be combined with --restore"
    return ""


def _run(args: argparse.Namespace, selection: Selection) -> int:
    """Prunes or restores as the options say and prints the report."""
    if args.variant:
        changed = choose_variant(args.root, args.variant)
        sys.stdout.write(f"Variant {args.variant}: {len(changed)} files moved or changed\n")
        if selection.is_empty():
            return 0
    if args.restore:
        report = restore_repository(
            args.root,
            selection,
            source=args.source,
            dry_run=args.dry_run,
            relock=not args.no_lock,
        )
        _print_restore(report, dry_run=args.dry_run)
        return 0
    pruned_report = prune_repository(
        args.root, selection, dry_run=args.dry_run, relock=not args.no_lock
    )
    _print_prune(pruned_report, dry_run=args.dry_run)
    return 1 if pruned_report.orphans else 0


def main(argv: list[str] | None = None) -> int:
    """Entry point for scripts/prune."""
    args = _parser().parse_args(argv)
    selection = Selection(
        blocks=frozenset(args.blocks),
        languages=frozenset(args.without_language),
        pointers=frozenset(args.pointer),
        template_only=bool(args.template_only),
    )
    if problem := _usage_error(args, selection):
        sys.stderr.write(f"prune: {problem}\n")
        return 2
    try:
        return _run(args, selection)
    except (ValueError, RuntimeError, OSError) as error:
        sys.stderr.write(f"prune: {error}\n")
        return 1
    except subprocess.CalledProcessError as error:
        command = " ".join(map(str, error.cmd))
        sys.stderr.write(
            f"prune: {command} failed with exit code {error.returncode}; the files are changed "
            "already: run it again by hand, or go back with Git\n"
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
