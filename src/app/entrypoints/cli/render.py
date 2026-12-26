"""Human output of each command's result; labels and phrases come from i18n (UI-15).

Every command that is no session has one renderer here; a structural test checks that none is
missing.
"""

from collections.abc import Callable
from dataclasses import dataclass

# Any (QUA-02): a renderer takes the result of any command.
from typing import Any

from app.catalog.commands import COMMANDS
from app.entrypoints.cli import units

# aquarium:begin block external-access
from app.entrypoints.cli.render_accesses import render_access, render_access_list

# aquarium:end block external-access
from app.entrypoints.cli.render_accounts import (
    render_account,
    render_account_list,
    render_role,
    render_role_list,
)
from app.entrypoints.cli.render_backup import (
    render_backup,
    render_backup_list,
    render_restore,
    render_verify,
)
from app.entrypoints.cli.render_connections import (
    render_connection,
    render_connection_check,
    render_connection_list,
    render_webhook,
    render_webhook_details,
    render_webhook_list,
)
from app.entrypoints.cli.render_dashboard import render_layout  # aquarium:block dashboard
from app.entrypoints.cli.render_data import counted, render_list_export
from app.entrypoints.cli.render_events import render_error, render_event_list
from app.entrypoints.cli.render_external_db import (  # aquarium:block external-db
    render_migrate_external,  # aquarium:block external-db
)  # aquarium:block external-db
from app.entrypoints.cli.render_jobs import (
    render_approved,
    render_job,
    render_job_list,
    render_job_report,
    render_rejected,
    render_stop,
)
from app.entrypoints.cli.render_project import PROJECT_FOOTERS, PROJECT_RENDERERS, PROJECT_WARNINGS
from app.entrypoints.cli.render_protection import render_undo
from app.entrypoints.cli.render_records import render_audit_list, render_metric_list
from app.entrypoints.cli.render_schedules import render_schedule, render_schedule_list

# aquarium:begin block two-factor
from app.entrypoints.cli.render_two_factor import render_two_factor, render_two_factor_setup

# aquarium:end block two-factor
# aquarium:begin block user-secrets
from app.entrypoints.cli.render_user_secrets import render_user_secret, render_user_secret_list

# aquarium:end block user-secrets
from app.entrypoints.cli.styled import FAIL_MARK, NO_MARK, OK_MARK, Role, Styled
from app.kernel.databases import DatabaseCapabilities
from app.kernel.files import Reach, StorageCapabilities
from app.kernel.settings import Source
from app.modules.system import (
    ConnectionStatus,
    HealthReport,
    LastDay,
    PreferencesExport,
    ServerStatus,
    SettingsExport,
    SettingsImport,
    SettingsView,
    StatusReport,
    ToolEntry,
    ToolState,
    VolumeStatus,
)
from app.platform.capacity import quota_cores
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


def render_preferences(report: PreferencesExport, t: Translator) -> list[str]:
    """`export preference`: whose preferences and how many; the file itself goes to stdout."""
    if report.file is None:
        lines = [
            t.text(
                "settings.preferences_export_planned", values=report.values, account=report.account
            )
        ]
    else:
        lines = [
            t.text(
                "settings.preferences_exported",
                values=report.values,
                account=report.account,
                file=report.file,
            )
        ]
    return lines + ["  " + t.text("settings.document", kind=kind) for kind in report.documents]


def render_import(report: SettingsImport, t: Translator) -> list[str]:
    """`import setting` and `import preference`: the values that apply, the changes, the rest."""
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
    return lines + ["  " + t.text("settings.document", kind=kind) for kind in report.documents]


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
    """`status`: the overview, with the parts that can be up or down as marked rows (CLI-12).

    Args:
        report: The result of `status`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    lines: list[str] = [
        f"{report.program} {report.version}",
        t.text("status.platform", python=report.python, architecture=report.architecture),
        t.text("status.language", language=report.language),
        t.text("status.log_files_on" if report.log_files else "status.log_files_off"),
    ]
    lines += _row_lines(
        [
            *(_volume_row(volume, t) for volume in report.volumes),
            *(_connection_row(c, t) for c in report.connections if c.configured),
            _web_row(report.server, t),
            *(_tool_row(tool, t) for tool in report.tools),
        ]
    )
    if report.same_device:
        lines.append(t.text("status.same_device"))
    if report.waiting_backups:
        lines.append(t.text("status.backups_waiting", count=report.waiting_backups))
    lines += [
        t.text("status.cleanup_due", user=due.user, cleanups=", ".join(due.cleanups))
        if due.user is not None
        else t.text("status.cleanup_due_anonymous", cleanups=", ".join(due.cleanups))
        for due in report.cleanups_due
    ]
    if report.backup_key is None:
        lines.append(t.text("status.backup_key_unreadable"))
    else:
        lines.append(t.text("status.backup_key", fingerprint=report.backup_key))
    if report.data:
        parts = ", ".join(f"{part.name} {units.size_text(part.size)}" for part in report.data)
        total = units.size_text(sum(part.size for part in report.data))
        lines.append(t.text("status.data", total=total, parts=parts))
    lines += [
        t.text("status.connection_none", name=_connection_label(c, t))
        for c in report.connections
        if not c.configured
    ]
    lines += _system_lines(report, t)
    return [*lines, *_server_lines(report.server, t), *_last_day_lines(report.last_day, t)]


@dataclass(frozen=True, slots=True)
class _Row:
    """A part of the program that is up or down: what it is, its state word and the details.

    Attributes:
        healthy: `True` for a part that works, `False` for one that does not, `None` for one that
            is off by design, such as the web interface while `serve` does not run.
    """

    name: str
    state: str
    detail: str
    healthy: bool | None


def _row_lines(rows: list[_Row]) -> list[str]:
    """The rows as columns: mark (flair), name, state word in its meaning color, details."""
    if not rows:
        return []
    name_width = max(len(row.name) for row in rows)
    state_width = max(len(row.state) for row in rows)
    marks: dict[bool | None, tuple[Role, str]] = {
        True: ("mark_ok", OK_MARK),
        False: ("mark_fail", FAIL_MARK),
        None: ("mark_none", NO_MARK),
    }
    roles: dict[bool | None, Role] = {True: "ok", False: "error", None: "dim"}
    return [
        Styled(
            marks[row.healthy],
            row.name.ljust(name_width),
            "  ",
            (roles[row.healthy], row.state.ljust(state_width)),
            f"  {row.detail}",
        )
        for row in rows
    ]


def _volume_row(volume: VolumeStatus, t: Translator) -> _Row:
    detail = _volume_detail(volume, t)
    if volume.files is not None:
        detail = f"{detail} · {_files_text(volume.files, t)}"
    state = t.text("status.state.ready" if volume.writable else "status.state.not_ready")
    return _Row(t.text("status.row.volume", name=volume.name), state, detail, volume.writable)


def _volume_detail(volume: VolumeStatus, t: Translator) -> str:
    """Where a volume is, how much is free and whether the program writes there."""
    if volume.files is not None and volume.files.reach is Reach.REMOTE:
        if volume.free_bytes is None:  # its server does not answer now
            return t.text("status.detail.volume_unreachable", path=volume.path)
        if not volume.files.free_space:
            return t.text("status.detail.volume_free_unknown", path=volume.path)
    if volume.free_bytes is None:  # a missing folder has no free space to show
        return t.text("status.detail.volume_missing", path=volume.path)
    return t.text(
        "status.detail.volume" if volume.writable else "status.detail.volume_read_only",
        path=volume.path,
        free=units.size_text(volume.free_bytes),
    )


_REACH = {
    Reach.LOCAL: "status.files.local",
    Reach.SHARE: "status.files.share",
    Reach.REMOTE: "status.files.remote",
}


def _files_text(files: StorageCapabilities, t: Translator) -> str:
    """How the file gateway reaches an area and what it can do there, such as `local folder: …`."""
    held = (
        ("status.files.folders", files.folders),
        ("status.files.atomic_rename", files.atomic_rename),
        ("status.files.server_side_copy", files.server_side_copy),
        ("status.files.range_reads", files.range_reads),
        ("status.files.free_space", files.free_space),
        ("status.files.set_times", files.set_times),
    )
    can = ", ".join(t.text(key) for key, has in held if has)
    return t.text("status.files.can", reach=t.text(_REACH[files.reach]), can=can)


def _web_row(server: ServerStatus, t: Translator) -> _Row:
    name = t.text("status.row.web")
    if not server.running:
        detail = t.text(
            "status.detail.web_stopped", least=server.workers_min, by_cores=server.workers_by_cores
        )
        return _Row(name, t.text("status.state.offline"), detail, None)
    # The threads stay out until they are counted, a moment after the start.
    detail = t.text(
        "status.detail.web_uncounted" if server.threads is None else "status.detail.web",
        workers=server.workers,
        least=server.workers_min,
        by_cores=server.workers_by_cores,
        limit=server.threads_limit,
        threads=server.threads,
    )
    return _Row(name, t.text("status.state.online"), detail, True)


def _tool_row(tool: ToolEntry, t: Translator) -> _Row:
    if tool.version:
        detail = t.text("status.detail.tool", version=tool.version, path=tool.path)
    else:
        detail = t.text("status.detail.tool_unversioned", path=tool.path)
    ready = tool.state is ToolState.OK
    if not ready:
        detail += " \N{MIDDLE DOT} " + t.text(f"status.tool_state.{tool.state.value}")
    state = t.text("status.state.ready" if ready else "status.state.not_ready")
    return _Row(t.text("status.row.tool", name=tool.name), state, detail, ready)


def _system_lines(report: StatusReport, t: Translator) -> list[str]:
    """What the last start recorded of the system (DAT-07); the tools are rows."""
    system = report.system
    if system is None:
        return [t.text("status.system_none")]
    return [
        t.text(
            "status.system",
            django=system.django,
            granian=system.granian,
            base_image=system.base_image or t.text("status.no_base_image"),
        )
    ]


def _connection_label(connection: ConnectionStatus, t: Translator) -> str:
    """The display name of one connection: a named one of a `multiple` need with its need's label.

    The name comes first, as `dir connection` shows it and the commands take it.
    """
    if connection.need is not None and connection.need != connection.name:
        need_key = f"status.connection_name.{connection.need}"
        need_name = t.text(need_key) if t.has(need_key) else connection.need
        return f"{connection.name} ({need_name})"
    key = f"status.connection_name.{connection.name}"
    return t.text(key) if t.has(key) else connection.name


def _connection_row(connection: ConnectionStatus, t: Translator) -> _Row:
    """One connection to a service outside the program that is set up: reachable or not."""
    name = _connection_label(connection, t)
    can = (
        ""
        if connection.capabilities is None
        else " \N{MIDDLE DOT} " + _database_text(connection.capabilities, t)
    )
    if connection.reachable is None:  # its probe is not done yet
        detail = t.text("status.detail.connection_checking", target=connection.target)
        return _Row(name, t.text("status.state.checking"), detail + can, True)
    if not connection.reachable or connection.seconds is None:
        detail = t.text("status.detail.connection_down", target=connection.target)
        return _Row(name, t.text("status.state.offline"), detail + can, False)
    milliseconds = round(connection.seconds * 1000)
    detail = t.text("status.detail.connection", target=connection.target, ms=milliseconds)
    state = "interrupted" if connection.restore_interrupted else connection.migrations
    if state not in {None, "current"}:
        detail += " \N{MIDDLE DOT} " + t.text(f"status.migrations.{state}")
    return _Row(name, t.text("status.state.online"), detail + can, True)


def _database_text(database: DatabaseCapabilities, t: Translator) -> str:
    """The database and what it can do, such as `sqlite: transactional DDL, …`."""
    held = (
        ("status.database.transactional_ddl", database.transactional_ddl),
        ("status.database.migration_lock", database.migration_lock),
        ("status.database.backup", database.backup),
        ("status.database.alter_in_place", database.alter_in_place),
    )
    can = ", ".join(t.text(key) for key, has in held if has)
    return t.text("status.database.can", dialect=database.dialect, can=can)


def _last_day_lines(day: LastDay, t: Translator) -> list[str]:
    """The last 24 hours in two lines; the status page draws them as charts (UI-13).

    A peak nobody measured, such as the memory without a limit, stays out of the line.
    """
    if day.minutes:
        parts = [t.text("status.last_day_minutes", minutes=day.minutes)]
        if day.memory_peak is not None:
            parts.append(t.text("status.last_day_memory", memory=f"{day.memory_peak:.1f}"))
        if day.stage_peak is not None:
            parts.append(t.text("status.last_day_stage", stage=day.stage_peak))
        parts.append(t.text("status.last_day_jobs", jobs=day.jobs_peak))
        parts.append(t.text("status.last_day_requests", requests=day.requests))
        line = t.text("status.last_day", parts=", ".join(parts))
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
    """Cores, memory and the emergency mode (UI-02, CTR-16); the web interface is a row."""
    cores = quota_cores(server.quota)
    quota = (
        t.text("status.no_quota")
        if cores is None
        else t.text("status.quota_cores", cores=units.cores_number(cores))
    )
    lines = [t.text("status.cores", cores=server.cores, quota=quota)]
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
    if server.regulator:
        state = t.text(f"status.regulator_state.{server.regulator}")
        lines.append(t.text("status.regulator", state=state))
        if server.regulator_change and server.regulator_why:
            change = t.text(f"status.regulator_change.{server.regulator_change}")
            why = t.text(f"status.regulator_why.{server.regulator_why}")
            lines.append(t.text("status.regulator_last", change=change, why=why))
    if server.caches_used is not None and server.caches_budget:
        lines.append(
            t.text(
                "status.caches",
                used=units.size_text(server.caches_used),
                budget=units.size_text(server.caches_budget),
            )
        )
    # aquarium:begin part rack-cache
    if server.cache_tmpfs and server.rack_most:
        lines.append(
            t.text(
                "status.cache_ceiling",
                tmpfs=units.size_text(server.cache_tmpfs),
                most=units.size_text(server.rack_most),
            )
        )
    # aquarium:end part rack-cache
    return lines + _operation_lines(server, t)


def _operation_lines(server: ServerStatus, t: Translator) -> list[str]:
    """The caps, the stewards, `/dev/shm`, the caches, the watcher and the others."""
    lines = []
    if server.workers_most is not None:
        # aquarium:begin part worker-limit
        source = "environment" if server.workers_ceiling is not None else "cores"
        # aquarium:end part worker-limit
        # aquarium:without worker-limit source = "cores"
        lines.append(
            t.text(
                "status.workers_most",
                most=server.workers_most,
                source=t.text(f"status.workers_source.{source}"),
            )
        )
    if server.jobs_most is not None:
        source = "environment" if server.jobs_ceiling is not None else "program"
        lines.append(
            t.text(
                "status.jobs_most",
                most=server.jobs_most,
                source=t.text(f"status.jobs_source.{source}"),
            )
        )
    if server.steward_requests is not None:
        lines.append(t.text("status.stewards", web=server.steward_requests))
    if server.mcp_steward_requests is not None:
        lines.append(t.text("status.mcp_steward", mcp=server.mcp_steward_requests))
    if server.shm_size is not None and server.shm_used is not None:
        lines.append(
            t.text(
                "status.shm",
                used=units.size_text(server.shm_used),
                size=units.size_text(server.shm_size),
            )
        )
    # aquarium:begin part rack-cache
    if server.cache_rack is not None:
        used = units.size_text(server.cache_rack)
        if server.cache_entries is None:  # while they cannot be counted
            lines.append(t.text("status.rack_cache_uncounted", used=used))
        else:
            lines.append(t.text("status.rack_cache", used=used, entries=server.cache_entries))
    # aquarium:end part rack-cache
    # aquarium:begin variant reef
    if server.scribe_queue is not None:
        lines.append(
            t.text("status.scribe", queue=server.scribe_queue, failed=server.scribe_failed or 0)
        )
    # aquarium:end variant reef
    if server.watched is not None:
        lines.append(
            t.text(
                "status.watcher",
                watched=server.watched,
                crashes=server.crashes or 0,
                freezes=server.freezes or 0,
            )
        )
    return lines


def _backup_footer(backups: Any, t: Translator) -> str | None:
    if not backups.backups:
        return None
    size = units.size_text(sum(info.size for info in backups.backups))
    return t.text("footer.backups", count=len(backups.backups), size=size)


# What a question is about to do, with the number from the preview: `17 file(s) will be changed!`.
# Returns the text key and the count, `None` where the preview counts nothing.
WARNINGS: dict[str, Callable[[Any], tuple[str, int]]] = {
    "restore": lambda preview: ("warning.restore", len(preview.replaced)),
    "undo_job": lambda preview: ("warning.undo_job", len(preview.restored) + len(preview.removed)),
    "import_setting": lambda preview: ("warning.import", preview.values),
    "import_preference": lambda preview: ("warning.import", preview.values),
    **PROJECT_WARNINGS,
}


RENDERERS: dict[str, Renderer] = {
    "set": render_settings,
    "export_setting": render_export,
    "import_setting": render_import,
    "export_preference": render_preferences,
    "import_preference": render_import,
    "type_layout": render_layout,  # aquarium:block dashboard
    "edit_layout": render_layout,  # aquarium:block dashboard
    "del_layout": render_layout,  # aquarium:block dashboard
    "health": render_health,
    "status": render_status,
    "dir_audit": render_audit_list,
    "dir_metric": render_metric_list,
    "dir_event": render_event_list,
    "type_error": render_error,
    "backup": render_backup,
    "dir_backup": render_backup_list,
    "verify": render_verify,
    "restore": render_restore,
    "migrate_external": render_migrate_external,  # aquarium:block external-db
    "dir_job": render_job_list,
    "type_job": render_job,
    "stop_job": render_stop,
    "cont_job": render_job_report,
    "retry_job": render_job_report,
    "approve_job": render_approved,
    "reject_job": render_rejected,
    "undo_job": render_undo,
    "dir_user": render_account_list,
    "new_user": lambda report, t: render_account(report, t, "created"),
    "edit_password": lambda report, t: render_account(report, t, "password"),
    "del_user": lambda report, t: render_account(report, t, "deleted"),
    "edit_user": lambda report, t: render_account(report, t, "role_changed"),
    "dir_role": render_role_list,
    "type_role": render_role,
    "new_role": lambda report, t: render_role(report, t, "created"),
    "edit_role": lambda report, t: render_role(report, t, "changed"),
    "ren_role": lambda report, t: render_role(report, t, "renamed"),
    "del_role": lambda report, t: render_role(report, t, "deleted"),
    "new_two-factor": render_two_factor_setup,  # aquarium:block two-factor
    "edit_two-factor": render_two_factor,  # aquarium:block two-factor
    "del_two-factor": render_two_factor,  # aquarium:block two-factor
    # aquarium:begin block external-access
    "dir_access": render_access_list,
    "new_access": lambda report, t: render_access(report, t, "created"),
    "del_access": lambda report, t: render_access(report, t, "deleted"),
    # aquarium:end block external-access
    # aquarium:begin block user-secrets
    "dir_user-secret": render_user_secret_list,
    "edit_user-secret": lambda report, t: render_user_secret(report, t, "stored"),
    "del_user-secret": lambda report, t: render_user_secret(report, t, "removed"),
    # aquarium:end block user-secrets
    "dir_connection": render_connection_list,
    "type_connection": render_connection_check,
    "new_connection": lambda report, t: render_connection(report, t, "created"),
    "edit_connection": lambda report, t: render_connection(report, t, "changed"),
    "edit_connection-secret": lambda report, t: render_connection(report, t, "secret_set"),
    "del_connection": lambda report, t: render_connection(report, t, "deleted"),
    "dir_webhook": render_webhook_list,
    "type_webhook": render_webhook_details,
    "new_webhook": lambda report, t: render_webhook(report, t, "created"),
    "del_webhook": lambda report, t: render_webhook(report, t, "deleted"),
    "run_webhook": lambda report, t: render_webhook(report, t, "tested"),
    "dir_schedule": render_schedule_list,
    "new_schedule": lambda report, t: render_schedule(report, t, "created"),
    "edit_schedule": lambda report, t: render_schedule(report, t, "changed"),
    "hold_schedule": lambda report, t: render_schedule(report, t, "held"),
    "unhold_schedule": lambda report, t: render_schedule(report, t, "unheld"),
    "del_schedule": lambda report, t: render_schedule(report, t, "deleted"),
    "run_schedule": lambda report, t: render_schedule(report, t, "queued"),
    # Every `export <object>`, one for each list.
    **{command.key: render_list_export for command in COMMANDS if command.exports},
    **PROJECT_RENDERERS,
}


# The line below a `dir` list on stderr, in the Aquarium tone (CLI-12); a person at a terminal
# sees it, a pipe and `-q` do not.
FOOTERS: dict[str, Callable[[Any, Translator], str | None]] = {
    "dir_job": counted("footer.jobs", "jobs"),
    "dir_audit": counted("footer.audit", "entries"),
    "dir_metric": counted("footer.metrics", "series"),
    "dir_event": counted("footer.events", "events"),
    "dir_backup": _backup_footer,
    "dir_user": counted("footer.users", "accounts"),
    "dir_role": counted("footer.roles", "roles"),
    "dir_schedule": counted("footer.schedules", "schedules"),
    **PROJECT_FOOTERS,
}
