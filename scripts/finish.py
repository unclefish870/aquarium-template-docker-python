#!/usr/bin/env python3
"""Checks and safe actions for the closing milestone clean-up (FIN-01, FIN-06 to FIN-09).

Commands:
- `check`: every read-only check below; exit 1 while anything is open. Findings stop the closing
  milestone, notes need a decision or a look. It does not look into `.secrets/`: the dev container
  hides that folder (SEC-06), so `secrets` runs on the host.
- `blocks`: the building blocks the plan does not keep, planned blocks that are gone, kept blocks
  nothing uses (BLK-04); with `--remove` they go through `scripts/prune` (FIN-06).
- `clean`: leftovers of the template, the stays/goes list, comments that wait for work, open
  suggestions, the banner (FIN-06); with `--apply` the reference blocks and the template-only files
  go through `scripts/prune`.
- `inbox`: the items of `inbox/` and `inbox/processed/` against `records/inbox-index.md`; with
  `--delete`, after the one question to the user, both folders are deleted (FIN-07, PLN-15).
- `secrets`: the entries of `.secrets/`: mode, Git and Docker ignore, a value that leaked into a
  file (never printed), what the user has to decide per entry (FIN-08, SEC-06).
- `records`: the records are complete and free of credentials; with `--apply` they leave Git as the
  variant of `permissions` says (FIN-09).
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

# Any (QUA-02): the blocks of blocks.toml as tomllib reads them.
from typing import Any

import prune
import setup as setup_tool
from finish_secrets import check_secrets

ROOT = Path(__file__).resolve().parents[1]
PLAN = Path("records/plan.md")
INBOX_INDEX = Path("records/inbox-index.md")
STACK = Path(".agents/skills/aquarium-stack/references/rules-stack.md")
BANNER = Path("src/app/banner.txt")
STRUCTURE_TESTS = (
    "tests/structure/test_blocked_tools.py",
    "tests/structure/test_purpose_table.py",
    "tests/structure/test_documentation.py",
    "tests/structure/test_forced_duplicates.py",
    "tests/structure/test_banner.py",
)
# What stays after the build (FIN-06); its absence is a finding.
STAYS = (
    "AGENTS.md",
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    ".agents/skills/aquarium-main/SKILL.md",
    "config/build/targets.toml",
    "docs",
    "uv.lock",
    "frontend/package-lock.json",
)
TEMPLATE_BANNER_MARK = "A Q U A R I U M"
# Where a block's identifiers do not count as a use of the block.
_NO_USE = (
    "tests/",
    "docs/",
    "records/",
    ".agents/",
    "config/build/",
    "config/frontend/i18n/",
    "frontend/tests/",
    "frontend/src/api/generated.ts",
    "THIRD_PARTY_NOTICES.md",
    "uv.lock",
    "frontend/package-lock.json",
)
_SCAN_DIRS = ("src/", "frontend/src/", "frontend/tests/", "scripts/", "tests/")
_SCAN_SKIP = ("scripts/finish.py", "tests/unit/scripts/test_finish.py")
_WAITING = re.compile(r"(?:#|//|/\*|<!--|^\s*\*)\s*(?:TODO|FIXME)\b")
# The Git variants of `permissions` (GIT-09) as `--variant` names them, keyed by how
# scripts/setup reads the answer.
_VARIANTS = {"github": "github", "local-first": "local-first", "local-only": "local"}
_CREDENTIALS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
)
_ASSIGNED = re.compile(
    r"(?i)\b(?:password|passwd|secret|token|api[_-]?key)\b\s*[:=]\s*[\"']?"
    r"(?!<|\$|\{|your|example|none|null|\*+)[^\s\"'|`]{6,}"
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_HARMLESS_MAIL = ("users.noreply.github.com", "example.com", "example.org", "example.net")
_DECISION = 3
_RECORDS_IGNORE = ("/records/", "records/", "/records")


@dataclass(slots=True)
class Report:
    """What the checks found: findings stop the closing milestone, notes need a look."""

    findings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def find(self, rule: str, message: str) -> None:
        """Adds a finding."""
        self.findings.append(f"{rule}: {message}")

    def note(self, rule: str, message: str) -> None:
        """Adds a note."""
        self.notes.append(f"{rule}: {message}")


@dataclass(frozen=True, slots=True)
class BlockStatus:
    """The building blocks against the plan (BLK-04)."""

    reference: tuple[str, ...]
    unused: tuple[str, ...]
    missing: tuple[str, ...]
    unverified: tuple[str, ...]
    # Blocks the plan does not keep but the code uses: never removed without a decision.
    unplanned: tuple[str, ...] = ()

    def removable(self) -> tuple[str, ...]:
        """The blocks `blocks --remove` takes without names: reference and unused ones."""
        return tuple(sorted({*self.reference, *self.unused}))


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Runs git in `root`; the arguments are fixed words and paths of this script."""
    return subprocess.run(  # noqa: S603 - fixed words and paths of this script
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )


def _is_repository(root: Path) -> bool:
    return (root / ".git").exists()


def _first_table(lines: list[str]) -> list[list[str]]:
    """The body rows of the first Markdown table in `lines` as lists of cells."""
    rows: list[list[str]] = []
    for line in lines:
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells and not set(cells[0]) <= {"-", " ", ":"}:
                rows.append(cells)
        elif rows:
            break
    return rows[1:]


def _section(text: str, heading: str) -> list[str]:
    """The lines below `## <heading>` up to the next `## ` heading."""
    lines: list[str] = []
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower() == heading.lower()
        elif inside:
            lines.append(line)
    return lines


# --- building blocks (BLK-04, STK-02) -----------------------------------------------------------


def _missing_requirements(blocks: dict[str, dict[str, Any]], kept: set[str]) -> set[str]:
    """One block for each unmet `requires` entry of `kept`."""
    more: set[str] = set()
    for name in kept:
        for requirement in blocks.get(name, {}).get("requires", []):
            alternatives = [alt.strip() for alt in requirement.split("|")]
            if not any(alt in kept for alt in alternatives):
                more.add(alternatives[0])
    return more


def _with_required(blocks: dict[str, dict[str, Any]], wanted: set[str]) -> set[str]:
    """`wanted` with every block they need; of `a | b` the first stays."""
    result = set(wanted)
    while more := _missing_requirements(blocks, result):
        result |= more
    return result


def _block_is_used(root: Path, block: dict[str, Any], name: str, files: list[str]) -> bool:
    """Whether a file outside the block names one of its identifiers off the block's own lines."""
    identifiers: list[str] = block.get("identifiers", [])
    if not identifiers:
        return True
    own = block.get("files", [])
    for rel in files:
        if rel.startswith(_NO_USE) or any(PurePosixPath(rel).full_match(glob) for glob in own):
            continue
        content = prune.read_text(root / rel)
        if content is None:
            continue
        if any(item in prune.without_markers(content, {("block", name)}) for item in identifiers):
            return True
    return False


def block_status(root: Path) -> BlockStatus | None:
    """The blocks against `records/plan.md`; `None` while there is no plan."""
    plan = root / PLAN
    if not plan.is_file():
        return None
    _, planned = setup_tool.parse_plan_answers(plan, root)
    blocks: dict[str, dict[str, Any]] = prune.load_manifest(root).get("block", {})
    reference = {name for name, block in blocks.items() if block.get("kind") == "reference"}
    kept = _with_required(blocks, planned - reference)
    files = prune.repo_files(root)
    by_need = sorted((planned & blocks.keys()) - reference)
    not_kept = sorted(blocks.keys() - reference - kept)
    used = {name for name in not_kept if _block_is_used(root, blocks[name], name, files)}
    return BlockStatus(
        reference=tuple(sorted(reference)),
        unused=tuple(name for name in not_kept if name not in used),
        unplanned=tuple(sorted(used)),
        missing=tuple(sorted(planned - blocks.keys())),
        unverified=tuple(
            name
            for name in by_need
            if blocks[name].get("kind") == "by need"
            and not _block_is_used(root, blocks[name], name, files)
        ),
    )


def check_blocks(root: Path, report: Report) -> None:
    """BLK-04, FIN-06: reference, unused, missing and unverified blocks."""
    status = block_status(root)
    if status is None:
        report.find("PLN-10", f"{PLAN} is missing: which building blocks stay is unknown")
        return
    if status.reference:
        report.find(
            "SET-03",
            f"reference block(s) still present: {', '.join(status.reference)}"
            " (scripts/finish clean --apply)",
        )
    if status.unused:
        report.find(
            "BLK-04",
            f"block(s) the plan does not keep: {', '.join(status.unused)}"
            " (scripts/finish blocks --remove)",
        )
    if status.unplanned:
        report.find(
            "BLK-04",
            f"the code uses block(s) the plan does not keep: {', '.join(status.unplanned)}"
            " (name the function in the plan, or remove the use first)",
        )
    if status.missing:
        report.find(
            "BLK-04",
            f"planned block(s) gone: {', '.join(status.missing)}"
            " (scripts/prune --restore <block>, or take them out of the plan)",
        )
    if status.unverified:
        report.find(
            "BLK-04",
            f"nothing outside {', '.join(status.unverified)} uses the block: remove it with"
            " scripts/finish blocks --remove <block> or name the function in the plan",
        )


def purpose_blocks(root: Path) -> list[str]:
    """The block names the purpose table (STK-02) names in its `Kind` column."""
    text = (root / STACK).read_text(encoding="utf-8")
    section = text.split("## STK-02", 1)[1].split("\n## ", 1)[0]
    return re.findall(r"building block `([\w-]+)`", section)


def check_purpose_table(root: Path, report: Report) -> None:
    """STK-02: every block of the manifest that is no reference has a row in the purpose table."""
    if not (root / STACK).is_file():
        return
    named = set(purpose_blocks(root))
    blocks: dict[str, dict[str, Any]] = prune.load_manifest(root).get("block", {})
    missing = sorted(
        name
        for name, block in blocks.items()
        if block.get("kind") != "reference" and name not in named
    )
    if missing:
        report.find("STK-02", f"no row in the purpose table for block(s): {', '.join(missing)}")


def check_structure_tests(root: Path, report: Report) -> None:
    """STK-07, DOC-10: the blocked-tools test and the documentation drift tests."""
    present = [name for name in STRUCTURE_TESTS if (root / name).is_file()]
    if not present:
        return
    command = [sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
    result = subprocess.run(  # noqa: S603 - pytest with fixed options
        [*command, *present], cwd=root, capture_output=True, text=True, check=False
    )
    if result.returncode:
        tail = "\n    ".join(result.stdout.strip().splitlines()[-12:])
        report.find("STK-07", f"the structural tests fail ({', '.join(present)}):\n    {tail}")


# --- clean-up (FIN-06) --------------------------------------------------------------------------


def waiting_comments(root: Path) -> list[str]:
    """`path:line` of every TODO or FIXME comment in the program, its interface and its tests."""
    found: list[str] = []
    for rel in prune.repo_files(root):
        skip = rel in _SCAN_SKIP or ".min." in rel or "/vendor/" in rel
        if skip or not rel.startswith(_SCAN_DIRS):
            continue
        content = prune.read_text(root / rel)
        if content is None:
            continue
        found.extend(
            f"{rel}:{number}"
            for number, line in enumerate(content.splitlines(), 1)
            if _WAITING.search(line)
        )
    return found


def open_suggestions(root: Path) -> list[str]:
    """Every suggestion still in `records/plan.md`: decided ones move to the decisions (FIN-06).

    A row without its last cells counts as one without a decision.
    """
    plan = root / PLAN
    if not plan.is_file():
        return []
    rows = _first_table(_section(plan.read_text(encoding="utf-8"), "Suggestions"))
    found = []
    for row in rows:
        cells = [*row, *[""] * (_DECISION + 1 - len(row))]
        if cells[1]:
            found.append(f"{cells[1]} ({cells[_DECISION] or 'no decision'})")
    return found


def check_clean(root: Path, report: Report) -> None:
    """FIN-06: leftovers of the template, the stays/goes list, waiting comments, suggestions."""
    manifest = prune.load_manifest(root)
    if "template_only" in manifest or (root / "tests" / "template").exists():
        report.find("SET-04", "template-only files are still there (scripts/finish clean --apply)")
    missing = [name for name in STAYS if not (root / name).exists()]
    if missing:
        report.find("FIN-06", f"must stay, but missing: {', '.join(missing)}")
    banner = root / BANNER
    if banner.is_file() and TEMPLATE_BANNER_MARK in banner.read_text(encoding="utf-8"):
        report.find(
            "SET-10", f"{BANNER} still shows the template's picture, not the program's name"
        )
    if waiting := waiting_comments(root):
        report.find("FIN-06", f"TODO or FIXME comment(s) wait for work: {', '.join(waiting[:20])}")
    if suggestions := open_suggestions(root):
        report.find(
            "FIN-06",
            f"suggestion(s) still in {PLAN}: decide each, then move it to records/decisions.md: "
            f"{'; '.join(suggestions)}",
        )
    report.note(
        "FIN-06",
        "commented-out code: ruff's ERA rule finds it in Python (scripts/gates fast); read the"
        " interface sources and the templates yourself",
    )


def check_playground(root: Path, report: Report) -> None:
    """PLN-20, FIN-06: `playground/` is empty or missing."""
    folder = root / "playground"
    entries = sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []
    if entries:
        report.find(
            "PLN-20",
            f"playground/ is not empty ({', '.join(entries)}): the result of each topic goes to"
            " records/ or an ADR, then the folder is deleted in a commit of its own",
        )


# --- inbox (FIN-07, PLN-15) ---------------------------------------------------------------------


def inbox_items(root: Path) -> tuple[list[str], list[str]]:
    """The items waiting in `inbox/` and the items in `inbox/processed/`, by name."""
    inbox = root / "inbox"
    if not inbox.is_dir():
        return [], []
    waiting = sorted(path.name for path in inbox.iterdir() if path.name != "processed")
    processed = inbox / "processed"
    done = sorted(path.name for path in processed.iterdir()) if processed.is_dir() else []
    return waiting, done


def _indexed(root: Path) -> list[str]:
    """The first cells of `records/inbox-index.md`, lower case, without code marks."""
    index = root / INBOX_INDEX
    if not index.is_file():
        return []
    rows = _first_table(index.read_text(encoding="utf-8").splitlines())
    return [row[0].replace("`", "").lower() for row in rows if row and not row[0].startswith("<")]


def inbox_open(root: Path) -> list[str]:
    """What still stands between the inbox and its deletion: waiting items, items not indexed."""
    waiting, done = inbox_items(root)
    problems: list[str] = []
    if waiting:
        problems.append(
            f"not worked through: {', '.join(waiting)} (incorporate it or mark it not relevant in"
            f" {INBOX_INDEX}, then move it to inbox/processed/)"
        )
    indexed = _indexed(root)
    unindexed = [name for name in [*waiting, *done] if not any(name.lower() in c for c in indexed)]
    if unindexed:
        problems.append(f"not in {INBOX_INDEX}: {', '.join(unindexed)}")
    return problems


def check_inbox(root: Path, report: Report) -> None:
    """FIN-07: every item worked through and indexed, then one question, then both folders go."""
    if not (root / "inbox").exists():
        return
    problems = inbox_open(root)
    for problem in problems:
        report.find("FIN-07", problem)
    if not problems:
        count = sum(len(names) for names in inbox_items(root))
        report.find(
            "FIN-07",
            f"inbox/ holds {count} item(s): show the list, ask the user once whether everything may"
            " be deleted, then scripts/finish inbox --delete",
        )


def delete_inbox(root: Path) -> list[str]:
    """Deletes `inbox/` with `inbox/processed/` and returns the names that were in them.

    Raises:
        ValueError: while an item is still waiting or is missing from the index (FIN-07).
    """
    if problems := inbox_open(root):
        raise ValueError("; ".join(problems))
    names = [name for group in inbox_items(root) for name in group]
    shutil.rmtree(root / "inbox")
    return names


# --- records (FIN-09, FIN-12) -------------------------------------------------------------------


def permissions_variant(answer: str) -> str | None:
    """`local`, `local-first` or `github` from the answer to `permissions` (PLN-05).

    Read in every working language exactly as `scripts/setup` reads it, so that both agree.
    """
    variant, _ = setup_tool._plan_git(answer)
    return _VARIANTS.get(variant)


def plan_variant(root: Path) -> str | None:
    """The Git variant the plan names under `permissions`."""
    plan = root / PLAN
    if not plan.is_file():
        return None
    answers, _ = setup_tool.parse_plan_answers(plan, root)
    return permissions_variant(answers.get("permissions", ""))


def credentials_in_records(root: Path) -> tuple[list[str], list[str]]:
    """`(credentials, possible personal data or credentials)` as `path:line` in `records/`."""
    strong: list[str] = []
    weak: list[str] = []
    records = root / "records"
    paths = (
        sorted(path for path in records.rglob("*") if path.is_file()) if records.is_dir() else []
    )
    for path in paths:
        content = prune.read_text(path)
        for number, line in enumerate((content or "").splitlines(), 1):
            where = f"{path.relative_to(root)}:{number}"
            if any(pattern.search(line) for pattern in _CREDENTIALS):
                strong.append(where)
            elif _ASSIGNED.search(line):
                weak.append(f"{where} (credential?)")
            elif any(not mail.endswith(_HARMLESS_MAIL) for mail in _EMAIL.findall(line)):
                weak.append(f"{where} (e-mail address)")
    return strong, weak


def _records_tracked(root: Path) -> bool:
    return bool(_git(root, "ls-files", "records").stdout.strip())


def _records_ignored(root: Path) -> bool:
    ignore = root / ".gitignore"
    lines = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
    return any(line.strip() in _RECORDS_IGNORE for line in lines)


def check_records(root: Path, report: Report, variant: str | None = None) -> None:
    """FIN-09, FIN-12: complete, free of credentials, out of Git where the variant says so."""
    missing = [
        f"records/{name}"
        for name in setup_tool.RECORD_TEMPLATES
        if not (root / "records" / name).is_file()
    ]
    if missing:
        report.find("FIN-09", f"missing: {', '.join(missing)}")
    if not any((root / "records" / "reports").glob("final-report-*.md")):
        report.find("FIN-12", "no final report in records/reports/ (final-report-<date>.md)")
    strong, weak = credentials_in_records(root)
    if strong:
        report.find("FIN-09", f"credentials in the records: {', '.join(strong)}")
    if weak:
        report.note("FIN-09", f"look at before the records leave Git: {', '.join(weak[:20])}")
    chosen = variant or plan_variant(root)
    if chosen is None:
        report.find("PLN-05", "`permissions` is open in the plan: pass --variant")
    elif chosen != "local" and _is_repository(root):
        if _records_tracked(root):
            report.find("FIN-09", "records/ is still in Git (scripts/finish records --apply)")
        if not _records_ignored(root):
            report.find("FIN-09", "records/ is not in .gitignore (scripts/finish records --apply)")


def apply_records(root: Path, variant: str) -> list[str]:
    """Takes `records/` out of Git for the GitHub variants and returns what was done.

    Raises:
        ValueError: when the records still hold credentials (FIN-09).
    """
    strong, _ = credentials_in_records(root)
    if strong:
        raise ValueError(f"credentials in the records: {', '.join(strong)}")
    if variant == "local":
        return ["records/ stays in Git (local only)"]
    done: list[str] = []
    if _records_tracked(root):
        result = _git(root, "rm", "-r", "--cached", "-q", "records")
        if result.returncode:
            raise ValueError(result.stderr.strip() or "git rm failed")
        done.append("records/ removed from the Git index (the folder stays)")
    if not _records_ignored(root):
        ignore = root / ".gitignore"
        old = ignore.read_text(encoding="utf-8") if ignore.is_file() else ""
        glue = "" if old.endswith("\n") or not old else "\n"
        entry = f"{old}{glue}\n# The records leave Git (FIN-09)\n/records/\n"
        ignore.write_text(entry, encoding="utf-8")
        done.append("/records/ added to .gitignore")
    return done or ["records/ is out of Git already"]


# --- actions through scripts/prune --------------------------------------------------------------


def remove_blocks(
    root: Path, names: list[str], *, dry_run: bool, template_only: bool = False
) -> prune.PruneReport:
    """Removes blocks (and the template-only files) the way `scripts/prune` does (FIN-06)."""
    selection = prune.Selection(blocks=frozenset(names), template_only=template_only)
    return prune.prune_repository(root, selection, dry_run=dry_run, relock=not dry_run)


def _write_prune(report: prune.PruneReport, *, dry_run: bool) -> None:
    verb = "would remove" if dry_run else "removed"
    parts = [f"block {name}" for name in report.blocks]
    if report.template_only:
        parts.append("template-only files")
    sys.stdout.write(f"finish: {verb} {', '.join(parts) or 'nothing'}\n")
    sys.stdout.write(
        f"  files: {len(report.removed_files)}, updated: {len(report.updated_files)}\n"
    )
    sys.stderr.writelines(f"  leftover: {item}\n" for item in report.orphans)


# --- command line -------------------------------------------------------------------------------


def _write(report: Report) -> int:
    sys.stderr.writelines(f"finish: {text}\n" for text in report.findings)
    sys.stdout.writelines(f"note: {text}\n" for text in report.notes)
    if report.findings:
        sys.stderr.write(f"finish: {len(report.findings)} open\n")
        return 1
    sys.stdout.write("finish: nothing open\n")
    return 0


def run_check(root: Path, *, tests: bool = True, variant: str | None = None) -> Report:
    """Every read-only check except `secrets`."""
    report = Report()
    check_blocks(root, report)
    check_purpose_table(root, report)
    if tests:
        check_structure_tests(root, report)
    check_clean(root, report)
    check_playground(root, report)
    check_inbox(root, report)
    check_records(root, report, variant)
    report.note(
        "FIN-08", ".secrets/ is hidden in the dev container: run scripts/finish secrets on the host"
    )
    return report


def _command_blocks(root: Path, args: argparse.Namespace) -> int:
    status = block_status(root)
    if status is None:
        sys.stderr.write(f"finish: {PLAN} is missing: which building blocks stay is unknown\n")
        return 2
    if not args.remove:
        report = Report()
        check_blocks(root, report)
        return _write(report)
    names = args.names or list(status.removable())
    try:
        pruned = remove_blocks(root, names, dry_run=args.dry_run)
    except (ValueError, RuntimeError) as error:
        sys.stderr.write(f"finish: {error}\n")
        return 1
    _write_prune(pruned, dry_run=args.dry_run)
    return 1 if pruned.orphans else 0


def _command_clean(root: Path, args: argparse.Namespace) -> int:
    report = Report()
    check_clean(root, report)
    if not args.apply:
        return _write(report)
    status = block_status(root)
    names = list(status.reference) if status else []
    template_only = "template_only" in prune.load_manifest(root)
    try:
        pruned = remove_blocks(root, names, dry_run=args.dry_run, template_only=template_only)
    except (ValueError, RuntimeError) as error:
        sys.stderr.write(f"finish: {error}\n")
        return 1
    stray_template = root / "tests" / "template"
    if not template_only and stray_template.exists():
        if not args.dry_run:
            shutil.rmtree(stray_template)
        pruned.removed_files.append("tests/template/")
    _write_prune(pruned, dry_run=args.dry_run)
    return 1 if pruned.orphans else 0


def _command_inbox(root: Path, args: argparse.Namespace) -> int:
    if not args.delete:
        report = Report()
        check_inbox(root, report)
        waiting, done = inbox_items(root)
        sys.stdout.writelines(f"  waiting: {name}\n" for name in waiting)
        sys.stdout.writelines(f"  processed: {name}\n" for name in done)
        return _write(report)
    try:
        names = delete_inbox(root)
    except ValueError as error:
        sys.stderr.write(f"finish: {error}\n")
        return 1
    sys.stdout.write(f"finish: inbox/ deleted ({len(names)} item(s))\n")
    return 0


def _command_secrets(root: Path, _args: argparse.Namespace) -> int:
    report = Report()
    check_secrets(root, report)
    return _write(report)


def _command_records(root: Path, args: argparse.Namespace) -> int:
    variant = args.variant or plan_variant(root)
    if not args.apply:
        report = Report()
        check_records(root, report, variant)
        return _write(report)
    if variant is None:
        sys.stderr.write("finish: `permissions` is open in the plan: pass --variant\n")
        return 2
    try:
        done = apply_records(root, variant)
    except ValueError as error:
        sys.stderr.write(f"finish: {error}\n")
        return 1
    sys.stdout.writelines(f"finish: {text}\n" for text in done)
    return 0


def _command_check(root: Path, args: argparse.Namespace) -> int:
    return _write(run_check(root, tests=not args.no_tests, variant=args.variant))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scripts/finish", description="Checks and safe actions for the closing milestone."
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="project root (default: this one)")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="every read-only check except secrets")
    check.add_argument("--no-tests", action="store_true", help="skip the structural tests")
    check.add_argument("--variant", choices=sorted(_VARIANTS.values()), default=None)
    blocks = sub.add_parser("blocks", help="building blocks against the plan (BLK-04)")
    blocks.add_argument("names", nargs="*", help="blocks to remove (default: the unused ones)")
    blocks.add_argument("--remove", action="store_true", help="remove them with scripts/prune")
    blocks.add_argument("--dry-run", action="store_true", help="show what would go")
    clean = sub.add_parser("clean", help="leftovers, stays/goes list, waiting comments (FIN-06)")
    clean.add_argument(
        "--apply", action="store_true", help="remove reference blocks and template-only files"
    )
    clean.add_argument("--dry-run", action="store_true", help="show what would go")
    inbox = sub.add_parser("inbox", help="inbox against its index (FIN-07)")
    inbox.add_argument("--delete", action="store_true", help="delete both folders (after asking)")
    sub.add_parser("secrets", help="the entries of .secrets/ (FIN-08), on the host")
    records = sub.add_parser("records", help="records complete, out of Git per variant (FIN-09)")
    records.add_argument("--variant", choices=sorted(_VARIANTS.values()), default=None)
    records.add_argument("--apply", action="store_true", help="take records/ out of Git")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for scripts/finish."""
    args = _parser().parse_args(argv)
    commands = {
        "check": _command_check,
        "blocks": _command_blocks,
        "clean": _command_clean,
        "inbox": _command_inbox,
        "secrets": _command_secrets,
        "records": _command_records,
    }
    return commands[args.command](args.root, args)


if __name__ == "__main__":
    sys.exit(main())
