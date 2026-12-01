"""Collect and verify the tools and Debian packages for one architecture (`fetch` stage, CTR-04).

Runs only inside the `fetch` stage of the Dockerfile, with the bundled Python and the standard
library alone, after the stage has set up apt against the Debian snapshot and installed the CA
certificates for itself.

Files: the [[file]] entries of `config/build/targets.toml` for this architecture and the chosen
kinds (--kinds; the browser is for the dev stage only, which loads it on its own). With
`from = "source"` they are downloaded from their recorded source (REL-03), with retries for server
errors and lost connections; with `from = "release"` they are taken from the local toolchain (the
named build context `toolchain`, filled by scripts/update_toolchain fetch). Every file is checked
against the size and SHA-256 of its entry and copied to the output folder in the toolchain layout.
Python itself is unpacked by the stage before this script runs, and source packages and SBOMs are
for the licenses only, so neither is a kind to choose.

Debian packages: the groups of [debian_packages], in their order, resolved by apt against the dpkg
status of the base image as it was before the stage installed anything (--base-status), so that
each group holds what the base image lacks; a later group gets only what the earlier ones do not
bring. apt checks every package against the signed package index of the snapshot. The group
`runtime` goes to debs/runtime/ for the final image, the others to debs/ for the dev stage. The
group `native`, the compiler of the stage `native`, is resolved on top of `runtime` alone (that
stage builds on `system`) and goes to debs/native/; no other stage installs it, and later groups
do not count on it.

Any missing or mismatching file stops the build, with every problem named.

--leave-out <python folder>: only removes from that Python the parts [python] leave_out_modules
and leave_out_paths name (LIC-05), for the runtime image; a name that matches nothing stops it.

Usage:
    python fetch_toolchain.py --arch x86_64|aarch64 --targets <targets.toml>
        --toolchain <dir> --out <dir> [--kinds tool,model] [--base-status <dpkg status>]
    python fetch_toolchain.py --targets <targets.toml> --leave-out <python folder>
"""

import argparse
import hashlib
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from http import HTTPStatus
from pathlib import Path

# Any (QUA-02): the entries of targets.toml as tomllib reads them.
from typing import Any

# Folder per file kind, the same layout as the local toolchain/ folder.
FOLDERS = {
    "tool": "tools",
    "browser": "browsers",
    "model": "models",
    "wheel": "wheels",
    "license": "wheels",
}
CHUNK = 1 << 20
ATTEMPTS = 8
# The CA certificates the stage installed from the Debian snapshot.
CA_FILE = Path("/etc/ssl/certs/ca-certificates.crt")
# apt names a cached package with its epoch (`1%3a`); the pool file has none.
EPOCH = re.compile(r"_\d+%3a")
# The group of the final image, and the one of the stage that compiles from source (see the header).
RUNTIME = "runtime"
NATIVE = "native"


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


def load(entry: dict[str, Any], target: Path, context: ssl.SSLContext) -> str | None:
    """Load one file from its source to target once; return why it does not match, or None.

    At most one byte more than the recorded size is read, so an oversized answer fails early.
    """
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        part = Path(temp) / entry["name"]
        # The scheme is checked by download(), and the content is verified against its SHA-256.
        with (
            urllib.request.urlopen(entry["source"], context=context, timeout=60) as response,  # noqa: S310 - an https address from targets.toml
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
            error.close()  # it holds the server's answer open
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


def fetch_files(
    entries: list[dict[str, Any]], arch: str, kinds: set[str], toolchain: Path, out: Path
) -> tuple[int, list[str]]:
    """Collect the files of this architecture and kinds; return how many, and the problems."""
    wanted = [e for e in entries if e["arch"] in (arch, "any") and e["kind"] in kinds]
    context = None
    errors = []
    for entry in wanted:
        target = out / FOLDERS[entry["kind"]] / entry["name"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if entry["from"] == "source":
            context = context or ssl.create_default_context(cafile=CA_FILE)
            reason = download(entry, target, context)
        else:
            reason = copy_local(entry, toolchain, target)
        if reason:
            errors.append(f"{entry['name']}: {reason}")
    return len(wanted), errors


def apt_download(packages: list[str], status: Path, archives: Path) -> set[str]:
    """Download what installing the packages onto the given dpkg status needs; return the files."""
    (archives / "partial").mkdir(parents=True)
    options = {
        "Dir::State::status": status,
        "Dir::Cache::archives": archives,
        "Debug::NoLocking": "true",
        "Acquire::Retries": "5",
    }
    command = ["apt-get", "-qq", *(f"-o{key}={value}" for key, value in options.items())]
    command += ["install", "--download-only", "--no-install-recommends", "--yes", *packages]
    # A fixed command line; only package names from targets.toml are inserted.
    done = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603 - a fixed command line with names from targets.toml
    if done.returncode != 0:
        sys.exit(f"fetch: apt cannot install {' '.join(packages)}:\n{done.stdout}{done.stderr}")
    return {path.name for path in archives.glob("*.deb")}


def fetch_debs(groups: dict[str, list[str]], status: Path, out: Path) -> int:
    """Resolve and load every group (see the header); return how many packages."""
    earlier: list[str] = []
    before: set[str] = set()
    runtime: set[str] = set()
    count = 0
    with tempfile.TemporaryDirectory() as temp:
        for group, names in groups.items():
            archives = Path(temp) / group
            if group == NATIVE:
                files = apt_download([*groups.get(RUNTIME, []), *names], status, archives)
                count += copy_debs(archives, files - runtime, out / "debs" / NATIVE)
                continue
            files = apt_download(earlier + names, status, archives)
            folder = out / "debs" / RUNTIME if group == RUNTIME else out / "debs"
            count += copy_debs(archives, files - before, folder)
            earlier += names
            before = files
            if group == RUNTIME:
                runtime = files
    return count


def copy_debs(archives: Path, names: set[str], folder: Path) -> int:
    """Copy the named packages from apt's archive folder; return how many."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in sorted(names):
        shutil.copyfile(archives / name, folder / EPOCH.sub("_", name))
    return len(names)


def leave_out(python: Path, section: dict[str, Any]) -> tuple[int, list[str]]:
    """Remove the modules and paths [python] leaves out; return how many, and what matched nothing.

    A module is its file in lib-dynload (`_dbm.cpython-315-x86_64-linux-gnu.so`); a path is a
    pattern relative to the Python folder.
    """
    modules = section.get("leave_out_modules", [])
    patterns = [f"lib/python3.*/lib-dynload/{name}.*.so" for name in modules]
    patterns += section.get("leave_out_paths", [])
    removed = 0
    unmatched = []
    for pattern in patterns:
        found = sorted(python.glob(pattern))
        if not found:
            unmatched.append(pattern)
        for path in found:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
            removed += 1
    return removed, unmatched


def kinds(value: str) -> set[str]:
    """Return the kinds of a comma-separated list; only those this script can load."""
    chosen = set(value.split(","))
    if unknown := chosen - FOLDERS.keys():
        raise argparse.ArgumentTypeError(f"unknown kinds: {', '.join(sorted(unknown))}")
    return chosen


def main() -> None:
    """Collect, verify and copy every file the build needs for one architecture."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--targets", required=True, type=Path)
    leaving = "--leave-out" in sys.argv
    parser.add_argument("--leave-out", type=Path, help="only leave parts out of this Python")
    parser.add_argument("--arch", required=not leaving, choices=["x86_64", "aarch64"])
    parser.add_argument("--toolchain", required=not leaving, type=Path)
    parser.add_argument("--out", required=not leaving, type=Path)
    parser.add_argument(
        "--kinds",
        default="tool,model,wheel,license",
        type=kinds,
        help="default: tool,model,wheel,license",
    )
    parser.add_argument("--base-status", type=Path, help="resolve the Debian packages against it")
    args = parser.parse_args()

    targets = tomllib.loads(args.targets.read_text(encoding="utf-8"))
    if args.leave_out:
        removed, unmatched = leave_out(args.leave_out, targets.get("python", {}))
        if unmatched:
            sys.exit(
                f"fetch: nothing in Python matches {', '.join(unmatched)} ([python] leave_out)"
            )
        sys.stderr.write(f"fetch: {removed} parts of Python left out of the runtime\n")
        return
    entries = targets.get("file", [])
    files, errors = fetch_files(entries, args.arch, args.kinds, args.toolchain, args.out)
    if errors:
        sys.stderr.write("fetch: the toolchain is incomplete or damaged:\n")
        sys.stderr.writelines(f"  {line}\n" for line in errors)
        sys.stderr.write("Run scripts/update_toolchain fetch on the host first.\n")
        sys.exit(1)
    debs = 0
    if args.base_status:
        section = targets.get("debian_packages", {})
        groups = {key: value for key, value in section.items() if isinstance(value, list)}
        debs = fetch_debs(groups, args.base_status, args.out)
    sys.stderr.write(f"fetch: {files} files and {debs} Debian packages verified for {args.arch}\n")


if __name__ == "__main__":
    main()
