#!/usr/bin/env python3
"""Setup helper for the project setup step M1-S1 (SET-01 through SET-13).

Supports two subcommands:
- `check`: verifies the starting state (SET-02): no remote pointing to the Aquarium template
  repository, valid `[standards]` in `config/build/targets.toml`, and with `--plan` that every
  mandatory item of PLN-05 that applies is answered in `records/plan.md` and that the building
  blocks agree with the answers (PLN-05, PLN-06, BLK-02).
- `apply`: applies the approved plan (either parsed from `--from-plan records/plan.md` or given
  via explicit CLI flags) in a single repeatable pass:
  - prunes unselected building blocks, `example`/`example-db`, unused AI pointer files, optional
    UI languages and template-only files via `scripts/prune.py` (SET-03, SET-04, SET-05, SET-11),
  - sets program name, the version `0.0.0` (REL-08), description, license, owner,
    repository URL and architectures across `pyproject.toml`, `Dockerfile` and `targets.toml`,
    and the description as `program.description` in the English texts (SET-09, SET-10),
  - decouples `[toolchain]` and image mirrors in `config/build/targets.toml` (SET-07, SET-08),
  - writes the user's `LICENSE` while keeping the Aquarium template in `[standards]` and
    `THIRD_PARTY_NOTICES.md` (LIC-01, SET-09): one of the shipped texts, or any other license
    from the text the user put into `inbox/` (`--license-file`),
  - names the program's command in the examples of the documents and compose files (SET-10),
  - replaces `README.md` from `assets/templates/project-README.md`, prepares the documentation
    skeleton in the chosen `doc_languages`, fills the project-owned sections of `AGENTS.md`
    (SET-04, SET-11), and completes `records/` from `assets/templates/` (SET-12).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import cast

import chat_package
import licenses as license_tool
import prune

# Size zone "small" of REL-03 and the toolchain folder of each kind of file (scripts/toolchain.py).
SMALL_FILE = 50 * 2**20
SMALL_TOTAL = 100 * 2**20
TOOLCHAIN_FOLDERS: dict[str, str] = {
    "python": "python",
    "tool": "tools",
    "browser": "browsers",
    "model": "models",
    "wheel": "wheels",
    "license": "wheels",
    "source": "sources",
    "sbom": "sources",
}
_GIT_FILES_HEAD = "# Archived files kept in Git (SET-07, REL-03), written by scripts/setup apply"
ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = Path(".agents/skills/aquarium-main/assets/templates")
TARGETS_PATH = Path("config/build/targets.toml")
PYPROJECT_PATH = Path("pyproject.toml")
DOCKERFILE_PATH = Path("Dockerfile")
AGENTS_PATH = Path("AGENTS.md")
GATES_PATH = Path("config/build/gates.toml")
# The texts of the program, one file per interface language; English is always there (UI-15).
I18N_DIR = Path("config/frontend/i18n")
I18N_EN_PATH = I18N_DIR / "en.json"
DOC_HEADINGS_PATH = Path("config/build/doc_headings.toml")
LANGUAGE_LITERAL_PATH = Path("src/app/kernel/settings.py")
SETTINGS_XML_PATH = Path("config/settings/settings.xml")
# The Dependabot configuration a project on GitHub gets (REL-02); the template keeps it here, so the
# template repository itself gets no update pull requests.
DEPENDABOT_TEMPLATE = Path(".agents/skills/aquarium-main/assets/templates/dependabot.yml")
DEPENDABOT_PATH = Path(".github/dependabot.yml")
CI_PATH = Path(".github/workflows/ci.yml")
# The test packages (QUA-14); without an answer of the user `standard` stands.
PACKAGES = ("light", "standard", "heavy", "complete")
LICENSE_PATH = Path("LICENSE")
README_PATH = Path("README.md")
INSTALLATION_PATH = Path("docs/installation.md")

# The six options of the scope (PLN-19); the pre-release only for a project that publishes (REL-07).
SCOPES = ("walking-skeleton", "playground", "minimal", "single-modules", "pre-release", "full")

# No version before the first milestone ends; every milestone end sets the next one (REL-08).
INITIAL_VERSION = "0.0.0"

# How the plan names each scope (PLN-19), in English and German, with or without a note
# such as "(1.0.0)".
_SCOPE_WORDS: tuple[tuple[str, str], ...] = (
    ("walking-skeleton", r"walking[- ]?skeleton|durchstich"),
    ("playground", r"playground|spielwiese"),
    ("minimal", r"minimal"),
    ("single-modules", r"single[- ]?modules?|einzelne[n]? module|einzelmodul"),
    ("pre-release", r"pre-?release|vorab"),
    ("full", r"\bfull\b|\bvoll"),
)

START_KINDS = ("new", "convert", "extend")
# A language as Django names it (UI-15, DOC-06): `fr`, `pt-br`, `zh-hans`.
_LANGUAGE_CODE = re.compile(r"^[a-z]{2,3}(?:-[a-z]{2,4})?$")
# The languages that ship ready: English always, German as the prepared option (UI-15, DOC-06).
SHIPPED_LANGUAGES = ("en", "de")
# German names of languages, since many plans are written in German; English and local names come
# from Django's list (`_language_names`).
_GERMAN_NAMES = {
    "englisch": "en", "deutsch": "de", "französisch": "fr", "spanisch": "es", "italienisch": "it",
    "niederländisch": "nl", "polnisch": "pl", "portugiesisch": "pt", "tschechisch": "cs",
    "schwedisch": "sv", "dänisch": "da", "norwegisch": "nb", "finnisch": "fi", "türkisch": "tr",
    "russisch": "ru", "ukrainisch": "uk", "griechisch": "el", "japanisch": "ja",
    "chinesisch": "zh-hans", "koreanisch": "ko", "arabisch": "ar", "ungarisch": "hu",
    "rumänisch": "ro",
}  # fmt: skip
ARCH_CHOICES: dict[str, list[str]] = {
    "x86_64": ["x86_64"],
    "aarch64": ["aarch64"],
    "both": ["x86_64", "aarch64"],
}
# The image runs CPython only; without that marker uv would also resolve for PyPy, where not every
# wheel exists.
UV_ENV_BY_ARCH: dict[str, str] = {
    arch: (
        f"sys_platform == 'linux' and platform_machine == '{arch}'"
        " and platform_python_implementation == 'CPython'"
    )
    for arch in ("x86_64", "aarch64")
}

# Asked building blocks mapped to their mandatory planning item (BLK-02, PLN-05).
ASKED_BLOCKS: tuple[str, ...] = (
    "two-factor",
    "backup-encryption",
    "external-access",
    "installable-app",
    "feedback",
    "external-db",
)
# Reference blocks always removed in the setup step (SET-03).
REFERENCE_BLOCKS: tuple[str, ...] = ("example", "example-db")

# The rule file whose tables list the mandatory items (PLN-05); `setup check --plan` reads them
# from there, so rule and script never disagree.
PLANNING_RULES = Path(".agents/skills/aquarium-planning/references/rules-planning.md")
# Mandatory items that decide an asked block, and the block (BLK-02, PLN-05).
ITEM_BLOCKS: dict[str, str] = {
    "two_factor": "two-factor",
    "external_access": "external-access",
    "installable_app": "installable-app",
    "feedback": "feedback",
}
# The kinds of the block table, in the plan's language (PLN-10, BLK-02).
_BLOCK_KINDS = frozenset({"asked", "by need", "gefragt", "nach bedarf"})
_YES = frozenset({"yes", "y", "ja", "true", "1"})
_NO = frozenset({"no", "n", "nein", "false", "0"})
_ONLY_THIS_MACHINE = re.compile(r"(?i)this machine|dieser rechner|diesem rechner|localhost")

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

# The licenses `setup apply` writes with their full text, one file each below
# `assets/templates/licenses/` with `{year}` and `{owner}` for the copyright line (LIC-01, SET-09).
LICENSES_DIR = TEMPLATES_DIR / "licenses"
LICENSE_CHOICES: tuple[str, ...] = (
    "MIT",
    "Apache-2.0",
    "GPL-3.0-only",
    "AGPL-3.0-only",
    "LicenseRef-Proprietary",
)
# An SPDX identifier or `LicenseRef-<name>` for a license brought as a text (LIC-01).
_SPDX_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+-]*$")
# A copyright line of a license text with a placeholder for year or holder, such as BSD's
# `Copyright (c) [year], [fullname]`; the owner's line replaces it (SET-09).
_COPYRIGHT_PLACEHOLDER = re.compile(r"(?im)^[ \t]*copyright\b[^\n]*[<\[{][^\n]*$")
# Free-text answers of the plan's `license` item mapped to an SPDX identifier (LIC-01).
_LICENSE_WORDS: tuple[tuple[str, str], ...] = (
    (r"\bAGPL", "AGPL-3.0-only"),
    (r"\bGPL", "GPL-3.0-only"),
    (r"\bApache", "Apache-2.0"),
    (r"\bMIT\b", "MIT"),
    (r"(?i)propriet|LicenseRef-Proprietary|all rights reserved", "LicenseRef-Proprietary"),
)

_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_GITHUB_REPO = re.compile(r"github\.com[:/]([A-Za-z0-9-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$")
_REPO_SLUG = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")
_ANY_URL = re.compile(r"(?:https?://|git@)\S+")
GIT_VARIANTS = ("local-only", "local-first", "github")
_TABLE_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*([^|]*)\|\s*([^|]*)\|")
_MAX_INLINE_LIST = 96
_PLACEHOLDER_VALUES = frozenset({"-", "\u2013", "\u2014", "open", "tbd", "todo"})


def _language_info() -> dict[str, dict[str, object]]:
    """Django's list of languages: code, English name, local name (FMT-13).

    The program's Django brings the translations of its own texts and the number formats of each,
    so a language it knows is one the program can speak.
    """
    from django.conf.locale import LANG_INFO  # noqa: PLC0415 - in the dev container, where setup runs

    return {code: info for code, info in LANG_INFO.items() if "name_local" in info}


def known_language(code: str) -> bool:
    """Whether `code` is a language the setup can wire: its form, and Django knows it."""
    return bool(_LANGUAGE_CODE.fullmatch(code)) and code in _language_info()


def language_name(code: str) -> str:
    """The language's name in itself, capitalized as a heading: `Deutsch`, `Français`."""
    name = str(_language_info()[code]["name_local"])
    return name[:1].upper() + name[1:]


def _language_names() -> dict[str, str]:
    """Every name a plan may give a language by, lowercase: English, local and German."""
    names: dict[str, str] = {}
    for code, info in _language_info().items():
        names.setdefault(str(info["name"]).lower(), code)
        names.setdefault(str(info["name_local"]).lower(), code)
    return names | _GERMAN_NAMES


@dataclass(frozen=True, slots=True)
class SetupConfig:
    """All choices needed to turn the template into a specific project (SET-01)."""

    name: str
    description: str
    owner: str
    scope: str = "full"
    version: str = ""
    start_kind: str = "new"
    working_language: str = "en"
    license: str = "MIT"
    license_file: str = ""
    year: int = 2026
    repository: str = ""
    decouple_repo: str = ""
    git_variant: str = "github"
    architectures: tuple[str, ...] = ("x86_64", "aarch64")
    doc_languages: tuple[str, ...] = ("en",)
    ui_languages: tuple[str, ...] = ("en", "de")
    ai_tools: tuple[str, ...] = ()
    keep_blocks: frozenset[str] = frozenset()
    working_data: str = ""
    backup_working_data: bool = False
    publishes: bool | None = None
    ci: bool = True
    package: str = "standard"
    # The variant of the family (docs/development.md); empty when the template has only one.
    variant: str = ""

    def has_ci(self) -> bool:
        """Whether the project keeps the GitHub CI (`ci`, REL-06): never without GitHub."""
        return self.ci and self.git_variant != "local-only"

    def does_publish(self) -> bool:
        """Returns whether the project publishes releases (REL-07, REL-11)."""
        if self.publishes is not None:
            return self.publishes
        return self.git_variant != "local-only"

    def resolved_version(self) -> str:
        """Returns the explicit version (a conversion keeps its own) or `0.0.0` (REL-08)."""
        return self.version or INITIAL_VERSION

    def resolved_repo_slug(self) -> str:
        """Returns the GitHub `owner/repo` of the project, or an empty string for local only."""
        if self.git_variant == "local-only":
            return ""
        if self.decouple_repo:
            return self.decouple_repo.strip("/")
        match = _GITHUB_REPO.search(self.repository)
        return match.group(1) if match else ""

    def repository_url(self) -> str:
        """Returns the project's repository URL, empty for local only (SET-10, DOC-08)."""
        if self.git_variant == "local-only":
            return ""
        return self.repository.rstrip("/") or f"https://github.com/{self.resolved_repo_slug()}"

    def validate(self) -> None:
        """Raises `ValueError` for a choice that the setup cannot carry out correctly."""
        self._validate_choices()
        self._validate_testing()
        self._validate_git()
        self._validate_languages()

    def _validate_languages(self) -> None:
        if not self.ui_languages or self.ui_languages[0] != "en":
            raise ValueError(
                "the interface is always English first, other languages follow (UI-15)"
            )
        if not self.doc_languages or ("en" in self.doc_languages and self.doc_languages[0] != "en"):
            raise ValueError("documents in English put English first (DOC-06)")
        for what, chosen in (
            ("ui_languages", self.ui_languages),
            ("doc_languages", self.doc_languages),
            ("working_language", (self.working_language,)),
        ):
            if len(set(chosen)) != len(chosen):
                raise ValueError(f"{what}: a language is named twice ({', '.join(chosen)})")
            if unknown := [code for code in chosen if not known_language(code)]:
                raise ValueError(
                    f"{what}: {', '.join(unknown)} is no language code Django knows, such as fr or "
                    "pt-br (UI-15, DOC-06)"
                )

    def _validate_choices(self) -> None:
        if not _NAME_PATTERN.fullmatch(self.name):
            raise ValueError(f"invalid program name {self.name!r} (lowercase letters, digits, -)")
        if self.scope not in SCOPES:
            raise ValueError(f"unknown scope {self.scope!r}")
        if self.scope == "pre-release" and self.git_variant == "local-only":
            raise ValueError(
                "a pre-release is published, and local only publishes nothing (PLN-19)"
            )
        if self.start_kind not in START_KINDS:
            raise ValueError(f"unknown start_kind {self.start_kind!r}")
        if not self.owner.strip():
            raise ValueError("the copyright owner is unknown; ask the user, pass --owner (SET-09)")
        if not _SPDX_ID.fullmatch(self.license):
            raise ValueError(
                f"{self.license!r} is no SPDX identifier; give it as in the SPDX list, for "
                "example BSD-3-Clause, or LicenseRef-<name> (LIC-01)"
            )
        if self.license not in LICENSE_CHOICES and not self.license_file:
            raise ValueError(
                f"no license text for {self.license!r}; the user puts its full text into inbox/, "
                "then --license-file inbox/<file> (SET-09, LIC-01)"
            )
        if self.git_variant not in GIT_VARIANTS:
            raise ValueError(f"unknown Git variant {self.git_variant!r} (GIT-09)")

    def _validate_testing(self) -> None:
        if self.package not in PACKAGES:
            raise ValueError(
                f"testing: package {self.package!r} is not light, standard, heavy or complete"
                " (QUA-14)"
            )

    def _validate_git(self) -> None:
        if self.git_variant == "local-only" and self.publishes is True:
            raise ValueError("local only cannot publish releases (REL-07, REL-11)")
        if self.scope == "pre-release" and not self.does_publish():
            raise ValueError(
                "a pre-release is published, and this project does not publish (PLN-19)"
            )
        if self.decouple_repo and not _REPO_SLUG.fullmatch(self.decouple_repo.strip("/")):
            raise ValueError(f"--decouple-repo {self.decouple_repo!r} is not <owner>/<repository>")
        if self.git_variant == "local-only":
            if self.repository or self.decouple_repo:
                raise ValueError("local only has no repository; drop --repository (GIT-09)")
        elif self.repository and not _GITHUB_REPO.search(self.repository):
            raise ValueError(
                f"{self.repository} is not a GitHub repository; the releases with the toolchain "
                "and the image mirrors need one (SET-07, SET-08); another host is local only "
                "(GIT-09)"
            )
        elif not self.resolved_repo_slug():
            raise ValueError(
                f"{self.git_variant} needs the GitHub repository from `permissions`: "
                "--repository https://github.com/<owner>/<repository> (SET-07, GIT-09)"
            )


@dataclass(slots=True)
class SetupReport:
    """Summary of what `setup apply` performed and what remains for the agent."""

    pruned_blocks: list[str] = field(default_factory=list)
    pruned_languages: list[str] = field(default_factory=list)
    pruned_pointers: list[str] = field(default_factory=list)
    orphans: list[str] = field(default_factory=list)
    git_files: list[str] = field(default_factory=list)
    updated_files: list[str] = field(default_factory=list)
    created_files: list[str] = field(default_factory=list)
    next_actions: list[str] = field(default_factory=list)
    removed_files: list[str] = field(default_factory=list)
    core_recorded: bool = False


def mandatory_items(root: Path = ROOT) -> tuple[list[str], list[str]]:
    """Returns the keys of PLN-05: those always asked and those asked when applicable.

    From the project's skill; a folder without one (a test fixture) reads this template's.
    """
    rules = root / PLANNING_RULES
    text = (rules if rules.is_file() else ROOT / PLANNING_RULES).read_text(encoding="utf-8")
    rule = text.split("## PLN-05", 1)[1].split("\n## PLN-06", 1)[0]
    always = rule.split("**Always**", 1)[1].split("**When applicable**", 1)[0]
    applicable = rule.split("**When applicable**", 1)[1].split("**Derived, no question**", 1)[0]
    key = re.compile(r"^\|\s*`([a-z_]+)`\s*\|", re.MULTILINE)
    return key.findall(always), key.findall(applicable)


def parse_plan_answers(plan_path: Path, root: Path = ROOT) -> tuple[dict[str, str], set[str]]:
    """Reads the mandatory items and the kept building blocks from `records/plan.md`.

    The plan is written in the working language (PLN-10), so rows are found by their key in the
    first cell, not by the headings: a mandatory item of PLN-05 gives its answer (third cell), a
    block of `config/build/blocks.toml` counts as kept.
    """
    always, applicable = mandatory_items(root)
    keys = {*always, *applicable}
    block_names = set(prune.load_manifest(root).get("block", {}))
    answers: dict[str, str] = {}
    blocks: set[str] = set()
    for line in plan_path.read_text(encoding="utf-8").splitlines():
        match = _TABLE_ROW.match(line)
        if not match:
            continue
        name, second, third = (part.strip() for part in match.groups())
        if name in keys:
            answers[name] = third
        elif name in block_names or second.lower() in _BLOCK_KINDS:
            # A block the plan keeps; one the manifest no longer has is named all the same.
            blocks.add(name)
    return answers, blocks


def _is_answered(value: str) -> bool:
    """Whether a mandatory item cell contains a concrete answer rather than a placeholder."""
    cleaned = value.strip()
    if not cleaned or cleaned.lower() in _PLACEHOLDER_VALUES:
        return False
    return not (cleaned.startswith("<") and cleaned.endswith(">"))


def yes_no(value: str) -> bool | None:
    """The answer's first word as yes (True) or no (False); None when it is neither."""
    words = re.findall(r"[A-Za-z0-9]+", value.lower())
    if not words:
        return None
    return True if words[0] in _YES else False if words[0] in _NO else None


# The mandatory items a building block brings along when the plan names it (PLN-05).
_BLOCK_ITEMS: dict[str, str] = {}
# The mandatory items about a part not every variant has: a database in a file needs no password.
_ITEM_PARTS: dict[str, str] = {}
# aquarium:begin block external-db
_BLOCK_ITEMS["external-db"] = "db_password_way"  # aquarium:part database-servers
_ITEM_PARTS["db_password_way"] = "database-servers"  # noqa: S105 - a part's name  # aquarium:part database-servers
# aquarium:end block external-db


def _required_items(root: Path, answers: dict[str, str], blocks: set[str]) -> list[str]:
    """The mandatory items this plan must answer: every `Always` item and the applicable ones.

    Conditions the script can see are checked here: the external database, external access,
    reachability beyond this machine and a conversion. Whether data is changed, a further target
    is named, notifications are wanted or data grows is the agent's judgment (PLN-05).
    """
    always, _ = mandatory_items(root)
    required = list(always)
    required += [item for block, item in _BLOCK_ITEMS.items() if block in blocks]
    if yes_no(answers.get("external_access", "")):
        required.append("mcp_schedule_changes")
    network = answers.get("network_access", "")
    if _is_answered(network) and not _ONLY_THIS_MACHINE.search(network):
        required += ["reverse_proxy", "https"]
    if re.search(r"(?i)convert|extend|umbau|erweiter", answers.get("start_kind", "")):
        required += ["conversion_path", "migration"]
    git_variant, _ = _plan_git(answers.get("permissions", ""))
    if git_variant in ("local-first", "github"):
        required.append("ci")
    if len(prune.variant_names(prune.load_manifest(root))) > 1:
        required.append("variant")
    away = _not_in_the_variant(root, answers.get("variant", ""))
    return [
        item
        for item in required
        if ITEM_BLOCKS.get(item) not in away.blocks and _ITEM_PARTS.get(item) not in away.parts
    ]


def _not_in_the_variant(root: Path, answer: str) -> prune.Selection:
    """The blocks and parts the variant of the plan does not have: nobody is asked about them.

    `answer` is the plan's to `variant`; without one the only variant there is counts (BLK-02).
    """
    manifest = prune.load_manifest(root)
    known = prune.variant_names(manifest)
    variant = _plan_variant(answer, root) if answer or len(known) != 1 else known[0]
    return prune.lacking(manifest, variant) if variant in known else prune.Selection()


def _foreign_blocks(root: Path, answer: str, blocks: Iterable[str]) -> list[str]:
    """What is wrong with a plan that keeps building blocks its variant does not have (BLK-02)."""
    return [
        f"the plan keeps the building block `{name}`, which its variant does not have (BLK-02)"
        for name in sorted(_not_in_the_variant(root, answer).blocks & set(blocks))
    ]


def _block_conflicts(answers: dict[str, str], blocks: set[str]) -> list[str]:
    """Asked blocks whose table row contradicts the answer to their item (BLK-02)."""
    problems = []
    for item, block in ITEM_BLOCKS.items():
        answer = yes_no(answers.get(item, ""))
        if answer is None or answer == (block in blocks):
            continue
        state = "keeps" if block in blocks else "lacks"
        problems.append(
            f"`{item}` is {'yes' if answer else 'no'}, but the block table {state} `{block}`"
            " (BLK-02)"
        )
    return problems


def _check_template_remote(root: Path, template_repo: str) -> list[str]:
    """Reports if any Git remote still points to the Aquarium template repository (SET-02)."""
    template_slug = _GITHUB_REPO.search(template_repo)
    if not ((root / ".git").exists() and template_slug):
        return []
    remotes = subprocess.run(
        ["git", "remote", "-v"],  # noqa: S607 - git from PATH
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


def _check_plan_file(root: Path, plan_path: Path) -> list[str]:
    """Reports open mandatory items and contradicting block rows in `plan_path` (PLN-05/06)."""
    if not plan_path.is_file():
        return [f"plan file not found: {plan_path} (PLN-10)"]
    answers, blocks = parse_plan_answers(plan_path, root)
    problems = [
        f"mandatory item `{key}` is open in {plan_path} (PLN-05)"
        for key in _required_items(root, answers, blocks)
        if not _is_answered(answers.get(key, ""))
    ]
    foreign = _foreign_blocks(root, answers.get("variant", ""), blocks)
    conflicts = _block_conflicts(answers, blocks)
    return problems + foreign + conflicts + _translation_steps(plan_path, answers)


def _translation_steps(plan_path: Path, answers: dict[str, str]) -> list[str]:
    """A UI language besides English and German needs its step in the plan (UI-15, PLN-05).

    The setup starts its texts as a copy of the English ones; the plan's first milestone has the
    step that translates them, which names the file.
    """
    answer = answers.get("ui_languages", "")
    if not _is_answered(answer):
        return []
    text = plan_path.read_text(encoding="utf-8")
    return [
        f"the plan has no step that translates the interface into {code}: add one to M1 that "
        f"names {I18N_DIR}/{code}.json (UI-15, PLN-05)"
        for code in _plan_languages(answer)
        if code not in SHIPPED_LANGUAGES and f"{I18N_DIR}/{code}.json" not in text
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
        problems.extend(_check_plan_file(root, plan_path))
    return problems


def _chosen_variant(root: Path, config: SetupConfig) -> str:
    """The variant the program becomes: the plan's, or the only one there is.

    Raises:
        ValueError: There are several, and neither the plan nor `--variant` names one, or it names
            one that does not exist.
    """
    settled = prune.is_settled(root)
    known = prune.variant_names(prune.load_manifest(root))
    if config.variant:
        if settled and config.variant != (own := prune.project_variant(root)):
            raise ValueError(f"the project is the variant {own} already, never {config.variant}")
        if not settled and config.variant not in known:
            raise ValueError(f"unknown variant {config.variant!r}; there is {', '.join(known)}")
        return config.variant
    if settled:
        return prune.project_variant(root)
    if len(known) != 1:
        raise ValueError(f"the plan names no `variant`: {', '.join(known)} (SET-01)")
    return known[0]


def _build_prune_selection(root: Path, config: SetupConfig) -> prune.Selection:
    """Computes the blocks, languages, pointers and template-only parts to prune."""
    manifest = prune.load_manifest(root)
    all_blocks = set(manifest.get("block", {}))
    kept = set(config.keep_blocks) - set(REFERENCE_BLOCKS)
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


def _relock_python(root: Path) -> None:
    """Locks uv.lock again for the project's name, version and environments (SET-03).

    The build installs with the lock frozen; a lock that still names the template stops it.
    """
    uv = shutil.which("uv")
    if uv is None:
        raise ValueError("uv is missing: run scripts/setup apply, which works in the dev container")
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    prune.run_with_offline_fallback([uv, "lock", "--offline"], [uv, "lock"], cwd=root, env=env)


def _update_pyproject(root: Path, config: SetupConfig) -> None:
    """Updates program metadata, the languages and uv environments in `pyproject.toml`."""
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
    if config.repository_url():
        text = _replace_toml_string(text, "project.urls", "Repository", config.repository_url())
    else:
        # Local only: the project has no repository, so it names none (SET-10).
        text = re.sub(r"(?m)^\[project\.urls\]\nRepository = \"[^\"]*\"\n\n?", "", text)
    text = _replace_toml_list(text, "tool.app.docs", "languages", list(config.doc_languages))
    text = _replace_toml_string(text, "tool.app.records", "language", config.working_language)
    text = _spelling_of_languages(root, text, config)
    text = _replace_toml_string(text, "tool.app.repository", "description_en", config.description)
    uv_envs = [UV_ENV_BY_ARCH[arch] for arch in config.architectures]
    text = _replace_toml_list(text, "tool.uv", "environments", uv_envs)
    text = _replace_toml_list(text, "tool.uv", "required-environments", uv_envs)
    path.write_text(text, encoding="utf-8")


# What is written in the working language (PLN-02).
_IN_WORKING_LANGUAGE = ("records/", "playground/")
# What is written in the documentation languages (DOC-06), for typos without English among them.
_DOCUMENTS_IN_DOC_LANGUAGES = (
    "/README.md",
    "/CHANGELOG.md",
    "/SECURITY.md",
    "docs/*.md",
    "docs/adr/",
)


def _spelling_of_languages(root: Path, text: str, config: SetupConfig) -> str:
    """`pyproject.toml` with typos reading only English (QUA-14): it knows English words only.

    Left out: the records and the playground in another working language (PLN-02); without English
    among the documentation languages, their documents; with English and others, the glossary,
    whose rows hold every language, and in each document the part of every other language, from
    its `## <language>` heading to the English part or the end, with the title and the notice
    above the English part, which speak every language (DOC-06, DOC-07).
    """
    excluded: list[tuple[str, str]] = []
    if config.working_language != "en":
        excluded += [(folder, "the working language (PLN-02)") for folder in _IN_WORKING_LANGUAGE]
    ignored: list[str] = []
    if "en" not in config.doc_languages:
        why = "the documentation languages (DOC-06)"
        excluded += [(path, why) for path in _DOCUMENTS_IN_DOC_LANGUAGES]
    elif len(config.doc_languages) > 1:
        excluded.append(("docs/glossary.md", "every documentation language (DOC-07)"))
        headings = doc_headings(root)
        english = re.escape(_part_name(headings, "en"))
        # The title and the notice: from the title at the start to the English part, with no
        # heading between them, so a guide that shows the headings of the parts stays checked.
        ignored = [r"(?m)^# .+ · .+$", rf"(?m)\A# [^\n]*\n(?:[^#\n][^\n]*\n|\n)*## {english}$"] + [
            rf"(?sm)^## {re.escape(_part_name(headings, code))}$.*?(?:^## {english}$|\z)"
            for code in config.doc_languages
            if code != "en"
        ]
    if excluded:
        start = text.find("extend-exclude = [", text.find("\n[tool.typos.files]\n"))
        end = text.find("\n]\n", start)
        if start < 0 or end < 0:
            raise ValueError(f"{PYPROJECT_PATH} has no `extend-exclude` in [tool.typos.files]")
        lines = "".join(f'\n    "{path}",  # in {why}' for path, why in excluded)
        text = text[:end] + lines + text[end:]
    if ignored:
        empty = "\n[tool.typos.default]\nextend-ignore-re = []\n"
        if empty not in text:
            raise ValueError(
                f"{PYPROJECT_PATH} has no empty `extend-ignore-re` [tool.typos.default]"
            )
        patterns = "".join(f"\n    {json.dumps(item, ensure_ascii=False)}," for item in ignored)
        text = text.replace(empty, f"\n[tool.typos.default]\nextend-ignore-re = [{patterns}\n]\n")
    return text


def _part_name(headings: dict[str, dict[str, object]], code: str) -> str:
    """The heading of a language's part in a document (DOC-06): `## English`, `## Deutsch`."""
    return str(headings.get(code, {}).get("part") or language_name(code))


def _update_dockerfile_labels(root: Path, config: SetupConfig) -> None:
    """Updates OCI and aquarium.* labels in Dockerfile to match pyproject.toml (DOC-08, SET-10)."""
    path = root / DOCKERFILE_PATH
    text = path.read_text(encoding="utf-8")
    pyproject = tomllib.loads((root / PYPROJECT_PATH).read_text(encoding="utf-8"))
    # Never the template's address: local only has none, and the labels say so (DOC-08).
    repository = config.repository_url()
    homepage = str(pyproject["tool"]["app"]["repository"].get("homepage", "")) or repository
    updates = {
        "org.opencontainers.image.title": config.name,
        "org.opencontainers.image.description": config.description,
        "org.opencontainers.image.version": config.resolved_version(),
        "org.opencontainers.image.licenses": config.license,
        "org.opencontainers.image.source": repository,
        "org.opencontainers.image.url": homepage,
        "org.opencontainers.image.documentation": (
            f"{repository}#for-ai-agents-and-scripts" if repository else ""
        ),
        "aquarium.commands": f"{config.name} --help --json",
        "aquarium.cli-reference": f"{repository}/blob/main/docs/cli.md" if repository else "",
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


def _archived_files(targets: dict[str, object]) -> list[dict[str, object]]:
    """The archived files of targets.toml: those the build takes from a release (REL-03)."""
    files = targets.get("file", [])
    if not isinstance(files, list):
        return []
    return [entry for entry in files if entry.get("from") == "release"]


def _in_small_zone(archived: list[dict[str, object]]) -> bool:
    """Whether every archived file is below 50 MiB and all together below 100 MiB (REL-03)."""
    sizes = [int(str(entry["size"])) for entry in archived]
    return all(size < SMALL_FILE for size in sizes) and sum(sizes) < SMALL_TOTAL


def _keep_in_git(root: Path, config: SetupConfig, targets: dict[str, object]) -> list[str]:
    """The archived files that go into the project's Git repository (SET-07, REL-03).

    Local only and local first keep every one there; with GitHub, the small zone goes into Git and
    the rest into the project's own toolchain release at the upload.
    """
    archived = _archived_files(targets)
    small = [entry for entry in archived if int(str(entry["size"])) < SMALL_FILE]
    in_zone = small if _in_small_zone(small) else []
    chosen = archived if config.git_variant != "github" else in_zone
    paths = []
    for entry in chosen:
        path = f"toolchain/{TOOLCHAIN_FOLDERS[str(entry['kind'])]}/{entry['name']}"
        if not (root / path).is_file():
            raise ValueError(f"{path} is missing; run scripts/update_toolchain fetch (SET-07)")
        paths.append(path)
    return sorted(paths)


def _track_in_git(root: Path, paths: list[str]) -> None:
    """Lets these toolchain files into Git; `.gitignore` keeps the rest of `toolchain/` out."""
    path = root / ".gitignore"
    text = path.read_text(encoding="utf-8")
    text = re.sub(rf"(?ms)^{re.escape(_GIT_FILES_HEAD)}\n.*?(?=^$|\Z)\n?", "", text)
    if paths:
        lines = [_GIT_FILES_HEAD]
        for folder in sorted({str(Path(p).parent) for p in paths}):
            lines += [f"!/{folder}/", f"/{folder}/*"]
        lines += [f"!/{p}" for p in paths]
        text = text.rstrip("\n") + "\n\n" + "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8")


def _decouple_targets(root: Path, config: SetupConfig) -> list[str]:
    """Decouples toolchain repository, mirrors and archived files in targets.toml (SET-07/08).

    Returns the archived files now kept in Git. No entry keeps a release of the template (its
    entries name none since v1.0.0; an older template's `release = "toolchain-…"` is removed); the
    files not kept in Git go into the project's own release with `scripts/update_toolchain
    upload`. The image mirrors move to the project's registry for full GitHub only; local only
    and local first keep the images as files instead (`[toolchain] images = "local"`, kept by
    scripts/mirror_images --save) until their upload moves them to the registry (SET-08, FIN-10).
    """
    path = root / TARGETS_PATH
    text = path.read_text(encoding="utf-8")
    text = _replace_toml_list(text, "toolchain", "architectures", list(config.architectures))
    slug = config.resolved_repo_slug()
    text = _replace_toml_string(text, "toolchain", "repository", slug or f"local/{config.name}")
    images = "registry" if config.git_variant == "github" else "local"
    text = _replace_toml_string(text, "toolchain", "images", images)
    if config.git_variant == "github":
        text = _replace_toml_string(text, "base_image", "mirror", f"ghcr.io/{slug}/debian")
        text = _replace_toml_string(text, "uv", "mirror", f"ghcr.io/{slug}/uv")
        # aquarium:begin block external-db
        # aquarium:begin part database-servers
        if "[postgres]" in text:
            text = _replace_toml_string(text, "postgres", "mirror", f"ghcr.io/{slug}/postgres")
        # aquarium:end part database-servers
        # aquarium:end block external-db
    in_git = _keep_in_git(root, config, tomllib.loads(text))
    # A release of the template is not the project's: no entry keeps one (SET-07). The template's
    # entries name none since v1.0.0; this removes the field an older template still wrote.
    text = re.sub(r'^release\s*=\s*"toolchain-[^"]*"\n', "", text, flags=re.MULTILINE)
    path.write_text(text, encoding="utf-8")
    _track_in_git(root, in_git)
    return in_git


def _set_gates(root: Path, config: SetupConfig) -> None:
    """Writes the user's test package into the gates' settings (QUA-14).

    The template tests itself with `complete`; the project as its user chose.
    """
    path = root / GATES_PATH
    text = path.read_text(encoding="utf-8")
    line = f'package = "{config.package}"'
    text, found = re.subn(r'^package = "[a-z]+"', line, text, flags=re.MULTILINE)
    if not found:
        text = text.rstrip("\n") + f"\n{line}\n"
    path.write_text(text, encoding="utf-8")


# The value of `program.description`, the first key of every texts file.
_PROGRAM_DESCRIPTION = re.compile(
    r'\A(\{\s*"program":\s*\{\s*"description":\s*)'  # the keys before the value
    r'"(?:[^"\\]|\\.)*"'  # the value, a JSON string
)


def _write_program_description(root: Path, config: SetupConfig) -> None:
    """Writes the one-line description into the English texts as `program.description` (SET-10).

    The program shows it beside its name at the start of the command line and in the web app's
    manifest (DOC-08). The other languages' files the agent translates (`_next_actions`).
    """
    path = root / I18N_EN_PATH
    text = path.read_text(encoding="utf-8")
    value = json.dumps(config.description, ensure_ascii=False)
    text, found = _PROGRAM_DESCRIPTION.subn(lambda match: match.group(1) + value, text, count=1)
    if not found:
        raise ValueError(f"{I18N_EN_PATH} does not start with program.description")
    path.write_text(text, encoding="utf-8")


def _texts_to_translate(root: Path) -> list[str]:
    """The texts files besides English, whose `program.description` the agent translates."""
    return sorted(
        str(path.relative_to(root))
        for path in (root / I18N_DIR).glob("*.json")
        if path.name != I18N_EN_PATH.name
    )


def new_ui_languages(root: Path, config: SetupConfig) -> list[str]:
    """The chosen UI languages the project does not have yet: the ones the setup wires (UI-15)."""
    return [
        code
        for code in config.ui_languages
        if code != "en" and not (root / I18N_DIR / f"{code}.json").is_file()
    ]


def new_doc_languages(root: Path, config: SetupConfig) -> list[str]:
    """The chosen documentation languages without headings yet (DOC-06)."""
    return [code for code in config.doc_languages if code not in doc_headings(root)]


# The languages of the type `Language`, on one line or one per line (UI-15).
_LANGUAGE_TYPE = re.compile(r"^type Language = Literal\[(.*?)\]$", re.MULTILINE | re.DOTALL)


def _marked(code: str, line: str, indent: str, comment: tuple[str, str]) -> str:
    """`line` between the markers of the language, as `scripts/prune` finds them (SET-11)."""
    opening, closing = comment
    return (
        f"{indent}{opening} aquarium:begin language {code}{closing}\n{indent}{line}\n"
        f"{indent}{opening} aquarium:end language {code}{closing}\n"
    )


def _add_ui_languages(root: Path, config: SetupConfig) -> list[str]:
    """Wires each new UI language the way German is wired, its texts English until translated.

    The texts file starts as a copy of the English one, which the agent translates in the step the
    plan gives it (UI-15, PLN-05); every texts file names the language in itself for the account
    page. The language joins the type `Language`, the choice of `ui.language` and
    `config/build/blocks.toml`, each marked so that `scripts/prune` can take it out again.
    Returns the files written.
    """
    added = new_ui_languages(root, config)
    if not added:
        return []
    written: list[str] = []
    english = json.loads((root / I18N_EN_PATH).read_text(encoding="utf-8"))
    for code in added:
        (root / I18N_DIR / f"{code}.json").write_text(
            json.dumps(english, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    for path in sorted((root / I18N_DIR).glob("*.json")):
        texts = json.loads(path.read_text(encoding="utf-8"))
        texts["vue"]["account"]["languages"].update({code: language_name(code) for code in added})
        path.write_text(json.dumps(texts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(str(path.relative_to(root)))
    literal = root / LANGUAGE_LITERAL_PATH
    text = literal.read_text(encoding="utf-8")
    found = _LANGUAGE_TYPE.search(text)
    if found is None:
        raise ValueError(f"{LANGUAGE_LITERAL_PATH} has no `type Language = Literal[...]`")
    inside = found[1]
    if "\n" not in inside:  # one line, as the formatter leaves English alone: `Literal["en"]`
        inside = "".join(f"\n    {entry.strip()}," for entry in inside.split(",") if entry.strip())
        inside += "\n"
    inside += "".join(_marked(code, f'"{code}",', "    ", ("#", "")) for code in added)
    literal.write_text(f"{text[: found.start(1)]}{inside}{text[found.end(1) :]}", encoding="utf-8")
    xml = root / SETTINGS_XML_PATH
    text = xml.read_text(encoding="utf-8")
    start = text.index('key="ui.language"')
    end = text.index("    </setting>\n", start)
    choices = "".join(
        _marked(code, f"<choice>{code}</choice>", "      ", ("<!--", " -->")) for code in added
    )
    xml.write_text(text[:end] + choices + text[end:], encoding="utf-8")
    manifest = root / prune.MANIFEST_PATH
    text = manifest.read_text(encoding="utf-8")
    entries = "".join(
        f"[language.{code}]\n"
        f"# {_language_info()[code]['name']} user interface (UI-15), added in the setup step.\n"
        f'files = ["{I18N_DIR}/{code}.json"]\n'
        f'texts = ["vue.account.languages.{code}"]\n\n'
        for code in added
    )
    text = _before_first(text, ("\n[pointer.", "\n[project]"), entries)
    manifest.write_text(text, encoding="utf-8")
    _exclude_from_spelling(root, added)
    written += [
        str(LANGUAGE_LITERAL_PATH),
        str(SETTINGS_XML_PATH),
        str(prune.MANIFEST_PATH),
        str(PYPROJECT_PATH),
    ]
    return written


def _exclude_from_spelling(root: Path, added: list[str]) -> None:
    """Leaves the texts of each new language out of the spelling check, as German's (QUA-14).

    typos knows English words only; a translated file would fail it. Each line is marked like
    German's, so that `scripts/prune --without-language <code>` takes it out again.
    """
    path = root / PYPROJECT_PATH
    text = path.read_text(encoding="utf-8")
    start = text.find("\n[tool.typos.files]\n")
    end = text.find("\n]\n", text.find("extend-exclude = [", start)) if start >= 0 else -1
    if end < 0:
        raise ValueError(f"{PYPROJECT_PATH} has no `extend-exclude` in [tool.typos.files]")
    lines = "".join(
        f'\n    "{I18N_DIR}/{code}.json",  # aquarium:language {code}' for code in added
    )
    path.write_text(text[:end] + lines + text[end:], encoding="utf-8")


def _before_first(text: str, headers: tuple[str, ...], entries: str) -> str:
    """`text` with `entries` before the first of `headers` found, in their order, else at its end.

    A project that is set up has lost its optional pointers (SET-03), so a later language takes
    the place before `[project]` or, with that gone as well, the end of the manifest.
    """
    for header in headers:
        if (at := text.find(header)) >= 0:
            return text[: at + 1] + entries + text[at + 1 :]
    return text.rstrip("\n") + "\n\n" + entries.rstrip("\n") + "\n"


def _add_doc_languages(root: Path, config: SetupConfig) -> list[str]:
    """Gives each new documentation language its headings, English until translated (DOC-06)."""
    added = new_doc_languages(root, config)
    if not added:
        return []
    path = root / DOC_HEADINGS_PATH
    english = doc_headings(root)["en"]
    sections = cast("dict[str, str]", english["sections"])
    tables = ""

    def value(item: object) -> str:
        return json.dumps(item, ensure_ascii=False)

    for code in added:
        tables += (
            f"\n[{code}]\npart = {value(language_name(code))}\n"
            f"frame = {value(english['frame'])}\nmap = {value(english['map'])}\n"
            f"planned = {value(english['planned'])}\n\n[{code}.sections]\n"
            + "".join(f"{value(key)} = {value(name)}\n" for key, name in sections.items())
        )
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text((ROOT / DOC_HEADINGS_PATH).read_text(encoding="utf-8"), encoding="utf-8")
    path.write_text(path.read_text(encoding="utf-8") + tables, encoding="utf-8")
    return [str(DOC_HEADINGS_PATH)]


def _write_license(root: Path, config: SetupConfig) -> None:
    """Writes the full text of the chosen license with the owner's copyright line (LIC-01, SET-09).

    MIT and the proprietary notice carry the line in their text; the Apache and GNU licenses are
    written verbatim below it, as their texts ask. A text the user brought (`--license-file`) gets
    the line in place of its copyright line with a placeholder, or above it when it has none.
    """
    line = f"Copyright (c) {config.year} {config.owner}"
    if config.license_file:
        source = root / config.license_file
        if not source.is_file():
            raise ValueError(f"{config.license_file} is missing; the user puts the text there")
        text = source.read_text(encoding="utf-8")
        text = _COPYRIGHT_PLACEHOLDER.sub(lambda _match: line, text)
        if line not in text:
            text = f"{line}\n\n{text}"
    else:
        text = (root / LICENSES_DIR / f"{config.license}.txt").read_text(encoding="utf-8")
        if "{owner}" in text:
            text = text.replace("{year}", str(config.year)).replace("{owner}", config.owner)
        else:
            text = f"{line}\n\n{text}"
    (root / LICENSE_PATH).write_text(text, encoding="utf-8")


def _name_the_command(root: Path, config: SetupConfig) -> list[str]:
    """Writes the program's command into the examples that show the template's (SET-10)."""
    changed = []
    for pattern in prune.COMMAND_EXAMPLE_FILES:
        for path in sorted(root.glob(pattern)):
            text = path.read_text(encoding="utf-8")
            named = prune.with_command(text, config.name)
            if named != text:
                path.write_text(named, encoding="utf-8")
                changed.append(str(path.relative_to(root)))
    return changed


def _write_install_source(root: Path, config: SetupConfig) -> list[str]:
    """Writes where the source comes from into `docs/installation.md` (SET-11, DOC-08).

    The template's first steps clone the template's repository, which `[standards]` names. A
    project's clone its own; local only, which has no repository, starts in the program's folder.
    The sentences that speak only about the template went with their markers (SET-04).
    """
    path = root / INSTALLATION_PATH
    targets = tomllib.loads((root / TARGETS_PATH).read_text(encoding="utf-8"))
    template_url = str(targets.get("standards", {}).get("repository", "")).rstrip("/")
    if not template_url or not path.is_file():
        return []
    clone = f"cd ~\ngit clone {template_url}.git\ncd {template_url.rpartition('/')[2]}\n"
    text = path.read_text(encoding="utf-8")
    if clone not in text:
        return []
    if slug := config.resolved_repo_slug():
        own = f"cd ~\ngit clone https://github.com/{slug}.git\ncd {slug.rpartition('/')[2]}\n"
    else:
        own = f"cd ~/{config.name}\n"
    path.write_text(text.replace(clone, own), encoding="utf-8")
    return [str(INSTALLATION_PATH)]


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
    # A badge only for a workflow the project keeps (REL-11).
    if not config.has_ci():
        content = re.sub(r"^\[!\[CI\]\(.*\n", "", content, flags=re.MULTILINE)
    if not config.does_publish():
        content = re.sub(r"^\[!\[Release\]\(.*\n", "", content, flags=re.MULTILINE)
    if "external-access" not in config.keep_blocks:
        content = re.sub(
            r"^- (?:With an access token|MCP server:).*?\n(?:\s+.*?\n)*",
            "",
            content,
            flags=re.MULTILINE,
        )
    (root / README_PATH).write_text(content, encoding="utf-8")


# The documents of DOC-03 the template does not bring, with a first sentence per language; the
# skeleton gives each its place, the agent writes it (SET-11).
_DOC_SKELETONS: dict[str, tuple[str, str, str, str]] = {
    "docs/functional-spec.md": (
        "Functional specification",
        "Fachliche Spezifikation",
        "What {name} does, function by function (DOC-05).",
        "Was {name} leistet, vollständig beschrieben (DOC-05).",
    ),
    "docs/user-guide.md": (
        "User guide",
        "Benutzerhandbuch",
        "Every function of {name} from the user's view, step by step, in the web and the CLI.",
        "Alles, was {name} kann, aus Sicht der Nutzer, Schritt für Schritt, im Web und im CLI.",
    ),
    "docs/ui.md": (
        "Interface",
        "Oberfläche",
        "The tools, building blocks, design tokens and components the interface of {name} uses.",
        "Werkzeuge, Bausteine, Design-Tokens und Komponenten der Oberfläche von {name}.",
    ),
    "docs/licensing.md": (
        "Licensing",
        "Lizenzen",
        "{name} is licensed under {license}. See `LICENSE` and `THIRD_PARTY_NOTICES.md`.",
        "Lizenz von {name}: {license}. Siehe `LICENSE` und `THIRD_PARTY_NOTICES.md`.",
    ),
    "docs/adr/README.md": (
        "Architecture decisions",
        "Architekturentscheidungen",
        "One record per decision, from the template `adr.md`.",
        "Je Entscheidung eine Datei, nach der Vorlage `adr.md`.",
    ),
    "CHANGELOG.md": (
        "Changelog",
        "Änderungen",
        "Generated from the Conventional Commits at every release.",
        "Bei jedem Release aus den Conventional Commits erzeugt.",
    ),
    "SECURITY.md": (
        "Security",
        "Sicherheit",
        "How to report a vulnerability in {name}.",
        "Wie man eine Schwachstelle in {name} meldet.",
    ),
}
_GLOSSARY = (
    "Glossary",
    "Glossar",
    "The terms of {name} in each documentation language, the basis of every translation.",
    "Die Begriffe von {name} in jeder Sprache der Dokumente, die Grundlage jeder Übersetzung.",
)

# Where the documentation skill says what goes into each framed document (DOC-03).
_GUIDE = "aquarium-documentation, references/guide-documents.md"
_FRAME_HINTS = {
    "docs/functional-spec.md": f"{_GUIDE} §3",
    "docs/user-guide.md": f"{_GUIDE} §4",
    "docs/ui.md": f"{_GUIDE} §6",
    "docs/licensing.md": f"{_GUIDE} §6",
    "docs/glossary.md": "aquarium-documentation, references/rules-documentation.md DOC-07",
}

# The map of the documentation (DOC-03): the row of each document the setup creates, and the
# reading order of every row (guide-documents.md §1).
MAP_PATH = Path("docs/README.md")
_MAP_ROWS = {
    "functional-spec.md": (
        "what the program does, function by function, with the acceptance criteria"
    ),
    "user-guide.md": "how to do each task in the web interface and on the command line",
    "ui.md": "the tools, building blocks, design tokens and components of the interface",
    "licensing.md": "the license of the program and of every component it ships",
    "glossary.md": "the terms in each documentation language, the basis of every translation",
    "adr/": "one record per architecture decision",
}
_MAP_ORDER = (
    "user-guide.md",
    "faq.md",
    "installation.md",
    "configuration.md",
    "backup.md",
    "operations.md",
    "troubleshooting.md",
    "security.md",
    "functional-spec.md",
    "architecture.md",
    "data.md",
    "ui.md",
    "development.md",
    "build.md",
    "patterns.md",
    "licensing.md",
    "glossary.md",
    "adr/",
    "cli.md",
    "api.md",
    "openapi.json",
    "mcp.md",
    "reference/",
)
_MAP_ROW = re.compile(r"^\| \[[^\]]+\]\(([^)]+)\) \|", re.MULTILINE)


def doc_headings(root: Path) -> dict[str, dict[str, object]]:
    """The headings of the documents per language (DOC-06): the project's, else the template's."""
    path = root / DOC_HEADINGS_PATH
    return tomllib.loads((path if path.is_file() else ROOT / DOC_HEADINGS_PATH).read_text("utf-8"))


def _anchor(heading: str) -> str:
    """The anchor GitHub gives a heading: lowercase, spaces as `-`, other signs left out."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def _doc_text(
    config: SetupConfig,
    parts: tuple[str, str, str, str],
    rel: str = "",
    headings: dict[str, dict[str, object]] | None = None,
) -> str:
    """One document skeleton in the form of the documentation languages (DOC-06).

    A document directly in `docs/` gets the frame of DOC-03: `Overview` first, `See also` last,
    with the headings of `config/build/doc_headings.toml`. A language besides English and German
    starts with the English sentences, which the agent translates (`_next_actions`).
    """
    headings = headings or doc_headings(ROOT)
    en_title, de_title, en_body, de_body = parts
    titles = {"en": en_title, "de": de_title}
    bodies = {"en": en_body, "de": de_body}
    hint = _FRAME_HINTS.get(rel)

    def part(language: str, level: str) -> str:
        body = bodies.get(language, en_body).format(name=config.name, license=config.license)
        if hint is None:
            return body
        table = headings.get(language, headings["en"])
        frame = cast("list[str]", table["frame"])
        return (
            f"{level} {frame[0]}\n\n{body}\n\n"
            f"<!-- What goes here: {hint}. -->\n\n"
            f"{level} {frame[-1]}\n\n- [README.md](README.md): {table['map']}."
        )

    languages = config.doc_languages
    if len(languages) == 1:
        return f"# {titles.get(languages[0], en_title)}\n\n{part(languages[0], '##')}\n"
    names = {language: _part_name(headings, language) for language in languages}
    title = " · ".join(dict.fromkeys(titles.get(language, en_title) for language in languages))
    notice = " · ".join(f"[{names[code]}](#{_anchor(names[code])})" for code in languages)
    body = "\n\n---\n\n".join(
        f"## {names[language]}\n\n{part(language, '###')}" for language in languages
    )
    return f"# {title}\n\n> {notice}\n\n{body}\n"


def _skeletons(config: SetupConfig) -> dict[str, tuple[str, str, str, str]]:
    """The documents of DOC-03 the project starts with, by path (SET-11, DOC-07)."""
    skeletons = dict(_DOC_SKELETONS)
    if not config.does_publish():
        skeletons.pop("SECURITY.md", None)
    if _has_glossary(config):
        skeletons["docs/glossary.md"] = _GLOSSARY
    return skeletons


def _has_glossary(config: SetupConfig) -> bool:
    """The glossary comes with every documentation language besides English (DOC-07)."""
    return any(language != "en" for language in config.doc_languages)


def _ensure_doc_skeleton(root: Path, config: SetupConfig) -> list[str]:
    """Creates the missing documents of DOC-03 in the chosen languages (SET-11, DOC-06, DOC-07)."""
    created: list[str] = []
    headings = doc_headings(root)
    for rel, parts in _skeletons(config).items():
        path = root / rel
        if path.is_file():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_doc_text(config, parts, rel, headings), encoding="utf-8")
        created.append(rel)
    return created


def _remove_manifest_files(root: Path, removed: list[str]) -> None:
    """Removes deleted REL-11 file entries from `config/build/blocks.toml` (BLK-03)."""
    manifest_file = root / prune.MANIFEST_PATH
    if not removed or not manifest_file.is_file():
        return
    text = manifest_file.read_text(encoding="utf-8")
    for rel in removed:
        text = re.sub(rf'"{re.escape(rel)}",?\s*', "", text)
    manifest_file.write_text(text, encoding="utf-8")


def _strip_security_links(root: Path) -> list[str]:
    """Removes links to `SECURITY.md` from docs and README when the project does not publish."""
    updated: list[str] = []
    replacements = (
        (
            MAP_PATH,
            r"; how to report a vulnerability is in \[SECURITY\.md\]\(\.\./SECURITY\.md\)\.",
            ".",
        ),
        (
            Path("docs/security.md"),
            r"\nHow to report a vulnerability is in `SECURITY\.md` in the repository root\.",
            "",
        ),
        (
            Path("docs/security.md"),
            r"\n- \[SECURITY\.md\]\(\.\./SECURITY\.md\):[^\n]*",
            "",
        ),
        (
            README_PATH,
            r"\n## Security\n\nPlease report vulnerabilities as described in "
            r"\[SECURITY\.md\]\(SECURITY\.md\)\.\n",
            "\n",
        ),
    )
    for rel, pattern, repl in replacements:
        path = root / rel
        if not path.is_file():
            continue
        before = path.read_text(encoding="utf-8")
        after = re.sub(pattern, repl, before)
        if after != before:
            path.write_text(after, encoding="utf-8")
            if str(rel) not in updated:
                updated.append(str(rel))
    return updated


def unused_github_files(config: SetupConfig) -> list[str]:
    """The GitHub files this project does not use (REL-11).

    The CI without `ci`, the release workflow without publishing, Dependabot without GitHub,
    zizmor's settings without a workflow.
    """
    unused = []
    if not config.has_ci():
        unused.append(".github/workflows/ci.yml")
    if not config.does_publish():
        unused.append(".github/workflows/release.yml")
    if config.git_variant == "local-only":
        unused.append(str(DEPENDABOT_PATH))
    if not config.has_ci() and not config.does_publish():
        unused.append(".github/zizmor.yml")
    return unused


def _remove_unused_github_files(root: Path, config: SetupConfig) -> tuple[list[str], list[str]]:
    """Removes the GitHub files this project does not use (REL-11).

    Returns the removed files and the documents whose links to `SECURITY.md` went with them.
    """
    removed: list[str] = []
    for rel in unused_github_files(config):
        path = root / rel
        if path.is_file():
            path.unlink()
            removed.append(rel)
    for folder in (root / ".github/workflows", root / ".github"):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    _remove_manifest_files(root, removed)
    if not config.does_publish():
        return removed, _strip_security_links(root)
    return removed, []


def _write_dependabot(root: Path, config: SetupConfig) -> list[str]:
    """Writes Dependabot's configuration for a project on GitHub (REL-02); none without GitHub."""
    target = root / DEPENDABOT_PATH
    source = root / DEPENDABOT_TEMPLATE
    if config.git_variant == "local-only" or target.is_file() or not source.is_file():
        return []
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    return [str(DEPENDABOT_PATH)]


def _project_starts(root: Path, config: SetupConfig) -> list[str]:
    """The files the setup writes for the project that are there, whichever run wrote them.

    A setup that stopped, at the license inventory for example, and ran again finds them written
    already; they are the project's all the same (BLK-03, SET-01).
    """
    written = [*_skeletons(config), str(DEPENDABOT_PATH)]
    return [rel for rel in written if (root / rel).is_file()]


def _complete_map(root: Path, config: SetupConfig, *, write: bool = True) -> bool:
    """Gives every document of the skeleton its row in the map, whichever run created it.

    A setup that stopped after the skeleton and before the map finds the documents there when it
    runs again; their rows are missing all the same (DOC-03, SET-01). The dry run asks the same
    with `write` off, so that it names the map exactly when the run changes it.
    """
    return _add_to_map(root, list(_skeletons(config)), write=write)


def _add_to_map(root: Path, documents: list[str], *, write: bool = True) -> bool:
    """Adds the missing row of each document of `docs/` to the map, in reading order (DOC-03).

    Returns whether a row was missing; with `write` off, the map stays as it is.
    """
    path = root / MAP_PATH
    if not path.is_file():
        return False
    lines = path.read_text(encoding="utf-8").split("\n")
    rank = {name: index for index, name in enumerate(_MAP_ORDER)}
    added = False
    for rel in documents:
        if not rel.startswith("docs/"):
            continue
        name = rel.removeprefix("docs/")
        name = "adr/" if name == "adr/README.md" else name
        if name not in _MAP_ROWS:
            continue
        rows = [(n, m.group(1)) for n, line in enumerate(lines) if (m := _MAP_ROW.match(line))]
        if not rows or any(target == name for _, target in rows):
            continue
        later = [n for n, target in rows if rank.get(target, len(rank)) > rank[name]]
        at = later[0] if later else rows[-1][0] + 1
        lines.insert(at, f"| [{name}]({name}) | {_MAP_ROWS[name]} |")
        added = True
    if added and write:
        path.write_text("\n".join(lines), encoding="utf-8")
    return added


def _documents_to_translate(root: Path, config: SetupConfig, created: list[str]) -> list[str]:
    """The template's documents still in English only, when other languages are chosen (DOC-06)."""
    if config.doc_languages == ("en",):
        return []
    return sorted(
        str(path.relative_to(root))
        for path in (root / "docs").glob("*.md")
        if str(path.relative_to(root)) not in created
    )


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
        f"- Scope: `{config.scope}` (version after the setup step `{config.resolved_version()}`)\n",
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


def _complete_records(root: Path, *, include_conversion: bool = False) -> list[str]:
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
    if include_conversion:
        conv_dir = records / "conversion"
        (conv_dir / "screens").mkdir(parents=True, exist_ok=True)
        for target_name, template_name in (
            ("inventory.md", "conversion-inventory.md"),
            ("deviation-report.md", "conversion-deviation-report.md"),
        ):
            target = conv_dir / target_name
            source = root / TEMPLATES_DIR / template_name
            if not target.is_file() and source.is_file():
                target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
                created.append(f"records/conversion/{target_name}")
    return created


def _write_project_section(root: Path, created: list[str], git_files: list[str]) -> bool:
    """Writes `[project]` in config/build/blocks.toml for project-owned files (BLK-03, QUA-14)."""
    manifest_file = root / prune.MANIFEST_PATH
    if not manifest_file.is_file():
        return False
    manifest = prune.load_manifest(root)
    other_globs = [
        glob
        for owner_name, globs in prune.manifest_owners(manifest).items()
        if owner_name != "project"
        for glob in globs
    ]
    # The template's starting files for the project (its own registers) stay the project's.
    candidates: set[str] = set(prune.manifest_owners(manifest).get("project", []))
    for name in ("README.md", "SECURITY.md", "CHANGELOG.md"):
        if (root / name).is_file():
            candidates.add(name)
    if (root / "records").is_dir() and any(p.is_file() for p in (root / "records").rglob("*")):
        candidates.add("records/**")
    for rel in created:
        if rel.startswith("records/"):
            continue
        candidates.add("docs/adr/**" if rel.startswith("docs/adr/") else rel)
    candidates.update(git_files)
    project_files = sorted(
        entry
        for entry in candidates
        if entry.endswith("/**")
        or not any(PurePosixPath(entry).full_match(glob) for glob in other_globs)
    )
    if not project_files:
        return False
    base = prune.without_sections(manifest_file.read_text(encoding="utf-8"), {"[project]"})
    block_lines = [
        "[project]",
        "# Files owned by this project, not Aquarium Core (BLK-03, QUA-14): its business modules,",
        "# their tests and frontend folders, project docs, records/ and deploy/.",
        "files = [",
        *(f'    "{entry}",' for entry in project_files),
        "]",
    ]
    manifest_file.write_text(base.rstrip("\n") + "\n\n" + "\n".join(block_lines) + "\n", "utf-8")
    return True


def _record_core_green(root: Path) -> bool:
    """Records the current tree as Aquarium Core's and mutation testing's green state (QUA-14).

    A tested template release ran every test and its whole mutation suite, so the project starts
    from there; `scripts/gates record-core` writes both states.
    """
    if not ((root / ".git").exists() and (root / "scripts" / "gates").is_file()):
        return False
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    subprocess.run(
        ["bash", "scripts/gates", "record-core"],  # noqa: S607 - bash from PATH
        cwd=root,
        env=env,
        check=True,
    )
    return True


_WRITTEN = (
    PYPROJECT_PATH, DOCKERFILE_PATH, TARGETS_PATH, LICENSE_PATH, README_PATH, AGENTS_PATH,
    GATES_PATH, I18N_EN_PATH,
)  # fmt: skip


def _fill_dry_run_report(
    root: Path,
    config: SetupConfig,
    report: SetupReport,
    targets: dict[str, object],
    *,
    regenerate: bool,
) -> SetupReport:
    """Populates `report` for `--dry-run` without writing any file."""
    report.updated_files.extend(str(path) for path in _WRITTEN)
    new_ui = new_ui_languages(root, config)
    report.created_files.extend(str(I18N_DIR / f"{code}.json") for code in new_ui)
    if new_ui:
        # every texts file that stays names the new language in itself (_add_ui_languages)
        report.updated_files += [
            str(path.relative_to(root))
            for path in sorted((root / I18N_DIR).glob("*.json"))
            if path.stem in config.ui_languages
        ]
        report.updated_files += [str(LANGUAGE_LITERAL_PATH), str(SETTINGS_XML_PATH)]
    if new_doc_languages(root, config):
        report.updated_files.append(str(DOC_HEADINGS_PATH))
    if (root / INSTALLATION_PATH).is_file():
        report.updated_files.append(str(INSTALLATION_PATH))
    unused = unused_github_files(config)
    report.removed_files.extend(rel for rel in unused if (root / rel).is_file())
    ci = root / CI_PATH
    if str(CI_PATH) not in report.removed_files and ci.is_file():
        text = ci.read_text(encoding="utf-8")
        if prune.project_ci(text) != text:
            report.updated_files.append(str(CI_PATH))
    if config.git_variant != "local-only" and not (root / DEPENDABOT_PATH).is_file():
        report.created_files.append(str(DEPENDABOT_PATH))
    report.git_files = _keep_in_git(root, config, targets)
    if report.git_files:
        report.updated_files.append(".gitignore")
    report.created_files.extend(
        rel
        for rel in [*_DOC_SKELETONS, "docs/glossary.md"]
        if not (root / rel).is_file()
        and (rel != "SECURITY.md" or config.does_publish())
        and (rel != "docs/glossary.md" or _has_glossary(config))
    )
    if _complete_map(root, config, write=False):
        report.updated_files.append(str(MAP_PATH))
    report.updated_files.append(str(prune.MANIFEST_PATH))
    if regenerate:
        report.updated_files.extend(
            [str(license_tool.NOTICES_PATH), str(license_tool.REFERENCE_PATH)]
        )
    report.updated_files = list(dict.fromkeys(report.updated_files))
    return report


def _inventory_ready(root: Path, *, needed: bool) -> None:
    """Checks that what the license inventory reads is there, before anything changes.

    A setup that stopped at the inventory, for npm packages not installed, would leave a pruned
    tree behind (SET-01, LIC-05).
    """
    if needed:
        license_tool.collect_shipped(root)


def _take_from_prune(report: SetupReport, pruned: prune.PruneReport, *, keep_ci: bool) -> None:
    """The orphans of the prune and the CI it gave a project's concurrency (REL-06), for the report.

    The CI counts only when the setup step keeps it; otherwise it removes the file afterward.
    """
    report.orphans = list(pruned.orphans)
    if keep_ci and CI_PATH.as_posix() in pruned.updated_files:
        report.updated_files.append(str(CI_PATH))


def _keep_the_chosen(root: Path, config: SetupConfig, report: SetupReport, *, relock: bool) -> None:
    """Settles the variant and prunes what the plan does not name (SET-03)."""
    changed = prune.choose_variant(root, _chosen_variant(root, config))
    # The chat package holds the texts of the skills, which may have lost those of other variants.
    if any(name.startswith(f"{prune.SKILLS_DIR}/") for name in changed):
        report.updated_files.extend(chat_package.write_knowledge(root))
    report.updated_files.extend(changed)
    # Read anew: a block the variant does not have is gone already.
    selection = _build_prune_selection(root, config)
    if not selection.is_empty():
        pruned = prune.prune_repository(
            root, selection, dry_run=False, relock=relock, regenerate_docs=False
        )
        _take_from_prune(report, pruned, keep_ci=config.has_ci())


def apply_setup(
    root: Path,
    config: SetupConfig,
    *,
    dry_run: bool = False,
    relock: bool = True,
    regenerate: bool = True,
) -> SetupReport:
    """Applies the M1-S1 setup configuration to the repository at `root`.

    `relock` follows `scripts/prune`: the lock files follow the pruned packages, so the build
    installs what `THIRD_PARTY_NOTICES.md` names (SET-03); only tests turn it off. A dry run
    lists what would change and writes nothing.
    """
    config.validate()
    _inventory_ready(root, needed=regenerate and not dry_run)
    selection = _build_prune_selection(root, config)
    report = SetupReport(
        pruned_blocks=sorted(selection.blocks),
        pruned_languages=sorted(selection.languages),
        pruned_pointers=sorted(selection.pointers),
    )
    targets = tomllib.loads((root / TARGETS_PATH).read_text(encoding="utf-8"))
    _chosen_variant(root, config)  # refuses a plan that names none of several, before any change
    if dry_run:
        return _fill_dry_run_report(root, config, report, targets, regenerate=regenerate)

    _keep_the_chosen(root, config, report, relock=relock)
    _update_pyproject(root, config)
    if relock:
        _relock_python(root)
    _update_dockerfile_labels(root, config)
    report.git_files = _decouple_targets(root, config)
    for write in (
        _write_license, _write_project_readme, _update_agents_md, _set_gates,
        _write_program_description,
    ):  # fmt: skip
        write(root, config)
    report.updated_files.extend(str(path) for path in _WRITTEN)
    added = _wire_languages(root, config, report)
    report.updated_files.extend(_name_the_command(root, config))
    report.updated_files.extend(_write_install_source(root, config))
    removed, unlinked = _remove_unused_github_files(root, config)
    report.removed_files.extend(removed)
    report.updated_files.extend(unlinked)
    report.created_files.extend(_write_dependabot(root, config))
    if report.git_files:
        report.updated_files.append(".gitignore")
    created = _ensure_doc_skeleton(root, config)
    report.created_files.extend(created)
    if _complete_map(root, config):
        report.updated_files.append(str(MAP_PATH))
    report.created_files.extend(
        _complete_records(root, include_conversion=config.start_kind in {"convert", "extend"})
    )

    if regenerate:
        license_tool.generate(root)
        report.updated_files.extend(
            [str(license_tool.NOTICES_PATH), str(license_tool.REFERENCE_PATH)]
        )
    if _write_project_section(root, _project_starts(root, config), report.git_files):
        report.updated_files.append(str(prune.MANIFEST_PATH))
    report.updated_files = list(dict.fromkeys(report.updated_files))
    if not report.orphans:
        report.core_recorded = _record_core_green(root)

    report.next_actions.extend(_next_actions(root, config, report, created, added))
    return report


def _wire_languages(
    root: Path, config: SetupConfig, report: SetupReport
) -> tuple[list[str], list[str]]:
    """Wires the new UI and documentation languages; returns them (UI-15, DOC-06)."""
    new_ui = new_ui_languages(root, config)
    new_docs = new_doc_languages(root, config)
    wired = _add_ui_languages(root, config) + _add_doc_languages(root, config)
    report.created_files.extend(str(I18N_DIR / f"{code}.json") for code in new_ui)
    report.updated_files.extend(
        path
        for path in dict.fromkeys(wired)
        if path not in report.updated_files and Path(path).stem not in new_ui
    )
    return new_ui, new_docs


def _next_actions(
    root: Path,
    config: SetupConfig,
    report: SetupReport,
    created: list[str],
    added: tuple[list[str], list[str]] = ([], []),
) -> list[str]:
    """What the agent still does in M1-S1 after the helper (SET-01).

    `added` holds the UI languages and the documentation languages the setup wired just now.
    """
    new_ui, new_docs = added
    actions = []
    if report.orphans:
        actions.append(
            "Remove the leftovers of what was not chosen before anything else (SET-03): "
            + ", ".join(report.orphans)
        )
    if not config.backup_working_data:
        actions.append(
            "Say in docs/backup.md that the external system backs up the working data (BAK-08)."
        )
    if translate := _documents_to_translate(root, config, created):
        actions.append(
            f"Bring {len(translate)} documents into the form of the documentation languages "
            f"(DOC-06): {', '.join(translate)}."
        )
    actions += [
        f"Translate config/frontend/i18n/{code}.json, a copy of the English texts, into "
        f"{language_name(code)} in the step of the plan that does it (UI-15, PLN-05); then "
        "scripts/generate_docs.py. Faker's locale (frontend/src/workbench/demo.ts) and a zxcvbn "
        "dictionary (frontend/src/components/password.ts) are optional (aquarium-frontend, "
        "guide-languages.md)."
        for code in new_ui
    ]
    actions += [
        f"Write the headings of [{code}] in {DOC_HEADINGS_PATH} in {language_name(code)}, then "
        "the documents' parts in it (DOC-06)."
        for code in new_docs
    ]
    shipped = [path for path in _texts_to_translate(root) if Path(path).stem not in new_ui]
    if texts := shipped:
        actions.append(
            f"Translate program.description, the one-line description, in {', '.join(texts)} "
            "(SET-10)."
        )
    actions += [
        "Draw the program name as ASCII art in src/app/banner.txt (SET-10).",
        "Write the skeleton's documents and deploy/<target>/ for the targets (SET-06, SET-11).",
        "Run scripts/generate_docs.py and scripts/gates verify before committing M1-S1 (SET-13).",
    ]
    if report.git_files:
        actions.append(
            "Commit the archived files kept in Git with the setup (SET-07): "
            + ", ".join(report.git_files)
        )
    if config.git_variant == "github":
        actions.append(
            "With the user's permission: scripts/mirror_images --confirm and "
            "scripts/update_toolchain upload --confirm (SET-07, SET-08)."
        )
    else:
        actions.append(
            'The images live as files ([toolchain] images = "local"): scripts/setup apply keeps '
            "them on the host with scripts/mirror_images --save, once per image and architecture "
            "in toolchain/images/; run it yourself if apply ran inside the dev container, and "
            "again after a new base image or uv (SET-08). At the upload of local first, "
            "scripts/mirror_images --confirm moves them to the project's registry (FIN-10)."
        )
    if config.start_kind in {"convert", "extend"}:
        actions.append(
            "Complete records/conversion/ inventory and deviation report before coding (CNV-06)."
        )
    return actions


def _plan_architectures(value: str) -> tuple[str, ...]:
    """x86-64, ARM64 or both from a free-text answer (PLN-02); empty when it names neither."""
    low = value.lower()
    if re.search(r"\bboth\b|\bbeide", low):
        return ("x86_64", "aarch64")
    found = []
    if re.search(r"x86|amd64|intel", low):
        found.append("x86_64")
    if re.search(r"arm64|aarch64", low):
        found.append("aarch64")
    return tuple(found)


_CODE_LIST = re.compile(r"[a-z]{2,3}(?:-[a-z]{2,4})?(?:\s*[,;/]\s*[a-z]{2,3}(?:-[a-z]{2,4})?)*")


def _plan_languages(value: str) -> tuple[str, ...]:
    """The languages a free-text answer names, English first, then in their order (PLN-05).

    A bare list of codes (`en, fr`) is read as codes. Otherwise the codes in backticks
    (`` `fr` ``) that name a language, the names of the languages outside them, in English, in
    themselves or in German, and `en`/`de` as words, all in the order they stand. Empty when it
    names none.
    """
    low = value.lower().strip()
    if _CODE_LIST.fullmatch(low):
        codes = re.findall(r"[a-z]{2,3}(?:-[a-z]{2,4})?", low)
    else:
        found: list[tuple[int, str]] = [
            (match.start(), match[1])
            for match in re.finditer(r"`([a-z]{2,3}(?:-[a-z]{2,4})?)`", low)
            if known_language(match[1])
        ]
        taken = re.sub(r"`[^`]*`", lambda quoted: " " * len(quoted[0]), low)
        for name, code in sorted(_language_names().items(), key=lambda item: -len(item[0])):
            for match in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", taken):
                found.append((match.start(), code))
                taken = taken[: match.start()] + " " * len(name) + taken[match.end() :]
        for code in ("en", "de"):
            found += [(match.start(), code) for match in re.finditer(rf"\b{code}\b", taken)]
        codes = [code for _, code in sorted(found)]
    unique = list(dict.fromkeys(codes))
    if "en" in unique:
        unique.remove("en")
        unique.insert(0, "en")
    return tuple(unique)


def _plan_language(value: str) -> tuple[str, ...]:
    """The working language: the one language the answer names (PLN-02); empty for none or more."""
    languages = _plan_languages(value)
    return languages if len(languages) == 1 else ()


def _plan_license(value: str) -> str:
    """The SPDX identifier the answer names, or the answer itself when it names none (LIC-01).

    An identifier with a version (`GPL-2.0-only`, `BSD-3-Clause`) or `LicenseRef-` is taken as it
    is; only words such as "Apache" or "proprietary" are mapped.
    """
    cleaned = value.strip("` ")
    exact = _SPDX_ID.fullmatch(cleaned) and (
        re.search(r"\d", cleaned) or cleaned.startswith("LicenseRef-")
    )
    if cleaned in LICENSE_CHOICES or exact:
        return cleaned
    for pattern, spdx in _LICENSE_WORDS:
        if re.search(pattern, cleaned):
            return spdx
    return cleaned


def _plan_git(value: str) -> tuple[str, str]:
    """The Git variant and the GitHub repository URL from the answer to `permissions` (GIT-09)."""
    low = value.lower()
    if re.search(r"local first|lokal zuerst|zuerst lokal", low):
        variant = "local-first"
    elif re.search(r"local only|nur lokal|lokal only", low):
        variant = "local-only"
    else:
        variant = "github" if "github" in low else ""
    url = next(iter(_ANY_URL.findall(value)), "").rstrip(".,;)`")
    return variant, url


def _choose[T](flag: str | None, plan: str, parse: Callable[[str], T], what: str) -> T:
    """The flag's value, else the plan's answer parsed; a value it cannot read is an error."""
    if flag is not None:
        if not (value := parse(flag)):
            option = what.replace("_", "-")
            raise ValueError(f"--{option} {flag!r} names no known value, or not the one asked for")
        return value
    if not _is_answered(plan):
        raise ValueError(f"{what}: give the flag or answer it in --from-plan")
    value = parse(plan)
    if not value:
        raise ValueError(f"{what}: the plan's answer {plan!r} names no known value; give the flag")
    return value


def _scope(raw: str) -> str:
    """The scope key from a flag or the plan's answer in any working language (PLN-19).

    An answer that names no scope, or more than one, stays as written, and `validate` refuses it.
    """
    low = raw.strip().lower()
    found = {key for key, words in _SCOPE_WORDS if re.search(words, low)}
    return found.pop() if len(found) == 1 else low


def _start_kind(raw: str) -> str:
    """New, convert or extend from a flag or a free-text answer (PLN-02)."""
    low = raw.strip().lower()
    if re.search(r"extend|erweiter", low):
        return "extend"
    if re.search(r"convert|umbau|umwandl", low):
        return "convert"
    if re.search(r"\bnew\b|\bneu", low):
        return "new"
    raise ValueError(f"start_kind {raw!r} is neither new, convert nor extend (PLN-02)")


def _plan_publishes(value: str) -> bool | None:
    """Whether `permissions` explicitly turns publishing on or off (REL-07, REL-11)."""
    low = value.lower()
    if re.search(
        r"no publish|not publish|publishing\s*[:=]?\s*no|releases?\s*[:=]?\s*no"
        r"|keine veröffentlichung|nicht veröffentlich",
        low,
    ):
        return False
    if re.search(
        r"publish\w*\s*[:=]?\s*yes|releases?\s*[:=]?\s*yes|veröffentlichung\s*[:=]?\s*ja", low
    ):
        return True
    return None


def _git_choice(args: argparse.Namespace, plan: dict[str, str]) -> tuple[str, str]:
    """The Git variant and repository URL: the flags first, then `permissions` (GIT-09)."""
    variant, plan_url = _plan_git(plan.get("permissions", ""))
    if args.local_only:
        variant = "local-only"
    elif args.local_first:
        variant = "local-first"
    elif args.repository or args.decouple_repo:
        variant = variant if variant in ("local-first", "github") else "github"
    if not variant:
        raise ValueError(
            "the Git variant is unknown: --local-only, --local-first or --repository, or "
            "`permissions` in --from-plan (GIT-09)"
        )
    return variant, args.repository or ("" if variant == "local-only" else plan_url)


def _kept_blocks(
    args: argparse.Namespace, plan: dict[str, str], plan_blocks: set[str]
) -> frozenset[str]:
    """The kept blocks: the plan's table, an asked block by its item's answer, flags win."""
    kept = set(plan_blocks) | set(args.keep_block or ())
    for item, block in ITEM_BLOCKS.items():
        flag: str | None = getattr(args, block.replace("-", "_"), None)
        answer = yes_no(flag) if flag is not None else yes_no(plan.get(item, ""))
        if answer is True:
            kept.add(block)
        elif answer is False:
            kept.discard(block)
    for block in ("backup-encryption", "external-db"):
        flag = getattr(args, block.replace("-", "_"), None)
        if flag is not None:
            (kept.add if yes_no(flag) else kept.discard)(block)
    return frozenset(kept)


def _config_from_args(args: argparse.Namespace, root: Path = ROOT) -> SetupConfig:
    """Builds a `SetupConfig` from CLI flags, the missing ones read from `records/plan.md`.

    Every choice comes from a flag or from the plan; nothing falls back to a default without a
    word. Flags win over the plan; an asked block's flag must agree with the plan's block table.
    """
    plan: dict[str, str] = {}
    plan_blocks: set[str] = set()
    if args.from_plan is not None:
        plan, plan_blocks = parse_plan_answers(args.from_plan, root)
        if conflicts := _block_conflicts(plan, plan_blocks):
            raise ValueError("; ".join(conflicts))

    name = args.name or plan.get("program_name", "").strip("` ")
    if not name:
        raise ValueError("--name is required (or `program_name` in --from-plan)")
    description = args.description or ""
    if not description:
        raise ValueError("--description is required: the one-line description (DOC-08)")
    working = _choose(
        args.working_language, plan.get("working_language", ""), _plan_language, "working_language"
    )
    scope = _scope(args.scope or plan.get("scope", ""))
    start_kind = _start_kind(args.start_kind or plan.get("start_kind", ""))
    architectures = _choose(
        args.architecture and " ".join(ARCH_CHOICES[args.architecture]),
        plan.get("architecture", ""),
        _plan_architectures,
        "architecture",
    )
    doc_languages = _choose(
        args.doc_languages, plan.get("doc_languages", ""), _plan_languages, "doc_languages"
    )
    ui_languages = _choose(
        args.ui_languages, plan.get("ui_languages", ""), _plan_languages, "ui_languages"
    )
    license_id = _choose(args.license, plan.get("license", ""), _plan_license, "license")
    git_variant, repository = _git_choice(args, plan)
    ai_raw = args.ai_tools if args.ai_tools is not None else plan.get("ai_tools", "")
    ai_tools = tuple(
        part.strip().lower()
        for part in re.split(r"[,;\s]+", ai_raw)
        if part.strip() and part.strip().lower() not in {"none", "keine", "-"}
    )
    kept = _kept_blocks(args, plan, plan_blocks)
    if foreign := _foreign_blocks(root, args.variant or plan.get("variant", ""), kept):
        raise ValueError("; ".join(foreign))
    if args.backup_working_data is None:
        raise ValueError(
            "--backup-working-data yes|no is required: the plan's answer to `backup` (BAK-08)"
        )
    publishes = (
        yes_no(args.publish)
        if args.publish is not None
        else _plan_publishes(plan.get("permissions", ""))
    )
    ci = _ci_choice(args.ci, plan.get("ci", "")) if git_variant != "local-only" else False
    package = args.package or _plan_package(plan.get("testing", "")) or "standard"
    return SetupConfig(
        name=name,
        description=description,
        owner=args.owner or "",
        scope=scope,
        version=args.version or "",
        start_kind=start_kind,
        working_language=working[0],
        license=license_id,
        license_file=args.license_file or "",
        year=args.year,
        repository=repository,
        decouple_repo=args.decouple_repo or "",
        git_variant=git_variant,
        architectures=architectures,
        doc_languages=doc_languages,
        ui_languages=ui_languages,
        ai_tools=ai_tools,
        keep_blocks=kept,
        working_data=args.working_data or plan.get("working_data", ""),
        backup_working_data=bool(yes_no(args.backup_working_data)),
        publishes=publishes,
        ci=ci,
        package=package,
        variant=_plan_variant(args.variant or plan.get("variant", ""), root),
    )


def _plan_variant(value: str, root: Path) -> str:
    """The variant an answer names, in any working language; "" without one."""
    known = {*prune.variant_names(prune.load_manifest(root)), prune.project_variant(root)}
    found = known.intersection(re.findall(r"[a-z]+", value.lower()))
    return found.pop() if len(found) == 1 else value.strip()


def _ci_choice(flag: str | None, plan: str) -> bool:
    """Whether a project on GitHub uses the GitHub CI: the flag, else `ci` in the plan (REL-06)."""
    answer = yes_no(flag if flag is not None else plan)
    if answer is None:
        raise ValueError(
            "ci: whether the project uses the GitHub CI is unknown; give --ci yes|no or answer "
            "`ci` in --from-plan (REL-06)"
        )
    return answer


# How the plan names the packages, in English and German (`Testpaket`, or its second half alone).
_PACKAGE_WORDS = {"leicht": "light", "schwer": "heavy", "vollständig": "complete"}
_PLAN_PACKAGE = re.compile(
    r"pa(?:cka|k)(?:ge|et)\W+(light|standard|heavy|complete|leicht|schwer|vollständig)\b"
)


def _plan_package(value: str) -> str:
    """The test package in the plan's answer to `testing` (QUA-14); "" without one."""
    match = _PLAN_PACKAGE.search(value.lower())
    return _PACKAGE_WORDS.get(match.group(1), match.group(1)) if match else ""


def _add_apply_arguments(parser: argparse.ArgumentParser) -> None:
    """Registers CLI arguments for `setup apply`."""
    parser.add_argument("--from-plan", type=Path, default=None, help="read answers from plan.md")
    parser.add_argument("--name", default=None, help="program name (SET-10)")
    parser.add_argument("--description", default=None, help="one-line description (DOC-08)")
    parser.add_argument("--owner", default=None, help="copyright owner name (SET-09)")
    parser.add_argument("--year", type=int, default=datetime.date.today().year, help="license year")
    parser.add_argument("--license", default=None, help="SPDX identifier (LIC-01)")
    parser.add_argument(
        "--license-file", default=None, help="full text of another license, in inbox/ (SET-09)"
    )
    parser.add_argument("--scope", choices=sorted(SCOPES), default=None, help="PLN-19")
    parser.add_argument(
        "--version", default=None, help="the version to keep instead of 0.0.0 (a conversion)"
    )
    parser.add_argument("--start-kind", choices=START_KINDS, default=None, help="PLN-02")
    parser.add_argument(
        "--working-language",
        default=None,
        help="the language of the conversation, e.g. en (PLN-02)",
    )
    parser.add_argument("--repository", default=None, help="project repository URL")
    parser.add_argument("--decouple-repo", default=None, help="GitHub owner/repo for decoupling")
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--local-only", action="store_true", help="Git variant local only")
    variant.add_argument("--local-first", action="store_true", help="local first, then GitHub")
    parser.add_argument("--architecture", choices=sorted(ARCH_CHOICES), default=None)
    parser.add_argument(
        "--doc-languages", default=None, help="languages of the documents, e.g. en,de (DOC-06)"
    )
    parser.add_argument(
        "--ui-languages",
        default=None,
        help="languages of the interface, en first, e.g. en,de (UI-15)",
    )
    parser.add_argument(
        "--variant", default=None, help="the variant of the family, e.g. reef (SET-01)"
    )
    parser.add_argument("--ai-tools", default=None, help="comma-separated AI tools to keep")
    for block in ASKED_BLOCKS:
        parser.add_argument(f"--{block}", choices=("yes", "no"), default=None)
    parser.add_argument("--keep-block", action="append", default=[], help="keep a by-need block")
    parser.add_argument("--working-data", default=None, help="summary of working data location")
    parser.add_argument("--backup-working-data", choices=("yes", "no"), default=None)
    parser.add_argument(
        "--ci", choices=("yes", "no"), default=None, help="project uses the GitHub CI (REL-06)"
    )
    parser.add_argument(
        "--package", choices=PACKAGES, default=None, help="test package, else standard (QUA-14)"
    )
    parser.add_argument(
        "--publish", choices=("yes", "no"), default=None, help="project publishes releases (REL-11)"
    )
    parser.add_argument("--dry-run", action="store_true", help="show changes without writing")
    parser.add_argument(
        "--no-relock", action="store_true", help="leave uv.lock and package-lock.json (tests only)"
    )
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
            config = _config_from_args(args, root)
            report = apply_setup(
                root,
                config,
                dry_run=args.dry_run,
                relock=not args.no_relock,
                regenerate=not args.no_regenerate,
            )
        except (ValueError, RuntimeError, OSError) as error:
            sys.stderr.write(f"setup: {error}\n")
            return 2
        except subprocess.CalledProcessError as error:
            command = " ".join(map(str, error.cmd))
            sys.stderr.write(f"setup: {command} failed with exit code {error.returncode}\n")
            return 2
        mode = "dry-run" if args.dry_run else "applied"
        core_state = (
            "would record (.git/aquarium/core-green and mutation-green, QUA-14)"
            if args.dry_run
            else "recorded (.git/aquarium/core-green and mutation-green, QUA-14)"
            if report.core_recorded
            else "not recorded (no Git repository or leftovers remain)"
        )
        lines = [
            f"setup ({mode}): {config.name} {config.resolved_version()} ({config.license})",
            f"  pruned blocks: {', '.join(report.pruned_blocks) or 'none'}",
            f"  pruned languages: {', '.join(report.pruned_languages) or 'none'}",
            f"  pruned pointers: {', '.join(report.pruned_pointers) or 'none'}",
            f"  {'would update' if args.dry_run else 'updated'}: {', '.join(report.updated_files)}",
            f"  {'would create' if args.dry_run else 'created'}: "
            f"{', '.join(report.created_files) or 'nothing'}",
            f"  {'would remove' if args.dry_run else 'removed'}: "
            f"{', '.join(report.removed_files) or 'nothing'}",
            f"  archived files in Git: {', '.join(report.git_files) or 'none'}",
            f"  Aquarium Core state: {core_state}",
        ]
        lines += [f"  leftover: {orphan}" for orphan in report.orphans]
        lines += [f"  next: {step}" for step in report.next_actions]
        sys.stdout.write("\n".join(lines) + "\n")
        return 1 if report.orphans else 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
