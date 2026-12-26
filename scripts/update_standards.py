#!/usr/bin/env python3
"""Check for and apply Aquarium standards updates (REL-12, REL-13).

Commands:
- `check`: read-only check against the template repository's releases on GitHub (default command).
  Skips cleanly when `update_check = false` or when offline; skips a declined version until a newer
  version exists. It offers the version that follows the project's own: none is skipped.
- `apply`: fetches the next template version (read-only) and replaces only template-owned files:
  the Aquarium skills `.agents/skills/aquarium-*/**`, pointer files of active AI tools,
  template-owned blocks of `AGENTS.md` and `chat/**` (when present); a skill the template dropped
  goes. Respects pruned building blocks (their skills and those skills' pointers too), languages
  and unused AI tool pointers and never restores them or touches project code.
- `code --target <folder>`: lays out the code of Aquarium Core before and after the update as this
  project has it: its variant, without the building blocks, languages and tools it left out. The
  folder is a Git repository with the commits `before` and `after`, so that the project takes what
  changed with `git fetch <folder>` and `git cherry-pick --no-commit FETCH_HEAD`, a three-way merge
  that keeps the project's own changes. It changes nothing in the project itself.
- `decline <version> ...`: records versions in `[standards].declined` of `config/build/targets.toml`
  so it is not offered again.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path, PurePosixPath

# Any (QUA-02): the releases' JSON and the manifests as they are read.
from typing import Any

import prune

ROOT = Path(__file__).resolve().parents[1]
TARGETS_PATH = Path("config/build/targets.toml")
AGENTS_PATH = Path("AGENTS.md")
SKILLS_DIR = Path(".agents/skills")
# Every template-owned skill is a folder `aquarium-<area>` (PRI-06).
SKILL_PREFIX = "aquarium-"
CHAT_DIR = Path("chat")
CHANGELOG_PATH = Path("CHANGELOG.md")
GITHUB_API = "https://api.github.com/repos"

_SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")
_GITHUB_SLUG = re.compile(r"github\.com[:/]([^/\s]+/[^/\s.]+?)(?:\.git)?/?$")
_PLAIN_SLUG = re.compile(r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)$")
_AGENTS_BLOCK = re.compile(
    r"(<!-- aquarium:begin ([\w-]+) v[^\s>]+ -->\n.*?<!-- aquarium:end \2 -->)",
    re.DOTALL,
)
_BUILT_WITH = re.compile(
    r"^(- Built with: Aquarium v)([^\s(]+)"
    r"( \(see `\[standards\]` in `config/build/targets\.toml`\))$",
    re.MULTILINE,
)
_MAX_INLINE_LIST = 96
# Whom a step of `### Code changes` concerns: `1. [all] …`, `2. [Reef] …`, `3. [Cove, Atoll] …`.
STEP_FOR = re.compile(r"\d+\. \[([A-Za-z]+(?:, [A-Za-z]+)*)\] ")
# What the project's own commands write after an update; two versions of it only make conflicts.
_WRITTEN_ANEW = (*prune.GENERATED_LATER, "THIRD_PARTY_NOTICES.md", "reference/seed/reference.*")
_SUMMARY_LINES = 12
# Tool settings go and come with their tool in setup/prune, yet stay project-editable afterward so
# standards updates never overwrite a project's own permissions or hooks (SET-05).
_PROJECT_EDITABLE_POINTER_FILES = frozenset({".claude/settings.json", ".gemini/settings.json"})


@dataclass(frozen=True, slots=True)
class SemVer:
    """Semantic version X.Y.Z with optional pre-release suffix (REL-08, REL-12)."""

    major: int
    minor: int
    patch: int
    prerelease: str = ""

    def __str__(self) -> str:
        """Returns canonical version without a leading `v`."""
        base = f"{self.major}.{self.minor}.{self.patch}"
        return f"{base}-{self.prerelease}" if self.prerelease else base

    @property
    def tag(self) -> str:
        """Returns the Git tag name `vX.Y.Z`."""
        return f"v{self}"

    def _key(self) -> tuple[int, int, int, int, tuple[tuple[int, int | str], ...]]:
        if not self.prerelease:
            return (self.major, self.minor, self.patch, 1, ())
        parts = tuple(
            (0, int(part)) if part.isdigit() else (1, part) for part in self.prerelease.split(".")
        )
        return (self.major, self.minor, self.patch, 0, parts)

    def __lt__(self, other: object) -> bool:
        """Compares two semantic versions for strict ordering."""
        if not isinstance(other, SemVer):
            return NotImplemented
        return self._key() < other._key()

    def __le__(self, other: object) -> bool:
        """Compares two semantic versions for less-than-or-equal."""
        if not isinstance(other, SemVer):
            return NotImplemented
        return self._key() <= other._key()

    def __gt__(self, other: object) -> bool:
        """Compares two semantic versions for greater-than."""
        if not isinstance(other, SemVer):
            return NotImplemented
        return self._key() > other._key()

    def __ge__(self, other: object) -> bool:
        """Compares two semantic versions for greater-than-or-equal."""
        if not isinstance(other, SemVer):
            return NotImplemented
        return self._key() >= other._key()


def parse_version(raw: str) -> SemVer:
    """Parses a SemVer string (with or without leading `v`).

    Raises:
        ValueError: When `raw` is not a valid SemVer string.
    """
    match = _SEMVER.fullmatch(raw.strip())
    if match is None:
        raise ValueError(f"invalid semantic version: {raw!r}")
    major, minor, patch, pre = match.groups()
    return SemVer(int(major), int(minor), int(patch), pre or "")


def classify_change(current: SemVer, target: SemVer) -> str:
    """Classifies the SemVer jump from `current` to `target` (REL-12)."""
    if target < current:
        return "downgrade"
    if target == current:
        return "same"
    if target.major > current.major:
        return "major"
    if target.minor > current.minor:
        return "minor"
    return "patch"


@dataclass(frozen=True, slots=True)
class StandardsConfig:
    """The `[standards]` section of `config/build/targets.toml` (REL-12, REL-13)."""

    version: SemVer
    repository: str
    license: str
    copyright: str
    update_check: bool
    declined: tuple[SemVer, ...]


@dataclass(frozen=True, slots=True)
class ReleaseInfo:
    """Metadata of one published standards release on GitHub."""

    version: SemVer
    tag: str
    url: str
    body: str
    prerelease: bool


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Outcome of a read-only standards update check (REL-13)."""

    status: str
    current: SemVer
    latest: SemVer | None = None
    kind: str = ""
    releases: tuple[ReleaseInfo, ...] = ()
    detail: str = ""
    undeclined: tuple[SemVer, ...] = ()  # the newer versions a "no" declines


@dataclass(slots=True)
class UpdateReport:
    """Summary of what `update_standards apply` changed or would change (REL-12)."""

    old_version: SemVer
    new_version: SemVer
    kind: str
    updated_files: list[str] = field(default_factory=list)
    added_files: list[str] = field(default_factory=list)
    removed_files: list[str] = field(default_factory=list)
    skipped_pointers: list[str] = field(default_factory=list)
    new_agents_blocks: list[str] = field(default_factory=list)
    # Template-owned files that are links in the project or the source; never written through.
    links: list[str] = field(default_factory=list)
    migration_notes: str = ""


def load_standards(root: Path) -> StandardsConfig:
    """Loads `[standards]` from `config/build/targets.toml`."""
    path = root / TARGETS_PATH
    if not path.is_file():
        raise ValueError(f"missing {TARGETS_PATH}")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    section = data.get("standards")
    if not isinstance(section, dict) or not section.get("version") or not section.get("repository"):
        raise ValueError(f"[standards] needs version and repository in {TARGETS_PATH}")
    declined = tuple(
        sorted(parse_version(str(item)) for item in section.get("declined", []) if str(item))
    )
    return StandardsConfig(
        version=parse_version(str(section["version"])),
        repository=str(section["repository"]).strip(),
        license=str(section.get("license", "")).strip(),
        copyright=str(section.get("copyright", "")).strip(),
        update_check=bool(section.get("update_check", True)),
        declined=declined,
    )


def repo_slug(repository: str) -> str:
    """Extracts `owner/repo` from a GitHub URL or slug."""
    cleaned = repository.strip().rstrip("/")
    if match := _GITHUB_SLUG.search(cleaned):
        return match.group(1)
    if match := _PLAIN_SLUG.fullmatch(cleaned):
        return match.group(1)
    raise ValueError(f"cannot extract owner/repo from repository: {repository!r}")


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # noqa: PLC0415 - optional outside the dev container
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def fetch_releases(
    repository: str, *, api_base: str = GITHUB_API, timeout: float = 10.0
) -> list[ReleaseInfo]:
    """Reads non-draft SemVer releases from GitHub's REST API (read-only, REL-13)."""
    slug = repo_slug(repository)
    url = f"{api_base.rstrip('/')}/{slug}/releases?per_page=100"
    if not url.startswith("https://"):
        raise ValueError(f"refusing non-https URL: {url}")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "aquarium-update-standards",
    }
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)  # noqa: S310 - validated https URL
    context = _ssl_context()
    with urllib.request.urlopen(request, timeout=timeout, context=context) as response:  # noqa: S310 - the https address of the template's releases
        payload: Any = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list):
        raise ValueError("unexpected response from GitHub releases API")
    return _parse_release_list(payload)


def _parse_release_list(payload: list[Any]) -> list[ReleaseInfo]:
    releases: list[ReleaseInfo] = []
    for item in payload:
        if not isinstance(item, dict) or item.get("draft"):
            continue
        tag = str(item.get("tag_name", "")).strip()
        if not tag.startswith("v"):
            continue
        try:
            ver = parse_version(tag)
        except ValueError:
            continue
        releases.append(
            ReleaseInfo(
                version=ver,
                tag=tag,
                url=str(item.get("html_url", "")),
                body=str(item.get("body", "") or "").strip(),
                prerelease=bool(item.get("prerelease") or ver.prerelease),
            )
        )
    releases.sort(key=lambda rel: rel.version)
    return releases


def check_updates(
    root: Path,
    *,
    include_prerelease: bool = False,
    force: bool = False,
    fetcher: Callable[[str], list[ReleaseInfo]] | None = None,
) -> CheckResult:
    """Checks whether a newer non-declined Aquarium standards release exists (REL-13)."""
    config = load_standards(root)
    if not config.update_check and not force:
        return CheckResult(
            status="disabled",
            current=config.version,
            detail="update_check = false in config/build/targets.toml",
        )
    load_releases = fetcher or fetch_releases
    try:
        all_releases = load_releases(config.repository)
    except urllib.error.HTTPError as exc:
        exc.close()
        reason = (
            "the repository is private or does not exist; a private one needs GH_TOKEN with "
            "read access, or, with gh signed in on the host, the newest release reads: "
            f"gh release view -R {config.repository} --json tagName"
            if exc.code in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND)
            else exc.reason
        )
        return CheckResult(
            status="offline",
            current=config.version,
            detail=f"{config.repository} answered HTTP {exc.code}: {reason}",
        )
    except (urllib.error.URLError, OSError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        return CheckResult(
            status="offline",
            current=config.version,
            detail=f"cannot reach {config.repository}: {exc}",
        )
    newer = sorted(
        (
            rel
            for rel in all_releases
            if rel.version > config.version and (include_prerelease or not rel.prerelease)
        ),
        key=lambda rel: rel.version,
    )
    if not newer:
        return CheckResult(status="current", current=config.version)
    # A decline holds until a newer version is out (REL-13); then the way there leads through it.
    if all(rel.version in config.declined for rel in newer):
        latest = newer[-1].version
        return CheckResult(
            status="declined",
            current=config.version,
            latest=latest,
            kind=classify_change(config.version, latest),
        )
    # One version after the other (REL-12); a candidate only while its release is not out.
    following = next((rel for rel in newer if not rel.prerelease), newer[-1])
    later = [str(rel.version) for rel in newer if rel.version > following.version]
    return CheckResult(
        status="update_available",
        current=config.version,
        latest=following.version,
        kind=classify_change(config.version, following.version),
        releases=(following,),
        detail=f"then one after the other: {', '.join(later)}" if later else "",
        undeclined=tuple(rel.version for rel in newer if rel.version not in config.declined),
    )


def _replace_toml_string(text: str, section: str, key: str, value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    target_header = f"[{section}]"
    key_re = re.compile(rf"^({re.escape(key)}\s*=\s*)\"[^\"]*\"(.*)$")
    inside = False
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("["):
            inside = stripped == target_header
        if inside and (match := key_re.match(line.rstrip("\n"))):
            ending = "\n" if line.endswith("\n") else ""
            out.append(f'{match.group(1)}"{escaped}"{match.group(2)}{ending}')
            continue
        out.append(line)
    return "".join(out)


def _replace_toml_list(text: str, section: str, key: str, values: list[str]) -> str:
    formatted = ", ".join(f'"{v}"' for v in values)
    replacement = f"{key} = [{formatted}]\n"
    if len(replacement) > _MAX_INLINE_LIST:
        inner = "".join(f'    "{v}",\n' for v in values)
        replacement = f"{key} = [\n{inner}]\n"
    target_header = f"[{section}]"
    inside = False
    skipping = False
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if skipping:
            if "]" in stripped:
                skipping = False
            continue
        if stripped.startswith("["):
            inside = stripped == target_header
        if inside and re.match(rf"^{re.escape(key)}\s*=\s*\[", stripped):
            out.append(replacement)
            if "]" not in stripped:
                skipping = True
            continue
        out.append(line)
    return "".join(out)


def decline_version(root: Path, *raw_versions: str) -> list[str]:
    """Records the versions in `[standards].declined` of `targets.toml` (REL-13)."""
    versions = {parse_version(raw) for raw in raw_versions}
    config = load_standards(root)
    declined = sorted({*config.declined, *versions})
    values = [str(item) for item in declined]
    path = root / TARGETS_PATH
    text = path.read_text(encoding="utf-8")
    if "declined" not in tomllib.loads(text)["standards"]:
        # No list yet: it goes at the end of [standards], before the next section.
        text = re.sub(
            r"(?ms)(^\[standards\]\n.*?)(\n*)(?=^\[|\Z)",
            lambda match: f"{match.group(1).rstrip()}\ndeclined = []\n" + (match.group(2) or ""),
            text,
            count=1,
        )
    updated = _replace_toml_list(text, "standards", "declined", values)
    if updated == path.read_text(encoding="utf-8"):
        if versions <= set(config.declined):
            return values
        raise ValueError(f"could not record the versions in [standards] of {TARGETS_PATH}")
    path.write_text(updated, encoding="utf-8")
    return values


def skill_dirs(root: Path) -> list[Path]:
    """Returns the template-owned skill folders below `root`, relative to it, sorted by name."""
    base = root / SKILLS_DIR
    if not base.is_dir():
        return []
    return sorted(
        SKILLS_DIR / path.name
        for path in base.iterdir()
        if path.is_dir() and path.name.startswith(SKILL_PREFIX)
    )


def verify_all_skill_checksums(root: Path) -> list[str]:
    """Checks the `SHA256SUMS` of every Aquarium skill below `root` (PRI-06)."""
    dirs = skill_dirs(root)
    if not dirs:
        return [f"no Aquarium skills in {SKILLS_DIR}"]
    return [
        f"{rel.name}: {problem}" for rel in dirs for problem in verify_skill_checksums(root / rel)
    ]


def verify_skill_checksums(skill_dir: Path) -> list[str]:
    """Checks the skill's `SHA256SUMS` against every file in `skill_dir` (PRI-06)."""
    sums_file = skill_dir / "SHA256SUMS"
    if not sums_file.is_file():
        return [f"missing {sums_file.name} in {skill_dir}"]
    listed: dict[str, str] = {}
    for line in sums_file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split("  ", 1)
        if len(parts) != 2:  # noqa: PLR2004 - a checksum and a name
            return [f"malformed SHA256SUMS line: {line!r}"]
        listed[parts[1]] = parts[0]
    present = {
        path.relative_to(skill_dir).as_posix()
        for path in skill_dir.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    problems: list[str] = []
    if missing := sorted(listed.keys() - present):
        problems.append(f"missing skill file(s): {', '.join(missing)}")
    if extra := sorted(present - listed.keys()):
        problems.append(f"unlisted skill file(s): {', '.join(extra)}")
    for name, digest in sorted(listed.items()):
        path = skill_dir / name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            problems.append(f"checksum mismatch: {name}")
    return problems


def _fetch_template_tag(repository: str, version: SemVer, dest: Path) -> Path:
    url = repository if "://" in repository else f"https://github.com/{repository}.git"
    done = subprocess.run(  # noqa: S603 - fixed read-only git clone of template tag
        ["git", "clone", "--quiet", "--depth", "1", "--branch", version.tag, url, str(dest)],  # noqa: S607 - git from PATH
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError(
            f"cannot fetch template tag {version.tag} from {url}: "
            f"{done.stderr.strip() or 'clone failed'}\n"
            f"Provide a local template checkout with --from <path>."
        )
    return dest


def _pruned_markers(
    project_manifest: dict[str, Any], template_manifest: dict[str, Any]
) -> tuple[set[tuple[str, str]], list[str], list[str]]:
    """Returns `(removed_markers, active_pointers, skipped_pointers)`."""
    pruned_blocks = set(template_manifest.get("block", {})) - set(project_manifest.get("block", {}))
    pruned_langs = set(template_manifest.get("language", {})) - set(
        project_manifest.get("language", {})
    )
    tpl_pointers = set(template_manifest.get("pointer", {}))
    proj_pointers = set(project_manifest.get("pointer", {}))
    pruned_pointers = tpl_pointers - proj_pointers
    active_pointers = sorted(proj_pointers & tpl_pointers)
    markers = (
        {("block", name) for name in pruned_blocks}
        | {("language", name) for name in pruned_langs}
        | {("pointer", name) for name in pruned_pointers}
    )
    # The setup removed what speaks only about the template; an update keeps it away (SET-04).
    if "template_only" in template_manifest and "template_only" not in project_manifest:
        markers.add(prune.TEMPLATE_MARKER)
    return markers, active_pointers, sorted(pruned_pointers)


def _sync_tree(  # noqa: PLR0913 - mirrors one template-owned subtree cleanly
    root: Path,
    template: Path,
    rel_dir: Path,
    report: UpdateReport,
    *,
    dry_run: bool,
    removed_markers: set[tuple[str, str]],
) -> None:
    """Mirrors `template / rel_dir` into `root / rel_dir`, stripping `removed_markers` if given."""
    src_dir = template / rel_dir
    if not src_dir.is_dir():
        return
    dst_dir = root / rel_dir
    src_files = {
        path.relative_to(template).as_posix()
        for path in src_dir.rglob("*")
        if path.is_file() and not path.is_symlink()
    }
    dst_files = (
        {path.relative_to(root).as_posix() for path in dst_dir.rglob("*") if path.is_file()}
        if dst_dir.is_dir()
        else set()
    )
    for rel in sorted(src_files):
        _sync_single_file(
            root, template, rel, report, dry_run=dry_run, removed_markers=removed_markers
        )
    for rel in sorted(dst_files - src_files):
        report.removed_files.append(rel)
        if not dry_run:
            (root / rel).unlink()
            _prune_empty_parents(root, (root / rel).parent)


def _remove_tree(root: Path, rel_dir: Path, report: UpdateReport, *, dry_run: bool) -> None:
    """Removes every file of `root / rel_dir`, a template-owned folder the template dropped."""
    for path in sorted((root / rel_dir).rglob("*")):
        if path.is_file():
            report.removed_files.append(path.relative_to(root).as_posix())
            if not dry_run:
                path.unlink()
                _prune_empty_parents(root, path.parent)


def _sync_single_file(  # noqa: PLR0913 - copies/updates one template-owned file
    root: Path,
    template: Path,
    rel: str,
    report: UpdateReport,
    *,
    dry_run: bool,
    removed_markers: set[tuple[str, str]],
) -> None:
    src = template / rel
    dst = root / rel
    if src.is_symlink() or _through_link(root, rel):
        # A link may lead out of the project; such a file is updated by hand.
        report.links.append(rel)
        return
    raw_bytes = src.read_bytes()
    if removed_markers:
        text = prune.read_text(src)
        if text is not None:
            raw_bytes = prune.without_markers(text, removed_markers).encode("utf-8")
    if not dst.exists():
        report.added_files.append(rel)
        if not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(raw_bytes)
        return
    if dst.read_bytes() != raw_bytes:
        report.updated_files.append(rel)
        if not dry_run:
            dst.write_bytes(raw_bytes)


def _through_link(root: Path, rel: str) -> bool:
    """Whether the path of `rel` in `root` is a link or passes through one."""
    path = root
    for part in PurePosixPath(rel).parts:
        path = path / part
        if path.is_symlink():
            return True
    return False


def _prune_empty_parents(root: Path, folder: Path) -> None:
    current = folder
    while current != root and current.is_dir():
        try:
            current.rmdir()
        except OSError:
            break
        current = current.parent


def _sync_active_pointers(  # noqa: PLR0913 - updates files of active AI tool pointers only
    root: Path,
    template: Path,
    template_manifest: dict[str, Any],
    active_pointers: list[str],
    report: UpdateReport,
    *,
    away: set[str],
    dry_run: bool,
    removed_markers: set[tuple[str, str]],
) -> None:
    tpl_files = prune.repo_files(template)
    proj_files = prune.repo_files(root)
    for pointer in active_pointers:
        globs: list[str] = template_manifest["pointer"][pointer].get("files", [])
        # A pointer or path hint stands only beside its skill: none for a pruned block's skill;
        # tool settings stay project-editable once created.
        src_matched = {
            name
            for name in tpl_files
            if name not in _PROJECT_EDITABLE_POINTER_FILES
            and any(PurePosixPath(name).full_match(g) for g in globs)
            and prune.skill_of_pointer(name) not in away
        }
        dst_matched = {
            name
            for name in proj_files
            if name not in _PROJECT_EDITABLE_POINTER_FILES
            and any(PurePosixPath(name).full_match(g) for g in globs)
        }
        for rel in sorted(src_matched):
            _sync_single_file(
                root, template, rel, report, dry_run=dry_run, removed_markers=removed_markers
            )
        for rel in sorted(dst_matched - src_matched):
            report.removed_files.append(rel)
            if not dry_run:
                (root / rel).unlink()
                _prune_empty_parents(root, (root / rel).parent)


def _update_agents_file(
    root: Path,
    template: Path,
    removed_markers: set[tuple[str, str]],
    report: UpdateReport,
    *,
    dry_run: bool,
) -> None:
    """Replaces template-owned blocks in `AGENTS.md` and keeps all project-owned sections."""
    dst = root / AGENTS_PATH
    src = template / AGENTS_PATH
    if not (dst.is_file() and src.is_file()):
        return
    if _through_link(root, AGENTS_PATH.as_posix()):
        report.links.append(AGENTS_PATH.as_posix())
        return
    tpl_blocks = {
        match.group(2): prune.without_markers(match.group(1), removed_markers)
        for match in _AGENTS_BLOCK.finditer(src.read_text(encoding="utf-8"))
    }
    before = dst.read_text(encoding="utf-8")
    seen: set[str] = set()

    def _replace(match: re.Match[str]) -> str:
        name = match.group(2)
        seen.add(name)
        return tpl_blocks.get(name, match.group(1))

    after = _AGENTS_BLOCK.sub(_replace, before)
    after = _BUILT_WITH.sub(rf"\g<1>{report.new_version}\g<3>", after, count=1)
    for name in sorted(tpl_blocks.keys() - seen):
        report.new_agents_blocks.append(name)
    if after != before:
        report.updated_files.append(AGENTS_PATH.as_posix())
        if not dry_run:
            dst.write_text(after, encoding="utf-8")


def _update_targets_standards(
    root: Path,
    template_config: StandardsConfig,
    project_config: StandardsConfig,
    report: UpdateReport,
    *,
    dry_run: bool,
) -> None:
    path = root / TARGETS_PATH
    before = path.read_text(encoding="utf-8")
    after = _replace_toml_string(before, "standards", "version", str(template_config.version))
    if template_config.license:
        after = _replace_toml_string(after, "standards", "license", template_config.license)
    if template_config.copyright:
        after = _replace_toml_string(after, "standards", "copyright", template_config.copyright)
    kept_declined = [str(v) for v in project_config.declined if v > template_config.version]
    after = _replace_toml_list(after, "standards", "declined", kept_declined)
    if after != before:
        report.updated_files.append(TARGETS_PATH.as_posix())
        if not dry_run:
            path.write_text(after, encoding="utf-8")


def steps_for(section: str, variant: str) -> str:
    """A changelog entry with the code steps that concern a project of `variant` alone.

    A step of `### Code changes` says in brackets whom it concerns, `[all]` or variants by name
    (maintaining/release.md); one without, from before the variants, concerns every project.
    """
    kept, inside, mine, any_step, any_mine = [], False, True, False, False
    for line in section.splitlines(keepends=True):
        if line.startswith("### "):
            inside, mine = line.strip() == "### Code changes", True
        elif inside and re.match(r"\d+\. ", line):
            marked = STEP_FOR.match(line)
            names = marked.group(1).lower().split(", ") if marked else ["all"]
            mine = "all" in names or variant in names
            any_step, any_mine = True, any_mine or mine
        if mine:
            kept.append(line)
    if any_step and not any_mine:
        kept.append(f"\nNo step concerns a project of the variant {variant.capitalize()}.\n")
    return "".join(kept)


def extract_changelog_range(
    changelog: Path, old: SemVer, new: SemVer, variant: str = prune.FIRST_VARIANT
) -> str:
    """Extracts `CHANGELOG.md` sections strictly after `old` up to `new`, for `variant`."""
    if not changelog.is_file():
        return ""
    heading = re.compile(r"^##\s+\[?(v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)\]?")
    sections: list[str] = []
    current_lines: list[str] = []
    keep = False
    for line in changelog.read_text(encoding="utf-8").splitlines(keepends=True):
        if match := heading.match(line):
            if keep and current_lines:
                sections.append("".join(current_lines).strip())
            try:
                ver = parse_version(match.group(1))
            except ValueError:
                keep = False
                current_lines = []
                continue
            keep = old < ver <= new
            current_lines = [line] if keep else []
        elif keep:
            current_lines.append(line)
    if keep and current_lines:
        sections.append("".join(current_lines).strip())
    return "\n\n".join(steps_for(section, variant) for section in sections)


def _as_the_project(root: Path, template: Path, target: Path) -> None:
    """Writes the template into the empty folder `target` as the project's setup left it."""
    prune.copy_files(template, target)
    prune.choose_variant(target, prune.project_variant(root))
    mine, theirs = prune.load_manifest(root), prune.load_manifest(target)
    blocks, languages, pointers = (
        frozenset(theirs.get(kind, {})) - frozenset(mine.get(kind, {}))
        for kind in ("block", "language", "pointer")
    )
    selection = prune.Selection(
        blocks=blocks,
        languages=languages,
        pointers=pointers,
        template_only="template_only" in theirs,
    )
    if not selection.is_empty():
        prune.prune_repository(target, selection, relock=False, regenerate_docs=False)
    # What `apply` brings itself is no code, and what a command writes is written anew afterward.
    globs = [glob for entry in theirs.get("pointer", {}).values() for glob in entry["files"]]
    globs += _WRITTEN_ANEW
    for name in prune.repo_files(target):
        taken = name == AGENTS_PATH.as_posix() or name.startswith(
            (f"{SKILLS_DIR}/", f"{CHAT_DIR}/")
        )
        if taken or any(PurePosixPath(name).full_match(glob) for glob in globs):
            (target / name).unlink()


def _git(folder: Path, *args: str) -> None:
    identity = ("-c", "user.name=Aquarium", "-c", "user.email=aquarium@localhost")
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    subprocess.run(["git", *identity, *args], cwd=folder, env=env, check=True)  # noqa: S603, S607 - git from PATH


def _version_of_the_project(folder: Path) -> None:
    """Gives the template's own version number the same value before and after.

    The number is the project's own in its files, so an update brings no change of it.
    """
    if not (folder / "pyproject.toml").is_file():
        return
    project = tomllib.loads((folder / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    named = f'name = "{project["name"]}"\nversion = "'
    labeled = 'org.opencontainers.image.version="'
    for name, lead in (("pyproject.toml", named), ("uv.lock", named), ("Dockerfile", labeled)):
        if (path := folder / name).is_file():
            text = path.read_text(encoding="utf-8")
            own = f'{lead}{project["version"]}"'
            path.write_text(text.replace(own, f'{lead}0.0.0"', 1), encoding="utf-8")


def lay_out_code(root: Path, before: Path, after: Path, target: Path) -> None:
    """Writes the templates `before` and `after`, as the project has them, as two commits.

    Raises:
        ValueError: `target` holds something already.
    """
    if target.exists() and any(target.iterdir()):
        raise ValueError(f"{target} is not empty; name an empty folder with --target")
    target.mkdir(parents=True, exist_ok=True)
    _git(target, "init", "--quiet", "--initial-branch", "main")
    for name, template in (("before", before), ("after", after)):
        for path in target.iterdir():
            if path.name != ".git":
                shutil.rmtree(path) if path.is_dir() else path.unlink()
        with tempfile.TemporaryDirectory(prefix="aquarium-code-") as temp:
            laid_out = Path(temp) / "project"
            _as_the_project(root, template, laid_out)
            _version_of_the_project(laid_out)
            shutil.copytree(laid_out, target, dirs_exist_ok=True, symlinks=True)
        _git(target, "add", "--all", "--force")
        _git(target, "commit", "--quiet", "--allow-empty", "--message", name)
        _git(target, "tag", name)


def lay_out_update(
    root: Path, target: Path, *, old: str, new: str | None, source: Path | None
) -> None:
    """Lays out the code of Aquarium Core of the version `old` and of the new one.

    Args:
        root: The project; it is only read.
        target: The new folder for the two commits.
        old: The version whose code the project has.
        new: The version whose code it is to get; the one of its rules by default.
        source: A template checkout of the new version, instead of its tag.
    """
    config = load_standards(root)
    with tempfile.TemporaryDirectory(prefix="aquarium-standards-") as temp:
        before = _fetch_template_tag(config.repository, parse_version(old), Path(temp) / "before")
        if source is None:
            wanted = parse_version(new) if new else config.version
            after = _fetch_template_tag(config.repository, wanted, Path(temp) / "after")
        else:
            after = source.resolve()
        lay_out_code(root, before, after, target)


def _apply_from_dir(
    root: Path, source: Path, *, dry_run: bool, allow_same: bool = False
) -> UpdateReport:
    """Applies the template at `source`, as the project's variant has it."""
    if checksum_errors := verify_all_skill_checksums(source):
        raise ValueError(
            f"template skill checksum verification failed: {'; '.join(checksum_errors)}"
        )
    with prune.as_variant(source, prune.project_variant(root)) as template:
        return _apply_template(root, template, dry_run=dry_run, allow_same=allow_same)


def _apply_template(root: Path, template: Path, *, dry_run: bool, allow_same: bool) -> UpdateReport:
    project_cfg = load_standards(root)
    template_cfg = load_standards(template)
    kind = classify_change(project_cfg.version, template_cfg.version)
    if kind == "downgrade":
        raise ValueError(f"refusing downgrade from {project_cfg.version} to {template_cfg.version}")
    if kind == "same" and not allow_same:
        return UpdateReport(
            old_version=project_cfg.version, new_version=template_cfg.version, kind=kind
        )
    proj_manifest = prune.load_manifest(root)
    tpl_manifest = prune.load_manifest(template)
    removed_markers, active_pointers, skipped_pointers = _pruned_markers(
        proj_manifest, tpl_manifest
    )
    report = UpdateReport(
        old_version=project_cfg.version,
        new_version=template_cfg.version,
        kind=kind,
        skipped_pointers=skipped_pointers,
        migration_notes=extract_changelog_range(
            template / CHANGELOG_PATH,
            project_cfg.version,
            template_cfg.version,
            prune.project_variant(root),
        ),
    )

    # Skill files stay exact (SHA256SUMS protects them, PRI-06); a skill the template dropped goes,
    # and so does the skill of a block the project pruned, with its pointer (BLK-03). Those of
    # another variant are not in `template`.
    pruned_blocks = set(tpl_manifest.get("block", {})) - set(proj_manifest.get("block", {}))
    away = prune.block_skills(tpl_manifest, pruned_blocks)
    template_skills = [rel for rel in skill_dirs(template) if rel.name not in away]
    for rel in template_skills:
        _sync_tree(root, template, rel, report, dry_run=dry_run, removed_markers=set())
    for rel in sorted(set(skill_dirs(root)) - set(template_skills)):
        _remove_tree(root, rel, report, dry_run=dry_run)
    _sync_active_pointers(
        root,
        template,
        tpl_manifest,
        active_pointers,
        report,
        away=away,
        dry_run=dry_run,
        removed_markers=removed_markers,
    )
    _update_agents_file(root, template, removed_markers, report, dry_run=dry_run)
    _sync_tree(root, template, CHAT_DIR, report, dry_run=dry_run, removed_markers=removed_markers)
    _update_targets_standards(root, template_cfg, project_cfg, report, dry_run=dry_run)
    return report


def _refuse_a_jump(
    config: StandardsConfig, target: SemVer, fetcher: Callable[[str], list[ReleaseInfo]]
) -> None:
    """Refuses an update that skips a release (REL-12); without the list there is nothing to say."""
    try:
        releases = fetcher(config.repository)
    except (urllib.error.URLError, OSError, ValueError):
        return
    between = [
        rel.version
        for rel in releases
        if not rel.prerelease and config.version < rel.version < target
    ]
    if between:
        raise ValueError(
            f"{target} skips {', '.join(map(str, sorted(between)))}: an update goes from one "
            f"version to the next (REL-12). First apply --version {min(between)}"
        )


def apply_update(  # noqa: PLR0913 - explicit CLI options for apply
    root: Path,
    *,
    version: str | None = None,
    source: Path | None = None,
    dry_run: bool = False,
    include_prerelease: bool = False,
    fetcher: Callable[[str], list[ReleaseInfo]] | None = None,
) -> UpdateReport:
    """Applies a standards update from `--from <path>` or from the template repository (REL-12)."""
    if source is not None:
        return _apply_from_dir(root, source.resolve(), dry_run=dry_run, allow_same=True)
    config = load_standards(root)
    if version is not None:
        target = parse_version(version)
    else:
        checked = check_updates(
            root, include_prerelease=include_prerelease, force=True, fetcher=fetcher
        )
        if checked.status == "offline":
            raise RuntimeError(checked.detail)
        if checked.status == "current" or checked.latest is None:
            return UpdateReport(old_version=config.version, new_version=config.version, kind="same")
        if checked.status == "declined":
            raise ValueError(
                f"{checked.latest} is declined and no newer version is out; if the user changed "
                f"their mind: apply --version {checked.latest} (REL-13)"
            )
        target = checked.latest
    kind = classify_change(config.version, target)
    if kind == "downgrade":
        raise ValueError(f"refusing downgrade from {config.version} to {target}")
    if kind == "same":
        return UpdateReport(old_version=config.version, new_version=target, kind="same")
    if version is not None:
        _refuse_a_jump(config, target, fetcher or fetch_releases)
    with tempfile.TemporaryDirectory(prefix="aquarium-standards-") as temp:
        fetched = _fetch_template_tag(config.repository, target, Path(temp) / "template")
        return _apply_from_dir(root, fetched, dry_run=dry_run)


# --- CLI output and argument parsing ------------------------------------------------------------


def _summarize_releases(releases: tuple[ReleaseInfo, ...]) -> list[str]:
    lines: list[str] = []
    for rel in releases:
        lines.append(f"  {rel.tag}: {rel.url}" if rel.url else f"  {rel.tag}")
        body_lines = [line.strip() for line in rel.body.splitlines() if line.strip()]
        lines.extend(f"    {line}" for line in body_lines[:_SUMMARY_LINES])
        if len(body_lines) > _SUMMARY_LINES:
            lines.append("    ...")
    return lines


def _kind_note(kind: str) -> str:
    notes = {
        "major": "major (code migration needed: follow migration notes in a milestone of its own)",
        "minor": "minor (new rules, options or building blocks)",
        "patch": "patch (clarifications and fixes)",
    }
    return notes.get(kind, kind)


def _print_check(result: CheckResult, *, as_json: bool) -> int:
    if as_json:
        payload = {
            "status": result.status,
            "current": str(result.current),
            "latest": str(result.latest) if result.latest else None,
            "kind": result.kind or None,
            "detail": result.detail or None,
            "releases": [
                {"tag": r.tag, "version": str(r.version), "url": r.url, "body": r.body}
                for r in result.releases
            ],
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        return 0
    if result.status == "disabled":
        sys.stdout.write(f"update_standards: check skipped ({result.detail})\n")
        return 0
    if result.status == "offline":
        sys.stdout.write(f"update_standards: check skipped ({result.detail})\n")
        return 0
    if result.status == "current":
        sys.stdout.write(f"update_standards: standards are current (v{result.current})\n")
        return 0
    if result.status == "declined":
        sys.stdout.write(
            f"update_standards: v{result.latest} was declined; waiting for a newer version\n"
        )
        return 0
    sys.stdout.write(
        f"update_standards: v{result.current} -> v{result.latest} ({_kind_note(result.kind)})\n"
    )
    sys.stdout.writelines(f"{line}\n" for line in _summarize_releases(result.releases))
    if result.detail:
        sys.stdout.write(f"  {result.detail}\n")
    sys.stdout.write(
        f"Load the update? yes/no\n"
        f"  yes: scripts/update_standards apply --version {result.latest}\n"
        f"  no:  scripts/update_standards decline {' '.join(map(str, result.undeclined))}\n"
    )
    return 0


def _print_apply(report: UpdateReport, *, dry_run: bool) -> int:
    if report.kind == "same" and not (
        report.updated_files or report.added_files or report.removed_files
    ):
        sys.stdout.write(f"update_standards: already at v{report.old_version}\n")
        return 0
    verb = "Would update" if dry_run else "Updated"
    sys.stdout.write(
        f"update_standards: {verb} v{report.old_version} -> v{report.new_version} "
        f"({_kind_note(report.kind)})\n"
    )
    sys.stdout.write(
        f"  updated: {len(report.updated_files)}, added: {len(report.added_files)}, "
        f"removed: {len(report.removed_files)}\n"
    )
    if report.skipped_pointers:
        sys.stdout.write(f"  pruned pointers kept absent: {', '.join(report.skipped_pointers)}\n")
    if report.links:
        sys.stdout.write(
            "  links left alone (replace each by the file, then apply again): "
            f"{', '.join(report.links)}\n"
        )
    if report.new_agents_blocks:
        sys.stdout.write(
            f"  new template-owned AGENTS.md block(s) to review: "
            f"{', '.join(report.new_agents_blocks)}\n"
        )
    if report.kind == "major":
        sys.stdout.write(
            "  action: major standards update — plan a dedicated milestone for the code migration"
            " (REL-12)\n"
        )
    if report.migration_notes:
        sys.stdout.write("\n--- Standards changelog ---\n" + report.migration_notes + "\n")
    if not dry_run:
        if "### Code changes" in report.migration_notes:
            sys.stdout.write(
                "  the code: scripts/update_standards code --old "
                f"{report.old_version} --target <empty folder>, then follow the code steps above\n"
            )
        sys.stdout.write(
            "  next: run scripts/licenses generate (if notices track the template version) and "
            "scripts/gates fast\n"
        )
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scripts/update_standards",
        description="Check for and apply Aquarium standards updates (REL-12, REL-13).",
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="project root (default: this repo)")
    sub = parser.add_subparsers(dest="command")

    check = sub.add_parser("check", help="check GitHub releases for a newer standards version")
    check.add_argument("--include-prerelease", action="store_true", help="include pre-releases")
    check.add_argument("--force", action="store_true", help="ignore update_check = false")
    check.add_argument("--json", action="store_true", dest="as_json", help="machine-readable JSON")

    apply_p = sub.add_parser("apply", help="replace template-owned files from a newer version")
    apply_p.add_argument(
        "--version", default=None, help="target SemVer version (default: the next)"
    )
    apply_p.add_argument("--from", dest="source", type=Path, help="local template checkout path")
    apply_p.add_argument("--dry-run", action="store_true", help="show what would change only")
    apply_p.add_argument("--include-prerelease", action="store_true", help="include pre-releases")

    code = sub.add_parser(
        "code", help="lay out the code of Aquarium Core before and after, as the project has it"
    )
    code.add_argument("--target", type=Path, required=True, help="an empty folder")
    code.add_argument("--old", required=True, help="the version whose code the project has")
    code.add_argument("--version", default=None, help="the version it is to get (default: its own)")
    code.add_argument("--from", dest="source", type=Path, help="local checkout of that version")

    decline = sub.add_parser("decline", help="record declined versions in targets.toml (REL-13)")
    decline.add_argument("versions", nargs="+", help="SemVer versions to decline, e.g. 1.1.0")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for scripts/update_standards."""
    args = _parser().parse_args(argv)
    command = args.command or "check"
    try:
        if command == "check":
            result = check_updates(
                args.root,
                include_prerelease=getattr(args, "include_prerelease", False),
                force=getattr(args, "force", False),
            )
            return _print_check(result, as_json=getattr(args, "as_json", False))
        if command == "decline":
            declined = decline_version(args.root, *args.versions)
            sys.stdout.write(
                f"update_standards: recorded declined version(s): {', '.join(declined)}\n"
            )
            return 0
        if command == "code":
            lay_out_update(
                args.root, args.target, old=args.old, new=args.version, source=args.source
            )
            sys.stdout.write(
                f"update_standards: {args.target} holds the commits `before` and `after`; in the "
                f"project: git fetch {args.target} && git cherry-pick --no-commit FETCH_HEAD\n"
            )
            return 0
        report = apply_update(
            args.root,
            version=args.version,
            source=args.source,
            dry_run=args.dry_run,
            include_prerelease=args.include_prerelease,
        )
    except (ValueError, RuntimeError) as error:
        sys.stderr.write(f"update_standards: {error}\n")
        return 1
    return _print_apply(report, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
