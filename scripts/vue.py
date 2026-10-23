#!/usr/bin/env python3
"""Installs, builds and checks the Vue frontend (UI-09, UI-10), offline from the toolchain.

    scripts/dev scripts/vue.py build      build islands and app into static/build/vue/
    scripts/dev scripts/vue.py watch      rebuild on every change
    scripts/dev scripts/vue.py check      ESLint and vue-tsc (fast gates)
    scripts/dev scripts/vue.py test       Vitest (full gates)
    scripts/dev scripts/vue.py audit      known vulnerabilities of the locked packages (full gates)

Every command first installs the npm packages when frontend/node_modules does not match
package-lock.json: the tarballs in toolchain/npm/ go into an empty npm cache, then `npm ci
--offline` installs exactly the lock file, its integrity checksums checked, without install
scripts. Nothing is installed from the registry; scripts/update_toolchain update loads new
packages.
The Dockerfile runs the same build with Node.js and the packages of the fetch stage.
"""

import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
PACKAGES = ROOT / "toolchain" / "npm"
# Marks which lock file node_modules was installed from.
INSTALLED = ".aquarium-lock"
COMMANDS = {
    "build": [["run", "build"]],
    "watch": [["run", "watch"]],
    "check": [["run", "lint"], ["run", "typecheck"]],
    "test": [["run", "test"]],
    # The one command that asks the registry: the advisories of every locked package (SEC-13).
    "audit": [["audit", "--audit-level=low"]],
}


def npm(frontend: Path, *arguments: str) -> None:
    """Runs npm in the frontend folder; stops with its exit code if it fails."""
    done = subprocess.run(["npm", *arguments], cwd=frontend, check=False)  # noqa: S603, S607
    if done.returncode != 0:
        sys.exit(done.returncode)


def install(frontend: Path, packages: Path) -> None:
    """Installs the packages of package-lock.json from the toolchain, unless they are in place."""
    lock = hashlib.sha256((frontend / "package-lock.json").read_bytes()).hexdigest()
    marker = frontend / "node_modules" / INSTALLED
    if marker.is_file() and marker.read_text(encoding="utf-8") == lock:
        return
    tarballs = sorted(str(path) for path in packages.glob("*.tgz"))
    if not tarballs:
        sys.exit(f"vue: no npm packages in {packages}; run scripts/update_toolchain fetch")
    with tempfile.TemporaryDirectory() as cache:
        quiet = ["--cache", cache, "--offline", "--loglevel", "error"]
        npm(frontend, "cache", "add", *tarballs, *quiet)
        npm(frontend, "ci", *quiet, "--ignore-scripts", "--no-audit", "--no-fund")
    marker.write_text(lock, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Installs when needed, then runs the command."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=[*COMMANDS, "install"])
    parser.add_argument("--frontend", type=Path, default=FRONTEND, help=f"default: {FRONTEND}")
    parser.add_argument("--packages", type=Path, default=PACKAGES, help=f"default: {PACKAGES}")
    parser.add_argument("--out", type=Path, help="build into this folder instead (the image)")
    options = parser.parse_args(argv)
    install(options.frontend, options.packages)
    out = ["--", "--outDir", str(options.out.resolve())] if options.out else []
    for arguments in COMMANDS.get(options.command, []):
        npm(options.frontend, *arguments, *(out if options.command in ("build", "watch") else []))
    return 0


if __name__ == "__main__":
    sys.exit(main())
