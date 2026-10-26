"""Collect and verify every toolchain file for one architecture (the `fetch` stage, CTR-04).

Runs only inside the `fetch` stage of the Dockerfile, with the bundled Python and the standard
library alone. Files with `from = "release"` are taken from the local toolchain (the named build
context `toolchain`, filled by scripts/update_toolchain fetch); files with `from = "source"` are
downloaded from their recorded source (REL-03), with retries for server errors and lost
connections (E112). Every file is checked against the size and SHA-256 in
`config/build/targets.toml` and copied to the output folder in the toolchain layout. Any missing
or mismatching file stops the build, with every problem named.

Usage:
    python fetch_toolchain.py --arch x86_64|aarch64 --targets <targets.toml>
        --toolchain <dir> --out <dir>
"""

import argparse
import hashlib
import shutil
import ssl
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
import zipfile
from http import HTTPStatus
from pathlib import Path
from typing import Any

# Folder per file kind, the same layout as the local toolchain/ folder.
FOLDERS = {
    "python": "python",
    "wheel": "wheels",
    "tool": "tools",
    "browser": "browsers",
    "deb": "debs",
    "npm": "npm",
    "model": "models",
}
CHUNK = 1 << 20
ATTEMPTS = 8


def sha256(path: Path) -> str:
    """Return the SHA-256 of a file as lowercase hex."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def check(path: Path, entry: dict[str, Any]) -> str | None:
    """Return why the file does not match its entry, or None if it does."""
    if path.stat().st_size != entry["size"]:
        return f"size {path.stat().st_size} instead of {entry['size']}"
    if sha256(path) != entry["sha256"]:
        return "SHA-256 does not match"
    return None


def ssl_context(entries: list[dict[str, Any]], toolchain: Path) -> ssl.SSLContext:
    """Build a TLS context from the CA bundle of the certifi wheel in the toolchain.

    The base image has no CA certificates, and installing them would mean a package index.
    """
    wheel = next(e for e in entries if e["kind"] == "wheel" and e["name"].startswith("certifi-"))
    path = toolchain / FOLDERS["wheel"] / wheel["name"]
    if not path.is_file() or check(path, wheel) is not None:
        sys.exit(f"fetch: {wheel['name']} is missing or damaged; it supplies the CA certificates")
    with zipfile.ZipFile(path) as archive:
        cadata = archive.read("certifi/cacert.pem").decode("ascii")
    return ssl.create_default_context(cadata=cadata)


def load(entry: dict[str, Any], target: Path, context: ssl.SSLContext) -> str | None:
    """Load one file from its source to target once; return why it does not match, or None.

    At most one byte more than the recorded size is read, so an oversized answer fails early.
    """
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        part = Path(temp) / entry["name"]
        # The scheme is checked by download(), and the content is verified against its SHA-256.
        with (
            urllib.request.urlopen(entry["source"], context=context, timeout=60) as response,  # noqa: S310
            part.open("wb") as out,
        ):
            left = entry["size"] + 1
            while left > 0 and (block := response.read(min(CHUNK, left))):
                out.write(block)
                left -= len(block)
        if reason := check(part, entry):
            return reason
        part.replace(target)
    return None


def download(entry: dict[str, Any], target: Path, context: ssl.SSLContext) -> str | None:
    """Download one file from its source to target; return why it does not match, or None.

    Server errors, rate limits and lost connections are retried; other HTTP errors are not.
    """
    sys.stderr.write(f"fetch: downloading {entry['name']} ({entry['size'] / 1e6:.1f} MB)\n")
    source = entry["source"]
    if not source.startswith("https://"):
        return f"only https sources are allowed: {source}"
    for attempt in range(1, ATTEMPTS + 1):
        try:
            reason = load(entry, target, context)
            return f"{reason} (source {source})" if reason else None
        except urllib.error.HTTPError as error:
            failure = f"HTTP {error.code}"
            if (
                error.code < HTTPStatus.INTERNAL_SERVER_ERROR
                and error.code != HTTPStatus.TOO_MANY_REQUESTS
            ):
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            failure = str(error)
        sys.stderr.write(f"fetch: {entry['name']}: {failure}, attempt {attempt} of {ATTEMPTS}\n")
        if attempt < ATTEMPTS:
            time.sleep(min(2**attempt, 60))
    return f"{failure} (source {source})"


def copy_local(entry: dict[str, Any], toolchain: Path, target: Path) -> str | None:
    """Copy one file from the local toolchain to target; return why it does not match, or None."""
    local = toolchain / FOLDERS[entry["kind"]] / entry["name"]
    if not local.is_file():
        return "not in the local toolchain"
    if reason := check(local, entry):
        return reason
    shutil.copyfile(local, target)
    return None


def main() -> None:
    """Collect, verify and copy every file the build needs for one architecture."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--arch", required=True, choices=["x86_64", "aarch64"])
    parser.add_argument("--targets", required=True, type=Path)
    parser.add_argument("--toolchain", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    entries = tomllib.loads(args.targets.read_text(encoding="utf-8"))["file"]
    # Source packages and SBOMs (`from = "sources"`) are for the licenses, never for the build.
    wanted = [e for e in entries if e["arch"] in (args.arch, "any") and e["from"] != "sources"]
    context = None
    errors = []
    for entry in wanted:
        folder = args.out / FOLDERS[entry["kind"]]
        # Debian packages of the group `runtime` go into the final image, the others only into dev.
        if entry["kind"] == "deb" and entry.get("tool") == "runtime":
            folder /= "runtime"
        target = folder / entry["name"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if entry["from"] == "source":
            context = context or ssl_context(entries, args.toolchain)
            reason = download(entry, target, context)
        else:
            reason = copy_local(entry, args.toolchain, target)
        if reason:
            errors.append(f"{entry['name']}: {reason}")

    if errors:
        sys.stderr.write("fetch: the toolchain is incomplete or damaged:\n")
        sys.stderr.writelines(f"  {line}\n" for line in errors)
        sys.stderr.write("Run scripts/update_toolchain fetch on the host first.\n")
        sys.exit(1)
    sys.stderr.write(f"fetch: {len(wanted)} files verified for {args.arch}\n")


if __name__ == "__main__":
    main()
