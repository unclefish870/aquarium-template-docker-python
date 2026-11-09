"""Human output of each command's result; labels and phrases come from i18n (UI-15).

Every command that is no session has one renderer here; a structural test checks that none is
missing.
"""

from collections.abc import Callable
from typing import Any

from app.entrypoints.cli import units
from app.entrypoints.cli.render_accounts import render_account, render_account_list
from app.entrypoints.cli.render_backup import (
    render_backup,
    render_backup_list,
    render_restore,
    render_verify,
)
from app.entrypoints.cli.render_data import render_dump
from app.entrypoints.cli.render_external_db import (  # aquarium:block external-db
    render_migrate_external,  # aquarium:block external-db
)  # aquarium:block external-db
from app.entrypoints.cli.render_jobs import (
    render_job,
    render_job_list,
    render_job_report,
    render_stop,
)
from app.entrypoints.cli.render_protection import render_undo  # aquarium:block data-protection
from app.entrypoints.cli.render_records import render_audit_list, render_metric_list
from app.entrypoints.cli.render_schedules import render_schedule, render_schedule_list

# aquarium:begin block two-factor
from app.entrypoints.cli.render_two_factor import render_two_factor, render_two_factor_setup

# aquarium:end block two-factor
from app.kernel.settings import Source

# aquarium:begin block example
from app.modules.example import (
    ChecksumRun,  # aquarium:block example-db
    ChecksumRunList,  # aquarium:block example-db
    Exclusion,
    ExclusionList,
    ExclusionReport,
    FileEntry,
    FileList,
)

# aquarium:end block example
from app.modules.system import (
    ConnectionStatus,
    HealthReport,
    LastDay,
    ServerStatus,
    SettingsExport,
    SettingsImport,
    SettingsView,
    StatusReport,
)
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


def render_export(report: SettingsExport, t: Translator) -> list[str]:
    """`export setting`: the document and how many values it holds, and whether it waits."""
    key = "settings.exported" if report.written else "settings.export_planned"
    lines = [t.text(key, values=report.values, file=report.file)]
    if report.waiting:
        lines.append(t.text("settings.export_waiting"))
    return lines


def render_import(report: SettingsImport, t: Translator) -> list[str]:
    """`import setting`: how many values apply, every change, then every value left out and why."""
    key = "settings.imported" if report.changed else "settings.import_planned"
    lines = [t.text(key, values=report.values, file=report.file)]
    for change in report.changes:
        value = change.value
        whom = " ".join(part for part in (value.scope, value.subject) if part)
        lines.append(
            "  "
            + t.text(
                "settings.change", whom=whom, key=value.key, before=change.before, after=value.value
            )
        )
    for skipped in report.skipped:
        value = skipped.value
        whom = " ".join(part for part in (value.scope, value.subject) if part)
        lines.append(
            "  " + t.text("settings.skipped", whom=whom, key=value.key, reason=skipped.reason)
        )
    return lines


def render_health(report: HealthReport, t: Translator) -> list[str]:
    """`health`: one short line (CLI-04).

    Args:
        report: The result of `health`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    lines = (
        [t.text("health.healthy")]
        if report.healthy
        else [t.text("health.unhealthy", checks=", ".join(report.failed))]
    )
    if report.unreachable:
        lines.append(t.text("health.unreachable", areas=", ".join(report.unreachable)))
    return lines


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
    if report.waiting_backups:
        lines.append(t.text("status.backups_waiting", count=report.waiting_backups))
    if report.backup_key is None:
        lines.append(t.text("status.backup_key_unreadable"))
    else:
        lines.append(t.text("status.backup_key", fingerprint=report.backup_key))
    if report.data:
        parts = ", ".join(f"{part.name} {units.size_text(part.size)}" for part in report.data)
        total = units.size_text(sum(part.size for part in report.data))
        lines.append(t.text("status.data", total=total, parts=parts))
    lines += [_connection_line(connection, t) for connection in report.connections]
    return [*lines, *_server_lines(report.server, t), *_last_day_lines(report.last_day, t)]


def _connection_line(connection: ConnectionStatus, t: Translator) -> str:
    """One connection to a service outside the program: not set up, reachable or not."""
    name = t.text(f"status.connection_name.{connection.name}")
    if not connection.configured:
        return t.text("status.connection_none", name=name)
    if not connection.reachable or connection.seconds is None:
        return t.text("status.connection_unreachable", name=name, target=connection.target)
    milliseconds = round(connection.seconds * 1000)
    line = t.text("status.connection", name=name, target=connection.target, ms=milliseconds)
    if connection.migrations not in {None, "current"}:
        line += "; " + t.text(f"status.migrations.{connection.migrations}")
    return line


def _last_day_lines(day: LastDay, t: Translator) -> list[str]:
    """The last 24 hours in two lines; the status page draws them as charts (UI-13)."""
    if day.minutes:
        memory = "?" if day.memory_peak is None else f"{day.memory_peak:.1f} %"
        line = t.text(
            "status.last_day",
            minutes=day.minutes,
            memory=memory,
            stage="?" if day.stage_peak is None else day.stage_peak,
            jobs=day.jobs_peak,
            requests=day.requests,
        )
    else:
        line = t.text("status.last_day_none")
    jobs = t.text(
        "status.jobs_day",
        finished=sum(hour.finished for hour in day.jobs),
        failed=sum(hour.failed for hour in day.jobs),
        stopped=sum(hour.stopped for hour in day.jobs),
    )
    return [line, jobs]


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


RENDERERS: dict[str, Renderer] = {
    "set": render_settings,
    "export_setting": render_export,
    "import_setting": render_import,
    "health": render_health,
    "status": render_status,
    "dir_audit": render_audit_list,
    "dir_metric": render_metric_list,
    "backup": render_backup,
    "dir_backup": render_backup_list,
    "verify": render_verify,
    "restore": render_restore,
    "dump": render_dump,
    "migrate_external": render_migrate_external,  # aquarium:block external-db
    "dir_job": render_job_list,
    "type_job": render_job,
    "stop_job": render_stop,
    "resume_job": render_job_report,
    "retry_job": render_job_report,
    "undo_job": render_undo,  # aquarium:block data-protection
    "dir_file": render_file_list,  # aquarium:block example
    "type_file": render_file,  # aquarium:block example
    "run_checksum": render_job_report,  # aquarium:block example
    "dir_exclusion": render_exclusion_list,  # aquarium:block example
    "new_exclusion": render_exclusion,  # aquarium:block example
    "del_exclusion": render_exclusion,  # aquarium:block example
    "dir_checksum-run": render_checksum_run_list,  # aquarium:block example-db
    "dir_user": render_account_list,
    "new_user": lambda report, t: render_account(report, t, "created"),
    "edit_password": lambda report, t: render_account(report, t, "password"),
    "del_user": lambda report, t: render_account(report, t, "deleted"),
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


def _exclusion_line(exclusion: Exclusion, width: int, t: Translator) -> str:
    owner = exclusion.owner or t.text("example.exclusion.terminal")
    made = t.text("example.exclusion.made", owner=owner, time=units.time_text(exclusion.created))
    return f"{exclusion.name.ljust(width)}  {exclusion.pattern}  {made}"


# aquarium:end block example
