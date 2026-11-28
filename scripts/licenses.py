#!/usr/bin/env python3
"""Shipped component inventory, THIRD_PARTY_NOTICES.md, reference.tinydb and license audit.

Implements LIC-01, LIC-02, LIC-05 and QUA-14 from one inventory:
- `generate` writes `THIRD_PARTY_NOTICES.md` and `reference/seed/reference.tinydb` (TinyDB JSON
  for the About page, DAT-07) covering only what ships in the runtime image or browser bundle.
- `audit` checks every shipped and development component against the license matrix of
  `config/build/licenses.toml`, verifies weak-copyleft approvals and checks that the generated
  files are up to date (full gates, QUA-14).
- `collect --out <dir>` writes the runtime image's license collection (`LICENSE`,
  `THIRD_PARTY_NOTICES.md`, the Aquarium template's MIT notice, NOTICE files of Apache-2.0
  components, weak-copyleft license texts with source references, and OFL-1.1 font licenses).
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import re
import shutil
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = Path("config/build/licenses.toml")
TARGETS_PATH = Path("config/build/targets.toml")
PYPROJECT_PATH = Path("pyproject.toml")
UV_LOCK_PATH = Path("uv.lock")
PACKAGE_JSON_PATH = Path("frontend/package.json")
PACKAGE_LOCK_PATH = Path("frontend/package-lock.json")
NOTICES_PATH = Path("THIRD_PARTY_NOTICES.md")
REFERENCE_TINYDB_PATH = Path("reference/seed/reference.tinydb")
BASE_STATUS_GLOB = "status-*"
DPKG_STATUS = Path("/var/lib/dpkg/status")
USR_SHARE_DOC = Path("/usr/share/doc")
SQLITE_MULTIWRITER_LICENSES = Path("/opt/aquarium/licenses/sqlite-multiwriter")

# Standard MIT text for the Aquarium template entry in THIRD_PARTY_NOTICES.md and the image
# license collection, kept independent of the project's own LICENSE file (LIC-01, SET-09).
_MIT_BODY = (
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
    "SOFTWARE."
)

# Common free-text license strings and Trove classifiers mapped to canonical SPDX identifiers.
_LICENSE_ALIASES: dict[str, str] = {
    "apache 2.0": "Apache-2.0",
    "apache-2": "Apache-2.0",
    "apache-2.0": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache software license": "Apache-2.0",
    "bsd-2-clause": "BSD-2-Clause",
    "bsd 2-clause": "BSD-2-Clause",
    "bsd 2-clause license": "BSD-2-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "bsd 3-clause": "BSD-3-Clause",
    "bsd 3-clause license": "BSD-3-Clause",
    "gpl-2+": "GPL-2.0-or-later",
    "gpl-3+": "GPL-3.0-or-later",
    "isc": "ISC",
    "isc license (iscl)": "ISC",
    "lgpl-2+": "LGPL-2.0-or-later",
    "lgpl-2.1+": "LGPL-2.1-or-later",
    "lgpl-3+": "LGPL-3.0-or-later",
    "mit": "MIT",
    "mit license": "MIT",
    "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0",
    "mpl-2.0": "MPL-2.0",
    "psfl": "PSF-2.0",
    "python software foundation license": "PSF-2.0",
    "0bsd": "0BSD",
}

_SPDX_TOKENS = re.compile(r"\(|\)|\bAND\b|\bOR\b|\bWITH\b|[A-Za-z0-9.+-]+")
_DEB_PKG_NAME = re.compile(r"\s*([a-z0-9+.-]+)")
_MAX_NOTICE_CHARS = 16000
_MAX_SHORT_LICENSE_CHARS = 80


@dataclass(frozen=True, slots=True)
class Component:
    """One shipped or development third-party component."""

    name: str
    version: str
    ecosystem: str
    license: str
    inclusion: str
    source: str
    changes: str = "unchanged"
    notice: str = ""
    license_text: str = ""
    dev_only: bool = False


@dataclass(frozen=True, slots=True)
class LicensePolicy:
    """Parsed contents of `config/build/licenses.toml`."""

    permissive: frozenset[str]
    font: frozenset[str]
    weak_copyleft: frozenset[str]
    strong_copyleft: frozenset[str]
    network_copyleft: frozenset[str]
    approved_weak: dict[tuple[str, str], dict[str, str]]
    overrides: dict[tuple[str, str], dict[str, str]]
    extra_notices: dict[tuple[str, str], str]


def normalize_package(name: str) -> str:
    """Normalizes a Python package name per PEP 503."""
    return re.sub(r"[-_.]+", "-", name).lower()


def load_policy(root: Path = ROOT) -> LicensePolicy:
    """Loads `config/build/licenses.toml` below `root`."""
    data = tomllib.loads((root / CONFIG_PATH).read_text(encoding="utf-8"))
    policy = data["policy"]
    approved = {
        (str(item["ecosystem"]), str(item["name"]).lower()): {k: str(v) for k, v in item.items()}
        for item in data.get("approved_weak_copyleft", [])
    }
    overrides = {
        (str(item["ecosystem"]), str(item["name"]).lower()): {k: str(v) for k, v in item.items()}
        for item in data.get("metadata_override", [])
    }
    extra = {
        (str(item["ecosystem"]), str(item["name"]).lower()): str(item["note"])
        for item in data.get("extra_notice", [])
    }
    return LicensePolicy(
        permissive=frozenset(policy["permissive"]),
        font=frozenset(policy["font"]),
        weak_copyleft=frozenset(policy["weak_copyleft"]),
        strong_copyleft=frozenset(policy["strong_copyleft"]),
        network_copyleft=frozenset(policy["network_copyleft"]),
        approved_weak=approved,
        overrides=overrides,
        extra_notices=extra,
    )


def _normalize_spdx(raw: str) -> str:
    """Maps common license names and classifiers to SPDX identifiers."""
    cleaned = " ".join(raw.strip().split())
    if not cleaned:
        return ""
    low = cleaned.lower()
    if low in _LICENSE_ALIASES:
        return _LICENSE_ALIASES[low]
    return cleaned


class _SpdxParser:
    """Recursive-descent evaluator for SPDX license expressions."""

    def __init__(self, symbols: list[str], allowed: frozenset[str]) -> None:
        self._symbols = symbols
        self._allowed = allowed
        self._pos = 0

    def matches(self) -> bool:
        """Returns True if the whole expression can be satisfied within `allowed`."""
        return bool(self._symbols) and self._parse_or() and self._pos == len(self._symbols)

    def _parse_or(self) -> bool:
        result = self._parse_and()
        while self._pos < len(self._symbols) and self._symbols[self._pos] == "OR":
            self._pos += 1
            right = self._parse_and()
            result = result or right
        return result

    def _parse_and(self) -> bool:
        result = self._parse_atom()
        while self._pos < len(self._symbols) and self._symbols[self._pos] == "AND":
            self._pos += 1
            right = self._parse_atom()
            result = result and right
        return result

    def _parse_atom(self) -> bool:
        if self._pos >= len(self._symbols):
            return False
        if self._symbols[self._pos] == "(":
            self._pos += 1
            value = self._parse_or()
            if self._pos < len(self._symbols) and self._symbols[self._pos] == ")":
                self._pos += 1
            return value
        name = self._symbols[self._pos]
        self._pos += 1
        if self._pos < len(self._symbols) and self._symbols[self._pos] == "WITH":
            self._pos += 2  # skip WITH <exception>
        return name in self._allowed


def classify_license(expr: str, policy: LicensePolicy) -> str:
    """Classifies an SPDX expression according to LIC-02.

    Returns one of: `permissive`, `font`, `weak_copyleft`, `strong_copyleft`,
    `network_copyleft`, or `unknown`.
    """
    normalized = _normalize_spdx(expr)
    if not normalized or normalized.upper() in {"UNKNOWN", "NONE", "NOASSERTION"}:
        return "unknown"
    symbols = _SPDX_TOKENS.findall(normalized)
    if not symbols:
        return "unknown"
    tiers = (
        ("permissive", policy.permissive),
        ("font", policy.font),
        ("weak_copyleft", policy.weak_copyleft),
        ("strong_copyleft", policy.strong_copyleft),
        ("network_copyleft", policy.network_copyleft),
    )
    allowed: set[str] = set()
    for label, tier in tiers:
        allowed |= tier
        if _SpdxParser(symbols, frozenset(allowed)).matches():
            return label
    return "unknown"


def _reach_python(root: Path) -> tuple[set[str], set[str], dict[str, str]]:
    """Reachable runtime and dev Python packages from pyproject.toml through uv.lock."""
    lock = tomllib.loads((root / UV_LOCK_PATH).read_text(encoding="utf-8"))
    pyproject = tomllib.loads((root / PYPROJECT_PATH).read_text(encoding="utf-8"))
    graph: dict[str, set[str]] = {}
    versions: dict[str, str] = {}
    for pkg in lock.get("package", []):
        name = normalize_package(str(pkg["name"]))
        versions[name] = str(pkg.get("version", ""))
        graph[name] = {normalize_package(str(d["name"])) for d in pkg.get("dependencies", [])}

    def reach(roots: set[str]) -> set[str]:
        seen: set[str] = set()
        waiting = list(roots)
        while waiting:
            current = waiting.pop()
            if current not in seen and current in graph:
                seen.add(current)
                waiting.extend(graph[current])
        return seen

    rt_roots = {
        normalize_package(re.split(r"[=<>!~;\s\[]", pin, maxsplit=1)[0])
        for pin in pyproject.get("project", {}).get("dependencies", [])
    }
    dev_roots = {
        normalize_package(re.split(r"[=<>!~;\s\[]", pin, maxsplit=1)[0])
        for pin in pyproject.get("dependency-groups", {}).get("dev", [])
    }
    return reach(rt_roots), reach(dev_roots), versions


def _python_source_url(meta: importlib.metadata.PackageMetadata, name: str) -> str:
    """Extracts the best upstream URL from Python distribution metadata."""
    urls = meta.get_all("Project-URL") or []
    preferred: dict[str, str] = {}
    for entry in urls:
        if "," in entry:
            label, url = entry.split(",", 1)
            preferred[label.strip().lower()] = url.strip()
    for key in ("source", "repository", "code", "homepage", "home"):
        if preferred.get(key):
            return preferred[key]
    home = meta.get("Home-page")
    if home and home.strip() and home.strip().upper() != "UNKNOWN":
        return home.strip()
    if preferred:
        return next(iter(preferred.values()))
    return f"https://pypi.org/project/{name}/"


def _python_license_expr(
    name: str, meta: importlib.metadata.PackageMetadata, policy: LicensePolicy
) -> str:
    """Determines the SPDX expression of an installed Python package."""
    override = policy.overrides.get(("python", name))
    if override and override.get("license"):
        return override["license"]
    expr = meta.get("License-Expression")
    if expr and expr.strip():
        return _normalize_spdx(expr)
    raw_lic = (meta.get("License") or "").strip()
    if raw_lic and len(raw_lic.splitlines()) == 1 and len(raw_lic) <= _MAX_SHORT_LICENSE_CHARS:
        norm = _normalize_spdx(raw_lic)
        if classify_license(norm, policy) != "unknown":
            return norm
    classifiers = [
        c.split("::")[-1].strip()
        for c in (meta.get_all("Classifier") or [])
        if c.startswith("License ::")
    ]
    mapped = [_normalize_spdx(c) for c in classifiers]
    valid = [m for m in mapped if classify_license(m, policy) != "unknown"]
    if valid:
        return " AND ".join(dict.fromkeys(valid))
    return _normalize_spdx(raw_lic)


def _read_dist_texts(dist: importlib.metadata.Distribution) -> tuple[str, str]:
    """Reads NOTICE and LICENSE texts from a distribution's installed metadata files."""
    notices: list[str] = []
    licenses: list[str] = []
    seen: set[str] = set()
    for file in dist.files or ():
        fname = Path(str(file)).name.lower()
        if fname in seen:
            continue
        is_notice = fname.startswith("notice")
        is_license = fname.startswith(("license", "copying"))
        if not (is_notice or is_license):
            continue
        seen.add(fname)
        located = Path(str(file.locate()))
        if not located.is_file():
            continue
        text = located.read_text(encoding="utf-8", errors="replace").strip()
        if not text:
            continue
        if is_notice:
            notices.append(text[:_MAX_NOTICE_CHARS])
        else:
            licenses.append(text[:_MAX_NOTICE_CHARS])
    return "\n\n---\n\n".join(notices), "\n\n---\n\n".join(licenses)


def _self_provided_sources(targets: dict[str, Any]) -> dict[str, str]:
    """Maps self-provided Python tool names to their source URLs in targets.toml."""
    return {
        normalize_package(str(entry["tool"])): str(entry.get("source", ""))
        for entry in targets.get("file", [])
        if entry.get("kind") == "wheel" and entry.get("tool")
    }


def collect_python(
    root: Path, policy: LicensePolicy, targets: dict[str, Any], *, include_dev: bool
) -> list[Component]:
    """Collects Python packages from uv.lock and importlib.metadata (LIC-05)."""
    rt_names, dev_names, lock_versions = _reach_python(root)
    self_provided = _self_provided_sources(targets)
    names = sorted(rt_names | dev_names) if include_dev else sorted(rt_names)
    items: list[Component] = []
    for name in names:
        is_dev = name not in rt_names
        version = lock_versions.get(name, "")
        override = policy.overrides.get(("python", name), {})
        try:
            dist = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            lic = override.get("license", "")
            src = override.get("source", f"https://pypi.org/project/{name}/")
            items.append(
                Component(
                    name=name,
                    version=version,
                    ecosystem="python",
                    license=lic,
                    inclusion="dev dependency" if is_dev else "Python runtime package",
                    source=src,
                    dev_only=is_dev,
                )
            )
            continue
        meta = dist.metadata
        lic = _python_license_expr(name, meta, policy)
        src = (
            policy.approved_weak.get(("python", name), {}).get("source")
            or override.get("source")
            or self_provided.get(name)
            or _python_source_url(meta, name)
        )
        notice, lic_text = ("", "") if is_dev else _read_dist_texts(dist)
        extra = policy.extra_notices.get(("python", name), "")
        if extra:
            notice = f"{extra}\n\n{notice}".strip()
        inclusion = (
            "dev dependency"
            if is_dev
            else (
                "Python runtime package (self-provided wheel)"
                if name in self_provided
                else "Python runtime package"
            )
        )
        items.append(
            Component(
                name=name,
                version=version or dist.version,
                ecosystem="python",
                license=lic,
                inclusion=inclusion,
                source=src,
                notice=notice,
                license_text=lic_text,
                dev_only=is_dev,
            )
        )
    return items


def _legacy_npm_license(pkg_json: dict[str, Any]) -> str:
    """Reads npm `license` or legacy `licenses` field (handles packages such as svg-tags)."""
    raw = pkg_json.get("license")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    if isinstance(raw, dict) and isinstance(raw.get("type"), str):
        return str(raw["type"]).strip()
    legacy = pkg_json.get("licenses")
    if isinstance(legacy, list):
        types = [
            str(entry["type"]).strip()
            for entry in legacy
            if isinstance(entry, dict) and isinstance(entry.get("type"), str)
        ]
        if types:
            return " OR ".join(dict.fromkeys(types))
    return ""


def _read_npm_texts(pkg_dir: Path) -> tuple[str, str]:
    """Reads NOTICE and LICENSE files from an installed npm package folder."""
    if not pkg_dir.is_dir():
        return "", ""
    notices: list[str] = []
    licenses: list[str] = []
    for entry in sorted(pkg_dir.iterdir()):
        if not entry.is_file():
            continue
        low = entry.name.lower()
        if low.startswith("notice") or low == "copyrightnotice.txt":
            text = entry.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                notices.append(text[:_MAX_NOTICE_CHARS])
        elif low.startswith(("license", "copying")):
            text = entry.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                licenses.append(text[:_MAX_NOTICE_CHARS])
    return "\n\n---\n\n".join(notices), "\n\n---\n\n".join(licenses)


def _resolve_npm_path(
    packages: dict[str, Any], by_name: dict[str, list[str]], parent: str, dep: str
) -> str | None:
    """Resolves `dep` from `parent` following Node's nested `node_modules` lookup."""
    parts = parent.split("/") if parent else []
    while True:
        candidate = "/".join([*parts, "node_modules", dep]) if parts else f"node_modules/{dep}"
        if candidate in packages:
            return candidate
        if not parts:
            return by_name.get(dep, [None])[0]
        parts.pop()


def _npm_runtime_paths(packages: dict[str, Any], direct_runtime: set[str]) -> set[str]:
    """Finds all package-lock paths reachable from `direct_runtime` dependencies."""
    by_name: dict[str, list[str]] = {}
    for path in packages:
        if path.startswith("node_modules/"):
            by_name.setdefault(path.rsplit("node_modules/", 1)[-1], []).append(path)
    seen: set[str] = set()
    waiting = [
        hit
        for name in sorted(direct_runtime)
        if (hit := _resolve_npm_path(packages, by_name, "", name))
    ]
    while waiting:
        current = waiting.pop()
        if current in seen:
            continue
        seen.add(current)
        entry = packages.get(current, {})
        deps = {**entry.get("dependencies", {}), **entry.get("optionalDependencies", {})}
        for dep in deps:
            hit = _resolve_npm_path(packages, by_name, current, dep)
            if hit and hit not in seen:
                waiting.append(hit)
    return seen


def collect_npm(root: Path, policy: LicensePolicy, *, include_dev: bool) -> list[Component]:
    """Collects npm packages from package.json and package-lock.json (LIC-05)."""
    pkg_json_path = root / PACKAGE_JSON_PATH
    lock_path = root / PACKAGE_LOCK_PATH
    if not (pkg_json_path.is_file() and lock_path.is_file()):
        return []
    manifest = json.loads(pkg_json_path.read_text(encoding="utf-8"))
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    packages: dict[str, Any] = lock.get("packages", {})
    direct_runtime = set(manifest.get("dependencies", {}))
    runtime_paths = _npm_runtime_paths(packages, direct_runtime)

    dedup: dict[tuple[str, str], Component] = {}
    for path, entry in sorted(packages.items()):
        if not path.startswith("node_modules/"):
            continue
        is_dev = path not in runtime_paths
        if is_dev and not include_dev:
            continue
        name = path.rsplit("node_modules/", 1)[-1]
        version = str(entry.get("version", ""))
        key = (name, version)
        if key in dedup and not dedup[key].dev_only:
            continue
        pkg_dir = root / "frontend" / path
        override = policy.overrides.get(("npm", name.lower()), {})
        lic = override.get("license") or str(entry.get("license") or "")
        if not lic and (pkg_dir / "package.json").is_file():
            pkg_meta = json.loads((pkg_dir / "package.json").read_text(encoding="utf-8"))
            lic = _legacy_npm_license(pkg_meta)
        lic = _normalize_spdx(lic)
        src = (
            override.get("source")
            or str(entry.get("resolved") or "")
            or f"https://www.npmjs.com/package/{name}/v/{version}"
        )
        notice, lic_text = ("", "") if is_dev else _read_npm_texts(pkg_dir)
        extra = policy.extra_notices.get(("npm", name.lower()), "")
        if extra:
            notice = f"{extra}\n\n{notice}".strip()
        dedup[key] = Component(
            name=name,
            version=version,
            ecosystem="npm",
            license=lic,
            inclusion="dev dependency" if is_dev else "bundled frontend package",
            source=src,
            notice=notice,
            license_text=lic_text,
            dev_only=is_dev,
        )
    return sorted(dedup.values(), key=lambda c: (c.name.lower(), c.version))


def _parse_dpkg_status(path: Path) -> dict[str, dict[str, str]]:
    """Parses a dpkg status file into package records."""
    if not path.is_file():
        return {}
    records: dict[str, dict[str, str]] = {}
    for block in path.read_text(encoding="utf-8", errors="replace").strip().split("\n\n"):
        rec: dict[str, str] = {}
        for line in block.splitlines():
            if not line.startswith(" ") and ":" in line:
                key, value = line.split(":", 1)
                rec[key.strip()] = value.strip()
        if "Package" in rec:
            records[rec["Package"]] = rec
    return records


def _base_sbom_licenses(root: Path, targets: dict[str, Any]) -> dict[str, str]:
    """Reads Debian base-image package licenses from the syft SPDX SBOM in toolchain/sources."""
    licenses: dict[str, str] = {}
    for entry in targets.get("file", []):
        if entry.get("kind") != "sbom":
            continue
        path = root / "toolchain" / "sources" / str(entry["name"])
        if not path.is_file():
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        for pkg in doc.get("packages", []):
            name = str(pkg.get("name", ""))
            declared = str(pkg.get("licenseDeclared") or pkg.get("licenseConcluded") or "")
            if name and declared and declared != "NOASSERTION":
                licenses.setdefault(name, declared)
    return licenses


def _copyright_licenses(package: str) -> str:
    """Extracts DEP-5 License headers from `/usr/share/doc/<package>/copyright`."""
    path = USR_SHARE_DOC / package / "copyright"
    if not path.is_file():
        return ""
    found: list[str] = []
    for match in re.finditer(
        r"^License:\s*(.+)$", path.read_text(encoding="utf-8", errors="replace"), re.MULTILINE
    ):
        value = match.group(1).strip()
        if value and value not in found:
            found.append(value)
    return " AND ".join(found)


def _dpkg_dep_names(record: dict[str, str]) -> list[str]:
    """Extracts package names from Depends and Pre-Depends fields."""
    raw = ", ".join(filter(None, (record.get("Depends", ""), record.get("Pre-Depends", ""))))
    out: list[str] = []
    for group in raw.split(","):
        for alt in group.split("|"):
            match = _DEB_PKG_NAME.match(alt)
            if match:
                out.append(match.group(1))
                break
    return out


def collect_debian(root: Path, policy: LicensePolicy, targets: dict[str, Any]) -> list[Component]:
    """Collects runtime Debian packages (base image + [debian_packages] runtime)."""
    base_dir = root / "toolchain" / ".base-image"
    status_files = sorted(base_dir.glob(BASE_STATUS_GLOB)) if base_dir.is_dir() else []
    base_pkgs = _parse_dpkg_status(status_files[0]) if status_files else {}
    installed = _parse_dpkg_status(DPKG_STATUS)
    sbom_licenses = _base_sbom_licenses(root, targets)
    snapshot = str(targets.get("debian_packages", {}).get("snapshot", ""))
    source_ref = (
        f"Debian snapshot {snapshot} (source packages in sources release, REL-04)"
        if snapshot
        else "Debian base image (source packages in sources release, REL-04)"
    )

    runtime_names = set(base_pkgs)
    waiting = list(targets.get("debian_packages", {}).get("runtime", []))
    while waiting:
        pkg = waiting.pop()
        if pkg in runtime_names or pkg not in installed:
            continue
        runtime_names.add(pkg)
        for dep in _dpkg_dep_names(installed[pkg]):
            if dep in installed and dep not in runtime_names:
                waiting.append(dep)

    items: list[Component] = []
    for name in sorted(runtime_names):
        rec = installed.get(name) or base_pkgs.get(name, {})
        version = rec.get("Version", "")
        override = policy.overrides.get(("debian", name.lower()), {})
        lic = (
            override.get("license")
            or sbom_licenses.get(name)
            or _copyright_licenses(name)
            or "See /usr/share/doc/" + name + "/copyright"
        )
        origin = "Debian base image package" if name in base_pkgs else "Debian runtime package"
        items.append(
            Component(
                name=name,
                version=version,
                ecosystem="debian",
                license=lic,
                inclusion=origin,
                source=source_ref,
                notice=f"Copyright and license text in /usr/share/doc/{name}/copyright.",
            )
        )
    return items


def collect_targets(root: Path, targets: dict[str, Any]) -> list[Component]:
    """Collects runtime tools, bundled Python, native extensions, vendored JS and Aquarium."""
    items: list[Component] = []
    standards = targets.get("standards", {})
    if standards:
        copyright_line = str(standards.get("copyright", ""))
        aq_license = str(standards.get("license", "MIT"))
        items.append(
            Component(
                name="Aquarium template",
                version=str(standards.get("version", "")),
                ecosystem="aquarium",
                license=aq_license,
                inclusion="project template (LIC-01)",
                source=str(standards.get("repository", "")),
                notice=f"{copyright_line}\n\n{_MIT_BODY}".strip(),
                license_text=f"MIT License\n\n{copyright_line}\n\n{_MIT_BODY}".strip(),
            )
        )
    py = targets.get("python", {})
    if py:
        py_entry: dict[str, Any] = next(
            (e for e in targets.get("file", []) if e.get("kind") == "python"), {}
        )
        items.append(
            Component(
                name="CPython (python-build-standalone)",
                version=f"{py.get('version', '')}+{py.get('build', '')}",
                ecosystem="tool",
                license="PSF-2.0",
                inclusion="bundled Python runtime",
                source=str(
                    py_entry.get("source", "https://github.com/astral-sh/python-build-standalone")
                ),
            )
        )
    mw = targets.get("sqlite_multiwriter", {})
    if mw:
        mw_entry: dict[str, Any] = next(
            (e for e in targets.get("file", []) if e.get("tool") == "sqlite-multiwriter"), {}
        )
        mw_notice = (
            (SQLITE_MULTIWRITER_LICENSES / "NOTICE").read_text(encoding="utf-8").strip()
            if (SQLITE_MULTIWRITER_LICENSES / "NOTICE").is_file()
            else ""
        )
        mw_lic = (
            (SQLITE_MULTIWRITER_LICENSES / "LICENSE").read_text(encoding="utf-8").strip()
            if (SQLITE_MULTIWRITER_LICENSES / "LICENSE").is_file()
            else ""
        )
        items.append(
            Component(
                name="sqlite-multiwriter",
                version=str(mw.get("version", "")),
                ecosystem="tool",
                license=str(mw.get("license", "Apache-2.0")),
                inclusion="compiled SQLite extension (/opt/aquarium/lib/multiwriter.so)",
                source=str(mw_entry.get("source", "")),
                notice=mw_notice,
                license_text=mw_lic,
            )
        )
    for key, vendored in sorted(targets.get("vendored", {}).items()):
        if not isinstance(vendored, dict):
            continue
        rel = str(vendored.get("path", ""))
        if rel and not (root / rel).is_file():
            continue
        items.append(
            Component(
                name=key,
                version=str(vendored.get("version", "")),
                ecosystem="vendored",
                license=str(vendored.get("license", "")),
                inclusion=f"vendored browser library ({rel})",
                source=str(vendored.get("source", "")),
            )
        )
    return items


def collect_shipped(root: Path = ROOT) -> list[Component]:
    """Collects every third-party component shipped in the runtime image or browser bundle."""
    policy = load_policy(root)
    targets = tomllib.loads((root / TARGETS_PATH).read_text(encoding="utf-8"))
    components = [
        *collect_targets(root, targets),
        *collect_python(root, policy, targets, include_dev=False),
        *collect_npm(root, policy, include_dev=False),
        *collect_debian(root, policy, targets),
    ]
    order = {"aquarium": 0, "tool": 1, "vendored": 2, "python": 3, "npm": 4, "debian": 5}
    return sorted(
        components,
        key=lambda c: (order.get(c.ecosystem, 9), c.name.lower(), c.version),
    )


def _md_cell(value: str) -> str:
    """Escapes Markdown table separators and line breaks."""
    return " ".join(value.replace("|", "\\|").splitlines())


def render_notices(components: list[Component]) -> str:
    """Renders `THIRD_PARTY_NOTICES.md` from the shipped component list (LIC-05)."""
    lines = [
        "# Third-party notices",
        "",
        "Generated by `scripts/licenses.py generate` (LIC-01, LIC-05); do not edit by hand.",
        "Lists every third-party component shipped in the runtime image or browser bundle.",
        "Debian base-image and runtime sources are provided in the sources release (REL-04).",
        "",
        "## Components",
        "",
        "| Component | Version | Ecosystem | License (SPDX) | Inclusion | Source | Changes |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in components:
        row = " | ".join(
            _md_cell(cell)
            for cell in (
                item.name,
                item.version,
                item.ecosystem,
                item.license,
                item.inclusion,
                item.source,
                item.changes,
            )
        )
        lines.append(f"| {row} |")

    noted = [item for item in components if item.notice and item.ecosystem != "debian"]
    if noted:
        lines.extend(["", "## Notices and attribution", ""])
        for item in noted:
            lines.append(f"### {item.name} {item.version} ({item.license})")
            lines.append("")
            lines.append("```text")
            lines.append(item.notice.strip())
            lines.append("```")
            lines.append("")

    weak = [
        item
        for item in components
        if item.ecosystem in {"python", "npm", "tool", "vendored"}
        and any(tok in item.license for tok in ("LGPL", "MPL", "OFL"))
        and item.license_text
    ]
    if weak:
        lines.extend(["## Weak-copyleft and font license texts", ""])
        for item in weak:
            lines.append(f"### {item.name} {item.version} ({item.license})")
            lines.append("")
            lines.append(f"Source: {item.source}")
            lines.append("")
            lines.append("```text")
            lines.append(item.license_text.strip())
            lines.append("```")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_tinydb(components: list[Component]) -> str:
    """Renders TinyDB JSON for `reference/seed/reference.tinydb` (DAT-07, LIC-01)."""
    records: dict[str, dict[str, Any]] = {}
    texts: dict[str, dict[str, Any]] = {}
    text_id = 0
    for index, item in enumerate(components, 1):
        records[str(index)] = {
            "name": item.name,
            "version": item.version,
            "ecosystem": item.ecosystem,
            "license": item.license,
            "inclusion": item.inclusion,
            "source": item.source,
            "changes": item.changes,
            "notice": item.notice,
        }
        needs_text = item.ecosystem == "aquarium" or (
            item.ecosystem in {"python", "npm", "tool", "vendored"}
            and any(tok in item.license for tok in ("LGPL", "MPL", "OFL"))
        )
        if needs_text and item.license_text:
            text_id += 1
            texts[str(text_id)] = {
                "name": item.name,
                "version": item.version,
                "ecosystem": item.ecosystem,
                "license": item.license,
                "source": item.source,
                "text": item.license_text,
            }
    payload = {"components": records, "license_texts": texts}
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _audit_weak_copyleft(item: Component, policy: LicensePolicy, tag: str) -> list[str]:
    """Checks weak-copyleft runtime approval, source reference and license text (LIC-02)."""
    if item.dev_only:
        return []
    if (item.ecosystem, item.name.lower()) not in policy.approved_weak:
        return [
            f"{tag} ({item.license}): weak copyleft requires an entry in "
            "config/build/licenses.toml [[approved_weak_copyleft]] (LIC-02)"
        ]
    problems: list[str] = []
    if not item.source:
        problems.append(f"{tag}: weak copyleft requires a source reference (LIC-02)")
    if not item.license_text:
        problems.append(f"{tag}: weak copyleft license text missing in metadata (LIC-05)")
    return problems


def _audit_component(item: Component, policy: LicensePolicy) -> list[str]:
    """Checks one component against the license class matrix (LIC-02)."""
    if item.ecosystem == "debian":
        return [] if item.license else [f"debian/{item.name}: missing license metadata"]
    cls = classify_license(item.license, policy)
    tag = f"{item.ecosystem}/{item.name}@{item.version}"
    if cls in {"permissive", "font"} or (cls == "strong_copyleft" and item.dev_only):
        return []
    if cls == "weak_copyleft":
        return _audit_weak_copyleft(item, policy, tag)
    if cls == "strong_copyleft":
        return [f"{tag} ({item.license}): strong copyleft may not be imported or bundled (LIC-02)"]
    if cls == "network_copyleft":
        return [f"{tag} ({item.license}): network copyleft is refused (LIC-02)"]
    return [f"{tag}: unknown or missing license {item.license!r} (LIC-02)"]


def audit(root: Path = ROOT, *, check_drift: bool = True) -> list[str]:
    """Audits every shipped and development component and optionally checks file drift (QUA-14)."""
    policy = load_policy(root)
    targets = tomllib.loads((root / TARGETS_PATH).read_text(encoding="utf-8"))
    shipped = collect_shipped(root)
    all_py = collect_python(root, policy, targets, include_dev=True)
    all_npm = collect_npm(root, policy, include_dev=True)
    dev_only = [c for c in [*all_py, *all_npm] if c.dev_only]

    problems: list[str] = []
    for item in [*shipped, *dev_only]:
        problems.extend(_audit_component(item, policy))

    shipped_keys = {(c.ecosystem, c.name.lower()) for c in shipped}
    for key in sorted(policy.approved_weak):
        if key not in shipped_keys:
            problems.append(
                f"{key[0]}/{key[1]}: stale [[approved_weak_copyleft]] entry in "
                "config/build/licenses.toml (package is not shipped)"
            )

    if check_drift:
        notices_file = root / NOTICES_PATH
        tinydb_file = root / REFERENCE_TINYDB_PATH
        if not notices_file.is_file() or notices_file.read_text(encoding="utf-8") != render_notices(
            shipped
        ):
            problems.append("THIRD_PARTY_NOTICES.md is out of date; run scripts/licenses generate")
        if not tinydb_file.is_file() or tinydb_file.read_text(encoding="utf-8") != render_tinydb(
            shipped
        ):
            problems.append(
                "reference/seed/reference.tinydb is out of date; run scripts/licenses generate"
            )
    return problems


def _safe_filename(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("_")


def collect_image_licenses(root: Path, out: Path, *, top_files_dir: Path | None = None) -> int:
    """Writes the runtime image's license collection below `out` from shipped files (LIC-05).

    Reads only `LICENSE`, `THIRD_PARTY_NOTICES.md` and `reference/seed/reference.tinydb` so it
    works inside the Dockerfile `build` stage without network, `node_modules` or `toolchain/`.
    """
    out.mkdir(parents=True, exist_ok=True)
    top = top_files_dir or root
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        src = top / name
        if src.is_file():
            shutil.copyfile(src, out / name)
    tinydb = json.loads((root / REFERENCE_TINYDB_PATH).read_text(encoding="utf-8"))
    components: list[dict[str, str]] = list(tinydb.get("components", {}).values())
    texts_by_key = {
        (str(entry["ecosystem"]), str(entry["name"])): str(entry["text"])
        for entry in tinydb.get("license_texts", {}).values()
    }
    written = 0
    notices_dir = out / "notices"
    notices_dir.mkdir(exist_ok=True)
    for item in components:
        eco = str(item.get("ecosystem", ""))
        name = str(item.get("name", ""))
        lic = str(item.get("license", ""))
        notice = str(item.get("notice", ""))
        lic_text = texts_by_key.get((eco, name), "")
        if eco == "aquarium":
            aq_dir = out / "aquarium-template"
            aq_dir.mkdir(exist_ok=True)
            (aq_dir / "LICENSE").write_text((lic_text or notice) + "\n", encoding="utf-8")
            written += 1
            continue
        if eco == "debian":
            continue
        if not (notice or lic_text):
            continue
        parts = [
            f"Component: {name} {item.get('version', '')}",
            f"Ecosystem: {eco}",
            f"License: {lic}",
            f"Source: {item.get('source', '')}",
        ]
        if notice:
            parts.extend(["", "NOTICE:", notice])
        if lic_text:
            parts.extend(["", "LICENSE:", lic_text])
        target = notices_dir / f"{_safe_filename(eco)}-{_safe_filename(name)}.txt"
        target.write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8")
        written += 1
    return written


def generate(root: Path = ROOT) -> tuple[int, Path, Path]:
    """Writes `THIRD_PARTY_NOTICES.md` and `reference/seed/reference.tinydb`."""
    components = collect_shipped(root)
    notices = root / NOTICES_PATH
    tinydb = root / REFERENCE_TINYDB_PATH
    tinydb.parent.mkdir(parents=True, exist_ok=True)
    notices.write_text(render_notices(components), encoding="utf-8")
    tinydb.write_text(render_tinydb(components), encoding="utf-8")
    return len(components), notices, tinydb


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """CLI entry point for `scripts/licenses.py`."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("generate", help="write THIRD_PARTY_NOTICES.md and reference.tinydb")
    audit_cmd = sub.add_parser("audit", help="check all licenses and verify generated files")
    audit_cmd.add_argument(
        "--no-drift", action="store_true", help="skip checking THIRD_PARTY_NOTICES.md/tinydb drift"
    )
    collect_cmd = sub.add_parser("collect", help="write the image license collection to a folder")
    collect_cmd.add_argument("--out", required=True, type=Path, help="target folder")
    collect_cmd.add_argument(
        "--root", default=None, type=Path, help="app root holding reference/seed/reference.tinydb"
    )
    collect_cmd.add_argument(
        "--top-files", default=None, type=Path, help="folder with LICENSE and THIRD_PARTY_NOTICES"
    )
    args = parser.parse_args(argv)

    if args.command == "generate":
        count, notices, tinydb = generate(root)
        sys.stdout.write(f"licenses: {count} shipped components -> {notices.name}, {tinydb.name}\n")
        return 0
    if args.command == "audit":
        problems = audit(root, check_drift=not args.no_drift)
        for problem in problems:
            sys.stderr.write(f"licenses: {problem}\n")
        if problems:
            return 1
        sys.stdout.write("licenses: audit green\n")
        return 0
    if args.command == "collect":
        target_root = args.root if args.root is not None else root
        written = collect_image_licenses(target_root, args.out, top_files_dir=args.top_files)
        sys.stdout.write(f"licenses: collected {written} notice files into {args.out}\n")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
