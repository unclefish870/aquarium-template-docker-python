"""Update the rest of the toolchain from the pinned versions (REL-02); runs in the dev container.

Started by `scripts/update_toolchain update` and `add`. Python and npm packages are not part of it:
uv.lock and frontend/package-lock.json pin them, and the build installs them from PyPI and npm; the
Debian packages come from the snapshot named in [debian_packages]. What stays is checked here
against the checksum its vendor publishes and entered in config/build/targets.toml. Files that did
not change keep their release (REL-01); new files have none until they are uploaded. A file whose
source URL did not change must keep its checksum. Where the build takes a file from (`from`, REL-03)
is the project's choice and stays, also for a new version of the same tool. Only the architectures
in [toolchain] architectures are loaded (PLN-02).

tools: the programs in [tools] and Python in [python], checked against the SHA-256 that GitHub
    shows for the vendor's release asset, or Node.js's SHASUMS256.txt. Entries of other tools,
    which a project added itself, stay as they are. The browser follows the Playwright pin of
    uv.lock, read from its wheel (checked against the lock); Chrome for Testing publishes no
    checksum, so x86-64 is compared with Google's own copy and ARM64 is recorded on first download.
    Reports a newer Python (QUA-01).
sources: for the sources attachment of the release (REL-04): every file of the source packages
    behind the base images and behind the Debian group `runtime` (resolved with apt against the
    snapshot and the dpkg status of each architecture's base image, which scripts/update_toolchain
    copies to toolchain/.base-image/ with Debian's archive keyring), checked against the signed
    source index; an SPDX SBOM of the base image per architecture (syft, made once per digest); and
    the source archive of each npm package in [npm_sources]. The build never reads them. The
    source archives a project added for its own programs (`add --kind source`) stay as they are.
inventory: config/build/debian_runtime.toml, the Debian packages of the runtime image per
    architecture (the base image's dpkg status and the group `runtime` resolved against the
    snapshot, each package with the roots that need it) and their license from the Debian
    copyright file in this container (LIC-05). And config/build/bundled_runtime.toml, what is
    compiled into the shipped binaries per architecture: the Rust crates and other libraries of the
    runtime wheels with a compiled part (the wheels of uv.lock, checked against its SHA-256, read
    from their SBOM in *.dist-info/sboms/, or from [[native_wheel]] in config/build/licenses.toml
    for exactly the locked version, whose license texts are checked against their SHA-256), and the
    libraries in CPython (PYTHON.json and the license texts of python-build-standalone's full
    archive for the same build, checked against the SHA-256 GitHub shows, with the versions of the
    release's downloads.json), without the modules [python] leaves out. Every Rust crate brings
    the license files it ships with (LICENSE*, COPYING*, NOTICE*): from its archive on crates.io,
    checked against the checksum of the crates.io index (one published without them: from its
    repository at the commit it was packaged from), a Git crate from its repository at the fixed
    commit, a crate of a wheel's own source distribution under the wheel's license files. Equal
    texts are kept once. scripts/licenses.py reads only these files, so the notices are the same
    on every machine and architecture.

split-image: one OCI archive per architecture from a `docker save` of an image pinned by digest
    (SET-08, local only and local first; scripts/mirror_images --save runs it): its root is the
    image's own index with that digest, named so that `docker load` files it under it, and only
    the blobs of that architecture. Every blob is checked against its digest.

add: a file the project brings itself, such as a program behind a tool adapter or a model file:
    loaded from its https source, checked against the vendor's SHA-256 when one is given
    (recorded on first download otherwise), and entered as a file of its own tool; a program
    names its license and version for the license inventory. With --kind source: the complete
    source archive of a program the project added, for exactly the version it ships (LIC-04): it
    goes into the sources attachment of every release, as the source packages do; an earlier
    source of the same program for another version goes.

bundle: the attachments of the release vX.Y.Z (REL-01, REL-04): one archive per architecture
    with what the build takes from the release, the source packages, the SBOMs, the list of every
    file and SHA256SUMS; the files go in unchanged (scripts/update_toolchain release).

Usage:
    python scripts/toolchain.py update [tools] [sources] [inventory]   (all if none named)
    python scripts/toolchain.py add --tool <name> --arch x86_64|aarch64|any [--kind tool|model]
        [--license <SPDX> --version <v>] [--sha256 <hex>] [--from source|release] <https url>
    python scripts/toolchain.py add --kind source --tool <name> --arch any --version <v>
        [--sha256 <hex>] <https url>
    python scripts/toolchain.py bundle --name <name> --version X.Y.Z --out <folder>
    python scripts/toolchain.py split-image --archive <saved.tar> --image <name:tag@digest>
        --arch x86_64|aarch64 --out <file.tar>
"""

import argparse
import base64
import hashlib
import io
import itertools
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from compression import zstd
from http import HTTPStatus
from pathlib import Path

# Any (QUA-02): targets.toml, registry answers and package indexes as they are read.
from typing import IO, Any

import certifi

import licenses as license_tool

ROOT = Path(__file__).resolve().parent.parent
TARGETS = ROOT / "config/build/targets.toml"
TOOLCHAIN = ROOT / "toolchain"
UV_LOCK = ROOT / "uv.lock"
FRONTEND = ROOT / "frontend"
KNOWN_ARCHITECTURES = ("x86_64", "aarch64")


def read_architectures() -> tuple[str, ...]:
    """Return the architectures in [toolchain] of targets.toml (PLN-02), in a fixed order."""
    chosen = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["toolchain"]["architectures"]
    if not chosen or set(chosen) - set(KNOWN_ARCHITECTURES):
        sys.exit(f"toolchain: [toolchain] architectures must be x86_64, aarch64 or both: {chosen}")
    return tuple(arch for arch in KNOWN_ARCHITECTURES if arch in chosen)


ARCHITECTURES = read_architectures()
CHUNK = 1 << 20
ATTEMPTS = 8
TLS = ssl.create_default_context(cafile=certifi.where())
GITHUB_API = "https://api.github.com/repos"
# Tool: repository, release tag and asset per architecture; {v} is the version in [tools].
GITHUB_TOOLS = {
    "actionlint": (
        "rhysd/actionlint",
        "v{v}",
        {
            "x86_64": "actionlint_{v}_linux_amd64.tar.gz",
            "aarch64": "actionlint_{v}_linux_arm64.tar.gz",
        },
    ),
    "gitleaks": (
        "gitleaks/gitleaks",
        "v{v}",
        {"x86_64": "gitleaks_{v}_linux_x64.tar.gz", "aarch64": "gitleaks_{v}_linux_arm64.tar.gz"},
    ),
    "syft": (
        "anchore/syft",
        "v{v}",
        {"x86_64": "syft_{v}_linux_amd64.tar.gz", "aarch64": "syft_{v}_linux_arm64.tar.gz"},
    ),
    "zizmor": (
        "zizmorcore/zizmor",
        "v{v}",
        {
            "x86_64": "zizmor-x86_64-unknown-linux-gnu.tar.gz",
            "aarch64": "zizmor-aarch64-unknown-linux-gnu.tar.gz",
        },
    ),
    # aquarium:begin block external-access
    "oasdiff": (
        "oasdiff/oasdiff",
        "v{v}",
        {"x86_64": "oasdiff_{v}_linux_amd64.tar.gz", "aarch64": "oasdiff_{v}_linux_arm64.tar.gz"},
    ),
    # aquarium:end block external-access
}
NODE = (
    "https://nodejs.org/dist/v{v}/",
    {"x86_64": "node-v{v}-linux-x64.tar.gz", "aarch64": "node-v{v}-linux-arm64.tar.gz"},
)
BROWSER = "chromium-headless-shell"
BROWSER_PATHS = {
    "x86_64": "linux64/chrome-headless-shell-linux64.zip",
    "aarch64": "linux-arm64/chrome-headless-shell-linux-arm64.zip",
}
BROWSER_CDN = "https://cdn.playwright.dev/builds/cft/{v}/"
BROWSER_GOOGLE = "https://storage.googleapis.com/chrome-for-testing-public/{v}/"
PYTHON_REPOSITORY = "astral-sh/python-build-standalone"
PYTHON_ASSET = "cpython-{version}+{build}-{arch}-unknown-linux-gnu-{flavor}.tar.gz"
# The tools `update` manages; files of other tools in targets.toml belong to the project.
MANAGED_TOOLS = frozenset({*GITHUB_TOOLS, "node", BROWSER, "python"})
# The tools of the source packages and SBOMs `update` writes; other source archives are the
# project's own (`add --kind source`) and stay.
SOURCE_TOOLS = license_tool.TOOLCHAIN_SOURCE_TOOLS
FOLDERS = {
    "python": "python",
    "tool": "tools",
    "browser": "browsers",
    "model": "models",
    "wheel": "wheels",
    "license": "wheels",
    "source": "sources",
    "sbom": "sources",
}
# Size zones of REL-03: large files may come directly from their source, very large ones must.
LARGE = 500 * 2**20
VERY_LARGE = 2 * 2**30
SNAPSHOT = "https://snapshot.debian.org/archive/{archive}/{snapshot}/"
# Debian keeps its security updates in an archive of their own; the snapshot mirrors both.
SNAPSHOT_ARCHIVES = ("debian", "debian-security")
ARCHIVES = ("https://deb.debian.org/debian/", "https://security.debian.org/debian-security/")
DEB_ARCHITECTURES = {"x86_64": "amd64", "aarch64": "arm64"}
BASE_STATUS = TOOLCHAIN / ".base-image"
DEBIAN_INVENTORY = ROOT / "config/build/debian_runtime.toml"
BUNDLED_INVENTORY = ROOT / "config/build/bundled_runtime.toml"
LICENSE_POLICY = ROOT / "config/build/licenses.toml"
PYTHON_FULL = "cpython-{version}+{build}-{arch}-unknown-linux-gnu-pgo+lto-full.tar.zst"
PYTHON_DOWNLOADS = (
    "https://raw.githubusercontent.com/astral-sh/python-build-standalone/{build}/"
    "pythonbuild/downloads.json"
)
WHEEL_NAME = re.compile(
    r"^(?P<name>[^-]+)-(?P<version>[^-]+)(?:-\d[^-]*)?"
    r"-(?P<python>[^-]+)-(?P<abi>[^-]+)-(?P<platform>[^-]+)\.whl$"
)
# The legacy manylinux names and the glibc they stand for (PEP 600).
MANYLINUX_LEGACY = {"manylinux1": (2, 5), "manylinux2010": (2, 12), "manylinux2014": (2, 17)}
DEBIAN_DOC = Path("/usr/share/doc")
CRATES_INDEX = "https://index.crates.io/{path}"
CRATE_FILE = "https://static.crates.io/crates/{name}/{name}-{version}.crate"
GITHUB_ARCHIVE = "https://codeload.github.com/{repository}/tar.gz/{commit}"
# A license text's id in the inventory: the start of its SHA-256, in hex.
TEXT_ID = 16
# The files a crate or repository ships its licenses in, by their path in its folder: LICENSE*,
# LICENCE*, COPYING* and NOTICE*, and the folder LICENSES/ of REUSE; never source code.
LICENSE_FILE = re.compile(
    r"(?!.*\.(?:rs|py|c|h|toml|json|ya?ml|sh|html)$)"
    r"(?:(?:licen[cs]e|copying|notice)(?:[-._ ][^/]*)?|licenses/[^/]+)",
    re.IGNORECASE,
)
# An AUTHORS file, which stands for the license files where it holds the license wording.
AUTHORS_FILE = re.compile(r"authors(?:[-._][^/]*)?", re.IGNORECASE)
LICENSE_WORDING = re.compile(
    r"permission is hereby granted|licensed under|redistribution and use", re.IGNORECASE
)
WHEEL_LICENSE = re.compile(
    r"[^/]+\.dist-info/(?:licenses/.+|(?:LICEN[CS]E|COPYING|NOTICE)[^/]*)", re.IGNORECASE
)
INSTALL = re.compile(
    r"^Inst (?P<name>[^\s:]+)\S* (?:\[(?P<old>[^\]]+)\] )?\((?P<new>\S+)", re.MULTILINE
)


def log(message: str) -> None:
    """Report progress on stderr."""
    sys.stderr.write(f"toolchain: {message}\n")


def sha256(path: Path) -> str:
    """Return the SHA-256 of a file as lowercase hex."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def open_url(url: str, method: str = "GET") -> Any:
    """Open an https URL with the CA bundle of certifi; retry server errors and lost connections."""
    if not url.startswith("https://"):
        sys.exit(f"toolchain: only https sources are allowed: {url}")
    request = urllib.request.Request(url, method=method)  # noqa: S310 - scheme checked above
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return urllib.request.urlopen(request, context=TLS, timeout=60)  # noqa: S310 - an https address from targets.toml
        except urllib.error.HTTPError as error:
            transient = (
                error.code >= HTTPStatus.INTERNAL_SERVER_ERROR
                or error.code == HTTPStatus.TOO_MANY_REQUESTS
            )
            if not transient or attempt == ATTEMPTS:
                raise
            error.close()  # it holds the server's answer open
            reason = f"HTTP {error.code}"
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt == ATTEMPTS:
                raise
            reason = str(error)
        log(f"{url}: {reason}, attempt {attempt} of {ATTEMPTS}")
        time.sleep(min(2**attempt, 60))
    raise AssertionError  # unreachable: the last attempt returns or raises


def fetch_json(url: str) -> Any:
    """Return the JSON document at an https URL."""
    with open_url(url) as response:
        return json.load(response)


class MismatchError(SystemExit):
    """A download that does not match its expected SHA-256; it ends the run unless caught."""


def store(folder: Path, name: str, url: str, expected: str | None) -> tuple[str, int]:
    """Make sure folder holds the file; return its SHA-256 and size.

    A cached file that matches the expected SHA-256 is kept, and a download must match it. Without
    an expected value the file is downloaded and its checksum returned.
    """
    target = folder / name
    if expected and target.is_file() and sha256(target) == expected:
        return expected, target.stat().st_size
    log(f"loading {name}")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        part = Path(temp) / name
        with open_url(url) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out, CHUNK)
        digest = sha256(part)
        if expected and digest != expected:
            raise MismatchError(f"toolchain: {name} does not match its SHA-256 (source {url})")
        part.replace(target)
    return digest, target.stat().st_size


def write_entries(
    kinds: tuple[str, ...], entries: list[dict[str, Any]], tools: frozenset[str] | None = None
) -> None:
    """Replace the [[file]] entries of these kinds in targets.toml, sorted by name, in place.

    With `tools`, only the entries of these tools are replaced; the others stay.
    """
    text = TARGETS.read_text(encoding="utf-8")
    head, *blocks = re.split(r"(?m)^(?=\[\[file\]\]\n)", text)
    if any(re.search(r"(?m)^\[(?!\[file\]\]$)", block) for block in blocks):
        sys.exit("toolchain: in targets.toml, other sections must come before the [[file]] entries")
    old = [tomllib.loads(block)["file"][0] for block in blocks]
    replaced = [e["kind"] in kinds and (tools is None or e.get("tool") in tools) for e in old]
    position = replaced.index(True) if True in replaced else len(blocks)
    # The last block lost its blank line to the rstrip below; entries after it need it back.
    kept = [
        block.rstrip("\n") + "\n\n" for block, old in zip(blocks, replaced, strict=True) if not old
    ]
    new = []
    for entry in sorted(entries, key=lambda e: e["name"]):
        fields = "".join(
            f"{k} = {v}\n" if isinstance(v, int) else f'{k} = "{v}"\n' for k, v in entry.items()
        )
        new.append(f"[[file]]\n{fields}\n")
    blocks = kept[:position] + new + kept[position:]
    TARGETS.write_text((head + "".join(blocks)).rstrip("\n") + "\n", encoding="utf-8")


def set_value(section: str, key: str, value: str) -> None:
    """Set a string value in a [section] of targets.toml, keeping the rest of the file."""
    text = TARGETS.read_text(encoding="utf-8")
    pattern = re.compile(rf'(?ms)(^\[{re.escape(section)}\]\n.*?^{re.escape(key)} = )"[^"]*"')
    if not pattern.search(text):
        sys.exit(f"toolchain: {key} is missing in [{section}] of targets.toml")
    TARGETS.write_text(pattern.sub(rf'\g<1>"{value}"', text, count=1), encoding="utf-8")


def identity(entry: dict[str, Any]) -> tuple[str, str, str] | None:
    """Return what a file is a version of: kind, tool, architecture; None for others."""
    if entry["kind"] in ("tool", "browser", "python"):
        return entry["kind"], entry["tool"], entry["arch"]
    return None


class Recorded:
    """The file entries of targets.toml before the update."""

    def __init__(self, entries: list[dict[str, Any]]) -> None:
        """Index the entries by name and checksum, by source, and where the build takes them."""
        self.release = {(e["name"], e["sha256"]): e["release"] for e in entries if "release" in e}
        self.by_source = {e["source"]: e["sha256"] for e in entries}
        self.origin = {e["name"]: e["from"] for e in entries}
        self.origin_of = {key: e["from"] for e in entries if (key := identity(e))}

    def expected(self, source: str, published: str | None) -> str | None:
        """Return the SHA-256 a file from this source must have; stop if the source changed it."""
        recorded = self.by_source.get(source)
        if published and recorded and published != recorded:
            sys.exit(f"toolchain: the file at {source} changed since it was recorded")
        return published or recorded

    def expected_at(self, sources: list[str], published: str | None) -> str | None:
        """As `expected`, for a file recorded under whichever of its places it came from."""
        source = next((s for s in sources if s in self.by_source), sources[0])
        return self.expected(source, published)

    def entry(self, fields: dict[str, Any]) -> dict[str, Any]:
        """Complete a new entry with `from` and, for an unchanged file, its release.

        `from` is the project's choice (REL-03): it stays for the same file and for a new version
        of the same tool; a new file goes into the release.
        """
        origin = self.origin.get(fields["name"])
        if origin is None and (key := identity(fields)):
            origin = self.origin_of.get(key)
        entry = {**fields, "from": origin or "release"}
        if entry["from"] != "source" and (fields["name"], fields["sha256"]) in self.release:
            entry["release"] = self.release[(fields["name"], fields["sha256"])]
        return entry


# --- tools, browser, Python ------------------------------------------------------------------


def github_assets(repository: str, tag: str) -> dict[str, dict[str, Any]]:
    """Return the assets of a GitHub release by name, with the SHA-256 GitHub shows."""
    quoted = urllib.parse.quote(tag, safe="")
    release = fetch_json(f"{GITHUB_API}/{repository}/releases/tags/{quoted}")
    return {asset["name"]: asset for asset in release["assets"]}


def asset_file(asset: dict[str, Any], kind: str, tool: str, arch: str) -> dict[str, Any]:
    """Return a file from a GitHub release asset, with the SHA-256 GitHub shows for it."""
    if not asset.get("digest", "").startswith("sha256:"):
        sys.exit(f"toolchain: GitHub shows no SHA-256 for {asset['name']}")
    url, digest = asset["browser_download_url"], asset["digest"].removeprefix("sha256:")
    return {
        "name": asset["name"],
        "kind": kind,
        "tool": tool,
        "arch": arch,
        "url": url,
        "sha256": digest,
    }


def github_files(tool: str, version: str) -> list[dict[str, Any]]:
    """Return the files of a tool released on GitHub, with their published SHA-256."""
    repository, tag, names = GITHUB_TOOLS[tool]
    assets = github_assets(repository, tag.format(v=version))
    files = []
    for arch in ARCHITECTURES:
        name = names[arch].format(v=version)
        if name not in assets:
            sys.exit(f"toolchain: {tool} {version} has no {name} on GitHub")
        files.append(asset_file(assets[name], "tool", tool, arch))
    return files


def node_files(version: str) -> list[dict[str, Any]]:
    """Return the Node.js archives with the SHA-256 from SHASUMS256.txt."""
    base, names = NODE
    base = base.format(v=version)
    with open_url(base + "SHASUMS256.txt") as response:
        sums = dict(reversed(line.split()) for line in response.read().decode().splitlines())
    files = []
    for arch in ARCHITECTURES:
        name = names[arch].format(v=version)
        if name not in sums:
            sys.exit(f"toolchain: node {version} has no {name}")
        file = {"name": name, "kind": "tool", "tool": "node", "arch": arch}
        files.append({**file, "url": base + name, "sha256": sums[name]})
    return files


def browser_version() -> str | None:
    """Return the Chrome Headless Shell version the locked Playwright expects, if it is locked.

    Every wheel of a Playwright release names the same browser; the first one is loaded and
    checked against the SHA-256 of uv.lock.
    """
    packages = tomllib.loads(UV_LOCK.read_text(encoding="utf-8"))["package"]
    playwright = next((p for p in packages if p["name"] == "playwright"), None)
    if playwright is None:
        return None
    wheel = playwright["wheels"][0]
    name = wheel["url"].rsplit("/", 1)[1]
    with tempfile.TemporaryDirectory() as temp:
        store(Path(temp), name, wheel["url"], wheel["hash"].removeprefix("sha256:"))
        with zipfile.ZipFile(Path(temp) / name) as archive:
            data = archive.read("playwright/driver/package/browsers.json")
    browsers = json.loads(data)["browsers"]
    return str(next(b["browserVersion"] for b in browsers if b["name"] == BROWSER))


def google_md5(version: str, path: str) -> tuple[str, int]:
    """Return the MD5 (base64) and size that Google's own copy of a Chrome for Testing file has."""
    with open_url(BROWSER_GOOGLE.format(v=version) + path, method="HEAD") as response:
        hashes = response.headers.get_all("x-goog-hash") or []
        md5 = next((h[4:] for h in hashes if h.startswith("md5=")), "")
        return md5, int(response.headers["content-length"])


def browser_entries(version: str, recorded: Recorded) -> list[dict[str, Any]]:
    """Load the browser per architecture; without vendor checksums, as described above."""
    entries = []
    for arch in ARCHITECTURES:
        path = BROWSER_PATHS[arch]
        name, url = path.rsplit("/", 1)[1], BROWSER_CDN.format(v=version) + path
        known = recorded.expected(url, None)
        digest, size = store(TOOLCHAIN / FOLDERS["browser"], name, url, known)
        if known is None and arch == "x86_64":
            md5 = hashlib.md5(
                (TOOLCHAIN / FOLDERS["browser"] / name).read_bytes(), usedforsecurity=False
            )
            if (base64.b64encode(md5.digest()).decode(), size) != google_md5(version, path):
                sys.exit(f"toolchain: {name} differs from Google's copy")
        elif known is None:
            log(f"{name}: no published checksum; recorded on first download")
        fields = {"name": name, "kind": "browser", "tool": BROWSER, "arch": arch}
        entries.append(recorded.entry({**fields, "sha256": digest, "size": size, "source": url}))
    return entries


def python_files(python: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Return the release (build) that has Python for every architecture, and its files.

    The recorded build first; for a new version the newest release that has it.
    """
    releases = [(python["build"], github_assets(PYTHON_REPOSITORY, python["build"]))]
    for build, assets in releases:
        names = [
            PYTHON_ASSET.format(
                version=python["version"], flavor=python["flavor"], build=build, arch=arch
            )
            for arch in ARCHITECTURES
        ]
        if all(name in assets for name in names):
            pairs = zip(ARCHITECTURES, names, strict=True)
            return build, [
                asset_file(assets[name], "python", "python", arch) for arch, name in pairs
            ]
        if len(releases) == 1:
            newest = fetch_json(f"{GITHUB_API}/{PYTHON_REPOSITORY}/releases?per_page=20")
            releases += [(r["tag_name"], {a["name"]: a for a in r["assets"]}) for r in newest]
    sys.exit(f"toolchain: no python-build-standalone release has Python {python['version']}")


def report_newer_python(python: dict[str, Any]) -> None:
    """Report a newer stable Python in the latest python-build-standalone release (QUA-01)."""
    assets = fetch_json(f"{GITHUB_API}/{PYTHON_REPOSITORY}/releases/latest")["assets"]
    pattern = re.compile(
        rf"cpython-(\d+)\.(\d+)\.(\d+)\+\d+-x86_64-unknown-linux-gnu-{python['flavor']}\.tar\.gz"
    )
    versions = [tuple(map(int, m.groups())) for a in assets if (m := pattern.fullmatch(a["name"]))]
    current = tuple(map(int, python["version"].split(".")))
    patch = max((v for v in versions if v[:2] == current[:2]), default=current)
    if patch > current:
        log(f"QUA-01: Python {'.'.join(map(str, patch))} is available, a new patch release")
    newest = max(versions, default=current)
    if newest[:2] > current[:2]:
        log(
            f"QUA-01: Python {'.'.join(map(str, newest))} is available; check its wheels first (W5)"
        )


def stored_entries(files: list[dict[str, Any]], recorded: Recorded) -> list[dict[str, Any]]:
    """Load files with a published SHA-256 and return their entries."""
    entries = []
    for file in files:
        expected = recorded.expected(file["url"], file["sha256"])
        digest, size = store(TOOLCHAIN / FOLDERS[file["kind"]], file["name"], file["url"], expected)
        fields = {k: file[k] for k in ("name", "kind", "tool", "arch")}
        entries.append(
            recorded.entry({**fields, "sha256": digest, "size": size, "source": file["url"]})
        )
    return entries


def update_tools(recorded: Recorded) -> None:
    """Bring the tool, browser and Python files and their entries to [tools] and [python]."""
    targets = tomllib.loads(TARGETS.read_text(encoding="utf-8"))
    tools = targets["tools"]
    files = [f for tool in GITHUB_TOOLS if tool in tools for f in github_files(tool, tools[tool])]
    if "node" in tools:
        files += node_files(tools["node"])
    entries = stored_entries(files, recorded)
    browsers = []
    if version := browser_version():
        set_value("tools", BROWSER, version)
        browsers = browser_entries(version, recorded)
    build, python = python_files(targets["python"])
    set_value("python", "build", build)
    write_entries(
        ("tool", "browser", "python"),
        entries + browsers + stored_entries(python, recorded),
        MANAGED_TOOLS,
    )
    report_newer_python(targets["python"])
    log(f"{len(entries)} tool, {len(browsers)} browser and {len(python)} Python files verified")


# --- npm sources ----------------------------------------------------------------------------


def npm_source_entries(recorded: Recorded) -> list[dict[str, Any]]:
    """Load the source archive of every locked package named in [npm_sources] (REL-04).

    The vendor publishes no checksum for it: the SHA-256 is recorded on first download, and a
    later download from the same address must match it.
    """
    lock: dict[str, Any] = {"packages": {}}
    if (FRONTEND / "package-lock.json").is_file():
        lock = json.loads((FRONTEND / "package-lock.json").read_text(encoding="utf-8"))
    sources = tomllib.loads(TARGETS.read_text(encoding="utf-8")).get("npm_sources", {})
    versions = {
        path.rpartition("node_modules/")[2]: package["version"]
        for path, package in lock["packages"].items()
        if path
    }
    entries = []
    for package, template in sorted(sources.items()):
        if package not in versions:
            continue
        url = template.format(version=versions[package])
        name = f"{package}-{versions[package]}-source.tar.gz"
        expected = recorded.expected(url, None)
        digest, size = store(TOOLCHAIN / FOLDERS["source"], name, url, expected)
        fields = {"name": name, "kind": "source", "tool": "npm", "arch": "any", "sha256": digest}
        entry = recorded.entry({**fields, "size": size, "source": url})
        entries.append({**entry, "from": "sources"})
    return entries


# --- Debian packages -------------------------------------------------------------------------


class Apt:
    """apt-get and apt-cache without root, with their own folder, against the Debian snapshot.

    Their configuration is a file of their own (APT_CONFIG); the image's apt settings do not apply.
    """

    def __init__(self, folder: Path, snapshot: str, codename: str) -> None:
        """Write sources and binaries for the architectures; apt checks them with Debian's key."""
        for sub in ("lists/partial", "cache/archives/partial", "parts"):
            (folder / sub).mkdir(parents=True)
        keyring = BASE_STATUS / "archive-keyring.gpg"
        if not keyring.is_file():
            sys.exit(f"toolchain: {keyring} is missing; scripts/update_toolchain copies it")
        deb_arches = [DEB_ARCHITECTURES[arch] for arch in ARCHITECTURES]
        binaries = f"arch={','.join(deb_arches)} signed-by={keyring}"
        suites = {
            "debian": (codename, f"{codename}-updates"),
            "debian-security": (f"{codename}-security",),
        }
        lines = []
        for archive, names in suites.items():
            uri = SNAPSHOT.format(archive=archive, snapshot=snapshot)
            for suite in names:
                lines.append(f"deb [{binaries}] {uri} {suite} main")
                lines.append(f"deb-src [signed-by={keyring}] {uri} {suite} main")
        (folder / "sources.list").write_text("\n".join(lines) + "\n", encoding="utf-8")
        settings = {
            "Dir::State": folder, "Dir::Cache": folder / "cache", "Dir::Etc::Main": "/dev/null",
            "Dir::Etc::Parts": folder / "parts", "Dir::Etc::SourceList": folder / "sources.list",
            "Dir::Etc::SourceParts": folder / "parts", "Acquire::https::CaInfo": certifi.where(),
            "Debug::NoLocking": "true", "APT::Update::Error-Mode": "any",
            # The snapshot's Release files are old by design; the signature still holds.
            "Acquire::Check-Valid-Until": "false",
        }  # fmt: skip
        config = "".join(f'{key} "{value}";\n' for key, value in settings.items())
        config += "APT::Architectures { " + "".join(f'"{a}"; ' for a in deb_arches) + "};\n"
        self.config = folder / "apt.conf"
        self.config.write_text(config, encoding="utf-8")

    def run(
        self, tool: str, args: list[str], arch: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Run apt-get or apt-cache as if the base image of this architecture were installed."""
        arch = arch or DEB_ARCHITECTURES[ARCHITECTURES[0]]
        options = [f"APT::Architecture={arch}", f"Dir::State::status={BASE_STATUS}/status-{arch}"]
        command = [tool, *(arg for option in options for arg in ("-o", option)), *args]
        env = {**os.environ, "APT_CONFIG": str(self.config)}
        # A fixed command line; only package names from targets.toml and from apt are inserted.
        return subprocess.run(command, capture_output=True, text=True, check=False, env=env)  # noqa: S603 - a fixed command line with names from targets.toml and apt

    def update(self) -> None:
        """Load the package index; the snapshot is often busy, so failures are retried."""
        for attempt in range(1, ATTEMPTS + 1):
            result = self.run("apt-get", ["update", "-qq"])
            if result.returncode == 0:
                return
            log(f"apt-get update failed, attempt {attempt} of {ATTEMPTS}")
            time.sleep(min(5 * attempt, 60))
        sys.exit("toolchain: apt-get update failed:\n" + result.stdout + result.stderr)

    def simulate(self, arch: str, packages: list[str]) -> set[tuple[str, str]]:
        """Return (name, version) of every package an installation would add or change."""
        args = ["install", "--simulate", "--no-install-recommends", *packages]
        result = self.run("apt-get", args, arch)
        if result.returncode:
            sys.exit(f"toolchain: apt cannot install the packages on {arch}:\n{result.stderr}")
        matches = INSTALL.finditer(result.stdout)
        return {(m["name"], m["new"]) for m in matches if m["old"] != m["new"]}

    def records(self, arch: str, packages: list[tuple[str, str]]) -> dict[tuple[str, str], Any]:
        """Return the index record of each (name, version) for this architecture (or `all`)."""
        queries = [f"{name}={version}" for name, version in packages]
        found: dict[tuple[str, str], Any] = {}
        for block in self.run("apt-cache", ["show", *queries], arch).stdout.split("\n\n"):
            fields = control_fields(block)
            if fields.get("Architecture") in (arch, "all"):
                found.setdefault((fields["Package"], fields["Version"]), fields)
        missing = [
            f"{name} {version}" for name, version in packages if (name, version) not in found
        ]
        if missing:
            sys.exit(f"toolchain: not in the package index for {arch}: {', '.join(missing)}")
        return found

    def source_records(self, wanted: set[tuple[str, str]]) -> dict[tuple[str, str], str]:
        """Return the index record of each (source package, version) as text."""
        names = sorted({name for name, _ in wanted})
        found: dict[tuple[str, str], str] = {}
        for block in self.run("apt-cache", ["showsrc", *names]).stdout.split("\n\n"):
            fields = control_fields(block)
            key = (fields.get("Package", ""), fields.get("Version", ""))
            if key in wanted:
                found.setdefault(key, block)
        if missing := sorted(wanted - found.keys()):
            sys.exit(f"toolchain: not in the source index: {', '.join(map(' '.join, missing))}")
        return found


def control_fields(block: str) -> dict[str, str]:
    """Return the single-line fields of a Debian control record."""
    return dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)


def group_packages(apt: Apt, arch: str, groups: dict[str, list[str]]) -> list[tuple[str, str, str]]:
    """Return (tool, name, version) per package for one architecture; each group adds its own.

    As in the fetch stage: the group `native` is resolved on top of `runtime` alone, and later
    groups do not count on it.
    """
    packages = []
    earlier: list[str] = []
    before: set[tuple[str, str]] = set()
    runtime: set[tuple[str, str]] = set()
    for tool, names in groups.items():
        if tool == "native":
            wanted = apt.simulate(arch, [*groups.get("runtime", []), *names])
            packages += [(tool, name, version) for name, version in sorted(wanted - runtime)]
            continue
        wanted = apt.simulate(arch, earlier + names)
        packages += [(tool, name, version) for name, version in sorted(wanted - before)]
        earlier += names
        before = wanted
        if tool == "runtime":
            runtime = wanted
    return packages


def pool_urls(snapshot: str, pool_path: str) -> list[str]:
    """The places of a pool file: its archive in the snapshot first, then on Debian's server.

    Security updates lie under pool/updates/ and only in the security archive; the first place is
    also the one recorded for a file that is cached already.
    """
    archive = 1 if pool_path.startswith("pool/updates/") else 0
    snapshot_url = SNAPSHOT.format(archive=SNAPSHOT_ARCHIVES[archive], snapshot=snapshot)
    return [snapshot_url + pool_path, ARCHIVES[archive] + pool_path]


def store_pool(
    folder: str, name: str, pool_path: str, snapshot: str, expected: str
) -> tuple[str, int, str]:
    """Load a file from the first place that has it; return its SHA-256, size and address."""
    target = TOOLCHAIN / folder
    failed = []
    for url in pool_urls(snapshot, pool_path):
        try:
            digest, size = store(target, name, url, expected)
        except (urllib.error.URLError, TimeoutError, ConnectionError, MismatchError) as error:
            # The snapshot sometimes ends a transfer early; the next place has the same file.
            if isinstance(error, urllib.error.HTTPError):
                error.close()  # it holds the server's answer open
            failed.append(url)
            continue
        if failed:
            log(f"{name}: loaded from {url}")
        return digest, size, url
    sys.exit(f"toolchain: {name} is in none of " + ", ".join(failed))


def base_sources() -> set[tuple[str, str]]:
    """Return (source package, version) of every package in the base image per architecture."""
    sources = set()
    for arch in ARCHITECTURES:
        status = BASE_STATUS / f"status-{DEB_ARCHITECTURES[arch]}"
        for block in status.read_text(encoding="utf-8").split("\n\n"):
            if fields := control_fields(block):
                sources.add(source_of(fields))
    return sources


def deb_sources(apt: Apt, groups: dict[str, list[str]]) -> set[tuple[str, str]]:
    """Return (source package, version) of the Debian packages the build installs.

    The groups are resolved per architecture as the fetch stage resolves them, against the
    snapshot and the base image's dpkg status.
    """
    sources = set()
    for arch in ARCHITECTURES:
        deb_arch = DEB_ARCHITECTURES[arch]
        packages = group_packages(apt, deb_arch, groups)
        records = apt.records(deb_arch, [(name, version) for _, name, version in packages])
        sources |= {source_of(fields) for fields in records.values()}
    return sources


def source_of(fields: dict[str, str]) -> tuple[str, str]:
    """Return (source package, version) of a binary package's control fields."""
    name, _, version = fields.get("Source", fields["Package"]).partition(" ")
    return name, version.strip("()") or fields["Version"]


def source_entries(recorded: Recorded, apt: Apt, snapshot: str) -> list[dict[str, Any]]:
    """Load every file of the source packages behind the images that are handed out (REL-04).

    The base image and the group `runtime`: what the program's image holds. The dev stage's groups
    (git, the browser's libraries) and the compiler of `native` never leave the build machine.
    """
    section = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["debian_packages"]
    groups = {"runtime": section["runtime"]}
    entries = []
    for block in apt.source_records(base_sources() | deb_sources(apt, groups)).values():
        directory = control_fields(block)["Directory"]
        for digest, size, name in re.findall(r"^ ([0-9a-f]{64}) (\d+) (\S+)$", block, re.MULTILINE):
            path = f"{directory}/{name}"
            expected = recorded.expected_at(pool_urls(snapshot, path), digest) or ""
            stored, length, url = store_pool(FOLDERS["source"], name, path, snapshot, expected)
            if length != int(size):
                sys.exit(f"toolchain: {name} does not match its size in the source index")
            new = {
                "name": name,
                "kind": "source",
                "tool": "debian",
                "arch": "any",
                "sha256": stored,
            }
            entries.append(recorded.entry({**new, "size": length, "source": url}))
    return entries


def sbom_entries() -> list[dict[str, Any]]:
    """Return an SPDX SBOM of the base image per architecture, made by syft once per digest."""
    targets = tomllib.loads(TARGETS.read_text(encoding="utf-8"))
    base = targets["base_image"]
    image = f"{base['name']}:{base['release']}@{base['index_digest']}"
    kept = {e["name"]: e for e in targets["file"] if e["kind"] == "sbom"}
    folder = TOOLCHAIN / FOLDERS["sbom"]
    entries = []
    for arch in ARCHITECTURES:
        deb_arch = DEB_ARCHITECTURES[arch]
        digest = base["digest"][arch].removeprefix("sha256:")[:12]
        name = f"{base['name']}-{base['release']}-{digest}-{arch}.spdx.json"
        # The name holds the digest of the base image: a recorded SBOM stays, wherever its file
        # lies (in a release, or only on this machine), and syft runs only for a new digest.
        if name in kept:
            entries.append(kept[name])
            continue
        log(f"making the SBOM {name}")
        folder.mkdir(parents=True, exist_ok=True)
        command = [
            "syft",
            "-q",
            f"registry:{image}",
            "--platform",
            f"linux/{deb_arch}",
            "-o",
            f"spdx-json={folder / name}",
        ]
        env = {**os.environ, "SSL_CERT_FILE": certifi.where(), "SYFT_CHECK_FOR_APP_UPDATE": "false"}
        # A fixed command line; only the image from targets.toml and a file name are inserted.
        subprocess.run(command, check=True, env=env)  # noqa: S603 - a fixed command line with the image from targets.toml
        new = {
            "name": name,
            "kind": "sbom",
            "tool": "syft",
            "arch": arch,
            "sha256": sha256(folder / name),
        }
        source = f"syft registry:{image} --platform linux/{deb_arch}"
        entries.append(
            {**new, "size": (folder / name).stat().st_size, "source": source, "from": "sources"}
        )
    return entries


def update_sources(recorded: Recorded, apt: Apt) -> None:
    """Bring the source packages, SBOMs and npm sources of the release up to date (REL-04)."""
    snapshot = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["debian_packages"]["snapshot"]
    sources = [{**entry, "from": "sources"} for entry in source_entries(recorded, apt, snapshot)]
    sboms = sbom_entries()
    npm = npm_source_entries(recorded)
    write_entries(("source", "sbom"), sources + sboms + npm, SOURCE_TOOLS)
    size = sum(entry["size"] for entry in sources) / 1e6
    log(f"{len(sources)} source files ({size:.0f} MB), {len(sboms)} SBOMs and {len(npm)} npm")
    log("source archives verified")


def copyright_license(package: str) -> str:
    """Return the License fields of a package's machine-readable Debian copyright file, joined."""
    path = DEBIAN_DOC / package / "copyright"
    if not path.is_file():
        sys.exit(f"toolchain: {path} is missing; rebuild the dev image (scripts/dev --build true)")
    text = path.read_text(encoding="utf-8", errors="replace")
    found = re.findall(r"^License:[ \t]*(\S.*)$", text, re.MULTILINE)
    return " AND ".join(dict.fromkeys(value.strip() for value in found))


def update_inventory(apt: Apt) -> None:
    """Write config/build/debian_runtime.toml: the runtime image's Debian packages (LIC-05)."""
    runtime = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["debian_packages"]["runtime"]
    packages: dict[str, dict[str, Any]] = {}
    for arch in ARCHITECTURES:
        deb_arch = DEB_ARCHITECTURES[arch]
        status = (BASE_STATUS / f"status-{deb_arch}").read_text(encoding="utf-8")
        for block in status.split("\n\n"):
            if (fields := control_fields(block)).get("Package"):
                entry = packages.setdefault(fields["Package"], {"needed_by": {"base image"}})
                entry[arch] = fields["Version"]
        for root in runtime:
            for name, version in apt.simulate(deb_arch, [root]):
                entry = packages.setdefault(name, {"needed_by": set()})
                entry["needed_by"].add(root)
                entry[arch] = version
    lines = [
        "# The Debian packages of the runtime image per architecture (LIC-05). Written by",
        "# scripts/toolchain.py update (inventory); do not edit by hand. `needed_by` names the",
        "# base image or the packages of [debian_packages] runtime that bring a package;",
        "# scripts/licenses.py lists a package while one of them is in the image. `license` holds",
        "# the License fields of the package's Debian copyright file.",
    ]
    for name in sorted(packages):
        entry = packages[name]
        if missing := [arch for arch in ARCHITECTURES if arch not in entry]:
            sys.exit(f"toolchain: {name} is not in the image for {', '.join(missing)}")
        needed = ", ".join(f'"{root}"' for root in sorted(entry["needed_by"]))
        lines += ["", f'[package."{name}"]', f"needed_by = [{needed}]"]
        lines.append(f"license = {json.dumps(copyright_license(name))}")
        lines += [f'{arch} = "{entry[arch]}"' for arch in ARCHITECTURES]
    DEBIAN_INVENTORY.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"{len(packages)} Debian packages of the runtime image in {DEBIAN_INVENTORY.name}")


# --- what is compiled into the shipped binaries (LIC-05) -------------------------------------

# One component per (ecosystem, name, version), with the hosts and architectures it is part of.
Found = dict[tuple[str, str, str], dict[str, Any]]


def toml_text(text: str) -> str:
    """Return a text as a TOML string: a multi-line literal where it can be one, else escaped."""
    plain = all(c in "\n\t" or (c >= " " and c != "\x7f") for c in text)
    if plain and "'''" not in text and not text.endswith("'"):
        return "'''\n" + text + "'''"
    return json.dumps(text, ensure_ascii=False)


def glibc_of(deb_arch: str) -> tuple[int, int]:
    """Return the glibc of the base image of this architecture, from its dpkg status.

    It must be [base_image] glibc of targets.toml, which names it for the wheels (PRI-13).
    """
    recorded = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["base_image"]["glibc"]
    status = (BASE_STATUS / f"status-{deb_arch}").read_text(encoding="utf-8")
    for block in status.split("\n\n"):
        fields = control_fields(block)
        version = re.match(r"(?:\d+:)?(\d+)\.(\d+)", fields.get("Version", ""))
        if fields.get("Package") == "libc6" and version:
            if f"{version[1]}.{version[2]}" != recorded:
                found = fields["Version"]
                sys.exit(f"toolchain: [base_image] glibc is {recorded}, the base image has {found}")
            return int(version[1]), int(version[2])
    sys.exit(f"toolchain: the base image for {deb_arch} has no libc6")


def abi_rank(py: str, abi: str, python: tuple[int, int]) -> tuple[int, int]:
    """Rank a wheel's Python and ABI tag; (0, 0) for a tag that does not fit.

    CPython's own ABI first, then abi3 for the newest Python, then none.
    """
    own = f"cp{python[0]}{python[1]}"
    if py == own and abi == own:
        return 3, 0
    if abi == "abi3" and re.fullmatch(r"cp3\d+", py) and int(py[3:]) <= python[1]:
        return 2, int(py[3:])
    if abi == "none" and py in ("py3", f"py{python[0]}{python[1]}", own):
        return 1, 0
    return 0, 0


def platform_level(platform: str, arch: str) -> tuple[int, int] | None:
    """Return the glibc a platform tag needs; (0, 0) for `any`, None for another platform."""
    if platform == "any":
        return 0, 0
    if legacy := re.fullmatch(rf"(manylinux\d+)_{arch}", platform):
        return MANYLINUX_LEGACY.get(legacy[1])
    if modern := re.fullmatch(rf"manylinux_(\d+)_(\d+)_{arch}", platform):
        return int(modern[1]), int(modern[2])
    return None


def wheel_rank(
    filename: str, arch: str, glibc: tuple[int, int], python: tuple[int, int]
) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """Rank a wheel for CPython on glibc Linux of this architecture; None if it does not fit.

    As pip and uv choose: the interpreter's own ABI before abi3 (the newest Python first) before
    none, then the most specific platform (the highest manylinux glibc that the base image has);
    `any` is pure Python.
    """
    match = WHEEL_NAME.match(filename)
    if match is None:
        return None
    ranks = [
        (rank, level)
        for py, abi, platform in itertools.product(
            match["python"].split("."), match["abi"].split("."), match["platform"].split(".")
        )
        if (rank := abi_rank(py, abi, python))[0]
        and (level := platform_level(platform, arch)) is not None
        and level <= glibc
    ]
    return max(ranks, default=None)


def runtime_packages() -> dict[str, dict[str, Any]]:
    """Return the uv.lock entries of the runtime packages ([project] dependencies), by name."""
    runtime, _, _ = license_tool._reach_python(ROOT)  # the same reach as the notices
    packages = tomllib.loads(UV_LOCK.read_text(encoding="utf-8"))["package"]
    return {
        name: package
        for package in packages
        if (name := license_tool.normalize_package(package["name"])) in runtime
    }


def sbom_license(component: dict[str, Any]) -> str:
    """Return the SPDX expression of a CycloneDX component, empty when it names none."""
    values = [
        entry.get("expression") or entry.get("license", {}).get("id") or ""
        for entry in component.get("licenses") or []
    ]
    values = [" ".join(value.split()) for value in values if value]
    if len(values) == 1:
        return values[0]
    return " AND ".join(f"({value})" if " OR " in value else value for value in values)


def sbom_source(purl: str, wheel: str, version: str) -> tuple[str, str]:
    """Return the ecosystem and the source address of a CycloneDX component's package URL."""
    kind, _, rest = purl.removeprefix("pkg:").partition("/")
    path, _, query = rest.partition("?")
    name, _, crate_version = path.partition("@")
    fields = dict(urllib.parse.parse_qsl(query))
    ecosystem = "cargo" if kind == "cargo" else "native"
    if vcs := fields.get("vcs_url"):
        return ecosystem, vcs.removeprefix("git+")
    if (download := fields.get("download_url", "")).startswith("https://"):
        return ecosystem, download
    if download:
        return ecosystem, f"https://pypi.org/project/{wheel}/{version}/ (source distribution)"
    if kind == "cargo":
        return ecosystem, f"https://crates.io/crates/{urllib.parse.unquote(name)}/{crate_version}"
    return ecosystem, purl


def sbom_components(document: dict[str, Any]) -> list[dict[str, Any]]:
    """Return every component of a CycloneDX document, nested ones too, except build-only ones."""
    found = []
    waiting = list(document.get("components", []))
    while waiting:
        component = waiting.pop(0)
        waiting.extend(component.get("components", []))
        if component.get("scope") != "excluded":
            found.append(component)
    return found


def declared_wheels() -> dict[str, dict[str, Any]]:
    """Return the [[native_wheel]] entries of config/build/licenses.toml by package name."""
    policy = tomllib.loads(LICENSE_POLICY.read_text(encoding="utf-8"))
    return {license_tool.normalize_package(e["name"]): e for e in policy.get("native_wheel", [])}


def declared_text(bundle: dict[str, Any], texts: dict[str, str]) -> str:
    """Load the license text of a declared library once and check it against its SHA-256."""
    url = bundle["text_url"]
    if url not in texts:
        with open_url(url) as response:
            data: bytes = response.read()
        if hashlib.sha256(data).hexdigest() != bundle["text_sha256"]:
            sys.exit(f"toolchain: the license text at {url} changed; check it again")
        texts[url] = data.decode("utf-8").strip()
    return texts[url]


class Texts:
    """The license texts of the inventory, each once, by the start of its SHA-256 (LIC-05).

    Equal texts of several components become one: a component names the ones it ships with.
    """

    def __init__(self) -> None:
        """Start without a text."""
        self.by_id: dict[str, dict[str, Any]] = {}

    def add(self, file: str, text: str) -> str:
        """Keep a text shipped as `file` (its name only) and return its id."""
        text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()[:TEXT_ID]
        entry = self.by_id.setdefault(key, {"text": text, "files": set()})
        if entry["text"] != text:
            sys.exit(f"toolchain: two license texts have the id {key}; make TEXT_ID longer")
        entry["files"].add(file.rsplit("/", 1)[-1])
        return key

    def of(self, files: dict[str, str]) -> dict[str, str]:
        """Keep the texts of a component, by file name; return their ids with the file of each."""
        return {self.add(name, text): name for name, text in sorted(files.items())}


def add_component(fields: dict[str, Any], host: str, arch: str, found: Found) -> None:
    """Add one component of a host (a wheel or `python`) and architecture, merging equal ones."""
    key = (fields["ecosystem"], fields["name"], fields["version"])
    entry = found.setdefault(key, {**fields, "part_of": set(), "architectures": set()})
    if entry["license"] != fields["license"]:
        sys.exit(f"toolchain: {fields['name']} {fields['version']} has two different licenses")
    entry["part_of"].add(host)
    entry["architectures"].add(arch)
    entry.setdefault("modules", set()).update(fields.get("modules", ()))
    entry.setdefault("texts", {}).update(fields.get("texts", {}))


def wheel_name(wheel: dict[str, Any]) -> str:
    """Return the file name of a uv.lock wheel, one from an index or one from a local path."""
    return str(wheel.get("filename") or wheel["url"].rsplit("/", 1)[1])


def chosen_wheel(package: dict[str, Any], arch: str) -> dict[str, Any]:
    """Return the uv.lock wheel of a package that uv installs in the image of this architecture."""
    version = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["python"]["version"]
    major, minor = version.split(".")[:2]
    glibc = glibc_of(DEB_ARCHITECTURES[arch])
    python = (int(major), int(minor))
    ranked = [
        (rank, wheel)
        for wheel in package.get("wheels", [])
        if (rank := wheel_rank(wheel_name(wheel), arch, glibc, python))
    ]
    if not ranked:
        sys.exit(f"toolchain: uv.lock has no wheel of {package['name']} for {arch}")
    chosen: dict[str, Any] = max(ranked, key=lambda pair: pair[0])[1]
    return chosen


def read_wheel(
    package: dict[str, Any], wheel: dict[str, Any]
) -> tuple[bool, list[str], list[Any], dict[str, str]]:
    """Read a wheel, checked against uv.lock: if it has a compiled part, its SBOMs and licenses.

    A wheel from an index is loaded; a self-provided one is read from its folder (REL-03). The
    license files are those of its metadata (`*.dist-info/licenses/`, or `LICENSE*` beside it).
    """
    filename = wheel_name(wheel)
    digest = wheel["hash"].removeprefix("sha256:")
    with tempfile.TemporaryDirectory() as temp:
        if "url" in wheel:
            store(Path(temp), filename, wheel["url"], digest)
            path = Path(temp) / filename
        else:
            path = ROOT / Path(package["source"]["path"]).parent / filename
            if not path.is_file() or sha256(path) != digest:
                sys.exit(f"toolchain: {path} is missing or does not match uv.lock")
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            sboms = sorted(
                n for n in names if re.fullmatch(r"[^/]+\.dist-info/sboms/[^/]+\.json", n)
            )
            documents = [json.loads(archive.read(name)) for name in sboms]
            licenses = {
                name.partition(".dist-info/")[2]: archive.read(name).decode("utf-8", "replace")
                for name in names
                if WHEEL_LICENSE.fullmatch(name)
            }
    compiled = any(name.endswith(".so") or ".so." in name for name in names)
    return compiled, [name.rsplit("/", 1)[1] for name in sboms], documents, licenses


def checked_declaration(
    name: str, version: str, filename: str, has_sbom: bool
) -> dict[str, Any] | None:
    """Return the [[native_wheel]] entry of a compiled wheel; stop where one is missing or old."""
    declaration = declared_wheels().get(name)
    if declaration and declaration["version"] != version:
        sys.exit(
            f"toolchain: [[native_wheel]] {name} in licenses.toml is for {declaration['version']}"
            f" and uv.lock has {version}; check what the new wheel compiles in"
        )
    if declaration is None and not has_sbom:
        sys.exit(
            f"toolchain: the wheel {filename} has a compiled part but no SBOM; check what it "
            "compiles in and add it as [[native_wheel]] to config/build/licenses.toml"
        )
    return declaration


def wheel_sbom_entries(
    name: str,
    version: str,
    documents: list[dict[str, Any]],
    bundles: dict[tuple[str, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return the components the SBOMs of a wheel name; one without a license must be a bundle."""
    entries = []
    for document in documents:
        for component in sbom_components(document):
            ecosystem, source = sbom_source(component.get("purl", ""), name, version)
            fields = {
                "name": component["name"],
                "version": str(component.get("version", "")),
                "ecosystem": ecosystem,
                "license": sbom_license(component),
                "source": source,
            }
            if fields["license"]:
                entries.append(fields)
            elif (fields["name"], fields["version"]) not in bundles:
                sys.exit(
                    f"toolchain: the SBOM of {name} {version} names {fields['name']} "
                    f"{fields['version']} without a license; add it as a bundle of "
                    f"[[native_wheel]] {name} to config/build/licenses.toml"
                )
    return entries


def wheel_components(
    packages: dict[str, dict[str, Any]], found: Found, registry: Texts
) -> dict[str, Any]:
    """Read what is compiled into each runtime wheel per architecture; return the wheels read.

    Pure wheels have no compiled part and are not listed. Each wheel read keeps its own license
    files (`licenses`), the texts of the crates its source distribution holds itself.
    """
    texts: dict[str, str] = {}
    read: dict[str, dict[str, Any]] = {}
    for name, package in sorted(packages.items()):
        for arch in ARCHITECTURES:
            wheel = chosen_wheel(package, arch)
            filename = wheel_name(wheel)
            if filename.endswith("-any.whl"):
                break
            compiled, sboms, documents, licenses = read_wheel(package, wheel)
            if not compiled:
                break
            version = package["version"]
            entry = read.setdefault(name, {"version": version, "sboms": sboms, "licenses": {}})
            entry[arch] = filename
            entry["licenses"].update(licenses)
            declaration = checked_declaration(name, version, filename, bool(sboms))
            bundles = {(b["name"], b["version"]): b for b in (declaration or {}).get("bundle", [])}
            for fields in wheel_sbom_entries(name, version, documents, bundles):
                add_component(fields, name, arch, found)
            for bundle in bundles.values():
                text = declared_text(bundle, texts)
                fields = {
                    **{key: bundle[key] for key in ("name", "version", "license", "source")},
                    "ecosystem": "native",
                    "texts": registry.of({bundle["text_url"].rsplit("/", 1)[1]: text}),
                }
                add_component(fields, name, arch, found)
    return read


# --- the license texts of the Rust crates (LIC-05) -------------------------------------------


def read_tar(data: bytes, wanted: Any) -> dict[str, bytes]:
    """Return the regular files of a gzip tar archive whose path `wanted` accepts, by path.

    Read in memory only; nothing of the archive is ever written to the disk.
    """
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar:
            stream = tar.extractfile(member) if member.isfile() and wanted(member.name) else None
            if stream is not None:
                files[member.name] = stream.read()
    return files


def license_texts_in(files: dict[str, bytes], folder: str) -> dict[str, str]:
    """Return the license files directly in a folder of an archive (and in its LICENSES/).

    Without one, an AUTHORS file that holds the license wording stands for them (`r-efi`).
    """
    prefix = f"{folder.strip('/')}/" if folder.strip("/") else ""
    inside = {
        name.removeprefix(prefix): data.decode("utf-8", errors="replace")
        for name, data in files.items()
        if name.startswith(prefix)
    }
    texts = {inner: text for inner, text in inside.items() if LICENSE_FILE.fullmatch(inner)}
    return texts or {
        inner: text
        for inner, text in inside.items()
        if AUTHORS_FILE.fullmatch(inner) and LICENSE_WORDING.search(text)
    }


def index_path(name: str) -> str:
    """Return the path of a crate in the sparse index of crates.io: `se/rd/serde`, `3/l/log`."""
    lower = name.lower()
    match len(lower):
        case 1 | 2:
            return f"{len(lower)}/{lower}"
        case 3:
            return f"3/{lower[0]}/{lower}"
        case _:
            return f"{lower[:2]}/{lower[2:4]}/{lower}"


def crate_checksums(name: str) -> dict[str, str]:
    """Return the SHA-256 of every published version of a crate, from the index of crates.io."""
    with open_url(CRATES_INDEX.format(path=index_path(name))) as response:
        lines = response.read().decode("utf-8").splitlines()
    return {
        str(entry["vers"]): str(entry["cksum"])
        for line in lines
        if line.strip() and (entry := json.loads(line))
    }


def github_repository(url: str) -> str:
    """Return `owner/name` of a GitHub repository URL; others cannot be read for license texts."""
    match = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?", url)
    if match is None:
        sys.exit(f"toolchain: only GitHub repositories can be read for license texts: {url}")
    return match[1]


def manifest_name(content: bytes) -> str:
    """Return the package name of a Cargo.toml; empty for a workspace or one TOML cannot read."""
    try:
        manifest = tomllib.loads(content.decode("utf-8", errors="replace"))
    except tomllib.TOMLDecodeError:
        return ""
    package = manifest.get("package")
    return str(package.get("name", "")) if isinstance(package, dict) else ""


def repository_texts(url: str, commit: str, crate: str, folder: str | None) -> dict[str, str]:
    """Return the license files of a crate in its repository at a fixed commit.

    Those in the crate's folder (`folder`, or the one whose Cargo.toml names the crate), else
    those at the root of the repository.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        sys.exit(f"toolchain: {crate} names no full commit of {url}: {commit!r}")
    repository = github_repository(url)
    with open_url(GITHUB_ARCHIVE.format(repository=repository, commit=commit)) as response:
        data = response.read()

    def wanted(path: str) -> bool:
        inner = path.partition("/")[2]
        last = inner.rsplit("/", 1)[-1]
        return last == "Cargo.toml" or bool(
            LICENSE_FILE.search(inner) or AUTHORS_FILE.fullmatch(last)
        )

    files = {name.partition("/")[2]: content for name, content in read_tar(data, wanted).items()}
    if folder is None:
        named = [
            path.removesuffix("Cargo.toml")
            for path, content in files.items()
            if path.endswith("Cargo.toml") and manifest_name(content) == crate
        ]
        if len(named) != 1:
            sys.exit(f"toolchain: {repository} at {commit} has no single crate {crate}")
        folder = named[0]
    texts = license_texts_in(files, folder) or license_texts_in(files, "")
    if not texts:
        sys.exit(f"toolchain: {crate} has no license file in {repository} at {commit}")
    return texts


def published_crate_texts(name: str, version: str, checksums: dict[str, str]) -> dict[str, str]:
    """Return the license files of a crate of crates.io, its archive checked against the index.

    A crate published without them has those of its repository at the commit it was packaged
    from (`.cargo_vcs_info.json`).
    """
    if version not in checksums:
        sys.exit(f"toolchain: the index of crates.io has no {name} {version}")
    url = CRATE_FILE.format(name=name, version=version)
    with open_url(url) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != checksums[version]:
        sys.exit(f"toolchain: {url} does not match the checksum of the crates.io index")
    top = f"{name}-{version}"

    def wanted(path: str) -> bool:
        inner = path.removeprefix(f"{top}/")
        return path.startswith(f"{top}/") and (
            inner in {"Cargo.toml", ".cargo_vcs_info.json"}
            or bool(LICENSE_FILE.fullmatch(inner) or AUTHORS_FILE.fullmatch(inner))
        )

    files = read_tar(data, wanted)
    if texts := license_texts_in(files, top):
        return texts
    vcs = json.loads(files.get(f"{top}/.cargo_vcs_info.json", b"{}"))
    manifest = tomllib.loads(files.get(f"{top}/Cargo.toml", b"").decode("utf-8"))
    repository = str(manifest.get("package", {}).get("repository", ""))
    commit = str(vcs.get("git", {}).get("sha1", ""))
    if not (repository and commit):
        sys.exit(f"toolchain: {name} {version} has no license file and names no repository commit")
    log(f"{name} {version} ships no license file; reading {repository} at {commit[:12]}")
    return repository_texts(repository, commit, name, vcs.get("path_in_vcs", ""))


def crate_texts(found: Found, wheels: dict[str, Any], registry: Texts) -> None:
    """Add the license files every Rust crate ships with to its entry (LIC-05, MIT and Apache-2.0).

    From crates.io, checked against the checksum of its index; a Git crate from its repository at
    the fixed commit; a crate of a wheel's own source distribution under the wheel's licenses.
    """
    crates = sorted(key for key in found if key[0] == "cargo")
    log(f"reading the license texts of {len(crates)} crates")
    checksums: dict[str, dict[str, str]] = {}
    for key in crates:
        entry = found[key]
        name, version, source = entry["name"], entry["version"], entry["source"]
        if source.startswith("https://crates.io/crates/"):
            if name not in checksums:
                checksums[name] = crate_checksums(name)
            files = published_crate_texts(name, version, checksums[name])
        elif source.endswith(" (source distribution)"):
            files = {
                file: text
                for host in sorted(entry["part_of"])
                for file, text in wheels[host]["licenses"].items()
            }
            if not files:
                sys.exit(f"toolchain: the wheel of {name} {version} has no license file")
        elif "@" in source and source.startswith("https://github.com/"):
            url, _, commit = source.rpartition("@")
            files = repository_texts(url, commit, name, None)
        else:
            sys.exit(f"toolchain: no way to read the license texts of {name} {version}: {source}")
        entry["texts"] = registry.of(files)


class Hashing(io.RawIOBase):
    """A readable stream that computes the SHA-256 of everything read through it."""

    def __init__(self, stream: IO[bytes]) -> None:
        """Wrap a binary stream."""
        super().__init__()
        self.stream = stream
        self.digest = hashlib.sha256()

    def readable(self) -> bool:
        """It can be read."""
        return True

    def readinto(self, buffer: Any) -> int:
        """Read into the buffer and count what was read."""
        data = self.stream.read(len(buffer))
        self.digest.update(data)
        buffer[: len(data)] = data
        return len(data)

    def drain(self) -> str:
        """Read the rest and return the SHA-256 of the whole stream."""
        while self.read(CHUNK):
            pass
        return self.digest.hexdigest()


def archive_members(tar: tarfile.TarFile) -> tuple[dict[str, Any], dict[str, str]]:
    """Return PYTHON.json and the license texts below licenses/ of a streamed archive."""
    info: dict[str, Any] = {}
    texts: dict[str, str] = {}
    for member in tar:
        inner = member.name.removeprefix("python/")
        wanted = inner == "PYTHON.json" or re.fullmatch(r"licenses/[^/]+", inner)
        stream = tar.extractfile(member) if member.isfile() and wanted else None
        if stream is None:
            continue
        data = stream.read()
        if inner == "PYTHON.json":
            info = json.loads(data)
        else:
            texts[inner] = data.decode("utf-8", errors="replace").strip()
    return info, texts


def python_archive(arch: str, python: dict[str, Any]) -> tuple[str, dict[str, Any], dict[str, str]]:
    """Read PYTHON.json and the license texts from the full archive of the shipped Python build.

    The archive is streamed once and never stored; its SHA-256 must be the one GitHub shows.
    """
    name = PYTHON_FULL.format(version=python["version"], build=python["build"], arch=arch)
    assets = github_assets(PYTHON_REPOSITORY, python["build"])
    if name not in assets:
        sys.exit(f"toolchain: python-build-standalone {python['build']} has no {name}")
    file = asset_file(assets[name], "python", "python", arch)
    log(f"reading {name}")
    with open_url(file["url"]) as response:
        stream = Hashing(response)
        with zstd.ZstdFile(stream) as unpacked, tarfile.open(fileobj=unpacked, mode="r|") as tar:
            info, texts = archive_members(tar)
        if stream.drain() != file["sha256"]:
            sys.exit(f"toolchain: {name} does not match its SHA-256 (source {file['url']})")
    if not info:
        sys.exit(f"toolchain: {name} holds no PYTHON.json")
    return name, info, texts


def library_name(key: str) -> str:
    """Return the name of a python-build-standalone download: `openssl-3.5` is `openssl`."""
    return re.sub(r"-\d+(?:\.\d+)*$", "", key)


def downloads_by_license(build: str) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    """Return the Linux downloads of a python-build-standalone release by their license file."""
    with open_url(PYTHON_DOWNLOADS.format(build=build)) as response:
        downloads = json.load(response)
    by_file: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for key, download in downloads.items():
        if download.get("license_file") and not re.search(r"windows|macos|^cpython-", key):
            by_file.setdefault(download["license_file"], []).append((key, download))
    return by_file


def module_libraries(
    module: str,
    variant: dict[str, Any],
    by_file: dict[str, list[tuple[str, dict[str, Any]]]],
    texts: dict[str, str],
    registry: Texts,
) -> list[dict[str, Any]]:
    """Return the libraries one extension module of CPython links, from its license files."""
    libraries = []
    for path in variant.get("license_paths") or []:
        downloads = by_file.get(path.rsplit("/", 1)[1])
        if not downloads or path not in texts:
            sys.exit(f"toolchain: {path} of {module} is not in the archive and downloads.json")
        for key, download in downloads:
            named = " AND ".join(download.get("licenses") or [])
            public = "LicenseRef-public-domain" if download.get("license_public_domain") else ""
            libraries.append(
                {
                    "name": library_name(key),
                    "version": str(download["version"]),
                    "ecosystem": "native",
                    "license": named or public,
                    "source": download["url"],
                    "texts": registry.of({path: texts[path]}),
                    "modules": {module},
                }
            )
    return libraries


def python_components(found: Found, registry: Texts) -> dict[str, Any]:
    """Read the libraries compiled into CPython per architecture; return the [python] table."""
    python = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["python"]
    left_out = set(python.get("leave_out_modules", []))
    by_file = downloads_by_license(python["build"])
    table: dict[str, Any] = {"version": f"{python['version']}+{python['build']}"}
    for arch in ARCHITECTURES:
        name, info, texts = python_archive(arch, python)
        table[arch] = name
        extensions = info["build_info"]["extensions"]
        if missing := sorted(left_out - extensions.keys()):
            sys.exit(f"toolchain: [python] leaves out {', '.join(missing)}, which {name} lacks")
        cpython = (" AND ".join(info["licenses"]), texts[info["license_path"]])
        if table.setdefault("cpython", cpython) != cpython:
            sys.exit("toolchain: CPython has another license on another architecture")
        kept = [
            (m, v)
            for m, variants in sorted(extensions.items())
            if m not in left_out
            for v in variants
        ]
        for module, variant in kept:
            for fields in module_libraries(module, variant, by_file, texts, registry):
                add_component(fields, "python", arch, found)
    return table


INVENTORY_HEAD = """\
# What is compiled into the shipped binaries per architecture (LIC-05): the Rust crates and
# libraries of the runtime wheels with a compiled part, and the libraries in CPython. Written by
# scripts/toolchain.py update (inventory); do not edit by hand. [wheel.<name>] names the wheel
# read per architecture and its SBOMs; `part_of` names the wheels a component is compiled into
# (`python` for CPython, with its `modules`); `texts` names the license texts it ships with, each
# kept once below as [text.<id>] (the start of its SHA-256) with the `files` it ships as.
"""


def inventory_lines(
    python: dict[str, Any], wheels: dict[str, Any], found: Found, registry: Texts
) -> list[str]:
    """Return the lines of config/build/bundled_runtime.toml; a component needs a license text."""
    license_, text = python["cpython"]
    lines = [
        INVENTORY_HEAD,
        "[python]",
        f'version = "{python["version"]}"',
        f"license = {json.dumps(license_)}",
        *(f'{arch} = "{python[arch]}"' for arch in ARCHITECTURES),
        f"text = {toml_text(text)}",
    ]
    for name, wheel in sorted(wheels.items()):
        sboms = ", ".join(f'"{sbom}"' for sbom in wheel["sboms"])
        lines += ["", f'[wheel."{name}"]', f'version = "{wheel["version"]}"']
        lines += [f'{arch} = "{wheel[arch]}"' for arch in ARCHITECTURES if arch in wheel]
        lines.append(f"sboms = [{sboms}]")
    used: set[str] = set()
    for key in sorted(found, key=lambda k: (k[0], k[1].lower(), k[2])):
        entry = found[key]
        if not entry.get("texts"):
            sys.exit(f"toolchain: {entry['name']} {entry['version']} ships no license text")
        lines += ["", "[[component]]"]
        fields = ("name", "version", "ecosystem", "license", "source")
        lines += [f"{field} = {json.dumps(entry[field])}" for field in fields]
        for field in ("part_of", "modules", "architectures"):
            if values := sorted(entry.get(field, ())):
                lines.append(f"{field} = [{', '.join(json.dumps(v) for v in values)}]")
        ids = sorted(entry["texts"], key=lambda i: (entry["texts"][i].lower(), i))
        used.update(ids)
        lines.append(f"texts = [{', '.join(json.dumps(i) for i in ids)}]")
    for text_id in sorted(used):
        kept = registry.by_id[text_id]
        files = ", ".join(json.dumps(f) for f in sorted(kept["files"]))
        lines += ["", f'[text."{text_id}"]', f"files = [{files}]"]
        lines.append(f"text = {toml_text(kept['text'])}")
    return lines


def update_bundled() -> None:
    """Write config/build/bundled_runtime.toml (LIC-05): what the shipped binaries compile in."""
    found: Found = {}
    registry = Texts()
    wheels = wheel_components(runtime_packages(), found, registry)
    python = python_components(found, registry)
    crate_texts(found, wheels, registry)
    lines = inventory_lines(python, wheels, found, registry)
    BUNDLED_INVENTORY.write_text("\n".join(lines) + "\n", encoding="utf-8")
    texts = sum(1 for line in lines if line.startswith("[text."))
    log(
        f"{len(found)} components of {len(wheels)} wheels and CPython with {texts} license texts"
        f" in {BUNDLED_INVENTORY.name}"
    )


# --- images kept as files (SET-08) -----------------------------------------------------------


def image_name(reference: str) -> str:
    """Return the name `docker load` files an image under: `repository@digest`, normalized.

    `debian:13-slim@sha256:…` is `docker.io/library/debian@sha256:…`, as Docker spells it.
    """
    repository, _, digest = reference.partition("@")
    first, _, rest = repository.partition("/")
    if not rest:
        repository = f"docker.io/library/{repository}"
    elif "." not in first and ":" not in first and first != "localhost":
        repository = f"docker.io/{repository}"
    last = repository.rsplit("/", 1)
    if ":" in last[-1]:
        repository = f"{last[0]}/{last[-1].split(':', 1)[0]}"
    return f"{repository}@{digest}"


def oci_blobs(archive: tarfile.TarFile) -> dict[str, bytes]:
    """Return the blobs of an OCI archive by digest, each checked against it."""
    blobs = {}
    for member in archive:
        stream = archive.extractfile(member) if member.name.startswith("blobs/sha256/") else None
        if stream is None:
            continue
        data = stream.read()
        digest = "sha256:" + member.name.rsplit("/", 1)[1]
        if f"sha256:{hashlib.sha256(data).hexdigest()}" != digest:
            sys.exit(f"toolchain: the blob {digest} does not match its digest")
        blobs[digest] = data
    return blobs


def split_image(archive: Path, reference: str, arch: str, out: Path) -> int:
    """Write the OCI archive of one architecture of an image (SET-08); return how many blobs."""
    digest = reference.rpartition("@")[2]
    with tarfile.open(archive) as saved:
        blobs = oci_blobs(saved)
        root = json.load(saved.extractfile("index.json"))  # type: ignore[arg-type]  # an image archive always holds `index.json`
    top = next((m for m in root.get("manifests", []) if m.get("digest") == digest), None)
    if top is None or digest not in blobs:
        sys.exit(f"toolchain: {archive.name} does not hold the image {reference}")
    index = json.loads(blobs[digest])
    platform = DEB_ARCHITECTURES[arch]
    own = [m for m in index["manifests"] if m.get("platform", {}).get("architecture") == platform]
    subjects = {m["digest"] for m in own}
    # The attestation of a platform (provenance, SBOM) names it as its subject; it comes along.
    notes = [
        m
        for m in index["manifests"]
        if m.get("annotations", {}).get("vnd.docker.reference.digest") in subjects
        and m["digest"] in blobs
    ]
    if not own or own[0]["digest"] not in blobs:
        sys.exit(f"toolchain: {archive.name} lacks the {arch} image of {reference}; pull it first")
    keep = {digest}
    for manifest in own + notes:
        keep.add(manifest["digest"])
        document = json.loads(blobs[manifest["digest"]])
        keep |= {part["digest"] for part in [document["config"], *document.get("layers", [])]}
    if missing := sorted(keep - blobs.keys()):
        sys.exit(f"toolchain: {archive.name} lacks {', '.join(missing)} of {reference}")
    name = image_name(reference)
    annotations = {"io.containerd.image.name": name, "org.opencontainers.image.ref.name": name}
    layout = {
        "schemaVersion": 2,
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [{**top, "annotations": {**top.get("annotations", {}), **annotations}}],
    }
    files = {
        "oci-layout": b'{"imageLayoutVersion":"1.0.0"}',
        "index.json": json.dumps(layout, sort_keys=True).encode(),
        **{f"blobs/sha256/{d.removeprefix('sha256:')}": blobs[d] for d in sorted(keep)},
    }
    part = out.with_name(f".{out.name}.part")
    with tarfile.open(part, "w") as tar:
        for path, data in files.items():
            info = tarfile.TarInfo(path)
            info.size, info.mode = len(data), 0o644
            tar.addfile(info, io.BytesIO(data))
    part.replace(out)
    return len(keep)


# --- files the project adds ------------------------------------------------------------------


def matching(pattern: str) -> Any:
    """Return an argparse type that accepts a value only if it matches the pattern completely."""

    def check(value: str) -> str:
        if not re.fullmatch(pattern, value):
            raise ValueError(value)
        return value

    return check


def source_checks(args: argparse.Namespace, entries: list[dict[str, Any]]) -> None:
    """Stop unless a source archive is for a program of the project, in the version it ships."""
    if args.arch != "any" or args.origin is not None or args.license:
        sys.exit(
            "toolchain: a source archive is for every architecture and goes into the sources "
            "attachment; use --arch any, without --from and --license"
        )
    if not args.version:
        sys.exit("toolchain: a source archive needs --version, its program's version (LIC-04)")
    versions = {
        str(e.get("version", ""))
        for e in entries
        if e["kind"] == "tool" and e.get("tool") == args.tool and e.get("license")
    }
    if not versions:
        sys.exit(
            f"toolchain: {args.tool} is no program of the project; add the program first "
            "(--license and --version)"
        )
    if len(versions) > 1:
        sys.exit(
            f"toolchain: {args.tool} ships the versions {', '.join(sorted(versions))} on its "
            "architectures; give each the same version first, then add its source (LIC-04)"
        )
    if args.version not in versions:
        shipped = ", ".join(sorted(versions))
        sys.exit(
            f"toolchain: {args.tool} ships version {shipped}; its source must be of exactly that "
            "version (LIC-04)"
        )


def checked_addition(args: argparse.Namespace) -> tuple[str, list[dict[str, Any]]]:
    """Stop on what would break the toolchain; return the file's name and the entries."""
    if args.tool in MANAGED_TOOLS:
        sys.exit(
            f"toolchain: update manages {args.tool}; change its version in targets.toml instead"
        )
    if args.tool in SOURCE_TOOLS:
        sys.exit(f"toolchain: update writes the sources of {args.tool}; choose another name")
    if args.arch != "any" and args.arch not in ARCHITECTURES:
        sys.exit(f"toolchain: {args.arch} is not in [toolchain] architectures")
    name = Path(urllib.parse.unquote(urllib.parse.urlparse(args.url).path)).name
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+~-]*", name):
        sys.exit(f"toolchain: {args.url} names no file, or one with unusual characters")
    entries = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["file"]
    if any(e["name"] == name for e in entries):
        sys.exit(f"toolchain: {name} is in targets.toml already")
    if args.kind == "tool" and not (args.license and args.version):
        sys.exit("toolchain: a program needs --license and --version (LIC-01)")
    if args.kind == "source":
        source_checks(args, entries)
    return name, entries


def check_size(name: str, size: int, origin: str) -> None:
    """Stop for a file too large for a release; name the large zone (REL-03, REL-10)."""
    if size >= VERY_LARGE and origin == "sources":
        sys.exit(f"toolchain: {name} is 2 GiB or larger; GitHub takes no such file (REL-10)")
    if size >= VERY_LARGE and origin != "source":
        sys.exit(f"toolchain: {name} is 2 GiB or larger; add it with --from source (REL-03)")
    if LARGE <= size < VERY_LARGE and origin == "release":
        log(f"{name} is in the large zone; --from source is the owner's alternative (REL-03)")


def add_file(args: argparse.Namespace) -> None:
    """Load a file the project brings itself, record its SHA-256 and size, and write its entry."""
    name, entries = checked_addition(args)
    origin = "sources" if args.kind == "source" else args.origin or "source"
    expected = args.sha256.lower() if args.sha256 else None
    digest, size = store(TOOLCHAIN / FOLDERS[args.kind], name, args.url, expected)
    if expected is None:
        log(f"{name}: SHA-256 {digest} recorded; compare it with the one the vendor publishes")
    check_size(name, size, origin)
    new = {"name": name, "kind": args.kind, "tool": args.tool, "arch": args.arch, "sha256": digest}
    new |= {"size": size, "source": args.url, "from": origin}
    if args.license:  # a vendor program of the runtime image: into the license inventory (LIC-01)
        new |= {"license": args.license, "version": args.version or ""}
    own = [e for e in entries if e["kind"] == args.kind and e.get("tool") == args.tool]
    if args.kind == "source":  # the source of exactly the shipped version (LIC-04)
        new |= {"version": args.version}
        for old in own:
            if old.get("version") != args.version:
                log(f"{old['name']}: the source of {args.tool} {old.get('version')} goes")
        own = [e for e in own if e.get("version") == args.version]
    write_entries((args.kind,), [*own, new], frozenset({args.tool}))
    log(f"{name} entered for {args.tool} ({args.arch}); it goes with the next release (REL-01)")


# --- the attachments of a release ------------------------------------------------------------

# The architecture in the names of the attachments, as people write it.
ARCHITECTURE_LABELS = {"x86_64": "x86-64", "aarch64": "arm64"}


def _tar(path: Path, members: list[dict[str, Any]], *, zst: bool = False) -> None:
    """A tar of the files as they are, in a fixed order and with fixed times."""
    with tarfile.open(path, "w:zst") if zst else tarfile.open(path, "w") as archive:
        for entry in sorted(members, key=lambda e: (FOLDERS[e["kind"]], e["name"])):
            file = TOOLCHAIN / FOLDERS[entry["kind"]] / entry["name"]
            info = archive.gettarinfo(file, arcname=f"{FOLDERS[entry['kind']]}/{entry['name']}")
            # No time, owner or mode of this computer: a second bundle is equal byte for byte.
            info = info.replace(mtime=0, uid=0, gid=0, uname="", gname="", mode=0o644, deep=False)
            with file.open("rb") as content:
                archive.addfile(info, content)


def bundle(name: str, version: str, out: Path) -> list[Path]:
    """The attachments of the release vX.Y.Z: every file of the toolchain, bundled (REL-01, REL-04).

    One archive per architecture with what the build takes from the release (`from = "release"`;
    `fetch` loads only its own), the source packages, the SBOMs (zstd, they are text), the list of
    every file and `SHA256SUMS` of the attachments. Every file must be in `toolchain/` as its entry
    says; the files go into the archives unchanged.
    """
    entries = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["file"]
    bundled = [e for e in entries if e["from"] in {"release", "sources"}]
    bad = [
        e["name"]
        for e in bundled
        if not (TOOLCHAIN / FOLDERS[e["kind"]] / e["name"]).is_file()
        or sha256(TOOLCHAIN / FOLDERS[e["kind"]] / e["name"]) != e["sha256"]
    ]
    if bad:
        sys.exit(
            f"toolchain: missing or damaged in toolchain/: {', '.join(sorted(bad))}; run fetch"
        )
    out.mkdir(parents=True, exist_ok=True)
    prefix = f"{name}-v{version}"
    archives: dict[str, list[dict[str, Any]]] = {
        f"{prefix}-toolchain-{ARCHITECTURE_LABELS[arch]}.tar": [
            e for e in bundled if e["from"] == "release" and e["arch"] in {arch, "any"}
        ]
        for arch in ARCHITECTURES
    }
    archives[f"{prefix}-sources.tar"] = [
        e for e in bundled if e["from"] == "sources" and e["kind"] != "sbom"
    ]
    archives[f"{prefix}-sbom.tar.zst"] = [e for e in bundled if e["kind"] == "sbom"]
    written = []
    for archive, members in archives.items():
        _tar(out / archive, members, zst=archive.endswith(".zst"))
        if (out / archive).stat().st_size >= VERY_LARGE:
            sys.exit(f"toolchain: {archive} is 2 GiB or larger; GitHub takes no such file (REL-10)")
        written.append(out / archive)
    listing = [
        {
            "file": e["name"],
            "kind": e["kind"],
            "tool": e.get("tool", ""),
            "version": e.get("version", ""),
            "arch": e["arch"],
            "size": e["size"],
            "sha256": e["sha256"],
            "source": e.get("source", ""),
            # A file of every architecture lies in the archive of each.
            "archives": [a for a, members in archives.items() if e in members],
        }
        for e in sorted(bundled, key=lambda e: e["name"])
    ]
    (out / f"{prefix}-toolchain.json").write_text(
        json.dumps(listing, indent=1) + "\n", encoding="utf-8"
    )
    written.append(out / f"{prefix}-toolchain.json")
    sums = "".join(f"{sha256(path)}  {path.name}\n" for path in written)
    (out / "SHA256SUMS").write_text(sums, encoding="utf-8")
    log(f"{len(written) + 1} attachments of v{version} in {out}, {len(bundled)} files")
    return [*written, out / "SHA256SUMS"]


def update(parts: list[str]) -> None:
    """Run the requested parts of the update."""
    parts = parts or ["tools", "sources", "inventory"]
    targets = tomllib.loads(TARGETS.read_text(encoding="utf-8"))
    recorded = Recorded(targets["file"])
    if "tools" in parts:
        update_tools(recorded)
    if "sources" not in parts and "inventory" not in parts:
        return
    with tempfile.TemporaryDirectory() as temp:
        snapshot = targets["debian_packages"]["snapshot"]
        apt = Apt(Path(temp), snapshot, targets["base_image"]["codename"])
        apt.update()
        if "sources" in parts:
            update_sources(recorded, apt)
        if "inventory" in parts:
            update_inventory(apt)
    if "inventory" in parts:
        update_bundled()


def main() -> None:
    """Run `update`, `add`, `bundle` or `split-image`."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    parts = commands.add_parser("update", help="bring the toolchain to the pins and versions")
    parts.add_argument("parts", nargs="*", choices=["tools", "sources", "inventory"])
    add = commands.add_parser("add", help="add a file the project brings itself")
    add.add_argument("--tool", required=True, type=matching(r"[a-z0-9][a-z0-9._-]*"))
    add.add_argument("--arch", required=True, choices=[*KNOWN_ARCHITECTURES, "any"])
    add.add_argument(
        "--kind", default="tool", choices=["tool", "model", "wheel", "license", "source"]
    )
    add.add_argument("--sha256", type=matching(r"[0-9a-fA-F]{64}"))
    add.add_argument("--from", dest="origin", choices=["release", "source"])
    add.add_argument("--license", type=matching(r"[A-Za-z0-9.+() -]+"))
    add.add_argument("--version", type=matching(r"[A-Za-z0-9][A-Za-z0-9._+~-]*"))
    add.add_argument("url", type=matching(r'https://[^\s"\\]+'))
    bundled = commands.add_parser("bundle", help="the attachments of a release vX.Y.Z (REL-01)")
    bundled.add_argument("--name", required=True, type=matching(r"[a-z0-9][a-z0-9._-]*"))
    bundled.add_argument(
        "--version", required=True, type=matching(r"\d+\.\d+\.\d+(?:-[a-z]+\.\d+)?")
    )
    bundled.add_argument("--out", required=True, type=Path)
    split = commands.add_parser("split-image", help="one OCI archive per architecture (SET-08)")
    split.add_argument("--archive", required=True, type=Path)
    split.add_argument("--image", required=True, type=matching(r"[^\s@]+@sha256:[0-9a-f]{64}"))
    split.add_argument("--arch", required=True, choices=KNOWN_ARCHITECTURES)
    split.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "split-image":
            count = split_image(args.archive, args.image, args.arch, args.out)
            log(f"{args.out.name}: {args.image} for {args.arch}, {count} blobs")
        elif args.command == "add":
            add_file(args)
        elif args.command == "bundle":
            bundle(args.name, args.version, args.out)
        else:
            update(args.parts)
    except urllib.error.HTTPError as error:
        error.close()
        sys.exit(f"toolchain: {error.url}: HTTP {error.code} {error.reason}")


if __name__ == "__main__":
    main()
