"""The terminal output of the program's own commands: a file of the project, not of Aquarium Core.

`render.py` adds these to its registers (QUA-14): a renderer `render_<thing>(result, t)` for every
command under its key in `PROJECT_RENDERERS`, the line below a `dir` list in `PROJECT_FOOTERS`
(`counted` counts its entries), and what a question is about to do in `PROJECT_WARNINGS` (CLI-12).
"""

from collections.abc import Callable

# Any (QUA-02): the registers hold renderers of every result type.
from typing import Any

# aquarium:begin block example
from app.entrypoints.cli import units
from app.entrypoints.cli.render_data import counted
from app.entrypoints.cli.render_jobs import render_job_report
from app.modules.example import (
    CheckStatus,
    ChecksumRun,  # aquarium:block example-db
    ChecksumRunList,  # aquarium:block example-db
    Exclusion,
    ExclusionList,
    ExclusionReport,
    FileArchived,
    FileCheck,
    FileEntry,
    FileList,
)

# aquarium:end block example
from app.platform.i18n import Translator

# aquarium:begin block example


def render_file_list(files: FileList, t: Translator) -> list[str]:
    """`dir file`: one line per entry, folders marked with a slash.

    Args:
        files: The result of `dir file`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not files.entries:
        return [t.text("example.folder_empty", path=files.folder)]
    return [_file_line(entry) for entry in files.entries]


def render_file(entry: FileEntry, t: Translator) -> list[str]:
    """`type file`: every field on its own line.

    Args:
        entry: The result of `type file`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    kind = t.text("example.kind_folder" if entry.folder else "example.kind_file")
    return [
        t.text("example.path", path=entry.path),
        t.text("example.kind", kind=kind),
        t.text("example.size", size=units.size_text(entry.size)),
        t.text("example.modified", modified=units.time_text(entry.modified)),
    ]


def render_file_check(check: FileCheck, t: Translator) -> list[str]:
    """`check file`: the verdict, and the recorded and the present SHA-256 where they differ.

    Args:
        check: The result of `check file`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    lines = [t.text("example.path", path=check.path), t.text(f"example.check.{check.status}")]
    if check.recorded is not None:
        when = units.time_text(check.recorded.recorded)
        lines.append(t.text("example.check.recorded", sha256=check.recorded.sha256, time=when))
    if check.status is not CheckStatus.INTACT:
        lines.append(t.text("example.check.found", sha256=check.sha256))
    return lines


def render_file_archived(report: FileArchived, t: Translator) -> list[str]:
    """`archive file`: where the file is now, or would be.

    Args:
        report: The result of `archive file`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    key = "example.archived" if report.changed else "example.would_archived"
    return [t.text(key, path=report.path, archived=report.archived)]


def render_exclusion_list(exclusions: ExclusionList, t: Translator) -> list[str]:
    """`dir exclusion`: one line per exclusion, its name and its pattern.

    Args:
        exclusions: The result of `dir exclusion`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not exclusions.exclusions:
        return [t.text("example.exclusion.none")]
    width = max(len(e.name) for e in exclusions.exclusions)
    return [_exclusion_line(e, width, t) for e in exclusions.exclusions]


def render_exclusion(report: ExclusionReport, t: Translator) -> list[str]:
    """`new` and `del exclusion`: what was done, or would be.

    Args:
        report: The result.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    action = "deleted" if report.removed else "created"
    key = action if report.changed else f"would_{action}"
    exclusion = report.exclusion
    return [
        t.text(f"example.exclusion.{key}", exclusion=exclusion.name),
        "  " + _exclusion_line(exclusion, len(exclusion.name), t),
    ]


# aquarium:end block example
# aquarium:begin block example-db
def render_checksum_run_list(runs: ChecksumRunList, t: Translator) -> list[str]:
    """`dir checksum-run`: one line per kept run, newest first.

    Args:
        runs: The result of `dir checksum-run`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not runs.runs:
        return [t.text("checksum_run.none")]
    return [_checksum_run_line(run, t) for run in runs.runs]


def _checksum_run_line(run: ChecksumRun, t: Translator) -> str:
    return t.text(
        "checksum_run.line",
        started=units.time_text(run.started),
        folder=run.folder,
        files=run.files,
        changed=run.changed,
        failed=run.failed,
        account=run.account or t.text("checksum_run.terminal"),
        job=run.job,
    )


# aquarium:end block example-db
# aquarium:begin block example


def _file_line(entry: FileEntry) -> str:
    name = entry.path.name + ("/" if entry.folder else "")
    return f"{units.time_text(entry.modified)}  {units.size_text(entry.size):>10}  {name}"


def _file_footer(files: FileList, t: Translator) -> str | None:
    """`dir file`: the files with their size, and the folders if there are any."""
    plain = [entry for entry in files.entries if not entry.folder]
    folders = len(files.entries) - len(plain)
    if not files.entries:
        return None
    size = units.size_text(sum(entry.size for entry in plain))
    footer = t.text("footer.files", count=len(plain), size=size)
    return footer + (
        f" \N{MIDDLE DOT} {t.text('footer.folders', count=folders)}" if folders else ""
    )


def _exclusion_line(exclusion: Exclusion, width: int, t: Translator) -> str:
    owner = exclusion.owner or t.text("example.exclusion.terminal")
    made = t.text("example.exclusion.made", owner=owner, time=units.time_text(exclusion.created))
    return f"{exclusion.name.ljust(width)}  {exclusion.pattern}  {made}"


# aquarium:end block example
PROJECT_RENDERERS: dict[str, Callable[[Any, Translator], list[str]]] = {
    "dir_file": render_file_list,  # aquarium:block example
    "type_file": render_file,  # aquarium:block example
    "check_file": render_file_check,  # aquarium:block example
    "archive_file": render_file_archived,  # aquarium:block example
    "run_checksum": render_job_report,  # aquarium:block example
    "dir_exclusion": render_exclusion_list,  # aquarium:block example
    "new_exclusion": render_exclusion,  # aquarium:block example
    "del_exclusion": render_exclusion,  # aquarium:block example
    "dir_checksum-run": render_checksum_run_list,  # aquarium:block example-db
}
PROJECT_FOOTERS: dict[str, Callable[[Any, Translator], str | None]] = {
    "dir_file": _file_footer,  # aquarium:block example
    "dir_exclusion": counted("footer.exclusions", "exclusions"),  # aquarium:block example
    "dir_checksum-run": counted("footer.runs", "runs"),  # aquarium:block example-db
}
PROJECT_WARNINGS: dict[str, Callable[[Any], tuple[str, int]]] = {
    "run_checksum": lambda job: ("warning.run_checksum", job.counts.done),  # aquarium:block example
}
