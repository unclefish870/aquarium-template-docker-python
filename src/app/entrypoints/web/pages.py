"""What the settings and the status page show, the same in Flask and Django (UI-13).

The frameworks render these values with their own templates; the values come from the use cases
of the wired program, the same ones the CLI calls (CLI-01).
"""

import typing
from dataclasses import dataclass
from typing import Literal

from app.entrypoints.web.site import LIVE_SETTINGS, Site
from app.entrypoints.web.theme import contrasts
from app.kernel.settings import Source
from app.modules.backup import BackupList  # aquarium:block backup
from app.modules.jobs import JobList, JobReport, JobSummary  # aquarium:block jobs
from app.modules.system import SettingEntry, SettingsView, StatusReport
from app.platform.config import setting_keys
from app.platform.log import LogEntry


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


def change_setting(web: Site, key: str, value: str | None) -> str:
    """Stores a value, or goes back to the default with `None`, like `set`; returns the message.

    Raises:
        AppError: The key or the value is refused; the page shows the message.
    """
    view = web.call(SettingsView, "set", key, value, reset=value is None)
    if key == "ui.language":
        web.use_language(view.entries[0].value)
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
    page["jobs"] = jobs_view(web)  # aquarium:block jobs
    page["backups"] = web.call(BackupList, "dir_backup", limit=1)  # aquarium:block backup
    return page


def _events(web: Site) -> list[LogEntry]:
    return list(reversed(web.recent.entries()))


# aquarium:begin block jobs
@dataclass(frozen=True, slots=True)
class JobsView:
    """The jobs of the status page: running ones with progress, interrupted ones with a question.

    Attributes:
        running: Jobs running now, in this or another container.
        interrupted: Jobs whose process ended without finishing them (DAT-10).
        starting: Job numbers this interface resumes, before their state says so.
    """

    running: tuple[JobSummary, ...]
    interrupted: tuple[JobSummary, ...]
    starting: tuple[int, ...]

    @property
    def active(self) -> bool:
        """Whether the page should ask again for progress."""
        return bool(self.running or self.starting)


def jobs_view(web: Site) -> JobsView:
    """The jobs section of the status page; htmx polls it while jobs run (UI-02)."""
    running = web.call(JobList, "dir_job", "running").jobs
    interrupted = web.call(JobList, "dir_job", "interrupted").jobs
    starting = tuple(
        job.id for job in interrupted if web.background.running(f"job-{job.id}") is not None
    )
    return JobsView(running, interrupted, starting)


def resume_job(web: Site, job: int) -> tuple[str, bool]:
    """Continues an interrupted job in the background, like `resume job` (DAT-10).

    The job is checked first, so that an error such as an unknown job reaches the page; what
    happens while it runs reaches the log and the status page.

    Returns:
        The message and whether it started; `False` while the job is being continued already or
        is not interrupted.

    Raises:
        AppError: The job does not exist, or the program lost its task.
    """
    actions = web.app.actions
    if web.call(JobReport, "resume_job", job, dry_run=True).state != "interrupted":
        return web.translator.text("web.jobs.not_interrupted", job=job), False
    started = web.background.start(
        f"job-{job}",
        "resume",
        lambda: actions["resume_job"](job),
        stop=lambda: actions["stop_job"](job),
        keep=False,
    )
    key = "web.jobs.resumed" if started else "web.jobs.busy"
    return web.translator.text(key, job=job), started


def stop_job(web: Site, job: int) -> str:
    """Asks a running job to stop, like `stop job` (DAT-10); returns the message.

    Raises:
        AppError: The job does not exist or does not run.
    """
    summary = web.call(JobSummary, "stop_job", job)
    return web.translator.text(f"jobs.stop.{summary.state}", job=job)


# aquarium:end block jobs
# aquarium:begin block backup
# One backup operation at a time: a backup, a verification or a restore.
BACKUP_SLOT = "backup"


def backup_page(web: Site) -> dict[str, object]:
    """The values of the backup page (BAK-01): the backups and the state of the last operation."""
    return {
        "backups": web.call(BackupList, "dir_backup"),
        "running": web.background.running(BACKUP_SLOT),
        "outcome": web.background.outcome(BACKUP_SLOT),
    }


def start_backup_operation(web: Site, action: str, *arguments: str) -> str | None:
    """Starts `backup`, `verify <name>` or `restore <name>` in the background (UI-02).

    Args:
        web: The site.
        action: `backup`, `verify` or `restore`.
        *arguments: The backup's name for `verify` and `restore`.

    Returns:
        The message if another operation runs, `None` once it started.
    """
    use_case = web.app.actions[action]
    if web.background.start(BACKUP_SLOT, action, lambda: use_case(*arguments)):
        return None
    return web.translator.text("web.backup.busy")


# aquarium:end block backup
