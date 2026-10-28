"""What the settings and the status page show (UI-13).

The frameworks render these values with their own templates; the values come from the use cases
of the wired program, the same ones the CLI calls (CLI-01).
"""

import typing
from dataclasses import dataclass
from typing import Literal

from app.catalog.schema import from_json
from app.entrypoints.web.site import LIVE_SETTINGS, SHOWN_EVENTS, Site
from app.entrypoints.web.theme import contrasts
from app.kernel.requester import Requester
from app.kernel.settings import Source
from app.modules.backup import BackupList
from app.modules.jobs import JobList, JobReport, JobState, JobSummary
from app.modules.system import SettingEntry, SettingsView, StatusReport
from app.platform.config import setting_keys
from app.platform.event_table import StoredEvent
from app.platform.files import parse_json


@dataclass(frozen=True, slots=True)
class SettingField:
    """One changeable setting as the settings page shows it.

    Attributes:
        entry: Key, value in effect, default and source.
        choices: The allowed values, for a list to choose from; empty for free text.
        fixed: An environment variable sets it, so a stored value has no effect (FMT-11).
        live: The interface applies a change at once; others need a restart.
    """

    entry: SettingEntry
    choices: tuple[str, ...]
    fixed: bool
    live: bool


def setting_fields(web: Site) -> list[SettingField]:
    """The changeable settings, as `set` lists them."""
    return [_field(entry) for entry in web.call(SettingsView, "set").entries]


def change_setting(web: Site, key: str, value: str | None, *, requester: Requester) -> str:
    """Stores a value, or goes back to the default with `None`, like `set`; returns the message.

    Raises:
        AppError: The key or the value is refused; the page shows the message.
    """
    web.call(SettingsView, "set", key, value, reset=value is None, requester=requester)
    message = web.translator.text("web.settings.saved", key=key)
    if key not in LIVE_SETTINGS:
        message += " " + web.translator.text("web.settings.restart")
    return message


def _field(entry: SettingEntry) -> SettingField:
    hint = setting_keys()[entry.key]
    choices: tuple[str, ...] = ()
    if typing.get_origin(hint) is Literal:
        choices = tuple(str(choice) for choice in typing.get_args(hint))
    elif hint is bool:
        choices = ("true", "false")
    return SettingField(
        entry,
        choices,
        fixed=entry.source in {Source.ENVIRONMENT, Source.ARGUMENT},
        live=entry.key in LIVE_SETTINGS,
    )


# How long browsers keep theme.css; it changes only with ui.json, which needs a restart.
THEME_MAX_AGE = 3600


def styleguide_page(web: Site) -> dict[str, object]:
    """The values of the style guide (UI-12): every token, and the contrast of the checked pairs."""
    theme = web.theme
    return {
        "tokens": [(name, value, theme.dark.get(name)) for name, value in theme.tokens.items()],
        "colors": theme.colors,
        "contrasts": contrasts(theme),
    }


def status_page(web: Site) -> dict[str, object]:
    """The values of the status page: system, jobs, the last backup, recent events."""
    page: dict[str, object] = {"status": web.call(StatusReport, "status"), "events": _events(web)}
    page["jobs"] = jobs_view(web)
    page["backups"] = web.call(BackupList, "dir_backup", limit=1)
    return page


def _events(web: Site) -> list[StoredEvent]:
    return web.events.latest(SHOWN_EVENTS)


@dataclass(frozen=True, slots=True)
class JobsView:
    """The jobs of the status page: waiting and running ones, interrupted ones with a question.

    Attributes:
        running: Jobs waiting in the queue or running now (DAT-10).
        interrupted: Jobs whose process ended without finishing them.
    """

    running: tuple[JobSummary, ...]
    interrupted: tuple[JobSummary, ...]

    @property
    def active(self) -> bool:
        """Whether the page should ask again for progress."""
        return bool(self.running)


def jobs_view(web: Site) -> JobsView:
    """The jobs section of the status page; htmx polls it while jobs run (UI-02)."""
    queued = web.call(JobList, "dir_job", "queued", reverse=True).jobs
    running = web.call(JobList, "dir_job", "running").jobs
    interrupted = web.call(JobList, "dir_job", "interrupted").jobs
    return JobsView(running + queued, interrupted)


def resume_job(web: Site, job: int, *, requester: Requester) -> tuple[str, bool]:
    """Puts an interrupted job back into the queue, like `resume job` (DAT-10).

    Returns:
        The message and whether it was queued; `False` when the job is not interrupted.

    Raises:
        AppError: The job does not exist, runs already, or the program lost its task.
    """
    if web.call(JobReport, "resume_job", job, dry_run=True).state != "interrupted":
        return web.translator.text("web.jobs.not_interrupted", job=job), False
    web.submit("resume_job", job=job, requester=requester)
    return web.translator.text("web.jobs.resumed", job=job), True


def stop_job(web: Site, job: int, *, requester: Requester) -> str:
    """Asks a running job to stop, like `stop job` (DAT-10); returns the message.

    Raises:
        AppError: The job does not exist or does not run.
    """
    summary = web.call(JobSummary, "stop_job", job, requester=requester)
    return web.translator.text(f"jobs.stop.{summary.state}", job=job)


# The backup page shows the newest job of these commands: one operation at a time.
BACKUP_COMMANDS = ("backup", "verify", "restore")
# How many of the newest jobs the backup page looks through for it.
_BACKUP_LOOK = 50


@dataclass(frozen=True, slots=True)
class Outcome:
    """How the last backup operation ended.

    Attributes:
        kind: `backup`, `verify` or `restore`.
        result: The command's result, `None` after an error.
        error: The message of the error, with its error ID if it has one.
    """

    kind: str
    result: object = None
    error: str | None = None


def backup_page(web: Site) -> dict[str, object]:
    """The values of the backup page (BAK-01): the backups and the last operation's state."""
    running, outcome = _last_operation(web)
    return {"backups": web.call(BackupList, "dir_backup"), "running": running, "outcome": outcome}


def _last_operation(web: Site) -> tuple[str | None, Outcome | None]:
    jobs = web.call(JobList, "dir_job", limit=_BACKUP_LOOK).jobs
    last = next((job for job in jobs if job.command in BACKUP_COMMANDS), None)
    queue = web.app.queue
    if last is None or queue is None:
        return None, None
    if last.state in {JobState.QUEUED, JobState.RUNNING}:
        return last.command, None
    found = queue.store.get(last.id)
    if found is None:
        return None, None
    if found.error is not None:
        text = web.translator.text(f"error.{found.error.key}", **found.error.params)
        if found.error.error_id is not None:
            text += f" ({web.translator.text('error.id', error_id=found.error.error_id)})"
        return None, Outcome(last.command, error=text)
    result_type = web.app.command_by_key(last.command).result
    if found.result is None or result_type is None:
        return None, None
    return None, Outcome(last.command, result=from_json(result_type, parse_json(found.result)))


def start_backup_operation(
    web: Site, action: str, *arguments: str, requester: Requester
) -> str | None:
    """Queues `backup`, `verify <name>` or `restore <name>` (DAT-10).

    Args:
        web: The site.
        action: `backup`, `verify` or `restore`.
        *arguments: The backup's name for `verify` and `restore`.
        requester: The signed-in account, for the audit log (LOG-14).

    Returns:
        The message if another operation waits or runs, `None` once it is queued.

    Raises:
        AppError: The job could not be queued.
    """
    running, _ = _last_operation(web)
    if running is not None:
        return web.translator.text("web.backup.busy")
    if arguments:
        web.submit(action, requester=requester, name=arguments[0])
    else:
        web.submit(action, requester=requester)
    return None
