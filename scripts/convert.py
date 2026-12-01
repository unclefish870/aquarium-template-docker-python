#!/usr/bin/env python3
"""Conversion helper for bringing an existing program into Aquarium (CNV-01, CNV-05, CNV-06).

Commands:
- `prepare`: Way A helper — copies template files of a template version into an existing
  repository without template-only files and without overwriting any existing file, sets
  `[standards]` in `config/build/targets.toml`, initializes `records/conversion/` from templates,
  and reports overlapping files that need deliberate merging (CNV-01, CNV-06).
- `check`: verifies conversion start preconditions (`[standards]`, skill checksums, no remote to
  the template repository, existing Git history for Way A, completed `records/conversion/` files
  and optional `records/plan.md` conversion items; CNV-02, CNV-03, CNV-06, CNV-11).
- `screens`: pairs reference screenshots of the old interface with Playwright screenshots of the
  rebuilt interface into side-by-side comparison PNGs and a markdown review table (CNV-05).
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

# Any (QUA-02): the manifest blocks.toml as tomllib reads it.
from typing import Any

import prune
import setup as setup_tool
import update_standards as std

ROOT = Path(__file__).resolve().parents[1]
TARGETS_PATH = Path("config/build/targets.toml")
CONVERSION_DIR = Path("records/conversion")
SCREENS_SUBDIR = CONVERSION_DIR / "screens"
COMPARISON_SUBDIR = CONVERSION_DIR / "comparison"
TEMPLATES_DIR = Path(".agents/skills/aquarium-main/assets/templates")
CONVERSION_TEMPLATES: dict[str, str] = {
    "inventory.md": "conversion-inventory.md",
    "deviation-report.md": "conversion-deviation-report.md",
}
CONVERSION_PLAN_KEYS: tuple[str, ...] = ("conversion_path", "migration")
_DIVIDER_PX = 16
_DIVIDER_COLOR = (128, 128, 128)
_PAD_COLOR = (245, 245, 245)
_STANDARDS_SECTION = re.compile(r"(?ms)^\[standards\]\n.*?(?=^\[|\Z)")
_VERDICT = re.compile(r"(?m)^Verdict:[ \t]*(.*)$")
_APPROVED = re.compile(r"(?m)^Status:[ \t]*approved on \d{4}-\d{2}-\d{2} by \S")
_PLACEHOLDER = re.compile(r"<[^<>\n`]{2,}>")


@dataclass(frozen=True, slots=True)
class PrepareConfig:
    """Options for `convert prepare` (Way A, CNV-01, CNV-06)."""

    source: Path
    target: Path
    template_owned_only: bool = False
    ai_tools: tuple[str, ...] = ()
    dry_run: bool = False


@dataclass(slots=True)
class PrepareReport:
    """Summary of what `convert prepare` copied, skipped or flagged for merging."""

    version: str
    copied: list[str] = field(default_factory=list)
    overlaps: list[str] = field(default_factory=list)
    identical: list[str] = field(default_factory=list)
    created_records: list[str] = field(default_factory=list)
    standards_written: bool = False


@dataclass(slots=True)
class ScreensReport:
    """Summary of side-by-side screenshot comparisons for visual review (CNV-05)."""

    matched: list[str] = field(default_factory=list)
    missing_in_new: list[str] = field(default_factory=list)
    extra_in_new: list[str] = field(default_factory=list)
    comparison_md: str = ""


def _selected_pointer_globs(manifest: dict[str, Any], ai_tools: tuple[str, ...]) -> list[str]:
    pointers: dict[str, dict[str, Any]] = manifest.get("pointer", {})
    wanted = {tool.lower() for tool in ai_tools} if ai_tools else set(pointers)
    return [
        glob
        for name, entry in pointers.items()
        if name.lower() in wanted
        for glob in entry.get("files", [])
    ]


def _excluded_globs(manifest: dict[str, Any], ai_tools: tuple[str, ...]) -> list[str]:
    globs: list[str] = list(manifest.get("template_only", {}).get("files", []))
    if ai_tools:
        wanted = {tool.lower() for tool in ai_tools}
        globs.extend(
            glob
            for name, entry in manifest.get("pointer", {}).items()
            if name.lower() not in wanted
            for glob in entry.get("files", [])
        )
    return globs


def _candidate_files(config: PrepareConfig, manifest: dict[str, Any]) -> list[str]:
    all_files = prune.repo_files(config.source)
    if config.template_owned_only:
        allowed = [
            ".agents/skills/aquarium-*/**",
            "AGENTS.md",
            "chat/**",
            # The planning so far (start round, suitability, way) moves with the work (CNV-01).
            "records/**",
            *_selected_pointer_globs(manifest, config.ai_tools),
        ]
        return [
            rel for rel in all_files if any(PurePosixPath(rel).full_match(glob) for glob in allowed)
        ]
    excluded = _excluded_globs(manifest, config.ai_tools)
    return [
        rel
        for rel in all_files
        if not any(PurePosixPath(rel).full_match(glob) for glob in excluded)
    ]


def _extract_standards_block(source_targets: Path) -> str:
    text = source_targets.read_text(encoding="utf-8")
    match = _STANDARDS_SECTION.search(text)
    if match is None:
        raise ValueError(f"missing [standards] section in {source_targets}")
    return match.group(0).rstrip("\n") + "\n"


def _ensure_standards_section(source: Path, target: Path, *, dry_run: bool) -> bool:
    """Ensures `[standards]` exists in `target/config/build/targets.toml` without clobbering."""
    dst = target / TARGETS_PATH
    src = source / TARGETS_PATH
    block = _extract_standards_block(src)
    if not dst.is_file():
        if not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(block, encoding="utf-8")
        return True
    parsed = tomllib.loads(dst.read_text(encoding="utf-8"))
    if "standards" in parsed:
        recorded = str(parsed["standards"].get("version", ""))
        offered = str(tomllib.loads(src.read_text(encoding="utf-8"))["standards"]["version"])
        if recorded != offered:
            raise ValueError(
                f"the target was prepared with template {recorded}, the source is {offered}; "
                "take the same version (CNV-06)"
            )
        return False
    if not dry_run:
        existing = dst.read_text(encoding="utf-8").rstrip("\n")
        prefix = f"{existing}\n\n" if existing else ""
        dst.write_text(prefix + block, encoding="utf-8")
    return True


def init_conversion_records(source: Path, target: Path, *, dry_run: bool = False) -> list[str]:
    """Creates missing `records/conversion/` files and `screens/` from templates (CNV-02/03)."""
    created: list[str] = []
    conv_dir = target / CONVERSION_DIR
    screens_dir = target / SCREENS_SUBDIR
    if not dry_run:
        conv_dir.mkdir(parents=True, exist_ok=True)
        screens_dir.mkdir(parents=True, exist_ok=True)
    for target_name, template_name in CONVERSION_TEMPLATES.items():
        dst = conv_dir / target_name
        src = source / TEMPLATES_DIR / template_name
        if not dst.is_file() and src.is_file():
            created.append((CONVERSION_DIR / target_name).as_posix())
            if not dry_run:
                dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return created


def _through_link(target: Path, rel: str) -> bool:
    """Whether the path of `rel` in `target` is a link or passes through one."""
    path = target
    for part in PurePosixPath(rel).parts:
        path = path / part
        if path.is_symlink():
            return True
    return False


def prepare_way_a(config: PrepareConfig) -> PrepareReport:
    """Copies Aquarium template files into an existing repo without overwriting (CNV-01/06)."""
    source = config.source.resolve()
    target = config.target.resolve()
    if source == target:
        raise ValueError("source template and target repository must be different directories")
    standards = std.load_standards(source)
    if checksum_errors := std.verify_all_skill_checksums(source):
        raise ValueError(
            f"template skill checksum verification failed: {'; '.join(checksum_errors)}"
        )
    manifest = prune.load_manifest(source)
    report = PrepareReport(version=str(standards.version))

    for rel in _candidate_files(config, manifest):
        src_file = source / rel
        dst_file = target / rel
        raw = src_file.read_bytes()
        if _through_link(target, rel):
            # A link in the target may lead out of it; such a file is merged by hand.
            report.overlaps.append(rel)
        elif not dst_file.exists():
            report.copied.append(rel)
            if not config.dry_run:
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                dst_file.write_bytes(raw)
                shutil.copymode(src_file, dst_file)
        elif dst_file.is_file() and dst_file.read_bytes() == raw:
            report.identical.append(rel)
        else:
            report.overlaps.append(rel)

    report.standards_written = _ensure_standards_section(source, target, dry_run=config.dry_run)
    report.created_records = init_conversion_records(source, target, dry_run=config.dry_run)
    return report


def _check_git_way_a(root: Path) -> list[str]:
    if not (root / ".git").exists():
        return ["Way A requires an existing Git repository (.git missing, CNV-01, CNV-07)"]
    head = subprocess.run(
        ["git", "rev-parse", "--verify", "HEAD"],  # noqa: S607 - git from the dev container's PATH
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if head.returncode != 0:
        return ["Way A repository has no commit history yet (CNV-01, CNV-07)"]
    return []


def _check_conversion_records(root: Path, *, require_approved: bool) -> list[str]:
    problems: list[str] = []
    inventory = root / CONVERSION_DIR / "inventory.md"
    if not inventory.is_file() or not inventory.read_text(encoding="utf-8").strip():
        problems.append("missing or empty records/conversion/inventory.md (CNV-02)")
    else:
        problems.extend(_check_inventory(inventory.read_text(encoding="utf-8")))
    report = root / CONVERSION_DIR / "deviation-report.md"
    if not report.is_file() or not report.read_text(encoding="utf-8").strip():
        problems.append("missing or empty records/conversion/deviation-report.md (CNV-03)")
    elif require_approved and not _APPROVED.search(report.read_text(encoding="utf-8")):
        problems.append(
            "deviation report is not approved: records/conversion/deviation-report.md needs "
            "`Status: approved on YYYY-MM-DD by <name>` (CNV-03, `migration`)"
        )
    return problems


def _check_inventory(text: str) -> list[str]:
    """The verdict is "Suitable" and sections 1 to 3 hold no placeholder (CNV-02, CNV-11)."""
    problems: list[str] = []
    verdict = _VERDICT.search(text)
    value = verdict.group(1).strip() if verdict else ""
    if not value or value.startswith("<"):
        problems.append(
            "the suitability verdict in records/conversion/inventory.md is open (CNV-11)"
        )
    elif re.match(r"(?i)not suitable", value):
        problems.append(
            "records/conversion/inventory.md says not suitable: Aquarium is declined, nothing is "
            "converted (CNV-11)"
        )
    elif not re.match(r"(?i)suitable for aquarium", value):
        problems.append(
            f"the verdict {value!r} in records/conversion/inventory.md is neither "
            "`Suitable for Aquarium` nor `Not suitable` (CNV-11)"
        )
    # Code spans hold fixed text such as `<script>`, never a placeholder.
    head = re.sub(r"`[^`\n]*`", "", re.split(r"(?m)^## 4\.", text, maxsplit=1)[0])
    if placeholders := sorted(set(_PLACEHOLDER.findall(head))):
        problems.append(
            "sections 1 to 3 of records/conversion/inventory.md still hold "
            f"{', '.join(placeholders[:5])} (CNV-02)"
        )
    return problems


def _kind_of(answer: str) -> str:
    """The start kind of a plan answer; an unreadable answer counts as new."""
    try:
        return setup_tool._start_kind(answer)
    except ValueError:
        return "new"


def _check_conversion_plan(root: Path, plan_path: Path) -> list[str]:
    if not plan_path.is_file():
        return [f"plan file not found: {plan_path} (PLN-10)"]
    answers, _ = setup_tool.parse_plan_answers(plan_path, root)
    problems = [
        f"conversion mandatory item `{key}` is open in {plan_path} (PLN-05, CNV-04)"
        for key in CONVERSION_PLAN_KEYS
        if not setup_tool._is_answered(answers.get(key, ""))
    ]
    start_kind = answers.get("start_kind", "")
    if setup_tool._is_answered(start_kind) and _kind_of(start_kind) == "new":
        problems.append(
            f"plan `start_kind` is {answers.get('start_kind')!r}, expected conversion or "
            "extension (PLN-02, PLN-17)"
        )
    return problems


def check_conversion(
    root: Path = ROOT, *, way: str = "a", plan_path: Path | None = None
) -> list[str]:
    """Checks CNV-06/CNV-11 preconditions for a Way A or Way B conversion."""
    if way not in {"a", "b"}:
        raise ValueError(f"unknown conversion way {way!r} (expected 'a' or 'b')")
    problems = setup_tool.check_start(root, plan_path)
    if (root / TARGETS_PATH).is_file():
        try:
            std.load_standards(root)
        except ValueError as error:
            problems.append(f"{error} (CNV-06)")
    problems.extend(std.verify_all_skill_checksums(root))
    if way == "a":
        problems.extend(_check_git_way_a(root))
    problems.extend(_check_conversion_records(root, require_approved=plan_path is not None))
    if plan_path is not None:
        problems.extend(_check_conversion_plan(root, plan_path))
    return problems


def _compose_side_by_side(old_path: Path, new_path: Path, out_path: Path) -> tuple[str, str]:
    """Places `old_path` on the left and `new_path` on the right without distorting either."""
    from PIL import Image  # noqa: PLC0415 - dev dependency, optional outside dev container

    with Image.open(old_path) as left_raw, Image.open(new_path) as right_raw:
        left = left_raw.convert("RGB")
        right = right_raw.convert("RGB")
        height = max(left.height, right.height)
        width = left.width + _DIVIDER_PX + right.width
        canvas = Image.new("RGB", (width, height), _PAD_COLOR)
        canvas.paste(left, (0, 0))
        divider = Image.new("RGB", (_DIVIDER_PX, height), _DIVIDER_COLOR)
        canvas.paste(divider, (left.width, 0))
        canvas.paste(right, (left.width + _DIVIDER_PX, 0))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out_path, format="PNG")
        return f"{left.width}x{left.height}", f"{right.width}x{right.height}"


def _render_comparison_md(
    rows: list[tuple[str, str, str, str]], missing: list[str], extra: list[str]
) -> str:
    lines = [
        "# Visual Comparison: Old vs. Rebuilt Interface (CNV-05)",
        "",
        "Compare each pair together (agent and user), not pixel by pixel. "
        "Record every rule-forced visual difference in `records/conversion/deviation-report.md`.",
        "",
        "| Screen | Old size | Rebuilt size | Side-by-side image |",
        "| --- | --- | --- | --- |",
    ]
    for name, old_size, new_size, image_name in rows:
        lines.append(f"| `{name}` | {old_size} | {new_size} | [{image_name}]({image_name}) |")
    if not rows:
        lines.append("| (none) | - | - | - |")
    if missing:
        lines.extend(["", "## Missing in rebuilt screenshots", ""])
        lines.extend(f"- `{name}`" for name in missing)
    if extra:
        lines.extend(["", "## Extra screens only in rebuilt screenshots", ""])
        lines.extend(f"- `{name}`" for name in extra)
    return "\n".join(lines) + "\n"


def compare_screens(old_dir: Path, new_dir: Path, out_dir: Path) -> ScreensReport:
    """Generates side-by-side comparison PNGs and `comparison.md` for visual review (CNV-05)."""
    if not old_dir.is_dir():
        raise ValueError(f"reference screenshots directory not found: {old_dir}")
    if not new_dir.is_dir():
        raise ValueError(f"rebuilt screenshots directory not found: {new_dir}")
    old_files = {p.name: p for p in sorted(old_dir.glob("*.png")) if p.is_file()}
    new_files = {p.name: p for p in sorted(new_dir.glob("*.png")) if p.is_file()}
    matched = sorted(old_files.keys() & new_files.keys())
    missing = sorted(old_files.keys() - new_files.keys())
    extra = sorted(new_files.keys() - old_files.keys())

    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[tuple[str, str, str, str]] = []
    for name in matched:
        stem = Path(name).stem
        out_name = f"{stem}-compare.png"
        old_size, new_size = _compose_side_by_side(
            old_files[name], new_files[name], out_dir / out_name
        )
        rows.append((stem, old_size, new_size, out_name))

    md_path = out_dir / "comparison.md"
    md_path.write_text(_render_comparison_md(rows, missing, extra), encoding="utf-8")
    return ScreensReport(
        matched=matched,
        missing_in_new=missing,
        extra_in_new=extra,
        comparison_md=md_path.as_posix(),
    )


def _run_prepare(args: argparse.Namespace) -> int:
    ai_tools = tuple(
        part.strip().lower() for part in re.split(r"[,;\s]+", args.ai_tools or "") if part.strip()
    )
    if args.source is not None:
        report = prepare_way_a(
            PrepareConfig(
                source=args.source,
                target=args.target,
                template_owned_only=args.template_owned_only,
                ai_tools=ai_tools,
                dry_run=args.dry_run,
            )
        )
    else:
        if not args.version:
            raise ValueError("provide --from <template_dir> or --version <ver>")
        ver = std.parse_version(args.version)
        repo = args.repository or std.load_standards(ROOT).repository
        with tempfile.TemporaryDirectory(prefix="aquarium-convert-") as temp:
            fetched = std._fetch_template_tag(repo, ver, Path(temp) / "template")
            report = prepare_way_a(
                PrepareConfig(
                    source=fetched,
                    target=args.target,
                    template_owned_only=args.template_owned_only,
                    ai_tools=ai_tools,
                    dry_run=args.dry_run,
                )
            )
    verb = "Would prepare" if args.dry_run else "Prepared"
    sys.stdout.write(
        f"convert: {verb} Way A from Aquarium v{report.version}\n"
        f"  copied: {len(report.copied)}, identical: {len(report.identical)}, "
        f"overlaps to merge: {len(report.overlaps)}\n"
    )
    if report.standards_written:
        sys.stdout.write("  [standards]: written to config/build/targets.toml\n")
    if report.created_records:
        sys.stdout.write(f"  records created: {', '.join(report.created_records)}\n")
    if report.overlaps:
        sys.stdout.write("  overlapping files left untouched (merge per CNV-06):\n")
        sys.stdout.writelines(f"    {name}\n" for name in report.overlaps)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scripts/convert",
        description="Conversion helper for Way A setup, CNV-06 checks and UI visual review.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    prep = sub.add_parser("prepare", help="copy Aquarium files into an existing repo (Way A)")
    prep.add_argument("--from", dest="source", type=Path, default=None, help="local template path")
    prep.add_argument(
        "--version", default=None, help="template SemVer tag to fetch if --from unset"
    )
    prep.add_argument("--repository", default=None, help="template repository URL or owner/repo")
    prep.add_argument("--target", type=Path, required=True, help="existing repository root")
    prep.add_argument(
        "--template-owned-only",
        action="store_true",
        help="copy only template-owned files and [standards] for planning (CNV-01)",
    )
    prep.add_argument("--ai-tools", default=None, help="comma-separated AI tools to include")
    prep.add_argument("--dry-run", action="store_true", help="report actions without writing")

    chk = sub.add_parser("check", help="verify conversion start preconditions (CNV-06, CNV-11)")
    chk.add_argument("--target", type=Path, default=ROOT, help="repository root to check")
    chk.add_argument("--way", choices=("a", "b"), default="a", help="conversion way (default a)")
    chk.add_argument("--plan", type=Path, default=None, help="optional records/plan.md to check")

    scr = sub.add_parser("screens", help="create side-by-side old vs. new screenshots (CNV-05)")
    scr.add_argument("--old", type=Path, default=SCREENS_SUBDIR, help="old reference PNG folder")
    scr.add_argument("--new", type=Path, required=True, help="rebuilt Playwright PNG folder")
    scr.add_argument("--out", type=Path, default=COMPARISON_SUBDIR, help="comparison output folder")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `scripts/convert.py`."""
    args = _parser().parse_args(argv)
    try:
        if args.command == "prepare":
            return _run_prepare(args)
        if args.command == "check":
            problems = check_conversion(args.target, way=args.way, plan_path=args.plan)
            if problems:
                sys.stderr.writelines(f"convert: {item}\n" for item in problems)
                return 1
            sys.stdout.write(f"convert: Way {args.way.upper()} check passed\n")
            return 0
        if args.command == "screens":
            report = compare_screens(args.old, args.new, args.out)
            sys.stdout.write(
                f"convert: compared {len(report.matched)} screen(s) -> {report.comparison_md}\n"
            )
            if report.missing_in_new:
                sys.stdout.write(f"  missing in rebuilt: {', '.join(report.missing_in_new)}\n")
            if report.extra_in_new:
                sys.stdout.write(f"  extra in rebuilt: {', '.join(report.extra_in_new)}\n")
            return 0
    except (ValueError, RuntimeError, OSError) as error:
        sys.stderr.write(f"convert: {error}\n")
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
