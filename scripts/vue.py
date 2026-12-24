#!/usr/bin/env python3
"""Installs, builds and checks the Vue frontend (UI-09, UI-10), from package-lock.json.

    scripts/dev scripts/vue.py build      build app, stylesheet and icons.svg into static/build/vue/
                                          and compress each file with Brotli and gzip
    scripts/dev scripts/vue.py dev        serve behind Vite's dev server: http://localhost:5173/
    scripts/dev scripts/vue.py check      ESLint, stylelint, vue-tsc, type coverage, knip and
                                          dependency-cruiser (fast gates)
    scripts/dev scripts/vue.py test       Vitest with coverage, its limits as
                                          the test package says (verify and full gates)
    scripts/dev scripts/vue.py related [FILE ...]
                                          Vitest without coverage, only the tests that import a
                                          file (below frontend/), all without files (check gates)
    scripts/dev scripts/vue.py mutation [FILE ...]
                                          Stryker: do the tests notice a changed line? Only the
                                          given modules, all without files (mutation gates)
    scripts/dev scripts/vue.py audit      known vulnerabilities of the locked packages (verify)
    scripts/dev scripts/vue.py treemap    frontend/reports/treemap.html: what each built file holds

Every command first installs the npm packages when frontend/node_modules does not match
package-lock.json: `npm ci` installs exactly the lock file from the npm registry, its integrity
checksums checked, without install scripts (frontend/.npmrc). A new or updated package is added
with `npm install --save-exact`, which takes only versions at least 5 days old (REL-02).
The Dockerfile installs the same lock file in its fetch stage and runs the same build offline.

`audit` fails on every advisory npm reports, except one that config/build/audit_exceptions.toml
accepts with its reason until its review date (SEC-13): a low one, or a moderate one that npm does
not report without the devDependencies, because only development and build use the package. An
accepted advisory that npm no longer reports fails as well, so that the list stays true.

`mutation` lets Stryker change the TypeScript modules line by line and run the tests that cover
the line (QUA-11); given files replace the globs of `mutate` in frontend/stryker.config.json, its
exclusions stay. Stryker works on a copy of frontend/ in a folder below frontend/.stryker-tmp/;
the tests also read config/, the rule files and the Django templates beside frontend/, so the same
names beside the copy lead to them. The reports of `test`, `mutation` and `treemap` are in
frontend/reports/, which is never committed.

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
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Collection
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Any (QUA-02): npm's JSON audit report and the exception list as they are read.
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
EXCEPTIONS = ROOT / "config" / "build" / "audit_exceptions.toml"
# Marks which lock file node_modules was installed from.
INSTALLED = ".aquarium-lock"
# How long `serve` may take to stop after the dev server ended (its children have 50 s, CTR-15).
SERVE_STOP_SECONDS = 60
# Where the build lands without --out: outDir of frontend/vite.config.ts, relative to the frontend.
BUILT = Path("../src/app/entrypoints/web/static/build/vue")
COMMANDS = {
    "build": [["run", "build"]],
    "check": [
        ["run", "lint"],
        ["run", "lint:styles"],
        ["run", "typecheck"],
        ["run", "types"],
        ["run", "unused"],
        ["run", "imports"],
    ],
    "test": [["run", "test"]],
}
# Stryker's configuration, relative to the frontend; `mutate` lists the files it mutates.
STRYKER_CONFIG = "stryker.config.json"
# Where Stryker keeps its copies of the frontend: tempDirName of frontend/stryker.config.json.
SANDBOXES = ".stryker-tmp"
# What the tests and the build read beside frontend/: tokens, texts, Django templates, rule files.
BESIDE = ("config", "src", ".agents")
# Vitest's coverage limits set to zero: coverage is measured and shown, without a limit (QUA-10).
NO_COVERAGE_LIMITS = tuple(
    f"--coverage.thresholds.{kind}=0" for kind in ("lines", "statements", "functions", "branches")
)
# Where `treemap` writes, relative to the frontend.
TREEMAP = Path("reports/treemap.html")
# What an exception may accept (SEC-13): low in any package, moderate only in development and build.
ACCEPTABLE = "low"
DEVELOPMENT_ONLY = "moderate"
# Development packages that still put code of their own into the files the browser gets: Vite's
# preload helper, the Vue plugin's export helper, the PWA plugin's `virtual:pwa-register`, and
# Workbox's modules in the service worker (every `workbox-*` but the build tool). `npm audit
# --omit=dev` leaves them out; the audit counts them as shipped.
BUNDLED = frozenset({"vite", "@vitejs/plugin-vue"})
BUNDLED |= {"vite-plugin-pwa"}  # aquarium:block installable-app
_ADVISORY = re.compile(r"/(GHSA(?:-[0-9a-z]{4}){3})$")


def coverage_limits(root: Path) -> bool:
    """Whether the project's test package has coverage limits: every one but `light` (QUA-10).

    scripts/gates names the package of a run in `AQUARIUM_TEST_PACKAGE`; else gates.toml has it.
    """
    chosen: object = os.environ.get("AQUARIUM_TEST_PACKAGE")
    gates = root / "config" / "build" / "gates.toml"
    if not chosen and gates.is_file():
        chosen = tomllib.loads(gates.read_text(encoding="utf-8")).get("package")
    return chosen != "light"


def npm(frontend: Path, *arguments: str) -> None:
    """Runs npm in the frontend folder; stops with its exit code if it fails."""
    done = subprocess.run(["npm", *arguments], cwd=frontend, check=False)  # noqa: S603, S607 - npm from the dev container
    if done.returncode != 0:
        sys.exit(done.returncode)


def install(frontend: Path) -> None:
    """Installs the packages of package-lock.json from the registry, unless they are in place."""
    lock = hashlib.sha256((frontend / "package-lock.json").read_bytes()).hexdigest()
    marker = frontend / "node_modules" / INSTALLED
    if marker.is_file() and marker.read_text(encoding="utf-8") == lock:
        return
    with tempfile.TemporaryDirectory() as cache:
        quiet = ["--cache", cache, "--loglevel", "error"]
        npm(frontend, "ci", *quiet, "--ignore-scripts", "--no-audit", "--no-fund")
    marker.write_text(lock, encoding="utf-8")


def compress(folder: Path) -> list[Path]:
    """Writes a Brotli and a gzip copy beside every built file they make smaller (UI-10).

    WhiteNoise serves the smallest copy the browser accepts, with `Content-Encoding`, and the file
    itself to any other; compressed once here, a request costs nothing. Images, fonts and archives
    are compressed already and stay as they are. Brotli at its best level takes a few seconds for
    the whole build, so the files are compressed side by side.
    """
    import brotli  # type: ignore[import-untyped]  # noqa: F401, PLC0415 - else WhiteNoise writes only gzip
    from whitenoise.compress import Compressor  # type: ignore[import-untyped]  # noqa: PLC0415 - only for this command; whitenoise ships no types

    compressor = Compressor(quiet=True)
    files = [
        str(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file() and compressor.should_compress(path.name)
    ]
    with ThreadPoolExecutor() as pool:
        written = pool.map(compressor.compress, files)
    return [Path(name) for names in written for name in names]


def dev(frontend: Path) -> int:
    """Runs `serve` and the dev server until the dev server ends; returns the dev server's code."""
    serving = subprocess.Popen([sys.executable, "-m", "app", "serve"], cwd=ROOT)
    try:
        done = subprocess.run(["npm", "run", "dev"], cwd=frontend, check=False)  # noqa: S607 - npm from the dev container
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


def mutated(frontend: Path, files: Collection[str]) -> list[str]:
    """The `mutate` globs for only these files: the files, then every exclusion configured."""
    configured = json.loads((frontend / STRYKER_CONFIG).read_text(encoding="utf-8"))["mutate"]
    return [*files, *(glob for glob in configured if glob.startswith("!"))]


def _configured_files(frontend: Path) -> list[str]:
    """Every file in `frontend` matched by `mutate` in stryker.config.json, sorted."""
    configured = json.loads((frontend / STRYKER_CONFIG).read_text(encoding="utf-8"))["mutate"]
    includes = [pattern for pattern in configured if not pattern.startswith("!")]
    excludes = [pattern.removeprefix("!") for pattern in configured if pattern.startswith("!")]
    found: set[str] = set()
    for pattern in includes:
        for path in frontend.glob(pattern):
            if path.is_file():
                found.add(path.relative_to(frontend).as_posix())
    excluded: set[str] = set()
    for pattern in excludes:
        for path in frontend.glob(pattern):
            if path.is_file():
                excluded.add(path.relative_to(frontend).as_posix())
    return sorted(found - excluded)


def parse_shard(spec: str) -> tuple[int, int]:
    """Parses a `K/N` shard specification (1-based index `K` of `N` shards)."""
    match = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", spec)
    if not match:
        raise ValueError(f"invalid shard {spec!r}: expected K/N (for example 1/4)")
    index, total = int(match[1]), int(match[2])
    if index > total:
        raise ValueError(f"invalid shard {spec!r}: shard index exceeds shard count")
    return index, total


# Minutes the mutants of a file take on a CI runner, from the long run of 1.4.0. For each mutant
# Stryker loads the test files that reach it, about 1.2 seconds each, until one of them fails: the
# number of test files decides, not the size. Every other file counts by its size. A part that
# takes much longer than the others in a long run calls for new numbers: the sum over the mutants
# in its `mutation-frontend-*` report, each with the test files it loaded.
_MINUTES = {
    "src/app/router.ts": 30,
    "src/api/http.ts": 15,
    "src/app/signals.ts": 12,
    "src/charts/tokens.ts": 12,
    "src/texts.ts": 10,
    "src/app/palette.ts": 7,
    "src/charts/activity.ts": 6,
    "src/app/tabs.ts": 5,
    "src/app/connection.ts": 4,
    "src/feedback/cues.ts": 4,
    "src/app/form.ts": 3,
    "src/app/theme.ts": 3,
}
_MINUTES_PER_KIB = 0.4


def _minutes(frontend: Path, rel: str) -> float:
    """The estimated minutes of the mutants of one file."""
    return _MINUTES.get(rel, (frontend / rel).stat().st_size / 1024 * _MINUTES_PER_KIB)


def shard_files(frontend: Path, index: int, total: int) -> list[str]:
    """Deterministic slice `index` (1-based) of `total`, balanced by the files' minutes."""
    costs = sorted(
        ((rel, _minutes(frontend, rel)) for rel in _configured_files(frontend)),
        key=lambda item: (-item[1], item[0]),
    )
    buckets: list[list[str]] = [[] for _ in range(total)]
    loads = [0.0] * total
    for rel, minutes in costs:
        lightest = min(range(total), key=lambda i: (loads[i], i))
        buckets[lightest].append(rel)
        loads[lightest] += minutes
    return sorted(buckets[index - 1])


def mutation(
    frontend: Path,
    files: Collection[str] = (),
    *,
    shard: tuple[int, int] | None = None,
    report: Path | None = None,
) -> None:
    """Runs Stryker on a fresh copy of the frontend, with what the tests read beside it (QUA-11)."""
    sandboxes = frontend / SANDBOXES
    shutil.rmtree(sandboxes, ignore_errors=True)
    sandboxes.mkdir()
    try:
        for name in BESIDE:
            (sandboxes / name).symlink_to(
                frontend.resolve().parent / name, target_is_directory=True
            )
        if shard is not None:
            index, total = shard
            selected = shard_files(frontend, index, total)
            target_report = (report or (frontend / "reports/mutation/mutation.json")).resolve()
            target_report.parent.mkdir(parents=True, exist_ok=True)
            if not selected:
                target_report.write_text(json.dumps({"files": {}}), encoding="utf-8")
                sys.stdout.write(f"vue: mutation shard {index}/{total}: no files assigned\n")
                return
            config = json.loads((frontend / STRYKER_CONFIG).read_text(encoding="utf-8"))
            config["mutate"] = mutated(frontend, selected)
            config["reporters"] = ["clear-text", "json", "progress-append-only"]
            config["jsonReporter"] = {"fileName": str(target_report)}
            thresholds = dict(config.get("thresholds", {}))
            thresholds["break"] = None
            config["thresholds"] = thresholds
            shard_config = sandboxes / "shard.config.json"
            shard_config.write_text(json.dumps(config, indent=2), encoding="utf-8")
            npm(frontend, "run", "mutation", "--", str(shard_config.relative_to(frontend)))
            return
        only = ["--", "--mutate", ",".join(mutated(frontend, files))] if files else []
        npm(frontend, "run", "mutation", *only)
    finally:
        shutil.rmtree(sandboxes, ignore_errors=True)


def _report_statuses(reports: Collection[Path]) -> list[str]:
    """All mutant status strings across the given Stryker JSON reports."""
    return [
        str(mutant.get("status", ""))
        for path in reports
        for entry in json.loads(path.read_text(encoding="utf-8")).get("files", {}).values()
        for mutant in entry.get("mutants", [])
    ]


def mutation_score(reports: Collection[Path], frontend: Path = FRONTEND) -> int:
    """Combines Stryker JSON shard reports and enforces `thresholds.break`."""
    if not reports:
        sys.stderr.write("vue: mutation-score requires at least one JSON report\n")
        return 2
    config = json.loads((frontend / STRYKER_CONFIG).read_text(encoding="utf-8"))
    minimum = float(config.get("thresholds", {}).get("break", 80))
    statuses = _report_statuses(reports)
    detected = sum(1 for status in statuses if status in {"Killed", "Timeout"})
    undetected = sum(1 for status in statuses if status in {"Survived", "NoCoverage"})
    valid = detected + undetected
    if valid == 0:
        sys.stderr.write("vue: mutation-score found no valid mutants across reports\n")
        return 1
    score = 100.0 * detected / valid
    sys.stdout.write(
        f"Frontend mutation score: {detected} of {valid} mutants killed "
        f"({score:.1f}%, minimum {minimum:.0f}%)\n"
    )
    return 0 if score >= minimum else 1


def treemap(frontend: Path) -> Path:
    """Builds into a folder that is thrown away and returns the picture of the build (UI-10)."""
    picture = (frontend / TREEMAP).resolve()
    os.environ["AQUARIUM_TREEMAP"] = str(picture)  # read by frontend/vite.config.ts
    with tempfile.TemporaryDirectory() as out:
        npm(frontend, "run", "build", "--", "--outDir", out, "--emptyOutDir")
    return picture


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
    report: dict[str, Any],
    exceptions: list[dict[str, Any]],
    today: datetime.date,
    shipped: Collection[str],
) -> list[str]:
    """What fails the audit: advisories without an exception, and exceptions that no longer hold.

    Args:
        report: `npm audit --json` over every package.
        exceptions: The entries of config/build/audit_exceptions.toml.
        today: The day the review dates are compared with.
        shipped: The advisories `npm audit --omit=dev` reports: packages the program ships; the
            packages of `BUNDLED` count as shipped too.
    """
    accepted = {str(entry["id"]): entry for entry in exceptions}
    problems = []
    for key, (package, severity, title) in sorted(advisories(report).items()):
        entry = accepted.get(key)
        if entry is None:
            problems.append(f"{key} ({package}, {severity}): {title}")
        elif severity not in {ACCEPTABLE, DEVELOPMENT_ONLY}:
            problems.append(
                f"{key} ({package}) is {severity}; an exception covers at most {DEVELOPMENT_ONLY}"
            )
        elif severity == DEVELOPMENT_ONLY and (key in shipped or bundled(package)):
            problems.append(
                f"{key} ({package}) is {severity} in a shipped package; an exception covers only"
                f" {ACCEPTABLE} there"
            )
        elif entry["review"] < today:
            problems.append(f"{key} ({package}): its review date {entry['review']} has passed")
    for key in sorted(accepted.keys() - advisories(report).keys()):
        problems.append(f"{key}: no longer reported; remove its exception")
    return problems


def bundled(package: str) -> bool:
    """Whether a development package's own code is in the files the browser gets (`BUNDLED`)."""
    return package in BUNDLED or (package.startswith("workbox-") and package != "workbox-build")


def audit_report(frontend: Path, *options: str) -> dict[str, Any] | None:
    """`npm audit --json` with the options; None, said on stderr, when npm gave no report."""
    done = subprocess.run(  # noqa: S603 - the options come only from this script
        ["npm", "audit", "--json", *options],  # noqa: S607 - npm from the dev container
        cwd=frontend,
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        report: dict[str, Any] = json.loads(done.stdout)
    except json.JSONDecodeError:
        sys.stderr.write(done.stdout + done.stderr)
        return None
    if "error" in report:  # for example no connection to the registry
        sys.stderr.write(f"vue: npm audit failed: {report['error']}\n")
        return None
    return report


def audit(frontend: Path, exceptions: Path = EXCEPTIONS) -> int:
    """Asks the registry for the advisories of every locked package (SEC-13)."""
    report = audit_report(frontend)
    shipped = audit_report(frontend, "--omit=dev")
    if report is None or shipped is None:
        return 1
    listed = tomllib.loads(exceptions.read_text(encoding="utf-8")).get("exception", [])
    today = datetime.datetime.now(tz=datetime.UTC).date()
    problems = audit_problems(report, listed, today, advisories(shipped).keys())
    for problem in problems:
        sys.stderr.write(f"vue: npm audit: {problem} ({exceptions.name})\n")
    found = len(advisories(report))
    sys.stdout.write(f"npm audit: {found} advisories, {len(problems)} not accepted\n")
    return 1 if problems else 0


def _passed_on(options: argparse.Namespace) -> list[str]:
    """What `build` and `test` pass on to their npm script: the folder, the limits switched off."""
    if options.command == "build" and options.out:
        return ["--", "--outDir", str(options.out.resolve())]
    if options.command == "test" and not coverage_limits(options.frontend.parent):
        return ["--", *NO_COVERAGE_LIMITS]
    return []


def main(argv: list[str] | None = None) -> int:
    """Installs when needed, then runs the command."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "command",
        choices=[
            *COMMANDS,
            "audit",
            "dev",
            "install",
            "mutation",
            "mutation-score",
            "related",
            "treemap",
        ],
    )
    parser.add_argument("files", nargs="*", help="related, mutation, mutation-score: paths")
    parser.add_argument("--frontend", type=Path, default=FRONTEND, help=f"default: {FRONTEND}")
    parser.add_argument("--out", type=Path, help="build into this folder instead (the image)")
    parser.add_argument("--shard", help="mutation: run only shard K/N (for example 1/4)")
    parser.add_argument("--report", type=Path, help="mutation: write JSON report to this path")
    options = parser.parse_args(argv)
    if options.command == "mutation-score":
        return mutation_score([Path(item) for item in options.files], options.frontend)
    install(options.frontend)
    if options.command in {"dev", "audit"}:
        return dev(options.frontend) if options.command == "dev" else audit(options.frontend)
    if options.command == "mutation":
        parsed_shard = parse_shard(options.shard) if options.shard else None
        mutation(options.frontend, options.files, shard=parsed_shard, report=options.report)
    elif options.command == "related":
        if options.files:
            npm(options.frontend, "run", "test:related", "--", *options.files)
        else:
            npm(options.frontend, "run", "test:all")
    elif options.command == "treemap":
        sys.stdout.write(f"vue: {treemap(options.frontend)}\n")
    else:
        extra = _passed_on(options)
        for arguments in COMMANDS.get(options.command, []):
            npm(options.frontend, *arguments, *extra)
        if options.command == "build":
            compress(options.out or (options.frontend / BUILT).resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
