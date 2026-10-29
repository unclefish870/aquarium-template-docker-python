"""Human output of each command's result; labels and phrases come from i18n (UI-15).

Every command that is no session has one renderer here; a structural test checks that none is
missing.
"""

from collections.abc import Callable
from typing import Any

from app.entrypoints.cli import units
from app.entrypoints.cli.render_accounts import (
    render_account,
    render_account_list,
    render_preferences,
)
from app.entrypoints.cli.render_backup import (
    render_backup,
    render_backup_list,
    render_restore,
    render_verify,
)
from app.entrypoints.cli.render_data import render_dump
from app.entrypoints.cli.render_jobs import (
    render_job,
    render_job_list,
    render_job_report,
    render_stop,
)
from app.entrypoints.cli.render_protection import render_undo  # aquarium:block data-protection
from app.entrypoints.cli.render_schedules import render_schedule, render_schedule_list

# aquarium:begin block two-factor
from app.entrypoints.cli.render_two_factor import render_two_factor, render_two_factor_setup

# aquarium:end block two-factor
from app.kernel.settings import Source
from app.modules.example import FileEntry, FileList  # aquarium:block example
from app.modules.system import HealthReport, ServerStatus, SettingsView, StatusReport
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
    if report.data:
        parts = ", ".join(f"{part.name} {units.size_text(part.size)}" for part in report.data)
        total = units.size_text(sum(part.size for part in report.data))
        lines.append(t.text("status.data", total=total, parts=parts))
    return [*lines, *_server_lines(report.server, t)]


def _server_lines(server: ServerStatus, t: Translator) -> list[str]:
    """Cores, web workers, threads, memory and the emergency mode (UI-02, CTR-16)."""
    quota = server.quota or t.text("status.no_quota")
    lines = [t.text("status.cores", cores=server.cores, quota=quota)]
    if server.running:
        threads = "?" if server.threads is None else server.threads
        lines.append(
            t.text(
                "status.web",
                workers=server.workers,
                by_cores=server.workers_by_cores,
                limit=server.threads_limit,
                threads=threads,
            )
        )
    else:
        lines.append(t.text("status.web_stopped", by_cores=server.workers_by_cores))
    if server.memory_used is not None and server.memory_limit:
        lines.append(
            t.text(
                "status.memory",
                used=units.size_text(server.memory_used),
                limit=units.size_text(server.memory_limit),
                pressure=f"{server.memory_pressure or 0:.1f}",
            )
        )
    if server.stage is not None:
        key = "status.stage_normal" if server.stage == 0 else "status.stage"
        lines.append(t.text(key, stage=server.stage))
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
    "backup": render_backup,
    "dir_backup": render_backup_list,
    "verify": render_verify,
    "restore": render_restore,
    "dump": render_dump,
    "dir_job": render_job_list,
    "type_job": render_job,
    "stop_job": render_stop,
    "resume_job": render_job_report,
    "retry_job": render_job_report,
    "undo_job": render_undo,  # aquarium:block data-protection
    "dir_file": render_file_list,  # aquarium:block example
    "type_file": render_file,  # aquarium:block example
    "run_checksum": render_job_report,  # aquarium:block example
    "dir_user": render_account_list,
    "new_user": lambda report, t: render_account(report, t, "created"),
    "edit_password": lambda report, t: render_account(report, t, "password"),
    "del_user": lambda report, t: render_account(report, t, "deleted"),
    "edit_preference": render_preferences,
    "new_two-factor": render_two_factor_setup,  # aquarium:block two-factor
    "edit_two-factor": render_two_factor,  # aquarium:block two-factor
    "del_two-factor": render_two_factor,  # aquarium:block two-factor
    "dir_schedule": render_schedule_list,
    "new_schedule": lambda report, t: render_schedule(report, t, "created"),
    "edit_schedule": lambda report, t: render_schedule(report, t, "changed"),
    "del_schedule": lambda report, t: render_schedule(report, t, "deleted"),
    "run_schedule": lambda report, t: render_schedule(report, t, "queued"),
}


# aquarium:begin block example
def _file_line(entry: FileEntry) -> str:
    name = entry.path.name + ("/" if entry.folder else "")
    return f"{units.time_text(entry.modified)}  {units.size_text(entry.size):>10}  {name}"


# aquarium:end block example
