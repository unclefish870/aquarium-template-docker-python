#!/usr/bin/env python3
"""The entries of `.secrets/` in the closing milestone (FIN-08, SEC-06), run on the host.

    python3 scripts/finish_secrets.py [--root <project>]     (through scripts/finish secrets)

The dev container hides `.secrets/` (SEC-06), so this check runs with the host's Python. It uses
only the standard library and the language of Python 3.9, the oldest `python3` a host may bring
(macOS), and imports nothing of the project: `scripts/finish` and its helpers need the dev
container's Python. Per entry it checks the mode, the Git and Docker ignore and whether a value
leaked into a file of the repository or `records/`; a value is never printed.
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).resolve().parents[1]
SECRETS = Path(".secrets")
# The folders prune and the gates leave alone, here as well (scripts/prune.py).
SKIPPED_FOLDERS = frozenset({".git", "playground", "toolchain", "node_modules", ".venv"})
MIN_SECRET = 8
MAX_SECRET_FILE = 64 * 1024
# A line of a multi-line secret file that every such file has: the armour of a PEM key, a JSON
# key name, a word without a digit (`"type": "service_account",`). Its value after `=` or `:`
# still counts.
_ARMOUR = re.compile(r"^-----(?:BEGIN|END) [A-Z0-9 ]+-----$")
_KEY_VALUE = re.compile(r"""^["']?[\w.-]+["']?\s*[:=]\s*["']?(.*?)["']?,?$""")
_PLAIN_WORD = re.compile(r"^[A-Za-z_ .-]+$")


class Findings(Protocol):
    """Where a check puts what it found (scripts/finish has its own report of this shape)."""

    def find(self, rule: str, message: str) -> None:
        """Adds a finding."""

    def note(self, rule: str, message: str) -> None:
        """Adds a note."""


class Report:
    """What the check found: findings stop the closing milestone, notes need a look."""

    def __init__(self) -> None:
        self.findings: list[str] = []
        self.notes: list[str] = []

    def find(self, rule: str, message: str) -> None:
        """Adds a finding."""
        self.findings.append(f"{rule}: {message}")

    def note(self, rule: str, message: str) -> None:
        """Adds a note."""
        self.notes.append(f"{rule}: {message}")


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Runs git in `root`; the arguments are fixed words and paths of this script."""
    return subprocess.run(  # noqa: S603 - fixed words and paths of this script
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


def secret_files(root: Path) -> list[Path]:
    """Every file below `.secrets/`."""
    folder = root / SECRETS
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.rglob("*") if path.is_file())


def secret_values(path: Path) -> set[str]:
    """What of a secret file must never appear elsewhere: the whole text, and per line its value.

    A file of one line is its value. In a file of several lines the armour of a key and lines
    that are a plain word are no secret; of a `key = value` line only the value counts.
    """
    if path.stat().st_size > MAX_SECRET_FILE:
        return set()
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return set()
    values = {content.strip()}
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if len(lines) > 1:
        for line in lines:
            if _ARMOUR.match(line):
                continue
            match = _KEY_VALUE.match(line)
            value = match.group(1) if match else line
            if not _PLAIN_WORD.match(value):
                values.add(value)
    return {value for value in values if len(value) >= MIN_SECRET}


def _repository_files(root: Path) -> set[Path]:
    """The files Git would commit, or every file when `root` is no repository."""
    if (root / ".git").exists():
        listing = _git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
        names = [name for name in listing.stdout.split("\0") if name]
    else:
        names = []
        for current, folders, files in os.walk(root):
            folders[:] = [name for name in folders if name not in SKIPPED_FOLDERS]
            base = Path(current).relative_to(root)
            names += [(base / name).as_posix() for name in files]
    found: set[Path] = set()
    for name in names:
        path = root / name
        parts = Path(name).parts
        skipped = not parts or parts[0] in SKIPPED_FOLDERS or "node_modules" in parts
        if not skipped and path.is_file() and not path.is_symlink():
            found.add(path)
    return found


def _scanned_files(root: Path) -> list[Path]:
    """Files of the repository and of `records/` (which may be ignored), never `.secrets/`."""
    names = _repository_files(root)
    records = root / "records"
    if records.is_dir():
        names |= {path for path in records.rglob("*") if path.is_file()}
    return sorted(path for path in names if SECRETS.name not in path.relative_to(root).parts)


def leaks(root: Path, secrets: list[Path]) -> list[str]:
    """`secret file -> file` for every secret value found in a file (the value is never named)."""
    values = {path: secret_values(path) for path in secrets}
    found: list[str] = []
    for path in _scanned_files(root):
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found.extend(
            f"{secret.relative_to(root)} -> {path.relative_to(root)}"
            for secret, items in values.items()
            if any(item in content for item in items)
        )
    return found


def _ignored(root: Path, path: Path) -> bool:
    return _git(root, "check-ignore", "-q", path.relative_to(root).as_posix()).returncode == 0


def check_secrets(root: Path, report: Findings) -> None:
    """FIN-08, SEC-06: the entries of `.secrets/`, their protection and any leak of a value."""
    secrets = secret_files(root)
    if not secrets:
        return
    for path in secrets:
        name = path.relative_to(root)
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077:
            report.find("SEC-06", f"{name} has mode {mode:04o}, expected 0600 (chmod 600)")
        if (root / ".git").exists() and not _ignored(root, path):
            report.find("SEC-06", f"{name} is not ignored by Git")
    dockerignore = root / ".dockerignore"
    text = dockerignore.read_text(encoding="utf-8") if dockerignore.is_file() else ""
    if ".secrets" not in text:
        report.find("SEC-06", ".secrets/ is not in .dockerignore")
    for leak in leaks(root, secrets):
        report.find("SEC-06", f"a value of {leak}: remove it from the file and rotate the secret")
    names = ", ".join(str(path.relative_to(root / SECRETS)) for path in secrets)
    report.note(
        "FIN-08",
        f".secrets/ holds {len(secrets)} entr(y/ies): {names}. Ask the user per entry whether it is"
        " still needed; with GitHub offer a Docker secret file outside the repository, a password"
        " manager, a masked variable in the NAS interface, or SOPS with age. gates full scans the"
        " Git history with gitleaks",
    )


def write(report: Report) -> int:
    """Prints the report the way scripts/finish does; exit 1 while anything is open."""
    sys.stderr.writelines(f"finish: {text}\n" for text in report.findings)
    sys.stdout.writelines(f"note: {text}\n" for text in report.notes)
    if report.findings:
        sys.stderr.write(f"finish: {len(report.findings)} open\n")
        return 1
    sys.stdout.write("finish: nothing open\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point of `scripts/finish secrets`."""
    parser = argparse.ArgumentParser(prog="scripts/finish secrets", description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="project root (default: this one)")
    args = parser.parse_args(argv)
    report = Report()
    check_secrets(args.root, report)
    return write(report)


if __name__ == "__main__":
    sys.exit(main())
