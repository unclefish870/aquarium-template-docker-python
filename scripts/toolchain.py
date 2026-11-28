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
sources: for the sources release (REL-04): every file of the source packages behind the base
    images and behind the Debian packages of [debian_packages] (resolved with apt against the
    snapshot and the dpkg status of each architecture's base image, which scripts/update_toolchain
    copies to toolchain/.base-image/ with Debian's archive keyring), checked against the signed
    source index; an SPDX SBOM of the base image per architecture (syft, made once per digest); and
    the source archive of each npm package in [npm_sources]. The build never reads them.

add: a file the project brings itself, such as a program behind a tool adapter or a model file
   : loaded from its https source, checked against the vendor's SHA-256 when one is given
    (recorded on first download otherwise), and entered as a file of its own tool.

Usage:
    python scripts/toolchain.py update [tools] [sources]   (both if none named)
    python scripts/toolchain.py add --tool <name> --arch x86_64|aarch64|any [--kind tool|model]
        [--sha256 <hex>] [--from release|source] <https url>
"""

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http import HTTPStatus
from pathlib import Path
from typing import Any

import certifi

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
PYTHON_ASSET = "cpython-{version}+{build}-{arch}-unknown-linux-gnu-{flavour}.tar.gz"
# The tools `update` manages; files of other tools in targets.toml belong to the project.
MANAGED_TOOLS = frozenset({*GITHUB_TOOLS, "node", BROWSER, "python"})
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
    request = urllib.request.Request(url, method=method)  # noqa: S310 (scheme checked above)
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return urllib.request.urlopen(request, context=TLS, timeout=60)  # noqa: S310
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
                version=python["version"], flavour=python["flavour"], build=build, arch=arch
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
        rf"cpython-(\d+)\.(\d+)\.(\d+)\+\d+-x86_64-unknown-linux-gnu-{python['flavour']}\.tar\.gz"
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
        return subprocess.run(command, capture_output=True, text=True, check=False, env=env)  # noqa: S603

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
    """Load every file of the source packages behind the base images and the Debian packages."""
    section = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["debian_packages"]
    groups = {key: value for key, value in section.items() if isinstance(value, list)}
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
        if name in kept and ("release" in kept[name] or (folder / name).is_file()):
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
        subprocess.run(command, check=True, env=env)  # noqa: S603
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
    """Bring source packages, SBOMs and npm sources of the sources release up to date (REL-04)."""
    snapshot = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["debian_packages"]["snapshot"]
    sources = [{**entry, "from": "sources"} for entry in source_entries(recorded, apt, snapshot)]
    sboms = sbom_entries()
    npm = npm_source_entries(recorded)
    write_entries(("source", "sbom"), sources + sboms + npm)
    size = sum(entry["size"] for entry in sources) / 1e6
    log(f"{len(sources)} source files ({size:.0f} MB), {len(sboms)} SBOMs and {len(npm)} npm")
    log("source archives verified")


# --- files the project adds ------------------------------------------------------------------


def matching(pattern: str) -> Any:
    """Return an argparse type that accepts a value only if it matches the pattern completely."""

    def check(value: str) -> str:
        if not re.fullmatch(pattern, value):
            raise ValueError(value)
        return value

    return check


def add_file(args: argparse.Namespace) -> None:
    """Load a file the project brings itself, record its SHA-256 and size, and write its entry."""
    if args.tool in MANAGED_TOOLS:
        sys.exit(
            f"toolchain: update manages {args.tool}; change its version in targets.toml instead"
        )
    if args.arch != "any" and args.arch not in ARCHITECTURES:
        sys.exit(f"toolchain: {args.arch} is not in [toolchain] architectures")
    name = Path(urllib.parse.unquote(urllib.parse.urlparse(args.url).path)).name
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+~-]*", name):
        sys.exit(f"toolchain: {args.url} names no file, or one with unusual characters")
    entries = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["file"]
    if any(e["name"] == name for e in entries):
        sys.exit(f"toolchain: {name} is in targets.toml already")
    expected = args.sha256.lower() if args.sha256 else None
    digest, size = store(TOOLCHAIN / FOLDERS[args.kind], name, args.url, expected)
    if expected is None:
        log(f"{name}: SHA-256 {digest} recorded; compare it with the one the vendor publishes")
    if size >= VERY_LARGE and args.origin != "source":
        sys.exit(f"toolchain: {name} is 2 GiB or larger; add it with --from source (REL-03)")
    if LARGE <= size < VERY_LARGE and args.origin == "release":
        log(f"{name} is in the large zone; --from source is the owner's alternative (REL-03)")
    new = {"name": name, "kind": args.kind, "tool": args.tool, "arch": args.arch, "sha256": digest}
    new |= {"size": size, "source": args.url, "from": args.origin}
    own = [e for e in entries if e["kind"] == args.kind and e.get("tool") == args.tool]
    write_entries((args.kind,), [*own, new], frozenset({args.tool}))
    log(f"{name} entered for {args.tool} ({args.arch}); then: scripts/update_toolchain upload")


def update(parts: list[str]) -> None:
    """Run the requested parts of the update."""
    parts = parts or ["tools", "sources"]
    targets = tomllib.loads(TARGETS.read_text(encoding="utf-8"))
    recorded = Recorded(targets["file"])
    if "tools" in parts:
        update_tools(recorded)
    if "sources" not in parts:
        return
    with tempfile.TemporaryDirectory() as temp:
        snapshot = targets["debian_packages"]["snapshot"]
        apt = Apt(Path(temp), snapshot, targets["base_image"]["codename"])
        apt.update()
        update_sources(recorded, apt)


def main() -> None:
    """Run `update` or `add`."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    parts = commands.add_parser("update", help="bring the toolchain to the pins and versions")
    parts.add_argument("parts", nargs="*", choices=["tools", "sources"])
    add = commands.add_parser("add", help="add a file the project brings itself")
    add.add_argument("--tool", required=True, type=matching(r"[a-z0-9][a-z0-9._-]*"))
    add.add_argument("--arch", required=True, choices=[*KNOWN_ARCHITECTURES, "any"])
    add.add_argument("--kind", default="tool", choices=["tool", "model", "wheel", "license"])
    add.add_argument("--sha256", type=matching(r"[0-9a-fA-F]{64}"))
    add.add_argument("--from", dest="origin", default="release", choices=["release", "source"])
    add.add_argument("url", type=matching(r'https://[^\s"\\]+'))
    args = parser.parse_args()
    try:
        if args.command == "add":
            add_file(args)
        else:
            update(args.parts)
    except urllib.error.HTTPError as error:
        error.close()
        sys.exit(f"toolchain: {error.url}: HTTP {error.code} {error.reason}")


if __name__ == "__main__":
    main()
