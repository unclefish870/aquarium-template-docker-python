"""Human output of each command's result; labels and phrases come from i18n (UI-15).

Every command that is no session has one renderer here; a structural test checks that none is
missing.
"""

from collections.abc import Callable
from typing import Any

from app.entrypoints.cli import units
from app.entrypoints.cli.render_access import render_password  # aquarium:block web-flask
from app.entrypoints.cli.render_backup import (  # aquarium:block backup
    render_backup,  # aquarium:block backup
    render_backup_list,  # aquarium:block backup
    render_restore,  # aquarium:block backup
    render_verify,  # aquarium:block backup
)  # aquarium:block backup
from app.entrypoints.cli.render_data import render_dump  # aquarium:block user-db
from app.entrypoints.cli.render_jobs import (  # aquarium:block jobs
    render_job,  # aquarium:block jobs
    render_job_list,  # aquarium:block jobs
    render_job_report,  # aquarium:block jobs
    render_stop,  # aquarium:block jobs
)  # aquarium:block jobs
from app.entrypoints.cli.render_protection import render_undo  # aquarium:block data-protection
from app.kernel.settings import Source
from app.modules.example import FileEntry, FileList  # aquarium:block example
from app.modules.system import HealthReport, SettingsView, StatusReport
from app.platform.i18n import Translator

type Renderer = Callable[[Any, Translator], list[str]]


def render_settings(view: SettingsView, t: Translator) -> list[str]:
    """`set`: one line per setting, with the source where it is not the default.

    Args:
        view: The result of `set`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    width = max((len(entry.key) for entry in view.entries), default=0)
    lines = []
    for entry in view.entries:
        line = f"{entry.key.ljust(width)}  {entry.value}"
        if entry.source is not Source.DEFAULT:
            line += "  " + t.text(f"settings.source.{entry.source}", default=entry.default)
        lines.append(line)
    if view.changed:
        lines.append(t.text("settings.saved"))
    return lines


def render_health(report: HealthReport, t: Translator) -> list[str]:
    """`health`: one short line (CLI-04).

    Args:
        report: The result of `health`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if report.healthy:
        return [t.text("health.healthy")]
    return [t.text("health.unhealthy", checks=", ".join(report.failed))]


def render_status(report: StatusReport, t: Translator) -> list[str]:
    """`status`: the overview.

    Args:
        report: The result of `status`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    lines = [
        f"{report.program} {report.version}",
        t.text("status.platform", python=report.python, architecture=report.architecture),
        t.text("status.language", language=report.language),
        t.text("status.log_files_on" if report.log_files else "status.log_files_off"),
    ]
    for volume in report.volumes:
        free = "?" if volume.free_bytes is None else units.size_text(volume.free_bytes)
        state = t.text("status.writable" if volume.writable else "status.not_writable")
        lines.append(
            t.text("status.volume", name=volume.name, path=volume.path, free=free, state=state)
        )
    if report.same_device:
        lines.append(t.text("status.same_device"))
    return lines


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


# aquarium:end block example


RENDERERS: dict[str, Renderer] = {
    "set": render_settings,
    "health": render_health,
    "status": render_status,
    "backup": render_backup,  # aquarium:block backup
    "dir_backup": render_backup_list,  # aquarium:block backup
    "verify": render_verify,  # aquarium:block backup
    "restore": render_restore,  # aquarium:block backup
    "dump": render_dump,  # aquarium:block user-db
    "dir_job": render_job_list,  # aquarium:block jobs
    "type_job": render_job,  # aquarium:block jobs
    "stop_job": render_stop,  # aquarium:block jobs
    "resume_job": render_job_report,  # aquarium:block jobs
    "retry_job": render_job_report,  # aquarium:block jobs
    "undo_job": render_undo,  # aquarium:block data-protection
    "dir_file": render_file_list,  # aquarium:block example
    "type_file": render_file,  # aquarium:block example
    "run_checksum": render_job_report,  # aquarium:block example
    "edit_password": render_password,  # aquarium:block web-flask
}


# aquarium:begin block example
def _file_line(entry: FileEntry) -> str:
    name = entry.path.name + ("/" if entry.folder else "")
    return f"{units.time_text(entry.modified)}  {units.size_text(entry.size):>10}  {name}"


# aquarium:end block example
