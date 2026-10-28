"""Update the toolchain from the pinned versions (REL-02); runs in the dev container, with network.

Started by `scripts/update_toolchain update` and `add`. Every file is checked against the
checksum its vendor publishes and stored in toolchain/; the entries in config/build/targets.toml
are rewritten. Files that did not change keep their release (REL-01); new files have none until they
are uploaded. A file whose source URL did not change must keep its checksum. Where the build takes a
file from (`from`, REL-03) is the project's choice and stays, also for a new version of the same
package or tool. Only the architectures in [toolchain] architectures are loaded (PLN-02).

wheels: every pin in requirements.txt and requirements-dev.txt gets the wheel that fits the base
    image best, for x86-64 and ARM64, chosen by the same tag priority as pip and checked against
    PyPI. Each requirements file must then resolve offline and completely from these wheels
    before its hashes are rewritten.
tools: the programs in [tools] and Python in [python], checked against the SHA-256 that GitHub
    shows for the vendor's release asset, or Node.js's SHASUMS256.txt. Entries of other tools,
    which a project added itself, stay as they are. The browser follows the Playwright pin; Chrome
    for Testing publishes no checksum, so x86-64 is compared with Google's own copy and ARM64 is
    recorded on first download. Reports a newer Python (QUA-01).
npm: the packages in frontend/package-lock.json (the vue block, UI-10). npm first brings the lock
    file to package.json (with network; what still fits stays). Every package the build can install
    on Linux with glibc for one of the architectures is loaded from the registry and checked
    against the integrity checksum of the lock file; packages for other systems are left out.
    The packages in [npm_sources] get their source archive in the sources release (REL-04).
debs: the groups in [debian_packages], resolved with apt against the Debian snapshot (the main
    and the security archive) and the dpkg status of each architecture's base image; the status
    and Debian's archive keyring come from the base image (scripts/update_toolchain copies them to
    toolchain/.base-image/). Checked against the signed package index. Files come from the
    snapshot, or from the main archives under the same pool path when the snapshot fails. The
    group `runtime` goes into the final image (CTR-05), the others only into the dev stage.
sources: for the sources release (REL-04): every file of the source packages behind the base
    images and the Debian packages, checked against the signed source index, and an SPDX SBOM of
    the base image per architecture (syft, made once per digest). The build never reads them.

add: a file the project brings itself, such as a program behind a tool adapter or a model file
   : loaded from its https source, checked against the vendor's SHA-256 when one is given
    (recorded on first download otherwise), and entered as a file of its own tool.

Usage:
    python scripts/toolchain.py update [wheels] [tools] [npm] [debs] [sources]   (all if none named)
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
from packaging.tags import Tag, compatible_tags, cpython_tags
from packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parent.parent
TARGETS = ROOT / "config/build/targets.toml"
TOOLCHAIN = ROOT / "toolchain"
WHEELS = TOOLCHAIN / "wheels"
REQUIREMENTS = (ROOT / "requirements.txt", ROOT / "requirements-dev.txt")
FRONTEND = ROOT / "frontend"
KNOWN_ARCHITECTURES = ("x86_64", "aarch64")


def read_architectures() -> tuple[str, ...]:
    """Return the architectures in [toolchain] of targets.toml (PLN-02), in a fixed order."""
    chosen = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["toolchain"]["architectures"]
    if not chosen or set(chosen) - set(KNOWN_ARCHITECTURES):
        sys.exit(f"toolchain: [toolchain] architectures must be x86_64, aarch64 or both: {chosen}")
    return tuple(arch for arch in KNOWN_ARCHITECTURES if arch in chosen)


ARCHITECTURES = read_architectures()
PIN = re.compile(
    r"^(?P<name>[A-Za-z0-9._-]+)==(?P<version>\S+) \\\n(?:    --hash=sha256:\w+(?: \\)?\n)+",
    re.MULTILINE,
)
LEGACY_MANYLINUX = {17: "manylinux2014", 12: "manylinux2010", 5: "manylinux1"}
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
    "biome": (
        "biomejs/biome",
        "@biomejs/biome@{v}",
        {"x86_64": "biome-linux-x64", "aarch64": "biome-linux-arm64"},
    ),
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
    "wheel": "wheels",
    "tool": "tools",
    "browser": "browsers",
    "deb": "debs",
    "npm": "npm",
    "model": "models",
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
NPM_ARCHITECTURES = {"x86_64": "x64", "aarch64": "arm64"}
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
    """Return what a file is a version of: kind, package or tool, architecture; None for others."""
    if entry["kind"] == "wheel":
        return "wheel", str(parse_wheel_filename(entry["name"])[0]), entry["arch"]
    if entry["kind"] in ("tool", "browser", "python"):
        return entry["kind"], entry["tool"], entry["arch"]
    if entry["kind"] == "npm":
        return "npm", entry["source"].split("/-/")[0], entry["arch"]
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
        of the same package or tool; a new file goes into the release.
        """
        origin = self.origin.get(fields["name"])
        if origin is None and (key := identity(fields)):
            origin = self.origin_of.get(key)
        entry = {**fields, "from": origin or "release"}
        if entry["from"] != "source" and (fields["name"], fields["sha256"]) in self.release:
            entry["release"] = self.release[(fields["name"], fields["sha256"])]
        return entry


# --- wheels ----------------------------------------------------------------------------------


def platforms(arch: str, glibc: str) -> list[str]:
    """Return the manylinux platform tags a base image with this glibc accepts, best first."""
    newest = int(glibc.split(".")[1])
    oldest = 17 if arch == "aarch64" else 5
    tags = []
    for minor in range(newest, oldest - 1, -1):
        tags.append(f"manylinux_2_{minor}_{arch}")
        if minor in LEGACY_MANYLINUX:
            tags.append(f"{LEGACY_MANYLINUX[minor]}_{arch}")
    return tags


def tag_priority(python: str, arch: str, glibc: str) -> dict[Tag, int]:
    """Return every wheel tag the runtime accepts with its rank, as pip orders them (0 is best)."""
    version = tuple(int(part) for part in python.split(".")[:2])
    plats = platforms(arch, glibc)
    abi = f"cp{version[0]}{version[1]}"
    tags = [*cpython_tags(version, abis=[abi], platforms=plats)]
    tags += compatible_tags(version, interpreter=abi, platforms=plats)
    return {tag: rank for rank, tag in reversed(list(enumerate(tags)))}


def read_pins(path: Path) -> list[tuple[str, str]]:
    """Return the (name, version) pins of a requirements file in file order."""
    text = path.read_text(encoding="utf-8")
    return [(match["name"], match["version"]) for match in PIN.finditer(text)]


def best_wheel(files: list[dict[str, Any]], priority: dict[Tag, int]) -> dict[str, Any] | None:
    """Return the PyPI file entry whose wheel tags rank best, or None if none fits."""
    ranked = []
    for entry in files:
        if entry["packagetype"] != "bdist_wheel" or entry.get("yanked"):
            continue
        tags = parse_wheel_filename(entry["filename"])[3]
        ranks = [priority[tag] for tag in tags if tag in priority]
        if ranks:
            ranked.append((min(ranks), entry["filename"], entry))
    return min(ranked, key=lambda item: item[:2])[2] if ranked else None


def choose_wheels(pins: list[tuple[str, str]], targets: dict[str, Any]) -> dict[str, Any]:
    """Choose the wheel per pin and architecture; return the files by name, with their arches."""
    python, glibc = targets["python"]["version"], targets["base_image"]["glibc"]
    priorities = {arch: tag_priority(python, arch, glibc) for arch in ARCHITECTURES}
    chosen: dict[str, Any] = {}
    missing = []
    for name, version in pins:
        files = fetch_json(f"https://pypi.org/pypi/{canonicalize_name(name)}/{version}/json")
        for arch, priority in priorities.items():
            entry = best_wheel(files["urls"], priority)
            if entry is None:
                missing.append(f"{name}=={version} ({arch})")
                continue
            item = chosen.setdefault(
                entry["filename"], {"pin": name, "file": entry, "arches": set()}
            )
            item["arches"].add(arch)
    if missing:
        sys.exit("toolchain: no wheel for " + ", ".join(missing) + " (PRI-12)")
    return chosen


def check_resolves(files: list[Path], arch: str, targets: dict[str, Any]) -> None:
    """Stop unless the requirements files resolve offline, with hashes, from toolchain/wheels/."""
    python = targets["python"]["version"].rsplit(".", 1)[0]
    abi = "cp" + python.replace(".", "")
    tags = platforms(arch, targets["base_image"]["glibc"])
    plats = [arg for tag in tags for arg in ("--platform", tag)]
    requirements = [arg for path in files for arg in ("-r", str(path))]
    with tempfile.TemporaryDirectory() as target:
        command = [
            sys.executable, "-m", "pip", "install", "--dry-run", "--quiet", "--ignore-installed",
            "--no-index", "--find-links", str(WHEELS), "--only-binary=:all:", "--require-hashes",
            "--python-version", python, "--implementation", "cp", "--abi", abi, "--abi", "abi3",
            "--abi", "none", *plats, "--target", target, *requirements,
        ]  # fmt: skip
        # The image's PIP_FIND_LINKS points into the build's fetch stage, which does not exist here.
        env = {key: value for key, value in os.environ.items() if key != "PIP_FIND_LINKS"}
        # A fixed command line; only paths and tags from targets.toml are inserted.
        if subprocess.run(command, check=False, env=env).returncode != 0:  # noqa: S603
            names = " + ".join(path.name for path in files)
            sys.exit(f"toolchain: {names} does not resolve for {arch}; add the missing pins")


def with_hashes(path: Path, hashes: dict[str, list[str]]) -> str:
    """Return the requirements file with new hash lines; names, order and comments stay."""

    def block(match: re.Match[str]) -> str:
        lines = [f"    --hash=sha256:{digest}" for digest in hashes[match["name"]]]
        return f"{match['name']}=={match['version']} \\\n" + " \\\n".join(lines) + "\n"

    return PIN.sub(block, path.read_text(encoding="utf-8"))


def update_wheels(recorded: Recorded) -> None:
    """Bring wheels, requirements hashes and the wheel entries of targets.toml to the pins."""
    targets = tomllib.loads(TARGETS.read_text(encoding="utf-8"))
    pins = [pin for path in REQUIREMENTS for pin in read_pins(path)]
    log(f"{len(pins)} pins, choosing wheels on PyPI")
    hashes: dict[str, list[str]] = {}
    entries = []
    for name, item in choose_wheels(pins, targets).items():
        file = item["file"]
        published = recorded.expected(file["url"], file["digests"]["sha256"])
        digest, size = store(WHEELS, name, file["url"], published)
        if size != file["size"]:
            sys.exit(f"toolchain: {name} does not match its size on PyPI")
        hashes.setdefault(item["pin"], []).append(digest)
        pure = all(tag.platform == "any" for tag in parse_wheel_filename(name)[3])
        arch = "any" if pure else min(item["arches"])
        fields = {"name": name, "kind": "wheel", "arch": arch, "sha256": digest, "size": size}
        entries.append(recorded.entry({**fields, "source": file["url"]}))

    texts = {
        path: with_hashes(path, {p: sorted(h) for p, h in hashes.items()}) for path in REQUIREMENTS
    }
    with tempfile.TemporaryDirectory() as temp:
        drafts = [Path(temp) / path.name for path in REQUIREMENTS]
        for draft, text in zip(drafts, texts.values(), strict=True):
            draft.write_text(text, encoding="utf-8")
        for arch in ARCHITECTURES:
            check_resolves(drafts[:1], arch, targets)
            check_resolves(drafts, arch, targets)
    for path, text in texts.items():
        path.write_text(text, encoding="utf-8")
    write_entries(("wheel",), entries)
    log(f"{len(entries)} wheels for {len(pins)} pins verified")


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
    """Return the Chrome Headless Shell version the pinned Playwright expects, if it is pinned."""
    pins = dict(read_pins(REQUIREMENTS[1]))
    if "playwright" not in pins:
        return None
    wheel = next(WHEELS.glob(f"playwright-{pins['playwright']}-*.whl"))
    with zipfile.ZipFile(wheel) as archive:
        browsers = json.loads(archive.read("playwright/driver/package/browsers.json"))["browsers"]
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


# --- npm packages ----------------------------------------------------------------------------


def allows(values: list[str] | None, wanted: str) -> bool:
    """Tell whether an os, cpu or libc field of package-lock.json admits a value.

    A missing field admits everything; `!name` excludes one value and admits the rest.
    """
    if values is None:
        return True
    if any(not value.startswith("!") for value in values):
        return wanted in values
    return f"!{wanted}" not in values


def npm_arches(package: dict[str, Any]) -> list[str]:
    """Return the architectures the build installs a locked package for: any, some, or none.

    A package for every chosen architecture is one file for all of them, as without `cpu`.
    """
    if not allows(package.get("os"), "linux") or not allows(package.get("libc"), "glibc"):
        return []
    if package.get("cpu") is None:
        return ["any"]
    arches = [arch for arch in ARCHITECTURES if allows(package["cpu"], NPM_ARCHITECTURES[arch])]
    return ["any"] if len(arches) == len(ARCHITECTURES) else arches


def npm_name(url: str) -> str:
    """Return the file name of a registry tarball, the scope in front as `npm pack` names it."""
    package, _, file = url.removeprefix("https://registry.npmjs.org/").partition("/-/")
    scope = package.split("/")[0].removeprefix("@") + "-" if package.startswith("@") else ""
    return scope + file


def check_integrity(path: Path, integrity: str) -> None:
    """Stop unless the file matches the sha512 integrity value of the lock file."""
    algorithm, _, expected = integrity.partition("-")
    if algorithm != "sha512":
        sys.exit(f"toolchain: {path.name} has no sha512 integrity in package-lock.json")
    digest = hashlib.sha512(path.read_bytes()).digest()
    if base64.b64encode(digest).decode() != expected:
        path.unlink()
        sys.exit(f"toolchain: {path.name} does not match its integrity in package-lock.json")


def locked_packages(lock: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """Return the tarballs the build may install: URL to architecture and integrity value."""
    wanted: dict[str, tuple[str, str]] = {}
    for path, package in lock["packages"].items():
        if not path or package.get("link") or package.get("inBundle"):
            continue  # the project itself, a link, or a package inside another package's tarball
        url = package.get("resolved", "")
        if not url.startswith("https://registry.npmjs.org/") or "integrity" not in package:
            sys.exit(f"toolchain: {path} in package-lock.json does not come from the npm registry")
        arches = npm_arches(package)
        if len(arches) > 1:  # one entry has one architecture; the file would need several
            sys.exit(f"toolchain: {path} fits some architectures of [toolchain], not all")
        if arches:
            wanted[url] = (arches[0], package["integrity"])
    names = [npm_name(url) for url in wanted]
    if doubled := {name for name in names if names.count(name) > 1}:
        sys.exit(f"toolchain: two packages have the same file name: {', '.join(sorted(doubled))}")
    return wanted


def update_npm(recorded: Recorded) -> None:
    """Bring the lock file to package.json, then the npm tarballs and their entries to the lock.

    A failed download or check puts the old lock file back, so that it never names packages the
    toolchain lacks.
    """
    entries: list[dict[str, Any]] = []
    lock: dict[str, Any] = {"packages": {}}
    if (FRONTEND / "package.json").is_file():
        before = (FRONTEND / "package-lock.json").read_bytes()
        try:
            entries, lock = _npm_entries(recorded)
        except BaseException:  # the lock file only changes together with the toolchain
            (FRONTEND / "package-lock.json").write_bytes(before)
            raise
    write_entries(("npm",), entries)
    log(f"{len(entries)} npm packages verified")
    update_npm_sources(recorded, lock)


def _npm_entries(recorded: Recorded) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Bring the lock file to package.json and load and check every tarball it names."""
    log("bringing frontend/package-lock.json to package.json")
    npm = ["npm", "install", "--package-lock-only", "--ignore-scripts", "--no-audit", "--no-fund"]
    subprocess.run(npm, cwd=FRONTEND, check=True)  # noqa: S603 - a fixed list, no shell
    lock = json.loads((FRONTEND / "package-lock.json").read_text(encoding="utf-8"))
    entries = []
    for url, (arch, integrity) in sorted(locked_packages(lock).items()):
        name = npm_name(url)
        digest, size = store(TOOLCHAIN / FOLDERS["npm"], name, url, recorded.expected(url, None))
        check_integrity(TOOLCHAIN / FOLDERS["npm"] / name, integrity)
        fields = {"name": name, "kind": "npm", "arch": arch, "sha256": digest, "size": size}
        entries.append(recorded.entry({**fields, "source": url}))
    return entries, lock


def update_npm_sources(recorded: Recorded, lock: dict[str, Any]) -> None:
    """Load the source archive of every locked package named in [npm_sources] (REL-04).

    The vendor publishes no checksum for it: the SHA-256 is recorded on first download, and a
    later download from the same address must match it.
    """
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
    write_entries(("source",), entries, frozenset({"npm"}))
    log(f"{len(entries)} npm source archives verified")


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
    """Return (tool, name, version) per package for one architecture; each group adds its own."""
    packages = []
    earlier: list[str] = []
    before: set[tuple[str, str]] = set()
    for tool, names in groups.items():
        wanted = apt.simulate(arch, earlier + names)
        packages += [(tool, name, version) for name, version in sorted(wanted - before)]
        earlier += names
        before = wanted
    return packages


def resolve_debs(apt: Apt, groups: dict[str, list[str]]) -> dict[str, dict[str, Any]]:
    """Resolve every group per architecture; return the files by name with tool and arches."""
    files: dict[str, dict[str, Any]] = {}
    for arch in ARCHITECTURES:
        deb_arch = DEB_ARCHITECTURES[arch]
        packages = group_packages(apt, deb_arch, groups)
        records = apt.records(deb_arch, [(name, version) for _, name, version in packages])
        for tool, name, version in packages:
            fields = records[(name, version)]
            new = {"tool": tool, "fields": fields, "arches": set()}
            file = files.setdefault(Path(fields["Filename"]).name, new)
            if file["tool"] != tool:
                sys.exit(f"toolchain: {name} belongs to different groups per architecture")
            file["arches"].add(arch)
    return files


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
        except urllib.error.URLError, TimeoutError, ConnectionError, MismatchError:
            # The snapshot sometimes ends a transfer early; the next place has the same file.
            failed.append(url)
            continue
        if failed:
            log(f"{name}: loaded from {url}")
        return digest, size, url
    sys.exit(f"toolchain: {name} is in none of " + ", ".join(failed))


def update_debs(recorded: Recorded, apt: Apt) -> None:
    """Bring the Debian packages and their entries to [debian_packages]."""
    section = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["debian_packages"]
    groups = {key: value for key, value in section.items() if isinstance(value, list)}
    stamp = section["snapshot"]
    files = resolve_debs(apt, groups)
    entries = []
    for name, file in sorted(files.items()):
        fields = file["fields"]
        urls = pool_urls(stamp, fields["Filename"])
        expected = recorded.expected_at(urls, fields["SHA256"]) or ""
        digest, size, url = store_pool("debs", name, fields["Filename"], stamp, expected)
        if size != int(fields["Size"]):
            sys.exit(f"toolchain: {name} does not match its size in the package index")
        arch = "any" if fields["Architecture"] == "all" else min(file["arches"])
        new = {"name": name, "kind": "deb", "tool": file["tool"], "arch": arch, "sha256": digest}
        entries.append(recorded.entry({**new, "size": size, "source": url}))
    write_entries(("deb",), entries)
    for tool in groups:
        for arch in ARCHITECTURES:
            count = sum(1 for e in entries if e["tool"] == tool and e["arch"] in (arch, "any"))
            log(f"{tool} {arch}: {count} packages")


def base_sources() -> set[tuple[str, str]]:
    """Return (source package, version) of every package in the base image per architecture."""
    sources = set()
    for arch in ARCHITECTURES:
        status = BASE_STATUS / f"status-{DEB_ARCHITECTURES[arch]}"
        for block in status.read_text(encoding="utf-8").split("\n\n"):
            if fields := control_fields(block):
                sources.add(source_of(fields))
    return sources


def deb_sources(debs: set[str]) -> set[tuple[str, str]]:
    """Return (source package, version) of these Debian packages of the toolchain.

    Only the .deb entries of targets.toml count; other files in toolchain/debs/ (left over from an
    earlier group) are not part of the toolchain.
    """
    sources = set()
    for name in sorted(debs):
        deb = TOOLCHAIN / FOLDERS["deb"] / name
        command = ["dpkg-deb", "--field", str(deb), "Package", "Version", "Source"]
        # A fixed command line; only a file name from targets.toml is inserted.
        result = subprocess.run(command, capture_output=True, text=True, check=True)  # noqa: S603
        sources.add(source_of(control_fields(result.stdout)))
    return sources


def source_of(fields: dict[str, str]) -> tuple[str, str]:
    """Return (source package, version) of a binary package's control fields."""
    name, _, version = fields.get("Source", fields["Package"]).partition(" ")
    return name, version.strip("()") or fields["Version"]


def source_entries(recorded: Recorded, apt: Apt, snapshot: str) -> list[dict[str, Any]]:
    """Load every file of the source packages behind the base images and the Debian packages."""
    debs = {
        e["name"]
        for e in tomllib.loads(TARGETS.read_text(encoding="utf-8"))["file"]
        if e["kind"] == "deb"
    }
    present = {path.name for path in (TOOLCHAIN / FOLDERS["deb"]).glob("*.deb")}
    if missing := debs - present:
        sys.exit(f"toolchain: {len(missing)} .deb files are missing; run fetch --arch all first")
    entries = []
    for block in apt.source_records(base_sources() | deb_sources(debs)).values():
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
    """Bring the source packages and SBOMs of the sources release (REL-04) up to date."""
    snapshot = tomllib.loads(TARGETS.read_text(encoding="utf-8"))["debian_packages"]["snapshot"]
    sources = [{**entry, "from": "sources"} for entry in source_entries(recorded, apt, snapshot)]
    sboms = sbom_entries()
    npm = [
        entry
        for entry in tomllib.loads(TARGETS.read_text(encoding="utf-8"))["file"]
        if entry["kind"] == "source" and entry.get("tool") == "npm"
    ]
    write_entries(("source", "sbom"), sources + sboms + npm)
    size = sum(entry["size"] for entry in sources) / 1e6
    log(f"{len(sources)} source files ({size:.0f} MB) and {len(sboms)} SBOMs verified")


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
    """Run the requested parts of the update, wheels first (the browser follows Playwright)."""
    parts = parts or ["wheels", "tools", "npm", "debs", "sources"]
    targets = tomllib.loads(TARGETS.read_text(encoding="utf-8"))
    recorded = Recorded(targets["file"])
    if "wheels" in parts:
        update_wheels(recorded)
    if "tools" in parts:
        update_tools(recorded)
    if "npm" in parts:
        update_npm(recorded)
    if "debs" not in parts and "sources" not in parts:
        return
    with tempfile.TemporaryDirectory() as temp:
        snapshot = targets["debian_packages"]["snapshot"]
        apt = Apt(Path(temp), snapshot, targets["base_image"]["codename"])
        apt.update()
        if "debs" in parts:
            update_debs(recorded, apt)
        if "sources" in parts:
            update_sources(recorded, apt)


def main() -> None:
    """Run `update` or `add`."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    parts = commands.add_parser("update", help="bring the toolchain to the pins and versions")
    parts.add_argument("parts", nargs="*", choices=["wheels", "tools", "npm", "debs", "sources"])
    add = commands.add_parser("add", help="add a file the project brings itself")
    add.add_argument("--tool", required=True, type=matching(r"[a-z0-9][a-z0-9._-]*"))
    add.add_argument("--arch", required=True, choices=[*KNOWN_ARCHITECTURES, "any"])
    add.add_argument("--kind", default="tool", choices=["tool", "model"])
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
        sys.exit(f"toolchain: {error.url}: HTTP {error.code} {error.reason}")


if __name__ == "__main__":
    main()
