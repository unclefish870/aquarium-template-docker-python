#!/usr/bin/env python3
"""Setup helper for the project setup step M1-S1 (SET-01 through SET-13).

Supports two subcommands:
- `check`: verifies the starting state (SET-02): no remote pointing to the Aquarium template
  repository, valid `[standards]` in `config/build/targets.toml`, and optionally validates that
  all mandatory items in `records/plan.md` are answered (PLN-05, PLN-06).
- `apply`: applies the approved plan (either parsed from `--from-plan records/plan.md` or given
  via explicit CLI flags) in a single repeatable pass:
  - prunes unselected building blocks, `example`/`example-db`, unused AI pointer files, optional
    UI languages and template-only files via `scripts/prune.py` (SET-03, SET-04, SET-05, SET-11),
  - sets program name, initial version from `scope` (PLN-19), description, license, owner,
    repository URL and architectures across `pyproject.toml`, `Dockerfile` and `targets.toml`
    (SET-09, SET-10),
  - decouples `[toolchain]` and image mirrors in `config/build/targets.toml` (SET-07, SET-08),
  - writes the user's `LICENSE` while keeping the Aquarium template in `[standards]` and
    `THIRD_PARTY_NOTICES.md` (LIC-01, SET-09),
  - replaces `README.md` from `assets/templates/project-README.md`, prepares the documentation
    skeleton in the chosen `doc_languages`, fills the project-owned sections of `AGENTS.md`
    (SET-04, SET-11), and completes `records/` from `assets/templates/` (SET-12).
"""

from __future__ import annotations

import argparse
import datetime
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import licenses as license_tool
import prune

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = Path(".agents/skills/aquarium/assets/templates")
TARGETS_PATH = Path("config/build/targets.toml")
PYPROJECT_PATH = Path("pyproject.toml")
DOCKERFILE_PATH = Path("Dockerfile")
AGENTS_PATH = Path("AGENTS.md")
LICENSE_PATH = Path("LICENSE")
README_PATH = Path("README.md")

# Initial version derived from the chosen scope (PLN-19).
SCOPE_VERSIONS: dict[str, str] = {
    "walking-skeleton": "0.1.0",
    "playground": "0.1.0",
    "minimal": "1.0.0",
    "single-modules": "1.0.0",
    "pre-release": "1.0.0-beta.1",
    "full": "1.0.0",
}

# Human-readable labels from plan.md mapped to canonical scope keys.
_SCOPE_ALIASES: dict[str, str] = {
    "trial: walking skeleton": "walking-skeleton",
    "walking skeleton": "walking-skeleton",
    "walking-skeleton": "walking-skeleton",
    "trial: playground": "playground",
    "playground": "playground",
    "minimal version": "minimal",
    "minimal": "minimal",
    "single modules": "single-modules",
    "single-modules": "single-modules",
    "pre-release": "pre-release",
    "prerelease": "pre-release",
    "full version": "full",
    "full": "full",
}

START_KINDS = ("new", "convert", "extend")
DOC_LANGUAGE_CHOICES: dict[str, list[str]] = {
    "en": ["en"],
    "en,de": ["en", "de"],
    "de": ["de"],
}
ARCH_CHOICES: dict[str, list[str]] = {
    "x86_64": ["x86_64"],
    "aarch64": ["aarch64"],
    "both": ["x86_64", "aarch64"],
}
UV_ENV_BY_ARCH: dict[str, str] = {
    "x86_64": "sys_platform == 'linux' and platform_machine == 'x86_64'",
    "aarch64": "sys_platform == 'linux' and platform_machine == 'aarch64'",
}

# Asked building blocks mapped to their mandatory planning item (BLK-02, PLN-05).
ASKED_BLOCKS: tuple[str, ...] = (
    "two-factor",
    "backup-encryption",
    "external-access",
    "external-connections",
    "installable-app",
    "feedback",
    "external-db",
)
# Reference blocks always removed in the setup step (SET-03).
REFERENCE_BLOCKS: tuple[str, ...] = ("example", "example-db")

# Mandatory keys verified when checking `records/plan.md` (PLN-05, PLN-06).
REQUIRED_PLAN_KEYS: tuple[str, ...] = (
    "working_language",
    "start_kind",
    "deployment_targets",
    "architecture",
    "ai_tools",
    "scope",
    "program_name",
    "two_factor",
    "license",
    "working_data",
    "backup",
    "doc_languages",
    "ui_languages",
)

# `records/` files created from `assets/templates/` if missing (SET-12).
RECORD_TEMPLATES: dict[str, str] = {
    "README.md": "records-README.md",
    "requirements.md": "requirements.md",
    "plan.md": "plan.md",
    "decisions.md": "decisions.md",
    "inbox-index.md": "inbox-index.md",
    "standards-feedback.md": "standards-feedback.md",
}
RECORD_SUBDIRS: tuple[str, ...] = ("sessions", "design", "reviews", "reports")

# Standard license texts written to `LICENSE` for the project owner (LIC-01, SET-09).
_LICENSE_TEMPLATES: dict[str, str] = {
    "MIT": (
        "MIT License\n\n"
        "Copyright (c) {year} {owner}\n\n"
        "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
        'of this software and associated documentation files (the "Software"), to deal\n'
        "in the Software without restriction, including without limitation the rights\n"
        "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
        "copies of the Software, and to permit persons to whom the Software is\n"
        "furnished to do so, subject to the following conditions:\n\n"
        "The above copyright notice and this permission notice shall be included in all\n"
        "copies or substantial portions of the Software.\n\n"
        'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n'
        "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
        "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
        "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
        "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
        "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
        "SOFTWARE.\n"
    ),
    "Apache-2.0": (
        "Apache License, Version 2.0\n\n"
        "Copyright (c) {year} {owner}\n\n"
        'Licensed under the Apache License, Version 2.0 (the "License");\n'
        "you may not use this file except in compliance with the License.\n"
        "You may obtain a copy of the License at\n\n"
        "    https://www.apache.org/licenses/LICENSE-2.0\n\n"
        "Unless required by applicable law or agreed to in writing, software\n"
        'distributed under the License is distributed on an "AS IS" BASIS,\n'
        "WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.\n"
        "See the License for the specific language governing permissions and\n"
        "limitations under the License.\n"
    ),
    "GPL-3.0-only": (
        "GNU General Public License v3.0\n\n"
        "Copyright (c) {year} {owner}\n\n"
        "This program is free software: you can redistribute it and/or modify\n"
        "it under the terms of the GNU General Public License as published by\n"
        "the Free Software Foundation, version 3 of the License.\n\n"
        "This program is distributed in the hope that it will be useful,\n"
        "but WITHOUT ANY WARRANTY; without even the implied warranty of\n"
        "MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the\n"
        "GNU General Public License for more details.\n\n"
        "Full license text: https://www.gnu.org/licenses/gpl-3.0.txt\n"
    ),
    "AGPL-3.0-only": (
        "GNU Affero General Public License v3.0\n\n"
        "Copyright (c) {year} {owner}\n\n"
        "This program is free software: you can redistribute it and/or modify\n"
        "it under the terms of the GNU Affero General Public License as published by\n"
        "the Free Software Foundation, version 3 of the License.\n\n"
        "Full license text: https://www.gnu.org/licenses/agpl-3.0.txt\n"
    ),
    "Proprietary": (
        "Copyright (c) {year} {owner}\n\n"
        "All rights reserved. Unauthorized copying, distribution or modification of\n"
        "this software, via any medium, is strictly prohibited.\n"
    ),
}

_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_GITHUB_REPO = re.compile(r"github\.com[:/]([^/\s]+/[^/\s.]+?)(?:\.git)?/?$")
_TABLE_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*([^|]*)\|\s*([^|]*)\|")
_MAX_INLINE_LIST = 96
_PLACEHOLDER_VALUES = frozenset({"-", "\u2013", "\u2014", "open", "tbd", "todo"})


@dataclass(frozen=True, slots=True)
class SetupConfig:
    """All choices needed to turn the template into a specific project (SET-01)."""

    name: str
    description: str
    owner: str
    scope: str = "full"
    version: str = ""
    start_kind: str = "new"
    license: str = "MIT"
    year: int = 2026
    repository: str = ""
    decouple_repo: str = ""
    local_only: bool = False
    architectures: tuple[str, ...] = ("x86_64", "aarch64")
    doc_languages: tuple[str, ...] = ("en",)
    ui_languages: tuple[str, ...] = ("en", "de")
    ai_tools: tuple[str, ...] = ()
    keep_blocks: frozenset[str] = frozenset()
    working_data: str = ""
    backup_working_data: bool = False

    def resolved_version(self) -> str:
        """Returns the explicit version or derives it from `scope` (PLN-19)."""
        return self.version or SCOPE_VERSIONS[self.scope]

    def resolved_repo_slug(self) -> str:
        """Returns `owner/repo` for decoupling, or empty string when local-only."""
        if self.local_only:
            return ""
        if self.decouple_repo:
            return self.decouple_repo.strip("/")
        match = _GITHUB_REPO.search(self.repository)
        return match.group(1) if match else ""


@dataclass(slots=True)
class SetupReport:
    """Summary of what `setup apply` performed and what remains for the agent."""

    pruned_blocks: list[str] = field(default_factory=list)
    pruned_languages: list[str] = field(default_factory=list)
    pruned_pointers: list[str] = field(default_factory=list)
    updated_files: list[str] = field(default_factory=list)
    created_files: list[str] = field(default_factory=list)
    next_actions: list[str] = field(default_factory=list)


def parse_plan_answers(plan_path: Path) -> tuple[dict[str, str], set[str]]:
    """Parses the mandatory items and building blocks tables from `records/plan.md`."""
    text = plan_path.read_text(encoding="utf-8")
    answers: dict[str, str] = {}
    blocks: set[str] = set()
    section = ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        match = _TABLE_ROW.match(line)
        if not match:
            continue
        key, col2, col3 = (part.strip() for part in match.groups())
        if section == "mandatory items":
            answers[key] = col3
        elif (
            section == "building blocks"
            and key
            and not key.startswith("<")
            and col2.lower() in {"asked", "by need"}
        ):
            blocks.add(key)
    return answers, blocks


def _is_answered(value: str) -> bool:
    """Whether a mandatory item cell contains a concrete answer rather than a placeholder."""
    cleaned = value.strip()
    if not cleaned or cleaned in _PLACEHOLDER_VALUES:
        return False
    return not (cleaned.startswith("<") and cleaned.endswith(">"))


def _check_template_remote(root: Path, template_repo: str) -> list[str]:
    """Reports if any Git remote still points to the Aquarium template repository (SET-02)."""
    template_slug = _GITHUB_REPO.search(template_repo)
    if not ((root / ".git").exists() and template_slug):
        return []
    remotes = subprocess.run(
        ["git", "remote", "-v"],  # noqa: S607
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    slug = template_slug.group(1)
    for line in remotes.stdout.splitlines():
        if slug in line:
            remote_name = line.split()[0]
            return [f"git remote points to template repository {slug}: {remote_name} (SET-02)"]
    return []


def _check_plan_file(plan_path: Path) -> list[str]:
    """Reports missing or unanswered mandatory items in `plan_path` (PLN-05, PLN-06)."""
    if not plan_path.is_file():
        return [f"plan file not found: {plan_path} (PLN-10)"]
    answers, _ = parse_plan_answers(plan_path)
    return [
        f"mandatory item `{key}` is open in {plan_path} (PLN-05)"
        for key in REQUIRED_PLAN_KEYS
        if not _is_answered(answers.get(key, ""))
    ]


def check_start(root: Path = ROOT, plan_path: Path | None = None) -> list[str]:
    """Checks SET-02 preconditions and optionally verifies that `records/plan.md` is complete."""
    targets_file = root / TARGETS_PATH
    if not targets_file.is_file():
        return [f"missing {TARGETS_PATH} (SET-02)"]
    targets = tomllib.loads(targets_file.read_text(encoding="utf-8"))
    standards = targets.get("standards", {})
    problems = [
        f"[standards].{field_name} is missing in {TARGETS_PATH} (SET-02)"
        for field_name in ("version", "repository", "license", "copyright")
        if not str(standards.get(field_name, "")).strip()
    ]
    problems.extend(_check_template_remote(root, str(standards.get("repository", ""))))
    if plan_path is not None:
        problems.extend(_check_plan_file(plan_path))
    return problems


def _build_prune_selection(root: Path, config: SetupConfig) -> prune.Selection:
    """Computes the blocks, languages, pointers and template-only parts to prune."""
    manifest = prune.load_manifest(root)
    all_blocks = set(manifest.get("block", {}))
    kept = set(config.keep_blocks) - set(REFERENCE_BLOCKS)
    # `external-access` requires `external-connections` (BLK-02).
    if "external-access" in kept:
        kept.add("external-connections")
    remove_blocks = all_blocks - kept
    remove_languages = {
        lang for lang in manifest.get("language", {}) if lang not in config.ui_languages
    }
    wanted_tools = {tool.lower() for tool in config.ai_tools}
    remove_pointers = {
        ptr for ptr in manifest.get("pointer", {}) if ptr.lower() not in wanted_tools
    }
    return prune.Selection(
        blocks=frozenset(remove_blocks),
        languages=frozenset(remove_languages),
        pointers=frozenset(remove_pointers),
        template_only="template_only" in manifest,
    )


def _replace_toml_string(text: str, section: str, key: str, value: str) -> str:
    """Replaces `key = "..."` inside `[section]` of a TOML text while preserving comments."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    lines = text.splitlines(keepends=True)
    inside = False
    target_header = f"[{section}]"
    key_re = re.compile(rf"^({re.escape(key)}\s*=\s*)\"[^\"]*\"(.*)$")
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("["):
            inside = stripped == target_header
        if inside and (m := key_re.match(line.rstrip("\n"))):
            ending = "\n" if line.endswith("\n") else ""
            out.append(f'{m.group(1)}"{escaped}"{m.group(2)}{ending}')
            continue
        out.append(line)
    return "".join(out)


def _replace_toml_list(text: str, section: str, key: str, values: list[str]) -> str:
    """Replaces a single- or multi-line string list `key = [...]` inside `[section]`."""
    formatted = ", ".join(f'"{v}"' for v in values)
    replacement = f"{key} = [{formatted}]\n"
    if len(replacement) > _MAX_INLINE_LIST:
        inner = "".join(f'    "{v}",\n' for v in values)
        replacement = f"{key} = [\n{inner}]\n"
    lines = text.splitlines(keepends=True)
    target_header = f"[{section}]"
    inside = False
    skipping_list = False
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if skipping_list:
            if "]" in stripped:
                skipping_list = False
            continue
        if stripped.startswith("["):
            inside = stripped == target_header
        if inside and re.match(rf"^{re.escape(key)}\s*=\s*\[", stripped):
            out.append(replacement)
            if "]" not in stripped:
                skipping_list = True
            continue
        out.append(line)
    return "".join(out)


def _update_pyproject(root: Path, config: SetupConfig) -> None:
    """Updates program metadata, docs languages and uv environments in `pyproject.toml`."""
    path = root / PYPROJECT_PATH
    text = path.read_text(encoding="utf-8")
    version = config.resolved_version()
    text = _replace_toml_string(text, "project", "name", config.name)
    text = _replace_toml_string(text, "project", "version", version)
    text = _replace_toml_string(text, "project", "description", config.description)
    text = _replace_toml_string(text, "project", "license", config.license)
    owner_escaped = config.owner.replace("\\", "\\\\").replace('"', '\\"')
    text = re.sub(
        r"^authors\s*=\s*\[.*\]$",
        f'authors = [{{ name = "{owner_escaped}" }}]',
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if config.repository:
        text = _replace_toml_string(text, "project.urls", "Repository", config.repository)
    text = _replace_toml_list(text, "tool.app.docs", "languages", list(config.doc_languages))
    text = _replace_toml_string(text, "tool.app.repository", "description_en", config.description)
    uv_envs = [UV_ENV_BY_ARCH[arch] for arch in config.architectures]
    text = _replace_toml_list(text, "tool.uv", "environments", uv_envs)
    text = _replace_toml_list(text, "tool.uv", "required-environments", uv_envs)
    path.write_text(text, encoding="utf-8")


def _update_dockerfile_labels(root: Path, config: SetupConfig) -> None:
    """Updates OCI and aquarium.* labels in Dockerfile to match pyproject.toml (DOC-08, SET-10)."""
    path = root / DOCKERFILE_PATH
    text = path.read_text(encoding="utf-8")
    pyproject = tomllib.loads((root / PYPROJECT_PATH).read_text(encoding="utf-8"))
    repository = config.repository or str(pyproject["project"]["urls"]["Repository"])
    homepage = str(pyproject["tool"]["app"]["repository"].get("homepage", "")) or repository
    updates = {
        "org.opencontainers.image.title": config.name,
        "org.opencontainers.image.description": config.description,
        "org.opencontainers.image.version": config.resolved_version(),
        "org.opencontainers.image.licenses": config.license,
        "org.opencontainers.image.source": repository,
        "org.opencontainers.image.url": homepage,
        "org.opencontainers.image.documentation": f"{repository}#for-ai-agents-and-scripts",
        "aquarium.commands": f"{config.name} --help --json",
        "aquarium.cli-reference": f"{repository}/blob/main/docs/cli.md",
        "aquarium.mcp": f"{config.name} mcp --profile read",
    }
    for label, value in updates.items():
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        text = re.sub(
            rf'({re.escape(label)}=)"[^"]*"',
            rf'\1"{escaped}"',
            text,
        )
    path.write_text(text, encoding="utf-8")


def _decouple_targets(root: Path, config: SetupConfig) -> None:
    """Decouples toolchain repository, mirrors and architectures in targets.toml (SET-07/08)."""
    path = root / TARGETS_PATH
    text = path.read_text(encoding="utf-8")
    text = _replace_toml_list(text, "toolchain", "architectures", list(config.architectures))
    slug = config.resolved_repo_slug()
    if slug:
        text = _replace_toml_string(text, "toolchain", "repository", slug)
        text = _replace_toml_string(text, "base_image", "mirror", f"ghcr.io/{slug}/debian")
        text = _replace_toml_string(text, "uv", "mirror", f"ghcr.io/{slug}/uv")
        if "[postgres]" in text:
            text = _replace_toml_string(text, "postgres", "mirror", f"ghcr.io/{slug}/postgres")
        # Clear template toolchain release tags so the project uploads to its own release (SET-07).
        text = re.sub(r'^release\s*=\s*"toolchain-[^"]*"\n', "", text, flags=re.MULTILINE)
    elif config.local_only:
        text = _replace_toml_string(text, "toolchain", "repository", f"local/{config.name}")
        text = re.sub(r'^release\s*=\s*"toolchain-[^"]*"\n', "", text, flags=re.MULTILINE)
    path.write_text(text, encoding="utf-8")


def _write_license(root: Path, config: SetupConfig) -> None:
    """Writes the user's chosen `LICENSE` with their copyright line (LIC-01, SET-09)."""
    template = _LICENSE_TEMPLATES.get(
        config.license,
        f"{config.license}\n\nCopyright (c) {{year}} {{owner}}\n",
    )
    (root / LICENSE_PATH).write_text(
        template.format(year=config.year, owner=config.owner), encoding="utf-8"
    )


def _write_project_readme(root: Path, config: SetupConfig) -> None:
    """Replaces `README.md` with the project README from `assets/templates/` (SET-04, DOC-04)."""
    template = (root / TEMPLATES_DIR / "project-README.md").read_text(encoding="utf-8")
    slug = config.resolved_repo_slug() or f"<owner>/{config.name}"
    owner_part, _, repo_part = slug.partition("/")
    content = template
    # Drop the template header comment.
    content = re.sub(r"^<!--.*?-->\n", "", content, count=1, flags=re.DOTALL)
    replacements = {
        "<program_name>": config.name,
        "<One sentence: what the program does.>": config.description,
        "<owner>": owner_part,
        "<repo>": repo_part or config.name,
        "license-MIT-blue": f"license-{config.license.replace('-', '--')}-blue",
        "License: MIT": f"License: {config.license}",
        "<license chosen by the user (LIC-01)>": config.license,
        "<year>": str(config.year),
        "<project owner>": config.owner,
    }
    for old, new in replacements.items():
        content = content.replace(old, new)
    if "external-access" not in config.keep_blocks:
        content = re.sub(
            r"^- (?:With an access token|MCP server:).*?\n(?:\s+.*?\n)*",
            "",
            content,
            flags=re.MULTILINE,
        )
    if "external-connections" not in config.keep_blocks:
        content = re.sub(r"^- Webhooks to other services:.*?\n", "", content, flags=re.MULTILINE)
    (root / README_PATH).write_text(content, encoding="utf-8")


def _ensure_doc_skeleton(root: Path, config: SetupConfig) -> list[str]:
    """Creates missing project documentation skeletons in the chosen languages (SET-11, DOC-06)."""
    created: list[str] = []
    bilingual = list(config.doc_languages) == ["en", "de"]
    german_only = list(config.doc_languages) == ["de"]
    skeletons = {
        "docs/index.md": (
            "Documentation",
            "Dokumentation",
            f"Documentation overview for {config.name}.",
            f"Dokumentationsübersicht für {config.name}.",
        ),
        "docs/installation.md": (
            "Installation",
            "Installation",
            f"Installation and rollback steps for {config.name}.",
            f"Installation und Rückweg für {config.name}.",
        ),
        "docs/licensing.md": (
            "Licensing",
            "Lizenzen",
            f"{config.name} is licensed under {config.license}. "
            "See `LICENSE` and `THIRD_PARTY_NOTICES.md`.",
            f"Lizenz von {config.name}: {config.license}. "
            "Siehe `LICENSE` und `THIRD_PARTY_NOTICES.md`.",
        ),
    }
    for rel, (en_title, de_title, en_body, de_body) in skeletons.items():
        path = root / rel
        if path.is_file():
            continue
        if bilingual:
            body = (
                f"# {en_title} · {de_title}\n\n"
                "> [English](#english) · [Deutsch](#deutsch)\n\n"
                f"## English\n\n{en_body}\n\n---\n\n"
                f"## Deutsch\n\n{de_body}\n"
            )
        elif german_only:
            body = f"# {de_title}\n\n{de_body}\n"
        else:
            body = f"# {en_title}\n\n{en_body}\n"
        path.write_text(body, encoding="utf-8")
        created.append(rel)
    return created


def _update_agents_md(root: Path, config: SetupConfig) -> None:
    """Fills project-owned sections of `AGENTS.md` without touching template-owned blocks."""
    path = root / AGENTS_PATH
    text = path.read_text(encoding="utf-8")
    targets = tomllib.loads((root / TARGETS_PATH).read_text(encoding="utf-8"))
    aq_version = str(targets.get("standards", {}).get("version", "1.0.0"))
    about_block = (
        "## 1. About this project\n\n"
        "<!-- project-owned -->\n"
        f"- Name: {config.name}\n"
        f"- Purpose: {config.description}\n"
        f"- Built with: Aquarium v{aq_version} (see `[standards]` in `config/build/targets.toml`)\n"
    )
    text = re.sub(
        r"## 1\. About this project\n\n<!-- project-owned -->\n.*?(?=\n## 2\.)",
        about_block,
        text,
        count=1,
        flags=re.DOTALL,
    )
    decisions_lines = [
        "## 6. Project decisions\n\n",
        "<!-- project-owned -->\n",
        f"- Start kind: `{config.start_kind}`\n",
        f"- Scope: `{config.scope}` (initial version `{config.resolved_version()}`)\n",
        f"- License: `{config.license}` (Copyright (c) {config.year} {config.owner})\n",
        f"- Architectures: {', '.join(config.architectures)}\n",
        f"- Documentation languages: {', '.join(config.doc_languages)}; "
        f"UI languages: {', '.join(config.ui_languages)}\n",
        f"- Kept blocks: {', '.join(sorted(config.keep_blocks)) or 'none (core only)'}\n",
        f"- Working data: {config.working_data or 'see records/plan.md'}\n",
        (
            "- Backup of working data: "
            f"{'yes' if config.backup_working_data else 'no (internal only)'}\n\n"
        ),
        "The full mandatory items table is in `records/plan.md`; "
        "architecture decisions are in `docs/adr/`.\n",
    ]
    text = re.sub(
        r"## 6\. Project decisions\n\n<!-- project-owned -->\n.*?(?=\n## 7\.)",
        "".join(decisions_lines),
        text,
        count=1,
        flags=re.DOTALL,
    )
    state_block = (
        "## 9. Current state\n\n"
        "<!-- project-owned -->\n"
        "- Milestone: M1\n"
        "- Step: M1-S1 (setup)\n"
        "- Done: setup helper applied (blocks pruned, metadata/license set, targets decoupled)\n"
        "- Next: draw ASCII banner in `src/app/banner.txt`, write `deploy/` files, run gates\n"
        "- Open points: -\n"
    )
    text = re.sub(
        r"## 9\. Current state\n\n<!-- project-owned -->\n.*",
        state_block,
        text,
        count=1,
        flags=re.DOTALL,
    )
    path.write_text(text, encoding="utf-8")


def _complete_records(root: Path) -> list[str]:
    """Creates missing `records/` files and folders from `assets/templates/` (SET-12)."""
    records = root / "records"
    records.mkdir(exist_ok=True)
    created: list[str] = []
    for subdir in RECORD_SUBDIRS:
        (records / subdir).mkdir(exist_ok=True)
    for target_name, template_name in RECORD_TEMPLATES.items():
        target = records / target_name
        source = root / TEMPLATES_DIR / template_name
        if not target.is_file() and source.is_file():
            target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
            created.append(f"records/{target_name}")
    return created


def apply_setup(
    root: Path,
    config: SetupConfig,
    *,
    dry_run: bool = False,
    relock: bool = False,
    regenerate: bool = True,
) -> SetupReport:
    """Applies the M1-S1 setup configuration to the repository at `root`."""
    if not _NAME_PATTERN.fullmatch(config.name):
        raise ValueError(f"invalid program name {config.name!r} (lowercase letters, digits, -)")
    if config.scope not in SCOPE_VERSIONS:
        raise ValueError(f"unknown scope {config.scope!r}")
    if config.start_kind not in START_KINDS:
        raise ValueError(f"unknown start_kind {config.start_kind!r}")

    selection = _build_prune_selection(root, config)
    report = SetupReport(
        pruned_blocks=sorted(selection.blocks),
        pruned_languages=sorted(selection.languages),
        pruned_pointers=sorted(selection.pointers),
    )
    if dry_run:
        return report

    if not selection.is_empty():
        prune.prune_repository(root, selection, dry_run=False, relock=relock, regenerate_docs=False)
    _update_pyproject(root, config)
    _update_dockerfile_labels(root, config)
    _decouple_targets(root, config)
    _write_license(root, config)
    _write_project_readme(root, config)
    _update_agents_md(root, config)
    report.updated_files.extend(
        [
            str(PYPROJECT_PATH),
            str(DOCKERFILE_PATH),
            str(TARGETS_PATH),
            str(LICENSE_PATH),
            str(README_PATH),
            str(AGENTS_PATH),
        ]
    )
    report.created_files.extend(_ensure_doc_skeleton(root, config))
    report.created_files.extend(_complete_records(root))

    if regenerate:
        license_tool.generate(root)
        report.updated_files.extend(["THIRD_PARTY_NOTICES.md", "reference/seed/reference.tinydb"])

    report.next_actions.extend(
        [
            "Draw the program name as ASCII art in src/app/banner.txt (SET-10).",
            "Write and test deploy/<target>/ files for chosen deployment targets (SET-06).",
            "Run scripts/generate_docs.py and scripts/gates full before committing M1-S1 (SET-13).",
        ]
    )
    if config.resolved_repo_slug():
        report.next_actions.append(
            "With user permission: run scripts/mirror_images --confirm and "
            "scripts/update_toolchain upload (SET-07, SET-08)."
        )
    if config.start_kind in {"convert", "extend"}:
        report.next_actions.append(
            "Complete records/conversion/ inventory and deviation report before coding (CNV-06)."
        )
    return report


def _parse_yes_no(value: str) -> bool:
    """Parses yes/no answers from CLI flags or plan tables."""
    return value.strip().lower() in {"yes", "y", "true", "1", "ja"}


def _config_from_args(args: argparse.Namespace) -> SetupConfig:
    """Builds a `SetupConfig` from CLI flags, optionally seeded from `records/plan.md`."""
    plan_answers: dict[str, str] = {}
    plan_blocks: set[str] = set()
    if args.from_plan is not None:
        plan_answers, plan_blocks = parse_plan_answers(args.from_plan)

    name = args.name or plan_answers.get("program_name", "").strip("` ")
    if not name:
        raise ValueError("--name is required (or set `program_name` in --from-plan)")
    description = args.description or plan_answers.get("purpose", "").strip() or f"{name} program."
    owner = args.owner or "Project Owner"
    raw_scope = (args.scope or plan_answers.get("scope", "full")).strip().lower()
    scope = _SCOPE_ALIASES.get(raw_scope, raw_scope)
    raw_start = (args.start_kind or plan_answers.get("start_kind", "new")).strip().lower()
    start_kind = (
        "extend"
        if "extend" in raw_start or "erweiter" in raw_start
        else ("convert" if "convert" in raw_start or "umbau" in raw_start else "new")
    )
    raw_arch = (args.architecture or plan_answers.get("architecture", "both")).strip().lower()
    arch_key = (
        "both"
        if "both" in raw_arch or "beide" in raw_arch
        else ("aarch64" if "arm64" in raw_arch or "aarch64" in raw_arch else "x86_64")
    )
    doc_lang_raw = (args.doc_languages or "en").strip().lower()
    ui_lang_raw = (args.ui_languages or "en,de").strip().lower()
    ai_raw = args.ai_tools if args.ai_tools is not None else plan_answers.get("ai_tools", "")
    ai_tools = tuple(
        part.strip().lower()
        for part in re.split(r"[,;\s]+", ai_raw)
        if part.strip() and part.strip().lower() != "none"
    )
    kept = set(plan_blocks) | set(args.keep_block or ())
    for block_name in ASKED_BLOCKS:
        flag_val: str | None = getattr(args, block_name.replace("-", "_"), None)
        if flag_val is not None:
            if _parse_yes_no(flag_val):
                kept.add(block_name)
            else:
                kept.discard(block_name)
    return SetupConfig(
        name=name,
        description=description,
        owner=owner,
        scope=scope,
        version=args.version or "",
        start_kind=start_kind,
        license=args.license or plan_answers.get("license", "MIT").strip("` ") or "MIT",
        year=args.year,
        repository=args.repository or "",
        decouple_repo=args.decouple_repo or "",
        local_only=bool(args.local_only),
        architectures=tuple(ARCH_CHOICES[arch_key]),
        doc_languages=tuple(DOC_LANGUAGE_CHOICES[doc_lang_raw]),
        ui_languages=tuple(part.strip() for part in ui_lang_raw.split(",") if part.strip()),
        ai_tools=ai_tools,
        keep_blocks=frozenset(kept),
        working_data=args.working_data or plan_answers.get("working_data", ""),
        backup_working_data=_parse_yes_no(args.backup_working_data or "no"),
    )


def _add_apply_arguments(parser: argparse.ArgumentParser) -> None:
    """Registers CLI arguments for `setup apply`."""
    parser.add_argument("--from-plan", type=Path, default=None, help="read answers from plan.md")
    parser.add_argument("--name", default=None, help="program name (SET-10)")
    parser.add_argument("--description", default=None, help="one-line description (DOC-08)")
    parser.add_argument("--owner", default=None, help="copyright owner name (SET-09)")
    parser.add_argument("--year", type=int, default=datetime.date.today().year, help="license year")
    parser.add_argument("--license", default=None, help="SPDX license (default MIT, LIC-01)")
    parser.add_argument("--scope", choices=sorted(SCOPE_VERSIONS), default=None, help="PLN-19")
    parser.add_argument("--version", default=None, help="override initial version from scope")
    parser.add_argument("--start-kind", choices=START_KINDS, default=None, help="PLN-02")
    parser.add_argument("--repository", default=None, help="project repository URL")
    parser.add_argument("--decouple-repo", default=None, help="GitHub owner/repo for decoupling")
    parser.add_argument("--local-only", action="store_true", help="decouple for local-only use")
    parser.add_argument("--architecture", choices=sorted(ARCH_CHOICES), default=None)
    parser.add_argument("--doc-languages", choices=sorted(DOC_LANGUAGE_CHOICES), default=None)
    parser.add_argument("--ui-languages", choices=("en", "en,de"), default=None)
    parser.add_argument("--ai-tools", default=None, help="comma-separated AI tools to keep")
    for block in ASKED_BLOCKS:
        parser.add_argument(f"--{block}", choices=("yes", "no"), default=None)
    parser.add_argument("--keep-block", action="append", default=[], help="keep a by-need block")
    parser.add_argument("--working-data", default=None, help="summary of working data location")
    parser.add_argument("--backup-working-data", choices=("yes", "no"), default=None)
    parser.add_argument("--dry-run", action="store_true", help="show changes without writing")
    parser.add_argument("--relock", action="store_true", help="run uv lock and npm lock update")
    parser.add_argument("--no-regenerate", action="store_true", help="skip regenerating notices")


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """CLI entry point for `scripts/setup.py`."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    sub = parser.add_subparsers(dest="command", required=True)
    check_cmd = sub.add_parser("check", help="verify start preconditions (SET-02)")
    check_cmd.add_argument("--plan", type=Path, default=None, help="check records/plan.md")
    apply_cmd = sub.add_parser("apply", help="apply M1-S1 setup choices")
    _add_apply_arguments(apply_cmd)
    args = parser.parse_args(argv)

    if args.command == "check":
        problems = check_start(root, args.plan)
        for problem in problems:
            sys.stderr.write(f"setup: {problem}\n")
        if problems:
            return 1
        sys.stdout.write("setup: start check passed\n")
        return 0
    if args.command == "apply":
        try:
            config = _config_from_args(args)
            report = apply_setup(
                root,
                config,
                dry_run=args.dry_run,
                relock=args.relock,
                regenerate=not args.no_regenerate,
            )
        except ValueError as error:
            sys.stderr.write(f"setup: {error}\n")
            return 2
        mode = "dry-run" if args.dry_run else "applied"
        sys.stdout.write(
            f"setup ({mode}): {config.name} {config.resolved_version()} ({config.license})\n"
            f"  pruned blocks: {', '.join(report.pruned_blocks) or 'none'}\n"
            f"  pruned languages: {', '.join(report.pruned_languages) or 'none'}\n"
            f"  pruned pointers: {', '.join(report.pruned_pointers) or 'none'}\n"
        )
        for step in report.next_actions:
            sys.stdout.write(f"  next: {step}\n")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
