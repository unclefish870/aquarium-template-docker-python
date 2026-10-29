#!/usr/bin/env python3
"""Installs, builds and checks the Vue frontend (UI-09, UI-10), offline from the toolchain.

    scripts/dev scripts/vue.py build      build app, stylesheet and icons.svg into static/build/vue/
    scripts/dev scripts/vue.py dev        serve behind Vite's dev server: http://localhost:5173/
    scripts/dev scripts/vue.py check      ESLint and vue-tsc (fast gates)
    scripts/dev scripts/vue.py test       Vitest (full gates)
    scripts/dev scripts/vue.py audit      known vulnerabilities of the locked packages (full gates)

Every command first installs the npm packages when frontend/node_modules does not match
package-lock.json: the tarballs in toolchain/npm/ go into an empty npm cache, then `npm ci
--offline` installs exactly the lock file, its integrity checksums checked, without install
scripts. Nothing is installed from the registry; scripts/update_toolchain update loads new
packages.
The Dockerfile runs the same build with Node.js and the packages of the fetch stage.

`audit` fails on every advisory npm reports, except a low one that
config/build/audit-exceptions.toml accepts with its reason until its review date (SEC-13); an
accepted advisory that npm no longer reports fails as well, so that the list stays true.

`dev` starts the program's `serve` in the dev container and Vite's dev server in front of it: Vite
answers its own files under /static/build/vue/ and passes everything else to `serve`, so pages,
API, cookie and CSRF work as in production on one origin. Ctrl+C ends both. scripts/dev publishes
the port on the host's 127.0.0.1 only. The data of this `serve` lives in the dev container and is
gone with it; the first account is set up with the code from its log each time.
"""

import argparse
import datetime
import hashlib
import json
import re
import signal
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
PACKAGES = ROOT / "toolchain" / "npm"
EXCEPTIONS = ROOT / "config" / "build" / "audit-exceptions.toml"
# Marks which lock file node_modules was installed from.
INSTALLED = ".aquarium-lock"
# How long `serve` may take to stop after the dev server ended (its children have 50 s, CTR-15).
SERVE_STOP_SECONDS = 60
COMMANDS = {
    "build": [["run", "build"]],
    "check": [["run", "lint"], ["run", "typecheck"]],
    "test": [["run", "test"]],
}
# The only severity an exception may accept (SEC-13).
ACCEPTABLE = "low"
_ADVISORY = re.compile(r"/(GHSA(?:-[0-9a-z]{4}){3})$")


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


def dev(frontend: Path) -> int:
    """Runs `serve` and the dev server until the dev server ends; returns the dev server's code."""
    serving = subprocess.Popen([sys.executable, "-m", "app", "serve"], cwd=ROOT)
    try:
        done = subprocess.run(["npm", "run", "dev"], cwd=frontend, check=False)  # noqa: S607
    except KeyboardInterrupt:  # Ctrl+C reached both; serve stops by itself
        done = subprocess.CompletedProcess([], 130)
    finally:
        if serving.poll() is None:
            serving.send_signal(signal.SIGTERM)
        try:
            serving.wait(SERVE_STOP_SECONDS)
        except subprocess.TimeoutExpired:  # never leave serve running in the container
            serving.kill()
            serving.wait()
    return done.returncode


def advisories(report: dict[str, Any]) -> dict[str, tuple[str, str, str]]:
    """The advisories of an `npm audit --json` report: ID → (package, severity, title)."""
    found: dict[str, tuple[str, str, str]] = {}
    for vulnerability in report.get("vulnerabilities", {}).values():
        for via in vulnerability.get("via", []):
            if isinstance(via, dict):  # a string names the dependency the advisory comes through
                match = _ADVISORY.search(str(via.get("url", "")))
                key = match[1] if match else str(via.get("url") or via.get("source"))
                found[key] = (str(via.get("name")), str(via.get("severity")), str(via.get("title")))
    return found


def audit_problems(
    report: dict[str, Any], exceptions: list[dict[str, Any]], today: datetime.date
) -> list[str]:
    """What fails the audit: advisories without an exception, and exceptions that no longer hold."""
    accepted = {str(entry["id"]): entry for entry in exceptions}
    problems = []
    for key, (package, severity, title) in sorted(advisories(report).items()):
        entry = accepted.get(key)
        if entry is None:
            problems.append(f"{key} ({package}, {severity}): {title}")
        elif severity != ACCEPTABLE:
            problems.append(
                f"{key} ({package}) is {severity}; an exception covers only {ACCEPTABLE}"
            )
        elif entry["review"] < today:
            problems.append(f"{key} ({package}): its review date {entry['review']} has passed")
    for key in sorted(accepted.keys() - advisories(report).keys()):
        problems.append(f"{key}: no longer reported; remove its exception")
    return problems


def audit(frontend: Path, exceptions: Path = EXCEPTIONS) -> int:
    """The one command that asks the registry: the advisories of every locked package (SEC-13)."""
    done = subprocess.run(
        ["npm", "audit", "--json"],  # noqa: S607
        cwd=frontend,
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        report = json.loads(done.stdout)
    except json.JSONDecodeError:
        sys.stderr.write(done.stdout + done.stderr)
        return 1
    if "error" in report:  # for example no connection to the registry
        sys.stderr.write(f"vue: npm audit failed: {report['error']}\n")
        return 1
    listed = tomllib.loads(exceptions.read_text(encoding="utf-8")).get("exception", [])
    problems = audit_problems(report, listed, datetime.datetime.now(tz=datetime.UTC).date())
    for problem in problems:
        sys.stderr.write(f"vue: npm audit: {problem} ({exceptions.name})\n")
    found = len(advisories(report))
    sys.stdout.write(f"npm audit: {found} advisories, {len(problems)} not accepted\n")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    """Installs when needed, then runs the command."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=[*COMMANDS, "audit", "dev", "install"])
    parser.add_argument("--frontend", type=Path, default=FRONTEND, help=f"default: {FRONTEND}")
    parser.add_argument("--packages", type=Path, default=PACKAGES, help=f"default: {PACKAGES}")
    parser.add_argument("--out", type=Path, help="build into this folder instead (the image)")
    options = parser.parse_args(argv)
    install(options.frontend, options.packages)
    if options.command == "dev":
        return dev(options.frontend)
    if options.command == "audit":
        return audit(options.frontend)
    out = ["--", "--outDir", str(options.out.resolve())] if options.out else []
    for arguments in COMMANDS.get(options.command, []):
        npm(options.frontend, *arguments, *(out if options.command == "build" else []))
    return 0


if __name__ == "__main__":
    sys.exit(main())
