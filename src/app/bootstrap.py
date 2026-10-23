"""The composition root (ARC-01): builds settings, paths, logging, adapters and use cases.

Only this module knows every part. Entry points receive the wired `Application`.
"""

import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.catalog.commands import COMMANDS
from app.entrypoints.application import Application, Session, StartOptions
from app.entrypoints.shell.shell import run_shell
from app.entrypoints.web.serve import WebServer  # aquarium:block web
from app.entrypoints.web.site import Scheduler, WebParts  # aquarium:block web
from app.entrypoints.web_django.interface import DjangoInterface  # aquarium:block web-django
from app.entrypoints.web_flask.app import FlaskInterface  # aquarium:block web-flask
from app.kernel.errors import AppError, ConfigError, InvocationError, SettingsError
from app.kernel.events import Event  # aquarium:block notifications
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import (
    BackupSchedule,  # aquarium:block backup
    LogSettings,
    Settings,
)
from app.modules.access import CheckPassword, SetPassword  # aquarium:block web-flask
from app.modules.access.adapters.password_file import PasswordFile  # aquarium:block web-flask
from app.modules.backup import (  # aquarium:block backup
    BackupScheduler,  # aquarium:block backup
    CreateBackup,  # aquarium:block backup
    Keep,  # aquarium:block backup
    ListBackups,  # aquarium:block backup
    RestoreBackup,  # aquarium:block backup
    RunningJobs,  # aquarium:block backup
    VerifyBackup,  # aquarium:block backup
    parse_time,  # aquarium:block backup
)  # aquarium:block backup
from app.modules.backup.adapters import (  # aquarium:block backup
    local_data,  # aquarium:block backup
    program_state,  # aquarium:block backup
    tar_archives,  # aquarium:block backup
)  # aquarium:block backup
from app.modules.example import ChecksumFiles, ListFiles, ShowFile  # aquarium:block example
from app.modules.example.adapters.local_files import LocalFileStore  # aquarium:block example
from app.modules.example.adapters.sha256sum import Sha256sumTool  # aquarium:block example
from app.modules.jobs import (  # aquarium:block jobs
    JobRunner,  # aquarium:block jobs
    ListJobs,  # aquarium:block jobs
    ResumeJob,  # aquarium:block jobs
    RunJob,  # aquarium:block example
    SequentialWorkers,  # aquarium:block jobs
    ShowJob,  # aquarium:block jobs
    StopJob,  # aquarium:block jobs
    Task,  # aquarium:block jobs
    Workers,  # aquarium:block jobs
)  # aquarium:block jobs
from app.modules.jobs.adapters.signals import SignalInterruption  # aquarium:block jobs
from app.modules.jobs.adapters.sqlite_jobs import SqliteJobStore  # aquarium:block jobs
from app.modules.protection import (  # aquarium:block data-protection
    ProtectChange,  # aquarium:block example
    UndoJob,  # aquarium:block data-protection
)  # aquarium:block data-protection
from app.modules.protection.adapters import (  # aquarium:block data-protection
    local_originals,  # aquarium:block data-protection
    sqlite_undo_log,  # aquarium:block data-protection
)  # aquarium:block data-protection
from app.modules.system import (
    CheckHealth,
    DumpData,  # aquarium:block user-db
    ManageSettings,
    ShowStatus,
)
from app.modules.system.adapters.machine import LocalVolumes, SettingsFileProbe, WritableFolderProbe
from app.modules.system.adapters.sqlite_dump import SqliteDumper  # aquarium:block user-db
from app.modules.system.adapters.xml_settings import XmlSettingsRepository
from app.platform import log
from app.platform import reference as reference_db  # aquarium:block reference-db
from app.platform.config import load_app_config, parse_value, resolve, valid_user_values
from app.platform.database import Database  # aquarium:block user-db
from app.platform.encryption import AesGcmCipher  # aquarium:block backup-encryption
from app.platform.files import Document, read_yaml
from app.platform.i18n import ENGLISH, Translator, load_texts
from app.platform.notify import (  # aquarium:block notifications
    NotificationHandler,  # aquarium:block notifications
    apprise_sender,  # aquarium:block notifications
    notification_urls,  # aquarium:block notifications
)  # aquarium:block notifications
from app.platform.parallel import PoolWorkers, worker_count  # aquarium:block parallel
from app.platform.secrets import SecretRegistry, SecretsReader
from app.platform.system import read_program_info
from app.platform.tools import ToolRunner  # aquarium:block example
from app.platform.user_settings import SCHEMA_VERSION as SETTINGS_SCHEMA  # aquarium:block backup
from app.platform.user_settings import UserSettingsFile


@dataclass(frozen=True, slots=True)
class _Parts:
    """What the wiring of every building block needs."""

    paths: AppPaths
    settings: Settings
    program: ProgramInfo
    options: StartOptions
    secrets: SecretsReader
    translator: Translator
    registry: SecretRegistry


class Bootstrap:
    """Wires the program for one process.

    Args:
        paths: The program paths; the container paths unless a test passes its own.
        environ: The process environment.
    """

    def __init__(
        self, paths: AppPaths | None = None, environ: Mapping[str, str] | None = None
    ) -> None:
        self._paths = paths or AppPaths.container()
        self._environ = os.environ if environ is None else environ

    def start(self, options: StartOptions) -> Application:
        """Builds the program with the global options of the call.

        Raises:
            AppError: Configuration, settings or texts cannot be loaded, or `--lang` names a
                language the program does not offer.
        """
        backend = self._paths.config / "backend"
        config = load_app_config(backend / "app_config.yaml")
        texts = load_texts(self._paths.config / "frontend" / "i18n")
        arguments = self._arguments(options)
        logging_config = read_yaml(backend / "logging.yaml")
        registry = SecretRegistry()
        # Logging starts with the defaults, so that reading the user settings can log already.
        self._configure_logging(logging_config, options, config.defaults.log, registry)
        settings_file = UserSettingsFile(self._paths.settings, self._paths.settings_default)
        changes = options.prepare_data and not options.peek_settings
        stored = settings_file.read() if changes else (settings_file.peek() or {})
        user = valid_user_values(config, stored)
        settings = resolve(config, user=user, environ=self._environ, arguments=arguments).settings
        if not options.peek_settings:
            self._configure_logging(logging_config, options, settings.log, registry)
        paths = self._paths.with_external(settings.external_paths)
        program = read_program_info(self._paths.program / "pyproject.toml")
        repository = XmlSettingsRepository(config, settings_file, self._environ, arguments)
        secrets = SecretsReader(paths.secrets, self._environ, registry)
        actions: dict[str, Callable[..., object]] = {
            "set": ManageSettings(repository),
            "health": CheckHealth(
                [WritableFolderProbe("data_volume", paths.data), SettingsFileProbe(settings_file)]
            ),
            "status": ShowStatus(program, settings, paths, LocalVolumes()),
        }
        translator = Translator(texts, settings.ui.language)
        parts = _Parts(paths, settings, program, options, secrets, translator, registry)
        sessions: dict[str, Session] = {"shell": run_shell}
        self._wire_blocks(actions, sessions, parts)
        return Application(
            program=program,
            paths=paths,
            settings=settings,
            translator=translator,
            commands=COMMANDS,
            actions=actions,
            sessions=sessions,
            config_sources=self._config_sources(config.environment, backend),
            secrets=secrets,
        )

    def _wire_blocks(
        self,
        actions: dict[str, Callable[..., object]],
        sessions: dict[str, Session],
        parts: _Parts,
    ) -> None:
        """Adds the use cases and sessions of the building blocks (BLK-02), marked per block."""
        paths, settings = parts.paths, parts.settings
        database = self._user_database(paths)  # aquarium:block user-db
        actions["dump"] = DumpData(SqliteDumper(database, paths, _now))  # aquarium:block user-db
        # aquarium:begin block example
        files = LocalFileStore(paths)
        actions |= {"dir_file": ListFiles(files), "type_file": ShowFile(files)}
        # aquarium:end block example
        # aquarium:begin block jobs
        jobs = SqliteJobStore(database, paths.locks, _now)
        runner = JobRunner(
            jobs, self._workers(settings), SignalInterruption(), settings.jobs.batch_size
        )
        tasks: dict[str, Task] = {}
        actions |= {
            "dir_job": ListJobs(jobs),
            "type_job": ShowJob(jobs),
            "stop_job": StopJob(jobs),
            "resume_job": ResumeJob(tasks, jobs, runner),
            "retry_job": ResumeJob(tasks, jobs, runner, retry=True),
        }
        # aquarium:end block jobs
        # aquarium:begin block data-protection
        undo_log = sqlite_undo_log.SqliteUndoLog(database, _now)
        originals = local_originals.LocalOriginals(settings.protection.originals)
        actions["undo_job"] = UndoJob(undo_log, originals, jobs)
        # aquarium:end block data-protection
        # aquarium:begin block example
        tool = ToolRunner(settings.tools.timeout_seconds, self._environ)
        checksum = ChecksumFiles(files, Sha256sumTool(tool), ProtectChange(undo_log, originals))
        tasks[checksum.name] = checksum
        actions["run_checksum"] = RunJob(checksum, jobs, runner)
        # aquarium:end block example
        # aquarium:begin block backup
        running: RunningJobs = program_state.NoRunningJobs()
        running = jobs  # aquarium:block jobs
        supported = {"settings": SETTINGS_SCHEMA}
        supported[paths.user_db.name] = database.latest()  # aquarium:block user-db
        cipher: tar_archives.StreamCipher | None = None
        cipher = _cipher(parts)  # aquarium:block backup-encryption
        archives = tar_archives.TarArchiveStore(
            paths.backups, paths.data, parts.program.name, cipher
        )
        data = local_data.LocalData(
            paths.data,
            paths.backups,
            settings.backup.exclude,
            paths.locks,
            kept_out=() if settings.web.backup_key else ("web/secret_key",),  # aquarium:block web
        )
        if parts.options.prepare_data:
            data.recover()  # before anything reads the data
        backup = CreateBackup(
            data,
            archives,
            parts.program,
            Keep(**_fields(settings.backup.keep)),
            _now,
            encrypted=settings.backup.encrypt,  # aquarium:block backup-encryption
        )
        after_restore: list[Callable[[], object]] = [
            database.migrate,  # aquarium:block user-db
            DjangoInterface.after_restore,  # aquarium:block web-django
        ]
        maintenance = program_state.MaintenanceFlag(paths.locks)
        restore = RestoreBackup(
            archives,
            data,
            backup,
            parts.program,
            supported=supported,
            jobs=running,
            maintenance=maintenance,
            migrate=lambda: [step() for step in after_restore],
            check=DjangoInterface.check_restored,  # aquarium:block web-django
        )
        actions |= {
            "backup": backup,
            "dir_backup": ListBackups(archives, str(paths.backups)),
            "verify": VerifyBackup(archives),
            "restore": restore,
        }
        _check_schedule(settings.backup.schedule.time)
        # One backup before migrations per process: the first covers all of /data (DAT-04).
        migration_backup = _once(lambda: backup(reason="migration"))
        # aquarium:end block backup
        # aquarium:begin block web
        _wire_web(
            actions,
            sessions,
            parts,
            restoring=maintenance.is_active,  # aquarium:block backup
            schedule=_backup_schedule(settings.backup.schedule, backup),  # aquarium:block backup
            migration_backup=migration_backup,  # aquarium:block backup
        )
        # aquarium:end block web
        # Notifications first, so that a failing backup or migration at the start notifies.
        self._notifications(parts)  # aquarium:block notifications
        # aquarium:begin block user-db
        if parts.options.prepare_data:
            before: Callable[[], object] | None = None
            before = migration_backup  # aquarium:block backup
            database.migrate(before)
        # aquarium:end block user-db

    def fallback_translator(self) -> Translator | None:
        """Returns English texts for a message when the start failed, if they can be loaded."""
        try:
            return Translator(load_texts(self._paths.config / "frontend" / "i18n"), ENGLISH)
        except AppError:
            return None

    @staticmethod
    def _arguments(options: StartOptions) -> dict[str, str]:
        """Settings from the command line; `--lang` with a language not offered is a wrong call."""
        if options.language is None:
            return {}
        try:
            parse_value("ui.language", options.language)
        except SettingsError as error:
            raise InvocationError(
                "language_unknown", language=options.language, available=error.params["allowed"]
            ) from error
        return {"ui.language": options.language}

    def _configure_logging(
        self,
        config: Document,
        options: StartOptions,
        settings: LogSettings,
        registry: SecretRegistry,
    ) -> None:
        level = options.console_level
        if level is None:  # a service logs at the level of the settings (LOG-04)
            level = logging.getLevelNamesMapping()[settings.level.upper()]
        log.configure(
            config,
            console_level=level,
            settings=settings,
            folder=self._paths.logs,
            registry=registry,
        )

    # aquarium:begin block user-db
    @staticmethod
    def _user_database(paths: AppPaths) -> Database:
        """Opens the user database; its migrations run once the backup is wired (DAT-04)."""
        reference: Path | None = None
        reference = Bootstrap._reference_database(paths)  # aquarium:block reference-db
        return Database(paths.user_db, paths.migrations / "user", paths.locks, reference=reference)

    # aquarium:end block user-db
    # aquarium:begin block reference-db
    @staticmethod
    def _reference_database(paths: AppPaths) -> Path:
        """The reference database; the dev container builds it when it is missing or outdated."""
        migrations = paths.migrations / "reference"
        if paths.development:
            reference_db.refresh(migrations, paths.seed, paths.reference_db)
        return paths.reference_db

    # aquarium:end block reference-db
    # aquarium:begin block notifications
    @staticmethod
    def _notifications(parts: _Parts) -> None:
        """Sends the chosen events through Apprise once `notification_urls` holds URLs (UI-16)."""
        settings = parts.settings.notifications
        known = {event.value for event in Event}
        unknown = [name for name in settings.events if name not in known]
        if unknown:
            raise _invalid("notifications.events", f"names no event: {unknown[0]}")
        urls = notification_urls(parts.secrets.read("notification_urls") or "")
        if not urls or not settings.events or not parts.options.prepare_data:
            return
        timeout = settings.timeout_seconds
        handler = NotificationHandler(
            [Event(name) for name in settings.events],
            apprise_sender(urls, timeout),
            parts.translator,
            parts.program.name,
            timeout,
        )
        handler.addFilter(log.SecretFilter(parts.registry))
        logging.getLogger().addHandler(handler)

    # aquarium:end block notifications
    # aquarium:begin block jobs
    @staticmethod
    def _workers(settings: Settings) -> Workers:
        """One item after another, or parallel with the `parallel` block (DAT-11)."""
        workers: Workers = SequentialWorkers()
        count = worker_count(settings.jobs.workers)  # aquarium:block parallel
        workers = PoolWorkers(count, settings.jobs.executor)  # aquarium:block parallel
        return workers

    # aquarium:end block jobs
    def _config_sources(self, environment: Mapping[str, str], backend: Path) -> tuple[str, ...]:
        variables = [name for name in environment.values() if name in self._environ]
        return (str(backend / "app_config.yaml"), str(self._paths.settings), *variables)


APP_CONFIG = "config/backend/app_config.yaml"


def _now() -> datetime:
    return datetime.now(UTC)


def _invalid(key: str, detail: str) -> ConfigError:
    """An invalid value in app_config.yaml that only the wiring can tell, for a block's key."""
    return ConfigError("config_key_invalid", file=APP_CONFIG, key=key, detail=detail)


# aquarium:begin block backup
def _once(make: Callable[[], object]) -> Callable[[], object]:
    """Runs `make` at its first call only and returns that result to every later call."""
    done: list[object] = []

    def once() -> object:
        if not done:
            done.append(make())
        return done[0]

    return once


def _fields(settings: object) -> dict[str, int]:
    """The fields of a settings dataclass, for a domain type with the same fields."""
    return {name: getattr(settings, name) for name in settings.__slots__}  # type: ignore[attr-defined]


def _backup_schedule(schedule: BackupSchedule, backup: CreateBackup) -> BackupScheduler | None:
    """The daily backup of a web container, if it is switched on (BAK-06)."""
    if not schedule.enabled:
        return None
    return BackupScheduler(backup, parse_time(schedule.time), _local_now)


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _check_schedule(text: str) -> None:
    """Checks `backup.schedule.time` at every start, not only when `serve` schedules."""
    try:
        parse_time(text)
    except ValueError as error:
        raise _invalid("backup.schedule.time", "must be a time as HH:MM") from error


# aquarium:end block backup
# aquarium:begin block backup-encryption
def _cipher(parts: _Parts) -> AesGcmCipher:
    """Encrypts and decrypts backups with the Docker secret `backup_password` (BAK-07)."""
    return AesGcmCipher(lambda: parts.secrets.read("backup_password"))


# aquarium:end block backup-encryption
# aquarium:begin block web
def _never() -> bool:
    """No restore runs: a program without the backup block has none."""
    return False


def _wire_web(  # noqa: PLR0913 - one keyword per block that adds to the web
    actions: dict[str, Callable[..., object]],
    sessions: dict[str, Session],
    parts: _Parts,
    *,
    restoring: Callable[[], bool] = _never,
    schedule: Scheduler | None = None,
    migration_backup: Callable[[], object] | None = None,
) -> None:
    """Adds `serve`, and the commands of the web block that stays (UI-02).

    Args:
        actions: Where the commands of Flask's password are added.
        sessions: Where `serve`, and Django's `manage`, are added.
        parts: The wired program's parts.
        restoring: Tells whether a restore runs now (BAK-04).
        schedule: The daily backup of the web container (BAK-06).
        migration_backup: Makes the backup before Django's database is migrated (DAT-04).
    """
    web = WebParts(parts.registry, restoring, schedule)
    django = DjangoInterface(migration_backup)  # aquarium:block web-django
    sessions["manage"] = django.manage  # aquarium:block web-django
    sessions["serve"] = WebServer(web, django)  # aquarium:block web-django
    # The template has both web blocks: Flask's replaces Django's `serve`.  aquarium:block web-flask
    sessions["serve"] = WebServer(web, _flask(actions, parts))  # aquarium:block web-flask


# aquarium:end block web
# aquarium:begin block web-flask
def _flask(actions: dict[str, Callable[..., object]], parts: _Parts) -> FlaskInterface:
    """The Flask interface and its password with `edit password` (UI-03).

    Args:
        actions: Where `edit password` is added.
        parts: The wired program's parts.

    Returns:
        The interface for `serve`.
    """
    passwords = PasswordFile(parts.paths.web / "password")
    actions["edit_password"] = SetPassword(passwords)
    return FlaskInterface(CheckPassword(passwords))


# aquarium:end block web-flask
