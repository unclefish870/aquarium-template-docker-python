#!/usr/bin/env python3
"""Shipped component inventory, THIRD_PARTY_NOTICES.md, the reference document and license audit.

Implements LIC-01, LIC-02, LIC-05 and QUA-14 from one inventory:
- `generate` writes `THIRD_PARTY_NOTICES.md` and the reference document `REFERENCE_PATH` for the
  About page (DAT-07), covering only what ships in the runtime image or browser bundle.
- `audit` checks every shipped and development component against the license matrix of
  `config/build/licenses.toml`, verifies weak-copyleft approvals and checks that the generated
  files are up to date (verify and full gates, QUA-14). A component the user decided to keep
  against a duty of its license (`[[user_decision]]`, PRI-08) is reported as a warning and blocks
  nothing.
- `collect --out <dir>` writes the runtime image's license collection (`LICENSE`,
  `THIRD_PARTY_NOTICES.md`, the Aquarium template's MIT notice, NOTICE files of Apache-2.0
  components, weak-copyleft license texts with source references, OFL-1.1 font licenses, and the
  license texts of the Rust crates and libraries compiled into the shipped binaries, each text
  once in `notices/texts/`).

What the binaries compile in (the Rust crates and libraries of the runtime wheels, the libraries
in CPython) and the Debian packages come from inventories that `scripts/toolchain.py update`
writes for every image architecture; nothing is read from the running system.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import re
import shutil
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Any (QUA-02): TOML files and package.json as they are read.
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = Path("config/build/licenses.toml")
TARGETS_PATH = Path("config/build/targets.toml")
# The tools of the source packages and SBOMs scripts/update_toolchain update writes into
# targets.toml; every other source archive belongs to a program of the project (LIC-04).
TOOLCHAIN_SOURCE_TOOLS = frozenset({"debian", "npm", "syft"})
PYPROJECT_PATH = Path("pyproject.toml")
UV_LOCK_PATH = Path("uv.lock")
PACKAGE_JSON_PATH = Path("frontend/package.json")
PACKAGE_LOCK_PATH = Path("frontend/package-lock.json")
NOTICES_PATH = Path("THIRD_PARTY_NOTICES.md")
REFERENCE_PATH = Path("reference/seed/reference.tinydb")  # aquarium:variant reef
DEBIAN_INVENTORY_PATH = Path("config/build/debian_runtime.toml")
BUNDLED_INVENTORY_PATH = Path("config/build/bundled_runtime.toml")
# aquarium:begin variant reef
# The dev and build stages copy the extension's LICENSE and NOTICE here (Dockerfile, stage native).
SQLITE_MULTIWRITER_LICENSES = Path("/opt/aquarium/licenses/sqlite-multiwriter")
# aquarium:end variant reef
ARCH_NAMES = {"x86_64": "x86-64", "aarch64": "ARM64"}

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

# The ecosystems whose components are linked or bundled into the program (LIC-02).
_LINKED = frozenset({"python", "npm", "tool", "vendored", "cargo", "native"})
_SPDX_TOKENS = re.compile(r"\(|\)|\bAND\b|\bOR\b|\bWITH\b|[A-Za-z0-9.+-]+")
_MAX_NOTICE_CHARS = 16000
_MAX_SHORT_LICENSE_CHARS = 80


@dataclass(frozen=True, slots=True)
class SharedText:
    """A license text that several compiled-in components ship with, kept once (LIC-05).

    `id` is the start of its SHA-256, `files` the names it ships as.
    """

    id: str
    files: tuple[str, ...]
    text: str


@dataclass(frozen=True, slots=True)
class Component:
    """One shipped or development third-party component."""

    name: str
    version: str
    ecosystem: str
    license: str
    inclusion: str
    source: str
    kind: str = ""
    part_of: str = ""
    changes: str = "unchanged"
    notice: str = ""
    license_text: str = ""
    dev_only: bool = False
    texts: tuple[SharedText, ...] = ()
    # A vendor program's source archives in targets.toml: file, version, where it goes (LIC-04).
    release_sources: tuple[tuple[str, str, str], ...] = ()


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
    native_wheels: dict[str, str]
    # The user's own decisions to keep a component against a duty (PRI-08): warnings, not problems.
    # By ecosystem, name and version: npm may ship two versions of one package.
    decisions: dict[tuple[str, str, str], dict[str, str]] = field(default_factory=dict)


def normalize_package(name: str) -> str:
    """Normalizes a Python package name per PEP 503."""
    return re.sub(r"[-_.]+", "-", name).lower()


def policy_name(ecosystem: str, name: str) -> str:
    """A component's name as the policy and the collections compare it: PEP 503 for Python."""
    return normalize_package(name) if ecosystem == "python" else name.lower()


def _policy_key(item: dict[str, Any]) -> tuple[str, str]:
    return str(item["ecosystem"]), policy_name(str(item["ecosystem"]), str(item["name"]))


def load_policy(root: Path = ROOT) -> LicensePolicy:
    """Loads `config/build/licenses.toml` below `root`."""
    data = tomllib.loads((root / CONFIG_PATH).read_text(encoding="utf-8"))
    policy = data["policy"]
    approved = {
        _policy_key(item): {k: str(v) for k, v in item.items()}
        for item in data.get("approved_weak_copyleft", [])
    }
    overrides = {
        _policy_key(item): {k: str(v) for k, v in item.items()}
        for item in data.get("metadata_override", [])
    }
    extra = {_policy_key(item): str(item["note"]) for item in data.get("extra_notice", [])}
    native = {
        normalize_package(str(item["name"])): str(item["version"])
        for item in data.get("native_wheel", [])
    }
    decisions = {
        (*_policy_key(item), str(item.get("version", ""))): {k: str(v) for k, v in item.items()}
        for item in data.get("user_decision", [])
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
        native_wheels=native,
        decisions=decisions,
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
            if not is_dev:
                raise InventoryError(
                    f"the runtime package {name} is not installed here; run it in the dev container"
                ) from None
            items.append(
                Component(
                    name=name,
                    version=version,
                    ecosystem="python",
                    license=override.get("license", ""),
                    inclusion="dev dependency",
                    source=override.get("source", f"https://pypi.org/project/{name}/"),
                    kind="dev",
                    dev_only=True,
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
                kind="dev" if is_dev else "python_wheel" if name in self_provided else "python",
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
        if not is_dev and not (pkg_dir / "package.json").is_file():
            raise InventoryError(
                f"frontend/{path} is missing; install the npm packages "
                "(scripts/dev scripts/vue.py build)"
            )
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
            kind="dev" if is_dev else "npm",
            notice=notice,
            license_text=lic_text,
            dev_only=is_dev,
        )
    return sorted(dedup.values(), key=lambda c: (c.name.lower(), c.version))


# DEP-5 short names that are not SPDX identifiers as they stand, and their SPDX identifier.
_DEP5_TO_SPDX = {
    "expat": "MIT",
    "mit/x11": "X11",
    "zlib": "Zlib",
    "artistic": "Artistic-1.0-Perl",
    "public-domain": "LicenseRef-public-domain",
    "psf-2": "PSF-2.0",
    "python": "PSF-2.0",
    "apache-2": "Apache-2.0",
    "artistic-2": "Artistic-2.0",
    "bsl-1": "BSL-1.0",
    # Without a version, the GPL means any version and the LGPL any from 2.0 on (DEP-5).
    "gpl": "GPL-1.0-or-later",
    "lgpl": "LGPL-2.0-or-later",
}
# SPDX identifiers that the Debian copyright files of the base image and runtime use, spelled as
# SPDX spells them (DEP-5 is case-insensitive).
_SPDX_KNOWN = {
    name.lower(): name
    for name in (
        "0BSD", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "BSD-4-Clause", "BSD-4-Clause-UC",
        "BSL-1.0", "Beerware", "CC0-1.0", "FSFAP", "FSFULLR", "ISC", "Latex2e", "MIT", "MPL-2.0",
        "OpenLDAP-2.8", "PostgreSQL", "Sleepycat", "SunPro", "TCL", "Unicode-DFS-2016", "X11",
        "Zlib", "curl", "Ms-PL", "BSD-3-Clause-Attribution", "GAP", "Unlicense", "MIT-CMU",
        "FSFUL", "CC-BY-3.0", "Artistic-2.0", "Kazlib", "BSD-2-Clause-NetBSD",
    )
}  # fmt: skip
_DEP5_NO_INVARIANTS = re.compile(
    r"(?i)^(?:GFDL-(\d\.\d)(\+)?-no-invariants?|GFDL-NIV-(\d\.\d)(\+)?)$"
)
_DEP5_VERSIONED = re.compile(r"(?i)^(A?L?GPL|GFDL)-(\d)(?:\.(\d))?(\+|-only|-or-later)?$")


def debian_spdx(raw: str) -> str:
    """Turns the License fields of a Debian copyright file into one SPDX expression (LIC-05).

    Every license named counts, whether the file joins them with `and`, `or` or a comma, so the
    expression lists them all with AND, sorted; an exception after `with` stays out, a name that
    SPDX does not know becomes `LicenseRef-<name>`.
    """
    found: set[str] = set()
    for part in re.split(r"(?i)\s+(?:and|or)\s+|,\s*|\s+AND\s+", raw):
        name = re.sub(r"(?i)^(?:and|or)\s+", "", part.strip())
        name = re.split(r"(?i)[\s-]+with[\s-]+", name, maxsplit=1)[0].strip().rstrip(",-")
        if not name:
            continue
        low = name.lower()
        if low in _DEP5_TO_SPDX:
            found.add(_DEP5_TO_SPDX[low])
        elif low in _SPDX_KNOWN:
            found.add(_SPDX_KNOWN[low])
        elif match := _DEP5_NO_INVARIANTS.match(name):
            version, later = match.group(1) or match.group(3), match.group(2) or match.group(4)
            found.add(f"GFDL-{version}-no-invariants-{'or-later' if later else 'only'}")
        elif match := _DEP5_VERSIONED.match(name):
            family, major, minor, later = match.groups()
            if family.upper() == "LGPL" and major == "2" and minor is None:
                minor = "0"
            suffix = "or-later" if later in ("+", "-or-later") else "only"
            found.add(f"{family.upper()}-{major}.{minor or '0'}-{suffix}")
        else:
            found.add("LicenseRef-" + re.sub(r"[^A-Za-z0-9.-]+", "-", name).strip("-"))
    return " AND ".join(sorted(found, key=str.lower))


class InventoryError(RuntimeError):
    """A source the inventory needs is missing; the inventory is never written incomplete."""


def _architectures(targets: dict[str, Any]) -> list[str]:
    """The image architectures of [toolchain], in a fixed order (PLN-02)."""
    chosen = targets.get("toolchain", {}).get("architectures", [])
    return [arch for arch in ("x86_64", "aarch64") if arch in chosen]


def _per_architecture(values: dict[str, str]) -> str:
    """One value, or each architecture's value when they differ (`3.11-4 (x86-64), …`)."""
    if len(set(values.values())) == 1:
        return next(iter(values.values()))
    return ", ".join(f"{value} ({ARCH_NAMES[arch]})" for arch, value in values.items())


def collect_debian(root: Path, targets: dict[str, Any]) -> list[Component]:
    """Collects the runtime image's Debian packages from config/build/debian_runtime.toml.

    The file holds both architectures, written by `scripts/toolchain.py update`; nothing is read
    from the running system, so the result is the same on every machine (LIC-05).
    """
    runtime = targets.get("debian_packages", {}).get("runtime")
    if runtime is None:
        return []
    path = root / DEBIAN_INVENTORY_PATH
    if not path.is_file():
        raise InventoryError(
            f"{DEBIAN_INVENTORY_PATH} is missing; run scripts/update_toolchain update"
        )
    packages = tomllib.loads(path.read_text(encoding="utf-8")).get("package", {})
    snapshot = str(targets.get("debian_packages", {}).get("snapshot", ""))
    source_ref = f"Debian snapshot {snapshot} (source packages in each release's sources, REL-04)"
    wanted = {"base image", *runtime}
    if unknown := sorted(set(runtime) - {r for p in packages.values() for r in p["needed_by"]}):
        raise InventoryError(
            f"{DEBIAN_INVENTORY_PATH} lacks {', '.join(unknown)}; "
            "run scripts/update_toolchain update"
        )
    items: list[Component] = []
    for name, entry in sorted(packages.items()):
        if not wanted & set(entry["needed_by"]):
            continue
        versions = {arch: str(entry[arch]) for arch in _architectures(targets) if arch in entry}
        if len(versions) != len(_architectures(targets)):
            raise InventoryError(
                f"{DEBIAN_INVENTORY_PATH}: {name} lacks an architecture; "
                "run scripts/update_toolchain update"
            )
        base = "base image" in entry["needed_by"]
        items.append(
            Component(
                name=name,
                version=_per_architecture(versions),
                ecosystem="debian",
                license=debian_spdx(str(entry.get("license", "")))
                or f"LicenseRef-see-usr-share-doc-{name}-copyright",
                inclusion="Debian base image package" if base else "Debian runtime package",
                kind="debian_base" if base else "debian_runtime",
                source=source_ref,
                notice=f"Copyright and license text in /usr/share/doc/{name}/copyright.",
            )
        )
    return items


def read_bundled(root: Path, targets: dict[str, Any]) -> dict[str, Any]:
    """Reads config/build/bundled_runtime.toml for the Python build of targets.toml (LIC-05)."""
    path = root / BUNDLED_INVENTORY_PATH
    if not path.is_file():
        raise InventoryError(
            f"{BUNDLED_INVENTORY_PATH} is missing; run scripts/update_toolchain update"
        )
    data: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
    py = targets.get("python", {})
    wanted = f"{py.get('version', '')}+{py.get('build', '')}"
    if py and data.get("python", {}).get("version") != wanted:
        raise InventoryError(
            f"{BUNDLED_INVENTORY_PATH} is for Python {data.get('python', {}).get('version')}, "
            f"not {wanted}; run scripts/update_toolchain update"
        )
    return data


def _compiled(name: str) -> bool:
    """Whether the installed distribution of a Python package has a compiled part."""
    try:
        files = importlib.metadata.distribution(name).files or []
    except importlib.metadata.PackageNotFoundError:
        return False
    return any(str(file).endswith(".so") or ".so." in str(file) for file in files)


def collect_bundled(root: Path, targets: dict[str, Any]) -> list[Component]:
    """Collects what the shipped binaries compile in, from config/build/bundled_runtime.toml.

    The Rust crates and libraries of the runtime wheels with a compiled part and the libraries in
    CPython, per architecture (LIC-05), each with the license texts it ships with (kept once in
    the inventory, `[text.<id>]`). A wheel the inventory names for another version, an installed
    runtime package with a compiled part that it does not name, and a text it does not hold stop
    the inventory.
    """
    data = read_bundled(root, targets)
    runtime, _, versions = _reach_python(root)
    wheels = data.get("wheel", {})
    problems = [
        f"{name} {wheel['version']} (uv.lock has {versions[name]})"
        for name, wheel in sorted(wheels.items())
        if name in runtime and wheel["version"] != versions[name]
    ]
    problems += [
        f"{name} (not in it, but compiled)"
        for name in sorted(runtime)
        if name not in wheels and _compiled(name)
    ]
    if problems:
        raise InventoryError(
            f"{BUNDLED_INVENTORY_PATH} is out of date for {', '.join(problems)}; "
            "run scripts/update_toolchain update"
        )
    every = _architectures(targets)
    kept = data.get("text", {})
    items: list[Component] = []
    for entry in data.get("component", []):
        if missing := [i for i in entry.get("texts", []) if i not in kept]:
            raise InventoryError(
                f"{BUNDLED_INVENTORY_PATH}: {entry['name']} {entry['version']} names the license "
                f"text {', '.join(missing)}, which it does not hold; run scripts/update_toolchain "
                "update"
            )
        hosts = [h for h in entry["part_of"] if h == "python" or h in runtime]
        if not hosts:
            continue
        names = [
            f"CPython ({', '.join(entry.get('modules', []))})" if h == "python" else h
            for h in hosts
        ]
        within = ", ".join(names)
        only = [a for a in every if a in entry.get("architectures", every)]
        place = (
            within
            if only == every
            else f"{within}, {' and '.join(ARCH_NAMES[a] for a in only)} only"
        )
        rust = entry["ecosystem"] == "cargo"
        items.append(
            Component(
                name=str(entry["name"]),
                version=str(entry["version"]),
                ecosystem=str(entry["ecosystem"]),
                license=str(entry.get("license", "")),
                inclusion=f"{'Rust crate' if rust else 'library'} compiled into {place}",
                source=str(entry.get("source", "")),
                kind="rust_crate" if rust else "native_library",
                part_of=within,
                texts=tuple(
                    SharedText(
                        id=str(key),
                        files=tuple(str(f) for f in kept[key].get("files", [])),
                        text=str(kept[key]["text"]),
                    )
                    for key in entry.get("texts", [])
                ),
            )
        )
    return items


def _changes(name: str, version: str) -> str:
    """What Aquarium changed in a component: its patch, when the version has its label (STK-08)."""
    upstream, _, label = version.partition("+patched.")
    return f"changed: config/build/patches/{name}-{upstream}.patch" if label else "unchanged"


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
                kind="template",
                notice=f"{copyright_line}\n\n{_MIT_BODY}".strip(),
                license_text=f"MIT License\n\n{copyright_line}\n\n{_MIT_BODY}".strip(),
            )
        )
    py = targets.get("python", {})
    if py:
        bundled = read_bundled(root, targets)["python"]
        archives = {
            str(e["arch"]): str(e["source"])
            for e in targets.get("file", [])
            if e.get("kind") == "python" and e.get("arch") in _architectures(targets)
        }
        items.append(
            Component(
                name="CPython (python-build-standalone)",
                version=f"{py.get('version', '')}+{py.get('build', '')}",
                ecosystem="tool",
                license=str(bundled["license"]),
                inclusion="bundled Python runtime",
                source=_per_architecture(dict(sorted(archives.items(), reverse=True)))
                if archives
                else "https://github.com/astral-sh/python-build-standalone",
                kind="python_runtime",
                notice=str(bundled.get("text", "")),
            )
        )
    # aquarium:begin variant reef
    mw = targets.get("sqlite_multiwriter", {})
    if mw:
        mw_entry: dict[str, Any] = next(
            (e for e in targets.get("file", []) if e.get("tool") == "sqlite-multiwriter"), {}
        )
        if not (SQLITE_MULTIWRITER_LICENSES / "NOTICE").is_file():
            raise InventoryError(
                f"{SQLITE_MULTIWRITER_LICENSES} is missing; run it in the dev container"
            )
        mw_notice = (SQLITE_MULTIWRITER_LICENSES / "NOTICE").read_text(encoding="utf-8").strip()
        mw_lic = (SQLITE_MULTIWRITER_LICENSES / "LICENSE").read_text(encoding="utf-8").strip()
        items.append(
            Component(
                name="sqlite-multiwriter",
                version=str(mw.get("version", "")),
                ecosystem="tool",
                license=str(mw.get("license", "Apache-2.0")),
                inclusion="compiled SQLite extension (/opt/aquarium/lib/multiwriter.so)",
                source=str(mw_entry.get("source", "")),
                kind="extension",
                changes=_changes("sqlite-multiwriter", str(mw.get("version", ""))),
                notice=mw_notice,
                license_text=mw_lic,
            )
        )
    # aquarium:end variant reef
    items += _vendor_programs(targets)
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
                kind="vendored",
            )
        )
    return items


def _vendor_programs(targets: dict[str, Any]) -> list[Component]:
    """The vendor programs the project adds (`update_toolchain add --license`), one per tool.

    They are installed in `/opt/aquarium/bin/<tool>` of the runtime image, their license text in
    `/opt/aquarium/licenses/<tool>/` (the build copies it from the vendor's archive). A source
    archive the project added for one (`add --kind source`) is named with its source (LIC-04).
    """
    tools: dict[str, list[dict[str, Any]]] = {}
    archives: dict[str, list[dict[str, Any]]] = {}
    for entry in targets.get("file", []):
        if entry.get("kind") == "tool" and entry.get("license"):
            tools.setdefault(str(entry["tool"]), []).append(entry)
        elif entry.get("kind") == "source":
            archives.setdefault(str(entry.get("tool", "")), []).append(entry)
    items = []
    for tool, entries in sorted(tools.items()):
        first = entries[0]
        sources = {str(e["arch"]): str(e.get("source", "")) for e in entries}
        source = (
            _per_architecture(dict(sorted(sources.items(), reverse=True)))
            if len(sources) > 1
            else next(iter(sources.values()))
        )
        own = sorted(archives.get(tool, []), key=lambda e: str(e["name"]))
        if own:
            names = ", ".join(str(e["name"]) for e in own)
            source += f"; complete source: {names} in the sources attachment of the release"
        items.append(
            Component(
                name=tool,
                version=str(first.get("version", "")),
                ecosystem="tool",
                license=str(first["license"]),
                inclusion=f"vendor program (/opt/aquarium/bin/{tool}, license in "
                f"/opt/aquarium/licenses/{tool}/)",
                source=source,
                kind="vendor_program",
                release_sources=tuple(
                    (str(e["name"]), str(e.get("version", "")), str(e.get("from", ""))) for e in own
                ),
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
        *collect_debian(root, targets),
        *collect_bundled(root, targets),
    ]
    order = {
        "aquarium": 0,
        "tool": 1,
        "native": 2,
        "vendored": 3,
        "python": 4,
        "cargo": 5,
        "npm": 6,
        "debian": 7,
    }
    return sorted(
        components,
        key=lambda c: (order.get(c.ecosystem, 9), c.name.lower(), c.version),
    )


def _md_cell(value: str) -> str:
    """Escapes Markdown table separators and line breaks."""
    return " ".join(value.replace("|", "\\|").splitlines())


def shared_texts(components: list[Component]) -> list[tuple[SharedText, list[Component]]]:
    """Returns each shared license text once, with the components that ship it, in their order."""
    found: dict[str, tuple[SharedText, list[Component]]] = {}
    for item in components:
        for text in item.texts:
            found.setdefault(text.id, (text, []))[1].append(item)
    return list(found.values())


def _fence(text: str) -> str:
    """A Markdown code fence longer than any run of backticks in the text."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def render_notices(components: list[Component]) -> str:
    """Renders `THIRD_PARTY_NOTICES.md` from the shipped component list (LIC-05)."""
    lines = [
        "# Third-party notices",
        "",
        "Generated by `scripts/licenses.py generate` (LIC-01, LIC-05); do not edit by hand.",
        "Lists every third-party component shipped in the runtime image or browser bundle.",
        "Debian base-image and runtime sources are provided in the sources attachment of each",
        "release (REL-04).",
        "A Debian package lists every license its copyright file names, as SPDX identifiers",
        "(`LicenseRef-…` where SPDX has none); the full texts are in /usr/share/doc in the image.",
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

    shared = shared_texts(components)
    if shared:
        lines.extend(
            [
                "## License texts of the compiled-in components",
                "",
                "The Rust crates and libraries compiled into the shipped binaries come with",
                "these license texts; each stands here once, with every component that ships it.",
                "",
            ]
        )
        for text, users in shared:
            fence = _fence(text.text)
            lines.append(f"### Text {text.id} ({', '.join(text.files)})")
            lines.append("")
            lines.append(f"Shipped by: {', '.join(f'{c.name} {c.version}' for c in users)}")
            lines.append("")
            lines.extend([f"{fence}text", text.text, fence, ""])

    weak = [
        item
        for item in components
        if item.ecosystem in _LINKED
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


def render_reference(components: list[Component]) -> str:
    """Renders the reference document of the About page (DAT-07, LIC-01).

    A component names the shared license texts it ships with (`texts`); each stands once in
    the table `notice_texts` (LIC-05).
    """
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
            "kind": item.kind,
            "part_of": item.part_of,
            "source": item.source,
            "changes": item.changes,
            "notice": item.notice,
            "texts": [text.id for text in item.texts],
        }
        needs_text = item.ecosystem == "aquarium" or (
            item.ecosystem in _LINKED and any(tok in item.license for tok in ("LGPL", "MPL", "OFL"))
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
    shared = {
        str(index): {"id": text.id, "files": list(text.files), "text": text.text}
        for index, (text, _) in enumerate(
            sorted(shared_texts(components), key=lambda pair: pair[0].id), 1
        )
    }
    payload = {"components": records, "license_texts": texts, "notice_texts": shared}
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
    approved = policy.approved_weak[(item.ecosystem, item.name.lower())].get("license", "")
    if approved != item.license:
        problems.append(
            f"{tag}: the approval in config/build/licenses.toml is for {approved!r}, the package "
            f"now says {item.license!r}; decide again (LIC-02)"
        )
    if not item.source:
        problems.append(f"{tag}: weak copyleft requires a source reference (LIC-02)")
    if not item.license_text:
        problems.append(f"{tag}: weak copyleft license text missing in metadata (LIC-05)")
    return problems


def _audit_vendor_copyleft(item: Component, policy: LicensePolicy, cls: str, tag: str) -> list[str]:
    """Checks that a copyleft vendor program has the source of its version in the release (LIC-04).

    The address of its download is no source: the archive itself goes into the sources attachment.
    A weak-copyleft program needs the user's approval too; network copyleft is the user's
    decision before it is added (LIC-02).
    """
    if not item.release_sources:
        return [
            f"{tag} ({item.license}): a copyleft program from its vendor needs its complete "
            "source in the release; add it with scripts/update_toolchain add --kind source "
            f"--tool {item.name} --arch any --version {item.version} <url>, or take a program "
            "under a permissive license or Debian's package (LIC-03, LIC-04)"
        ]
    problems = [
        f"{tag}: its source {name} is for version {version}; add the source of "
        f"{item.version} (LIC-04)"
        for name, version, _ in item.release_sources
        if version != item.version
    ]
    problems += [
        f'{tag}: its source {name} must go into the sources attachment (from = "sources", LIC-04)'
        for name, _, origin in item.release_sources
        if origin != "sources"
    ]
    if cls == "weak_copyleft":
        approved = policy.approved_weak.get(
            (item.ecosystem, policy_name(item.ecosystem, item.name))
        )
        if approved is None:
            problems.append(
                f"{tag} ({item.license}): weak copyleft requires an entry in "
                "config/build/licenses.toml [[approved_weak_copyleft]] (LIC-02)"
            )
        elif approved.get("license", "") != item.license:
            problems.append(
                f"{tag}: the approval in config/build/licenses.toml is for "
                f"{approved.get('license', '')!r}, the program now says {item.license!r}; "
                "decide again (LIC-02)"
            )
    return problems


# The classes the program never imports, links or bundles, and why (LIC-02).
_REFUSED = {
    "strong_copyleft": "strong copyleft may not be imported or bundled",
    "network_copyleft": "network copyleft is refused",
}


def _audit_component(item: Component, policy: LicensePolicy) -> list[str]:
    """Checks one component against the license class matrix (LIC-02)."""
    if item.ecosystem == "debian":
        return [] if item.license else [f"debian/{item.name}: missing license metadata"]
    cls = classify_license(item.license, policy)
    tag = f"{item.ecosystem}/{item.name}@{item.version}"
    if cls in {"permissive", "font"} or (cls == "strong_copyleft" and item.dev_only):
        return []
    # A copyleft program the code only calls is a separate program (LIC-03); its complete source
    # goes with the release (LIC-04).
    if item.kind == "vendor_program" and cls.endswith("copyleft"):
        return _audit_vendor_copyleft(item, policy, cls, tag)
    if cls == "weak_copyleft":
        return _audit_weak_copyleft(item, policy, tag)
    if cls in _REFUSED:
        return [f"{tag} ({item.license}): {_REFUSED[cls]} (LIC-02)"]
    return [f"{tag}: unknown or missing license {item.license!r} (LIC-02)"]


def _audit_stale_sources(targets: dict[str, Any], policy: LicensePolicy) -> list[str]:
    """Finds source archives the release would ship wrongly (LIC-04).

    Of a program the project no longer ships, and of another version than a program under a
    license without copyleft ships: its notice would name an old archive as its complete source.
    A copyleft program's archive of another version is a problem of the program itself.
    """
    files = targets.get("file", [])
    programs = {e.get("tool"): e for e in files if e.get("kind") == "tool" and e.get("license")}
    problems = []
    for e in files:
        if e.get("kind") != "source" or e.get("tool") in TOOLCHAIN_SOURCE_TOOLS:
            continue
        program = programs.get(e.get("tool"))
        if program is None:
            problems.append(
                f"{e['name']}: stale source archive in config/build/targets.toml ({e.get('tool')} "
                "is no program of the project); remove its entry"
            )
        elif str(e.get("version", "")) != str(program.get("version", "")) and not classify_license(
            str(program["license"]), policy
        ).endswith("copyleft"):
            problems.append(
                f"{e['name']}: stale source archive in config/build/targets.toml (for "
                f"{e.get('tool')} {e.get('version')}, which ships {program.get('version')}); "
                "remove its entry"
            )
    return problems


def _audit_vendor_entries(targets: dict[str, Any]) -> list[str]:
    """Finds a vendor program whose architectures ship different versions or licenses.

    The inventory, the notices and the source in the release name one version and one license
    of a program (LIC-01, LIC-04).
    """
    programs: dict[str, list[dict[str, Any]]] = {}
    for e in targets.get("file", []):
        if e.get("kind") == "tool" and e.get("license"):
            programs.setdefault(str(e["tool"]), []).append(e)
    problems = []
    for tool, entries in sorted(programs.items()):
        for key in ("version", "license"):
            values = sorted({str(e.get(key, "")) for e in entries})
            if len(values) > 1:
                problems.append(
                    f"tool/{tool}: its architectures ship the {key}s {', '.join(values)} in "
                    f"config/build/targets.toml; give every architecture the same {key} "
                    "(LIC-01, LIC-04)"
                )
    return problems


def _audit_native_wheels(
    policy: LicensePolicy, runtime: set[str], versions: dict[str, str]
) -> list[str]:
    """Checks that every [[native_wheel]] entry is for a shipped wheel and its locked version."""
    problems = []
    for name, version in sorted(policy.native_wheels.items()):
        if name not in runtime:
            problems.append(
                f"python/{name}: stale [[native_wheel]] entry in config/build/licenses.toml "
                "(package is not shipped)"
            )
        elif version != versions.get(name):
            problems.append(
                f"python/{name}: [[native_wheel]] in config/build/licenses.toml is for {version}, "
                f"uv.lock has {versions.get(name)}; check what the new wheel compiles in (LIC-05)"
            )
    return problems


def audit(root: Path = ROOT, *, check_drift: bool = True) -> list[str]:
    """The problems of `audit_report`: what blocks the verify and full gates and a release."""
    return audit_report(root, check_drift=check_drift)[0]


def _decided(items: list[Component], policy: LicensePolicy) -> tuple[list[str], list[str]]:
    """Checks every component; what the user decided to keep becomes a warning (PRI-08).

    A decision holds for the component, version and license it was made for; for another it is
    a problem, and so is one for a component that no longer needs it.
    """
    problems: list[str] = []
    warnings: list[str] = []
    used: set[tuple[str, str, str]] = set()
    for item in items:
        found = _audit_component(item, policy)
        key = (item.ecosystem, policy_name(item.ecosystem, item.name), item.version)
        others = sorted(k for k in policy.decisions if k[:2] == key[:2] and k != key)
        decision = policy.decisions.get(key)
        if not found or (decision is None and not others):
            problems.extend(found)
            continue
        used.update([key] if decision else others)
        if decision is None or decision.get("license") != item.license:
            made = decision or policy.decisions[others[0]]
            problems.extend(found)
            problems.append(
                f"{item.ecosystem}/{item.name}: the user's decision in config/build/licenses.toml "
                f"[[user_decision]] is for {made.get('version')} ({made.get('license')}), "
                f"now {item.version} ({item.license}); decide again (PRI-08)"
            )
            continue
        warnings.extend(
            f"{problem}; kept by the user's decision of {decision.get('decided', '?')}: "
            f"{decision.get('duty', '?')} (PRI-08)"
            for problem in found
        )
    problems.extend(
        f"{key[0]}/{key[1]}: stale [[user_decision]] entry in config/build/licenses.toml "
        "(the component is not included or meets its license); remove it"
        for key in sorted(set(policy.decisions) - used)
    )
    return problems, warnings


def audit_report(root: Path = ROOT, *, check_drift: bool = True) -> tuple[list[str], list[str]]:
    """Audits every shipped and development component and optionally checks file drift (QUA-14).

    Returns the problems and the warnings: a component the user decided to keep against a duty
    of its license (`[[user_decision]]`, PRI-08) is a warning that blocks nothing.
    """
    policy = load_policy(root)
    targets = tomllib.loads((root / TARGETS_PATH).read_text(encoding="utf-8"))
    shipped = collect_shipped(root)
    all_py = collect_python(root, policy, targets, include_dev=True)
    all_npm = collect_npm(root, policy, include_dev=True)
    dev_only = [c for c in [*all_py, *all_npm] if c.dev_only]

    problems, warnings = _decided([*shipped, *dev_only], policy)

    runtime, _, versions = _reach_python(root)
    problems.extend(_audit_native_wheels(policy, runtime, versions))

    shipped_keys = {(c.ecosystem, policy_name(c.ecosystem, c.name)) for c in shipped}
    for key in sorted(policy.approved_weak):
        if key not in shipped_keys:
            problems.append(
                f"{key[0]}/{key[1]}: stale [[approved_weak_copyleft]] entry in "
                "config/build/licenses.toml (package is not shipped)"
            )
    problems.extend(_audit_stale_sources(targets, policy))
    problems.extend(_audit_vendor_entries(targets))

    if check_drift:
        notices_file = root / NOTICES_PATH
        reference_file = root / REFERENCE_PATH
        if not notices_file.is_file() or notices_file.read_text(encoding="utf-8") != render_notices(
            shipped
        ):
            problems.append("THIRD_PARTY_NOTICES.md is out of date; run scripts/licenses generate")
        if not reference_file.is_file() or reference_file.read_text(
            encoding="utf-8"
        ) != render_reference(shipped):
            problems.append(f"{REFERENCE_PATH} is out of date; run scripts/licenses generate")
    return problems, warnings


def _safe_filename(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("_")


def _write_shared_texts(notices_dir: Path, shared: dict[str, dict[str, Any]]) -> None:
    """Writes each shared license text once to `texts/` below the notices (LIC-05)."""
    if not shared:
        return
    texts_dir = notices_dir / "texts"
    texts_dir.mkdir(exist_ok=True)
    for key, entry in sorted(shared.items()):
        head = f"Shipped as: {', '.join(str(f) for f in entry.get('files', []))}"
        body = f"{head}\n\n{str(entry['text']).rstrip()}\n"
        (texts_dir / f"{_safe_filename(key)}.txt").write_text(body, encoding="utf-8")


def _notice_file(item: dict[str, Any], lic_text: str, own_texts: list[str]) -> str:
    """The notice file of one component: its facts, NOTICE, license text and shared texts."""
    parts = [
        f"Component: {item.get('name', '')} {item.get('version', '')}",
        f"Ecosystem: {item.get('ecosystem', '')}",
        f"License: {item.get('license', '')}",
        f"Source: {item.get('source', '')}",
    ]
    if notice := str(item.get("notice", "")):
        parts.extend(["", "NOTICE:", notice])
    if lic_text:
        parts.extend(["", "LICENSE:", lic_text])
    if own_texts:
        parts.extend(["", "LICENSE TEXTS (in texts/):"])
        parts.extend(f"texts/{_safe_filename(key)}.txt" for key in own_texts)
    return "\n".join(parts).rstrip() + "\n"


def collect_image_licenses(root: Path, out: Path, *, top_files_dir: Path | None = None) -> int:
    """Writes the runtime image's license collection below `out` from shipped files (LIC-05).

    Reads only `LICENSE`, `THIRD_PARTY_NOTICES.md` and the reference document so it
    works inside the Dockerfile `build` stage without network, `node_modules` or `toolchain/`.
    The license texts that compiled-in components share stand once in `notices/texts/`.
    """
    out.mkdir(parents=True, exist_ok=True)
    top = top_files_dir or root
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        src = top / name
        if src.is_file():
            shutil.copyfile(src, out / name)
    reference = json.loads((root / REFERENCE_PATH).read_text(encoding="utf-8"))
    components: list[dict[str, Any]] = list(reference.get("components", {}).values())
    texts_by_key = {
        (str(entry["ecosystem"]), str(entry["name"])): str(entry["text"])
        for entry in reference.get("license_texts", {}).values()
    }
    shared = {str(entry["id"]): entry for entry in reference.get("notice_texts", {}).values()}
    written = 0
    notices_dir = out / "notices"
    notices_dir.mkdir(exist_ok=True)
    _write_shared_texts(notices_dir, shared)
    for item in components:
        eco = str(item.get("ecosystem", ""))
        name = str(item.get("name", ""))
        notice = str(item.get("notice", ""))
        lic_text = texts_by_key.get((eco, name), "")
        own_texts = [str(key) for key in item.get("texts", [])]
        if unknown := [key for key in own_texts if key not in shared]:
            raise InventoryError(f"{name}: the license texts {', '.join(unknown)} are missing")
        if eco == "aquarium":
            aq_dir = out / "aquarium-template"
            aq_dir.mkdir(exist_ok=True)
            (aq_dir / "LICENSE").write_text((lic_text or notice) + "\n", encoding="utf-8")
            written += 1
        elif eco != "debian" and (notice or lic_text or own_texts):
            # Two versions of one library can ship (one in CPython, one in a wheel).
            label = f"{name}-{item.get('version', '')}" if eco in {"cargo", "native"} else name
            target = notices_dir / f"{_safe_filename(eco)}-{_safe_filename(label)}.txt"
            target.write_text(_notice_file(item, lic_text, own_texts), encoding="utf-8")
            written += 1
    return written


def generate(root: Path = ROOT) -> tuple[int, Path, Path]:
    """Writes `THIRD_PARTY_NOTICES.md` and the reference document."""
    components = collect_shipped(root)
    notices = root / NOTICES_PATH
    reference = root / REFERENCE_PATH
    reference.parent.mkdir(parents=True, exist_ok=True)
    notices.write_text(render_notices(components), encoding="utf-8")
    reference.write_text(render_reference(components), encoding="utf-8")
    return len(components), notices, reference


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """CLI entry point for `scripts/licenses.py`."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("generate", help="write THIRD_PARTY_NOTICES.md and the reference document")
    audit_cmd = sub.add_parser("audit", help="check all licenses and verify generated files")
    audit_cmd.add_argument(
        "--no-drift",
        action="store_true",
        help="skip checking whether the generated files are up to date",
    )
    collect_cmd = sub.add_parser("collect", help="write the image license collection to a folder")
    collect_cmd.add_argument("--out", required=True, type=Path, help="target folder")
    collect_cmd.add_argument(
        "--root", default=None, type=Path, help="app root holding the reference document"
    )
    collect_cmd.add_argument(
        "--top-files", default=None, type=Path, help="folder with LICENSE and THIRD_PARTY_NOTICES"
    )
    args = parser.parse_args(argv)
    try:
        return _run(args, root)
    except InventoryError as error:
        sys.stderr.write(f"licenses: {error}\n")
        return 1


def _run(args: argparse.Namespace, root: Path) -> int:
    """Runs one command of `main`."""
    if args.command == "generate":
        count, notices, reference = generate(root)
        sys.stdout.write(
            f"licenses: {count} shipped components -> {notices.name}, {reference.name}\n"
        )
        return 0
    if args.command == "audit":
        problems, warnings = audit_report(root, check_drift=not args.no_drift)
        for warning in warnings:
            sys.stderr.write(f"licenses: warning: {warning}\n")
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
