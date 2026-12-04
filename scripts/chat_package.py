#!/usr/bin/env python3
"""Generates and validates the Aquarium chat package in `chat/` (DOC-13).

Pure chatbots (Custom GPTs, ChatGPT projects, Gemini Gems, Claude projects, Perplexity projects)
cannot load `.agents/skills/` directly. This script builds the generated knowledge files
(`chat/knowledge-*.md`) from the single source `.agents/skills/aquarium-*/` in the exact order
of the skill map in `aquarium-main/SKILL.md`, keeping the file count below the strictest platform
limit (4 knowledge files; fits ChatGPT Free projects' 5-file cap with one slot to spare, Gemini
Gems' 10-file cap and Custom GPTs' 20-file cap) and validates `chat/core.md` against the
8,000-character instruction limit.

    scripts/dev scripts/chat_package.py           generate chat/knowledge-*.md
    scripts/dev scripts/chat_package.py --check   exit 1 if chat/ is out of date or invalid
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = Path(".agents/skills")
MAIN_SKILL = SKILLS_DIR / "aquarium-main"
CHAT_DIR = Path("chat")
CORE_PATH = CHAT_DIR / "core.md"
README_PATH = CHAT_DIR / "README.md"
TARGETS_PATH = Path("config/build/targets.toml")
CORE_MAX_CHARS = 8000

_SKILL_ROW = re.compile(r"^\| `(aquarium-[\w-]+)` \| ([^|]+) \| [^|]+ \|$", re.MULTILINE)
_BLOCK_TAG = re.compile(r"only with the block `([\w-]+)`")
_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_DESCRIPTION = re.compile(r'^description:\s*"(.*)"\s*$', re.MULTILINE)
_FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
_RULE_HEADING = re.compile(r"^## ([A-Z]{2,3}-\d\d) ", re.MULTILINE)
_VERSION_LINE = re.compile(r"Aquarium v([^\s,;()]+)")


@dataclass(frozen=True, slots=True)
class SkillEntry:
    """One row from the skill map in `aquarium-main/SKILL.md`."""

    name: str
    purpose: str
    block: str | None


@dataclass(frozen=True, slots=True)
class KnowledgeBundle:
    """Definition of one generated knowledge file in `chat/`."""

    filename: str
    title: str
    summary: str
    skills: tuple[str, ...]
    include_index_and_templates: bool = False


# Four knowledge files in the exact order of `aquarium-main/SKILL.md` §7:
# under every platform's file cap (5 on ChatGPT Free projects, 10 on Gemini Gems, 20 on Custom
# GPTs) while separating workflow, core program areas, quality/delivery and index/templates.
BUNDLES: tuple[KnowledgeBundle, ...] = (
    KnowledgeBundle(
        filename="knowledge-01-workflow.md",
        title="Aquarium Knowledge 1: Entry and Workflow",
        summary=(
            "Main skill, question technique, planning, conversion, setup, workflow, "
            "debugging, review and closing milestone."
        ),
        skills=(
            "aquarium-main",
            "aquarium-questions",
            "aquarium-planning",
            "aquarium-conversion",
            "aquarium-setup",
            "aquarium-workflow",
            "aquarium-debugging",
            "aquarium-review",
            "aquarium-closing",
        ),
    ),
    KnowledgeBundle(
        filename="knowledge-02-program.md",
        title="Aquarium Knowledge 2: Architecture, Backend, Data and Interface",
        summary=(
            "Architecture and building blocks, backend commands and jobs, persistence and "
            "backup, frontend Vue app and UI design."
        ),
        skills=(
            "aquarium-architecture",
            "aquarium-backend",
            "aquarium-data",
            "aquarium-frontend",
            "aquarium-ui",
        ),
    ),
    KnowledgeBundle(
        filename="knowledge-03-quality-and-delivery.md",
        title="Aquarium Knowledge 3: Quality, Operations, Stack and Delivery",
        summary=(
            "Testing and gates, code quality, security, container and deployment, operations, "
            "stack and licenses, documentation, releases and external access."
        ),
        skills=(
            "aquarium-testing",
            "aquarium-code-quality",
            "aquarium-security",
            "aquarium-container",
            "aquarium-operations",
            "aquarium-stack",
            "aquarium-documentation",
            "aquarium-release",
            "aquarium-external-access",
        ),
    ),
    KnowledgeBundle(
        filename="knowledge-04-index-and-templates.md",
        title="Aquarium Knowledge 4: Rule Index and Templates",
        summary=(
            "Complete rule index across every Aquarium skill plus all Markdown templates for "
            "records, reports, reviews, ADRs and project README."
        ),
        skills=(),
        include_index_and_templates=True,
    ),
)


def _standards_version(root: Path) -> str:
    data = tomllib.loads((root / TARGETS_PATH).read_text(encoding="utf-8"))
    return str(data["standards"]["version"])


def skill_map(root: Path = ROOT) -> list[SkillEntry]:
    """Reads skill order, short purpose and optional block ownership from `aquarium-main`."""
    text = (root / MAIN_SKILL / "SKILL.md").read_text(encoding="utf-8")
    entries: list[SkillEntry] = []
    for name, raw_purpose in _SKILL_ROW.findall(text):
        purpose = raw_purpose.strip()
        match = _BLOCK_TAG.search(purpose)
        entries.append(
            SkillEntry(name=name, purpose=purpose, block=match.group(1) if match else None)
        )
    return entries


def _validate_bundle_coverage(entries: list[SkillEntry]) -> None:
    expected = [entry.name for entry in entries]
    grouped = [skill for bundle in BUNDLES for skill in bundle.skills]
    if grouped != expected:
        raise ValueError(
            f"knowledge bundles do not match aquarium-main skill order: {grouped!r} != {expected!r}"
        )


def _strip_frontmatter(text: str) -> tuple[str, str]:
    """Returns `(description, body)` with leading YAML frontmatter removed."""
    match = _FRONTMATTER.match(text)
    if match is None:
        return "", text.lstrip("\n")
    desc_match = _DESCRIPTION.search(match.group(1))
    description = desc_match.group(1).replace('\\"', '"') if desc_match else ""
    return description, text[match.end() :].lstrip("\n")


def _skill_files(root: Path, skill_name: str) -> list[Path]:
    """Returns a skill's files in order: `SKILL.md`, `rules-*.md`, `guide-*.md`."""
    folder = root / SKILLS_DIR / skill_name
    ordered: list[Path] = []
    skill_md = folder / "SKILL.md"
    if skill_md.is_file():
        ordered.append(skill_md)
    refs = folder / "references"
    if refs.is_dir():
        ordered.extend(sorted(refs.glob("rules-*.md")))
        ordered.extend(sorted(refs.glob("guide-*.md")))
    return ordered


def _render_skill_section(root: Path, entry: SkillEntry) -> str:
    """Renders one skill with its header, `SKILL.md`, `rules-*.md` and `guide-*.md`."""
    files = _skill_files(root, entry.name)
    skill_md = root / SKILLS_DIR / entry.name / "SKILL.md"
    description, skill_body = _strip_frontmatter(skill_md.read_text(encoding="utf-8"))
    rel_list = ", ".join(
        f"`{path.relative_to(root / SKILLS_DIR / entry.name).as_posix()}`" for path in files
    )
    parts: list[str] = [f"---\n\n# Skill: {entry.name}\n"]
    if description:
        parts.append(f"> **When to use:** {description}\n")
    parts.append(f"> **Files:** {rel_list}\n")
    for path in files:
        rel = path.relative_to(root).as_posix()
        body = skill_body if path == skill_md else path.read_text(encoding="utf-8")
        parts.append(f"\n> **File:** `{rel}`\n\n{body.rstrip()}\n")
    rendered = "".join(parts)
    if entry.block is not None:
        return (
            f"<!-- aquarium:begin block {entry.block} -->\n\n"
            f"{rendered}"
            f"<!-- aquarium:end block {entry.block} -->\n"
        )
    return "\n" + rendered


def _render_skill_bundle(
    root: Path, bundle: KnowledgeBundle, entries_by_name: dict[str, SkillEntry], version: str
) -> str:
    present = [
        entries_by_name[name]
        for name in bundle.skills
        if (root / SKILLS_DIR / name / "SKILL.md").is_file()
    ]
    toc_lines: list[str] = []
    for entry in present:
        files = _skill_files(root, entry.name)
        names = ", ".join(f"`{path.name}`" for path in files)
        marker = f" <!-- aquarium:block {entry.block} -->" if entry.block else ""
        toc_lines.append(f"- `{entry.name}`: {entry.purpose} ({names}){marker}")
    header = (
        f"# {bundle.title}\n\n"
        f"> Aquarium v{version} — Generated from `.agents/skills/` "
        "(`scripts/chat_package.py`); do not edit.\n"
        f"> {bundle.summary}\n\n"
        "## Contents\n\n" + "\n".join(toc_lines) + "\n"
    )
    sections = [_render_skill_section(root, entry) for entry in present]
    return header + "".join(sections)


def _render_index_and_templates(root: Path, bundle: KnowledgeBundle, version: str) -> str:
    index_path = root / MAIN_SKILL / "references" / "index.md"
    templates_dir = root / MAIN_SKILL / "assets" / "templates"
    templates = sorted(templates_dir.glob("*.md")) if templates_dir.is_dir() else []
    toc = ["- Rule index (`references/index.md`)"]
    toc.extend(f"- Template `{path.name}`" for path in templates)
    parts: list[str] = [
        f"# {bundle.title}\n\n",
        f"> Aquarium v{version} — Generated from `.agents/skills/` "
        "(`scripts/chat_package.py`); do not edit.\n",
        f"> {bundle.summary}\n",
        "> License text files in `assets/templates/licenses/` are omitted; "
        "`scripts/setup apply` writes `LICENSE`.\n\n",
        "## Contents\n\n" + "\n".join(toc) + "\n",
    ]
    if index_path.is_file():
        rel = index_path.relative_to(root).as_posix()
        body = index_path.read_text(encoding="utf-8").rstrip()
        parts.append(f"\n---\n\n> **File:** `{rel}`\n\n{body}\n")
    parts.append("\n---\n\n# Appendix: Templates\n")
    for path in templates:
        rel = path.relative_to(root).as_posix()
        body = path.read_text(encoding="utf-8").rstrip()
        parts.append(f"\n---\n\n> **Template:** `{path.name}` (`{rel}`)\n\n{body}\n")
    return "".join(parts)


def render_knowledge(root: Path = ROOT) -> dict[str, str]:
    """Renders all generated knowledge files in `chat/` keyed by filename."""
    entries = skill_map(root)
    _validate_bundle_coverage(entries)
    entries_by_name = {entry.name: entry for entry in entries}
    version = _standards_version(root)
    rendered: dict[str, str] = {}
    for bundle in BUNDLES:
        if bundle.include_index_and_templates:
            rendered[bundle.filename] = _render_index_and_templates(root, bundle, version)
        else:
            rendered[bundle.filename] = _render_skill_bundle(root, bundle, entries_by_name, version)
    return rendered


def extract_rule_ids(text: str) -> list[str]:
    """Returns every rule heading ID (`XX-01`) outside fenced code blocks."""
    prose = _FENCE.sub("", text)
    return _RULE_HEADING.findall(prose)


def _check_core(root: Path, expected_version: str, knowledge_names: list[str]) -> list[str]:
    problems: list[str] = []
    core = root / CORE_PATH
    if not core.is_file():
        return [f"missing {CORE_PATH.as_posix()}"]
    content = core.read_text(encoding="utf-8")
    if len(content) > CORE_MAX_CHARS:
        problems.append(
            f"{CORE_PATH.as_posix()} is {len(content)} characters (limit {CORE_MAX_CHARS})"
        )
    match = _VERSION_LINE.search(content)
    found_ver = match.group(1) if match else ""
    if found_ver != expected_version:
        problems.append(
            f"{CORE_PATH.as_posix()} names Aquarium v{found_ver or '?'}, "
            f"expected v{expected_version}"
        )
    for name in knowledge_names:
        if name not in content:
            problems.append(f"{CORE_PATH.as_posix()} does not reference {name}")
    return problems


def _check_knowledge_files(root: Path, expected: dict[str, str]) -> list[str]:
    problems: list[str] = []
    chat_dir = root / CHAT_DIR
    existing = (
        sorted(path.name for path in chat_dir.glob("knowledge-*.md")) if chat_dir.is_dir() else []
    )
    for extra in sorted(set(existing) - set(expected)):
        problems.append(f"unexpected generated file chat/{extra}")
    for name, content in expected.items():
        path = chat_dir / name
        if not path.is_file():
            problems.append(f"missing chat/{name}")
        elif path.read_text(encoding="utf-8") != content:
            problems.append(f"chat/{name} is out of date: run scripts/dev scripts/chat_package.py")
    return problems


def _check_rule_parity(root: Path, expected: dict[str, str]) -> list[str]:
    skill_ids: list[str] = []
    for path in sorted((root / SKILLS_DIR).glob("aquarium-*/references/rules-*.md")):
        skill_ids.extend(extract_rule_ids(path.read_text(encoding="utf-8")))
    chat_ids: list[str] = []
    for content in expected.values():
        chat_ids.extend(extract_rule_ids(content))
    problems: list[str] = []
    if dupes := sorted(rid for rid, count in Counter(chat_ids).items() if count > 1):
        problems.append(f"duplicate rule IDs in chat knowledge files: {', '.join(dupes)}")
    if missing := sorted(set(skill_ids) - set(chat_ids)):
        problems.append(f"missing rule IDs in chat knowledge files: {', '.join(missing)}")
    if extra := sorted(set(chat_ids) - set(skill_ids)):
        problems.append(f"unexpected rule IDs in chat knowledge files: {', '.join(extra)}")
    return problems


def check_chat_package(root: Path = ROOT, *, expected_version: str | None = None) -> list[str]:
    """Validates `chat/core.md`, `chat/README.md`, knowledge file parity and rule coverage."""
    version = expected_version or _standards_version(root)
    expected = render_knowledge(root)
    names = list(expected)
    problems = _check_core(root, version, names)
    if not (root / README_PATH).is_file():
        problems.append(f"missing {README_PATH.as_posix()}")
    problems.extend(_check_knowledge_files(root, expected))
    problems.extend(_check_rule_parity(root, expected))
    return problems


def write_knowledge(root: Path = ROOT) -> list[str]:
    """Writes all generated knowledge files into `chat/` and removes stale `knowledge-*.md`."""
    expected = render_knowledge(root)
    chat_dir = root / CHAT_DIR
    chat_dir.mkdir(parents=True, exist_ok=True)
    for existing in sorted(chat_dir.glob("knowledge-*.md")):
        if existing.name not in expected:
            existing.unlink()
    written: list[str] = []
    for name, content in expected.items():
        (chat_dir / name).write_text(content, encoding="utf-8")
        written.append(f"{CHAT_DIR.as_posix()}/{name}")
    return written


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: generate `chat/knowledge-*.md` or validate with `--check`."""
    parser = argparse.ArgumentParser(
        prog="scripts/chat_package.py",
        description="Generate or verify the Aquarium chat package in chat/ (DOC-13).",
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify chat/core.md limits and knowledge file parity without writing",
    )
    args = parser.parse_args(argv)
    if args.check:
        problems = check_chat_package(args.root)
        for problem in problems:
            sys.stderr.write(f"chat_package: {problem}\n")
        return 1 if problems else 0
    written = write_knowledge(args.root)
    for rel in written:
        sys.stdout.write(f"wrote {rel}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
