"""What bootstrap.py hands to the entry points: the wired program and the terminal it talks to."""

import inspect
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, TextIO
from urllib.parse import urlsplit

from app.catalog.model import Command, Kind
from app.entrypoints.cli.calls import Calls
from app.kernel.changes import Change, ReportsChanges
from app.kernel.errors import AppError
from app.kernel.exit_codes import ExitCode, ExitStatus
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import Settings
from app.platform import once
from app.platform.audit import AuditLog, Unwritten, Way
from app.platform.config_files import MEGABYTE, ConfigFiles
from app.platform.database import DatabaseError
from app.platform.i18n import Translator
from app.platform.log import MASK
from app.platform.routers import CORE, PROGRAM
from app.platform.secrets import SecretsReader
from app.platform.settings_definition import Definition
from app.platform.update import ProgramUpdate

if TYPE_CHECKING:
    from app.entrypoints.jobs import JobQueue


@dataclass(frozen=True, slots=True)
class Terminal:
    """The streams of a CLI or shell session; tests pass their own.

    Attributes:
        no_color: `--no-color` was given when the session started; each line may add it too.
    """

    stdin: TextIO = field(default_factory=lambda: sys.stdin)
    stdout: TextIO = field(default_factory=lambda: sys.stdout)
    stderr: TextIO = field(default_factory=lambda: sys.stderr)
    no_color: bool = False


@dataclass(frozen=True, slots=True)
class StartOptions:
    """The global options the entry point knows before the program is wired.

    Attributes:
        language: `--lang`, if given.
        console_level: The level of the stderr log for this call (LOG-04); `None` for a service
            without `-v` or `-q`, which logs at `log.level`.
        peek_settings: Read the user settings without creating, repairing or migrating them, for
            `--help` and `--version`, which must work even without a writable `/config`.
        prepare_data: Bring the program's data up to date: back up before an update, apply
            pending database migrations (DAT-04). Off for `--help`, `--version` and the
            commands that work on data of any version (`Command.prepares_data`); they read the
            settings without changing them.
        check_volume: Check that the data volume is mounted (CTR-13). Off for `--help`,
            `--version`, `health` and the children of `serve`, which checked it before it started
            them. The config volume and the rack cache are checked by every process but
            `--help` and `--version` (DAT-18).
        job: The job this process runs, in a job process (DAT-10); its own lock does not count
            as a running job, so that a restore can run as one.
        web_worker: The process is one of Granian's web workers: `health` leaves out the request
            to the web, which would ask this very process (CTR-10).
        manage_update: Compare the version with the data's and guard the migrations of an update
            (DAT-04); off for the children of `serve`, which started after it.
        finish_update: Record the new version at the end of the start; off for `serve`, which
            records it once its preparing child has migrated Django's database too.
        django: Set Django up for the core database (DAT-03). Off for `serve` itself
            (PID 1), `--help`, `--version` and `health`, which must stay quick and light.
        external_migrations: Migrate the databases outside /config at the start too, such as the
            external one (DAT-13), and record the tool directory with the system profile
            (DAT-07). Off for the web workers, the worker process and the job processes: `serve`'s
            preparing child or the command that started them did it.
    """

    language: str | None
    console_level: int | None
    peek_settings: bool = False
    prepare_data: bool = True
    check_volume: bool = True
    job: int | None = None
    web_worker: bool = False
    manage_update: bool = True
    finish_update: bool = True
    django: bool = True
    external_migrations: bool = True


type Session = Callable[["Application", Terminal, Sequence[str]], ExitCode]
"""Runs a session command such as `shell` until it ends; the words are those a `REST` argument
hands on (`manage`), the values of its own options in the order of the catalog (`mcp`), empty
for the others."""


@dataclass(frozen=True, slots=True)
class Application:
    """The wired program.

    Attributes:
        program: Name, version and platform.
        paths: The program paths.
        settings: The settings in effect.
        translator: Texts in the language in effect.
        commands: The command catalog.
        actions: The use case of every command that is no session, by command key.
        sessions: The runner of every session command, by command key.
        config_sources: The files and variables the settings came from, for the `run_started` event.
        definition: The settings users change (FMT-07), for the settings page.
        secrets: The secrets reader; values it reads are masked in every log (SEC-05, LOG-11).
        audit: The audit log (LOG-14); `None` while the core database is not prepared, for
            `--help` and `--version`.
        queue: The queue (DAT-10); `None` while the core database is not prepared.
        update: The guard of this start's migrations (DAT-04); `serve` finishes it once Django's
            database is migrated too. `None` while the core database is not prepared.
        calls: The command line's steward, which the shell's lines, the jobs and the schedules are
            announced to (DAT-11); `None` in a process no parent named one for, such as the
            program in the tests.
        changes_once: A command line that changes data runs once, in one transaction with its
            answer (DAT-11): the program with its databases, not `--help`, `serve` itself or
            `health`, which have no Django.
    """

    program: ProgramInfo
    paths: AppPaths
    settings: Settings
    translator: Translator
    commands: tuple[Command, ...]
    actions: Mapping[str, Callable[..., object]] = field(hash=False)
    sessions: Mapping[str, Session] = field(hash=False)
    config_sources: tuple[str, ...]
    definition: Definition = field(hash=False)
    secrets: SecretsReader
    audit: AuditLog | None = field(default=None, hash=False)
    queue: JobQueue | None = field(default=None, hash=False)
    update: ProgramUpdate | None = field(default=None, hash=False)
    calls: Calls | None = field(default=None, hash=False)
    changes_once: bool = False

    @property
    def files(self) -> ConfigFiles:
        """The writer of the config volume, with the reserve in effect (DAT-05)."""
        return ConfigFiles(self.paths.config, reserve=self.settings.config.reserve_mb * MEGABYTE)

    def command(self, verb: str, obj: str | None) -> Command | None:
        """Returns the command with this verb and object, if it exists."""
        return next((c for c in self.commands if c.verb == verb and c.object == obj), None)

    def command_by_key(self, key: str) -> Command:
        """Returns the command with this key, for example `dir_job`.

        Raises:
            KeyError: No command has the key; the catalog and the caller disagree.
        """
        found = next((c for c in self.commands if c.key == key), None)
        if found is None:
            raise KeyError(key)
        return found


def perform[T](  # noqa: PLR0913 - what the audit log needs of the call
    app: Application,
    command: Command,
    call: Callable[[], T],
    *,
    way: Way,
    actor: str | None,
    arguments: Mapping[str, object],
    access: str | None = None,
) -> T:
    """Runs a command's use case; one that changes or deletes data goes to the audit log (LOG-14).

    Every entry point calls its use cases through this function, so that no way is missing from
    the audit log. A dry run changes nothing and is not recorded, nor is a call that only reads,
    such as `set <key>` (`reads_without`). An entry that cannot be written in the transaction of a
    change of the core database fails the call, so that the change rolls back with it; the entry
    of a change of the program database goes into that change's transaction and is moved into the
    audit log after the commit. Every other entry, that of a call that failed too, is written
    once the call has ended, and one the core database refuses is kept and written again
    (platform/audit.py).

    Args:
        app: The wired program.
        command: The catalog entry.
        call: Runs the use case.
        way: How the command reached the program.
        actor: The account; `None` in a terminal.
        arguments: The arguments as the use case gets them; secret ones are masked here.
        access: The access from outside the call came through (UI-18); `None` for every other.

    Returns:
        The use case's result.
    """
    if app.audit is None or not (command.changes_data or command.deletes_data):
        return call()
    if arguments.get("dry_run") is True or command.only_reads(arguments):
        return call()
    code, error, ran = ExitCode.UNEXPECTED, None, False
    changes: tuple[Change, ...] = ()
    try:
        outcome = call()
    except AppError as failure:
        code, error = failure.exit_code, failure.message_key
        raise
    else:
        code = outcome.exit_status() if isinstance(outcome, ExitStatus) else ExitCode.SUCCESS
        if isinstance(outcome, ReportsChanges):
            changes = outcome.audit_changes()
        ran = True
        return outcome
    finally:
        _audit(
            app.audit,
            command,
            way=way,
            actor=actor,
            arguments=arguments,
            code=code,
            error=error,
            changes=changes,
            access=access,
            ran=ran,
        )


def call_command(  # noqa: PLR0913 - what `perform` needs of the call
    app: Application,
    key: str,
    args: Sequence[object] = (),
    kwargs: Mapping[str, object] | None = None,
    *,
    way: Way,
    actor: str | None = None,
    access: str | None = None,
) -> object:
    """Calls the use case of the catalog command `key` through `perform`, for the audit log.

    The one way for an entry point that has the arguments ready, such as the web's `Site.call`,
    `serve` or a schedule's dry run; the CLI and the job process call `perform` themselves.

    Args:
        app: The wired program.
        key: The command's key, for example `dir_backup`.
        args: The use case's positional arguments.
        kwargs: The use case's keyword arguments.
        way: How the command reached the program.
        actor: The account; `None` in a terminal or for the program itself.
        access: The access from outside the call came through (UI-18).

    Returns:
        The use case's result.
    """
    action, named = app.actions[key], dict(kwargs or {})
    arguments = inspect.signature(action).bind(*args, **named).arguments
    return perform(
        app,
        app.command_by_key(key),
        lambda: action(*args, **named),
        way=way,
        actor=actor,
        arguments=arguments,
        access=access,
    )


def shown_argument(name: str, value: object) -> object:
    """An argument as the audit and the log show it: an address without its path (LOG-11).

    The address of a webhook often holds its secret in the path (Slack, Discord, n8n); the
    scheme, host and port say where it goes.
    """
    if name != "url" or not isinstance(value, str):
        return value
    parts = urlsplit(value)
    if not parts.scheme or not parts.hostname:
        return MASK
    host = parts.netloc.rsplit("@", 1)[-1]
    return f"{parts.scheme}://{host}/{MASK if parts.path.strip('/') else ''}"


def _audit(  # noqa: PLR0913 - one value per column
    audit: AuditLog,
    command: Command,
    *,
    way: Way,
    actor: str | None,
    arguments: Mapping[str, object],
    code: ExitCode,
    error: str | None,
    changes: tuple[Change, ...],
    access: str | None,
    ran: bool,
) -> None:
    secret = {a.parameter for a in command.arguments if a.kind is Kind.SECRET or a.masked}
    shown = {
        name: MASK if name in secret and value is not None else shown_argument(name, value)
        for name, value in arguments.items()
        # The actor has a column of its own; an approval has its own entry, of `approve job`.
        if name not in {"dry_run", "requester", "approval"}
    }

    entry = audit.entry(
        actor=actor,
        way=way,
        command=command.key,
        arguments=shown,
        exit_code=int(code),
        error=error,
        changes=changes,
        access=access,
    )
    if ran and once.changed(CORE):  # part of the change: unwritten, the change rolls back
        audit.write(entry)
    elif ran and once.changed(PROGRAM):  # in the change's transaction, moved after its commit
        key = audit.stage(entry)
        once.after_commit(lambda: _moved(audit, key, entry))
    else:
        # A call that failed, a change outside both databases (a document, a file, another
        # system) or one committed already (the command line, a job): it stays whether the
        # request commits or rolls back, and so does its entry.
        once.after_end(lambda: _written_or_kept(audit, entry))


def _written_or_kept(audit: AuditLog, entry: Unwritten) -> None:
    """Writes an entry; one the core database refuses is kept and written again (LOG-14)."""
    try:
        audit.write(entry)
    except DatabaseError as failure:
        audit.keep(entry, failure)


def _moved(audit: AuditLog, key: int, entry: Unwritten) -> None:
    audit.move(key, entry)
