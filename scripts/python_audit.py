"""pip-audit over every package of uv.lock, with the accepted advisories (SEC-13).

Part of the verify and full gates.

An advisory passes only as a `[[python_exception]]` in config/build/audit_exceptions.toml: no fixed
version exists, the program never takes the affected path, and a test proves it (`guard`, a test
file of this repository). Each entry names the advisory (its ID or any alias, such as the CVE), the
package, the reason and the date by which it is checked again, and is a row in docs/security.md.
The audit fails on every other advisory, on an entry whose review date has passed, whose test is
missing or whose package differs, and on an entry pip-audit no longer reports.

Usage (in the dev container):
    python scripts/python_audit.py
"""

import datetime
import json
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

# Any (QUA-02): pip-audit's JSON report and the exception list as they are read.
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EXCEPTIONS = ROOT / "config" / "build" / "audit_exceptions.toml"
UV_LOCK = ROOT / "uv.lock"


def advisories(report: dict[str, Any]) -> list[tuple[str, str, set[str], list[str]]]:
    """(ID, package, its names: the ID and the aliases, fixed versions) per reported advisory."""
    found = []
    for dependency in report.get("dependencies", []):
        for vuln in dependency.get("vulns", []):
            names = {str(vuln["id"]), *map(str, vuln.get("aliases", []))}
            fixed = [str(version) for version in vuln.get("fix_versions", [])]
            found.append((str(vuln["id"]), str(dependency["name"]), names, fixed))
    return found


def audit_problems(
    report: dict[str, Any], exceptions: list[dict[str, Any]], today: datetime.date, root: Path
) -> list[str]:
    """What fails the audit: advisories without an exception, and exceptions that no longer hold.

    Args:
        report: `pip-audit --format json` over every locked package.
        exceptions: The `[[python_exception]]` entries of config/build/audit_exceptions.toml.
        today: The day the review dates are compared with.
        root: The repository, where each entry's test must be.
    """
    problems = []
    used: set[str] = set()
    # pip-audit reports one advisory under several IDs (PYSEC and GHSA); an entry covers all.
    for key, package, names, fixed in sorted(advisories(report)):
        entry = next((e for e in exceptions if str(e["id"]) in names), None)
        if entry is None:
            problems.append(f"{key} ({package}) has no exception")
            continue
        used.add(str(entry["id"]))
        if entry["package"] != package:
            problems.append(f"{key}: its exception names {entry['package']}, not {package}")
        elif fixed:
            problems.append(f"{key} ({package}) is fixed in {', '.join(fixed)}; update instead")
        elif entry["review"] < today:
            problems.append(f"{key} ({package}): its review date {entry['review']} has passed")
        elif not (root / str(entry["guard"])).is_file():
            problems.append(f"{key} ({package}): its test {entry['guard']} is missing")
    for entry in exceptions:
        if str(entry["id"]) not in used:
            problems.append(f"{entry['id']}: no longer reported; remove its exception")
    return problems


def self_provided_packages(lock_path: Path = UV_LOCK) -> list[tuple[str, str]]:
    """(name, version) of every package in uv.lock taken from a local toolchain path (REL-03)."""
    lock = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    found = [
        (str(pkg["name"]), str(pkg["version"]))
        for pkg in lock.get("package", [])
        if "path" in pkg.get("source", {})
    ]
    return sorted(found)


def strip_local_requirements(exported: str) -> str:
    """Removes local-path entries from `uv export` so `--require-hashes` sees registry pins only."""
    kept: list[str] = []
    skipping = False
    for line in exported.splitlines(keepends=True):
        stripped = line.lstrip()
        if skipping:
            skipping = stripped.startswith("--hash=") or line.rstrip().endswith("\\")
            continue
        if stripped.startswith(("./", "../", "/")) or " @ file://" in line:
            skipping = line.rstrip().endswith("\\")
            continue
        kept.append(line)
    return "".join(kept)


def _run_pip_audit(
    requirements: Path, *, cache_dir: Path, require_hashes: bool
) -> dict[str, Any] | None:
    command = [
        "pip-audit",
        "--disable-pip",
        "--progress-spinner",
        "off",
        "--cache-dir",
        str(cache_dir),
        "--format",
        "json",
    ]
    command.append("--require-hashes" if require_hashes else "--no-deps")
    command += ["-r", str(requirements)]
    done = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603 - a fixed command line; only a file name is inserted
    try:
        report: dict[str, Any] = json.loads(done.stdout)
    except json.JSONDecodeError:
        sys.stderr.write(done.stdout + done.stderr)
        return None
    return report


def report_of_lock() -> dict[str, Any] | None:
    """pip-audit's JSON report over every package of uv.lock, self-provided ones included."""
    with tempfile.TemporaryDirectory() as folder:
        locked = Path(folder) / "requirements.txt"
        exported = ["uv", "export", "--frozen", "--all-groups", "--format", "requirements-txt"]
        exported += ["--quiet", "--output-file", str(locked)]
        # Fixed command lines; only a temporary file name is inserted.
        subprocess.run(exported, check=True, cwd=ROOT)  # noqa: S603 - fixed command lines; only a temporary file name is inserted
        locked.write_text(
            strip_local_requirements(locked.read_text(encoding="utf-8")), encoding="utf-8"
        )
        cache = Path(folder) / "cache"
        cache.mkdir()
        report = _run_pip_audit(locked, cache_dir=cache, require_hashes=True)
        if report is None:
            return None
        local = self_provided_packages()
        if local:
            pins = Path(folder) / "self-provided.txt"
            pins.write_text(
                "".join(f"{name}=={version}\n" for name, version in local), encoding="utf-8"
            )
            extra = _run_pip_audit(pins, cache_dir=cache, require_hashes=False)
            if extra is None:
                return None
            report["dependencies"] = [
                *report.get("dependencies", []),
                *extra.get("dependencies", []),
            ]
    return report


def main() -> int:
    """Asks the advisory databases about every locked package (SEC-13)."""
    report = report_of_lock()
    if report is None:
        return 1
    listed = tomllib.loads(EXCEPTIONS.read_text(encoding="utf-8")).get("python_exception", [])
    today = datetime.datetime.now(tz=datetime.UTC).date()
    problems = audit_problems(report, listed, today, ROOT)
    for problem in problems:
        sys.stderr.write(f"python_audit: {problem} ({EXCEPTIONS.name})\n")
    found = len({key for key, *_ in advisories(report)})
    sys.stdout.write(f"pip-audit: {found} advisories, {len(problems)} not accepted\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
