"""The composition root (ARC-01): builds settings, paths, logging, adapters and use cases.

Only this module knows every part. Entry points receive the wired `Application`.
"""

import logging
import os
import sys
import time  # aquarium:block two-factor
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.catalog.commands import COMMANDS
from app.catalog.model import Level
from app.entrypoints.application import Application, Session, StartOptions
from app.entrypoints.jobs import JobQueue
from app.entrypoints.schedules import AccountOwners, CatalogLines, QueueRuns
from app.entrypoints.shell.shell import run_shell
from app.entrypoints.web.interface import DjangoInterface
from app.entrypoints.web.protection import secret_key  # aquarium:block two-factor
from app.entrypoints.web.serve import (
    PATHS_VARIABLE,
    PORT,
    STOP_SECONDS,
    WebServer,
    paths_variable,
)
from app.entrypoints.web.site import Scheduler, SecondFactorCheck, WebParts
from app.entrypoints.web.update_failed import serve_update_failed
from app.kernel.errors import (
    AppError,
    ConfigError,
    InvocationError,
    NotFoundError,
    SettingsError,
    UnsupportedVersionError,
    UpdateFailedError,
)
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import (
    LogSettings,
    Settings,
)
from app.modules.accounts import (
    ChangePassword,
    CreateAccount,
    DeleteAccount,
    EditPreferences,
    ListAccounts,
)
from app.modules.accounts.adapters import setting_preferences
from app.modules.accounts.adapters.django_accounts import DjangoAccountStore

# aquarium:begin block two-factor
from app.modules.accounts.adapters.django_two_factor import DjangoTwoFactorStore
from app.modules.accounts.two_factor import (
    BeginTwoFactor,
    CheckSecondFactor,
    ConfirmTwoFactor,
    RemoveTwoFactor,
)

# aquarium:end block two-factor
from app.modules.backup import (
    CreateBackup,
    Keep,
    ListBackups,
    RestoreBackup,
    RunningJobs,
    VerifyBackup,
)
from app.modules.backup.adapters import (
    local_data,
    program_state,
    tar_archives,
)
from app.modules.example import ChecksumFiles, ListFiles, ShowFile  # aquarium:block example
from app.modules.example.adapters.local_files import LocalFileStore  # aquarium:block example
from app.modules.example.adapters.sha256sum import Sha256sumTool  # aquarium:block example
from app.modules.jobs import (
    JobExecutor,
    JobRunner,
    ListJobs,
    Policy,
    QueueFigures,
    ReadOutput,
    ResumeJob,
    RunItems,
    RunJob,  # aquarium:block example
    SequentialWorkers,
    ShowJob,
    StopJob,
    SubmitJob,
    Task,
    Workers,
)
from app.modules.jobs.adapters.child_processes import ChildJobProcesses
from app.modules.jobs.adapters.container_capacity import ContainerCapacity
from app.modules.jobs.adapters.signals import SignalInterruption
from app.modules.jobs.adapters.sqlite_jobs import SqliteJobStore
from app.modules.jobs.adapters.sqlite_output import SqliteJobOutput
from app.modules.protection import (  # aquarium:block data-protection
    ProtectChange,  # aquarium:block example
    UndoJob,  # aquarium:block data-protection
)  # aquarium:block data-protection
from app.modules.protection.adapters import (  # aquarium:block data-protection
    local_originals,  # aquarium:block data-protection
    sqlite_undo_log,  # aquarium:block data-protection
)  # aquarium:block data-protection
from app.modules.schedules import (
    ChangeSchedule,
    CreateSchedule,
    DeleteSchedule,
    ListSchedules,
    Owners,
    RunSchedule,
    ScheduleClock,
)
from app.modules.schedules.adapters.sqlite_schedules import SqliteScheduleStore
from app.modules.system import (
    CheckHealth,
    DumpData,
    ExportSettings,
    ImportSettings,
    JobHour,
    ManageSettings,
    RecordActivity,
    ShowActivity,
    ShowAudit,
    ShowMetrics,
    ShowStatus,
)
from app.modules.system.adapters.machine import (
    LocalVolumes,
    ServeProbe,
    ServeStateServer,
    SettingsProbe,
    StorageProbe,
    WebProbe,
    WritableFolderProbe,
)
from app.modules.system.adapters.sqlite_activity import SqliteActivity
from app.modules.system.adapters.sqlite_audit import SqliteAuditTrail
from app.modules.system.adapters.sqlite_dump import SqliteDumper
from app.modules.system.adapters.sqlite_metrics import SqliteMetricReader
from app.modules.system.adapters.sqlite_settings import (
    SqliteSettingsRepository,
    peek_system_values,
)
from app.modules.system.adapters.xml_settings_documents import XmlSettingsDocuments
from app.platform import locks, log
from app.platform import reference as reference_db  # aquarium:block reference-db
from app.platform.audit import AuditLog
from app.platform.call_limit import CallLimit
from app.platform.capacity import measured_cores  # aquarium:block parallel
from app.platform.config import AppConfig, load_app_config, resolve, usable_values
from app.platform.cron import LocalCron, local_zone
from app.platform.database import Database, checkpoint
from app.platform.encryption import AesGcmCipher  # aquarium:block backup-encryption
from app.platform.event_table import EventTable, EventTableHandler
from app.platform.files import Document, parse_json, read_yaml, write_atomic
from app.platform.housekeeping import remove_leftovers
from app.platform.i18n import ENGLISH, Translator, load_texts
from app.platform.live_settings import LiveSettings
from app.platform.meter import Meter
from app.platform.metrics import Flusher, MetricStore
from app.platform.notify import (  # aquarium:block notifications
    NotificationHandler,  # aquarium:block notifications
    apprise_sender,  # aquarium:block notifications
    notification_urls,  # aquarium:block notifications
)  # aquarium:block notifications
from app.platform.parallel import PoolWorkers  # aquarium:block parallel
from app.platform.qr import path as qr_path  # aquarium:block two-factor
from app.platform.secrets import SecretRegistry, SecretsReader
from app.platform.serve_state import state_path
from app.platform.settings_definition import Definition, load_definition
from app.platform.shipped import CommandRow, mirror_catalog, mirror_texts, read_texts
from app.platform.storage import ACCEPT_NEW_VARIABLE, check_storage_mounted, prepare_storage
from app.platform.system import read_program_info
from app.platform.tools import ToolRunner  # aquarium:block example
from app.platform.update import ProgramUpdate
from app.platform.volumes import check_data_volume

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class _Wired:
    """The wired program, once it exists: Django is set up from it at the first user command.

    Attributes:
        app: The program.
        queue: The queue, once the jobs are wired.
        update: The guard of the migrations of this start (DAT-04).
        accounts: The accounts, once the web is wired; the settings of scope `user` need them.
    """

    app: Application | None = None
    queue: JobQueue | None = None
    update: ProgramUpdate | None = None
    accounts: DjangoAccountStore | None = None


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
    database: Database
    wired: _Wired
    port: int
    meter: Meter
    live: LiveSettings
    stored_settings: SqliteSettingsRepository


def paths_from(environ: Mapping[str, str]) -> AppPaths:
    """The paths `serve` hands its children, or the container's; only children and tests use it."""
    given = environ.get(PATHS_VARIABLE)
    if not given:
        return AppPaths.container()
    values = parse_json(given)
    return AppPaths(
        Path(values["program"]), Path(values["data"]), Path(values["storage"]),
        Path(values["secrets"]),
    )  # fmt: skip


class Bootstrap:
    """Wires the program for one process.

    Args:
        paths: The program paths; the container paths unless a child of `serve` or a test passes
            its own.
        environ: The process environment.
        port: The port of the web interface; tests choose a free one.
    """

    def __init__(
        self,
        paths: AppPaths | None = None,
        environ: Mapping[str, str] | None = None,
        port: int = PORT,
    ) -> None:
        self._environ = os.environ if environ is None else environ
        self._paths = paths or AppPaths.container()
        self._port = port

    def start(self, options: StartOptions) -> Application:
        """Builds the program with the global options of the call.

        Raises:
            AppError: Configuration, settings or texts cannot be loaded, or `--lang` names a
                language the program does not offer.
        """
        backend = self._paths.config / "backend"
        config = self._config(backend)
        definition = config.definition
        texts = load_texts(self._paths.config / "frontend" / "i18n")
        arguments = self._arguments(options, definition)
        logging_config = read_yaml(backend / "logging.yaml")
        registry = SecretRegistry()
        # Logging starts with the defaults, so that reading the stored settings can log already.
        self._configure_logging(logging_config, options, config.defaults.log, registry)
        # Before anything is written to the volume.
        if options.check_volume and not options.peek_settings:
            check_data_volume(self._paths.data)
        # Read only and before the migrations, so that the start already works with them (FMT-07).
        known, stored = peek_system_values(self._paths.program_db)
        environ = self._environ
        settings = resolve(
            config,
            stored=usable_values(definition, "system", stored),
            environ=environ,
            arguments=arguments,
        ).settings
        if not options.peek_settings:
            self._configure_logging(logging_config, options, settings.log, registry)
        # Before anything is written to the storage; also for the backup commands, which work on
        # data of any version; never for `health`, `--help` and `--version`.
        if not options.peek_settings and (options.prepare_data or options.check_volume):
            self._prepare_storage(options, settings)
        paths = self._paths.with_external(settings.external_paths)
        program = read_program_info(
            self._paths.program / "pyproject.toml",
            self._paths.program / "config" / "build" / "targets.toml",
        )
        secrets = SecretsReader(paths.secrets, self._environ, registry)
        meter = Meter()  # what this process measures for /metrics (LOG-13)
        database = self._program_database(paths, meter)
        wired = _Wired()
        repository, transfer = self._settings(config, database, arguments, wired, program)

        def effective() -> Settings:
            stored = repository.system_values()
            return resolve(config, stored=stored, environ=environ, arguments=arguments).settings

        live = LiveSettings(repository.version, effective, settings, known)
        actions: dict[str, Callable[..., object]] = {
            "set": ManageSettings(repository),
            **transfer,
            "dir_audit": ShowAudit(SqliteAuditTrail(AuditLog(database, _now))),
            "dir_metric": ShowMetrics(SqliteMetricReader(MetricStore(database))),
            "health": CheckHealth(
                [
                    WritableFolderProbe("data_volume", paths.data),
                    StorageProbe(paths.storage, paths.storage_record),
                    SettingsProbe(paths.program_db),
                    ServeProbe(state_path(paths.data)),
                    # A web worker's own /health must not ask the web again.
                    *([] if options.web_worker else [WebProbe(state_path(paths.data))]),
                ]
            ),
        }
        translator = Translator(texts, settings.ui.language)
        parts = _Parts(
            paths,
            settings,
            program,
            options,
            secrets,
            translator,
            registry,
            database,
            wired,
            self._port,
            meter,
            live,
            repository,
        )
        sessions: dict[str, Session] = {"shell": run_shell}
        self._wire_blocks(actions, sessions, parts)
        audit: AuditLog | None = None
        if options.prepare_data:  # the program database is migrated now
            repository.reconcile()
            translator = Translator(_shipped(database, texts), settings.ui.language)
            _record_events(parts)
            audit = AuditLog(database, _now)
        wired.app = Application(
            program=program,
            paths=paths,
            settings=settings,
            translator=translator,
            commands=COMMANDS,
            actions=actions,
            sessions=sessions,
            config_sources=self._config_sources(definition, backend),
            definition=definition,
            secrets=secrets,
            audit=audit,
            queue=None if options.peek_settings else wired.queue,
            update=wired.update,
        )
        return wired.app

    def _wire_blocks(  # noqa: PLR0915 - a few lines per building block
        self,
        actions: dict[str, Callable[..., object]],
        sessions: dict[str, Session],
        parts: _Parts,
    ) -> None:
        """Adds the use cases and sessions of the building blocks (BLK-02), marked per block."""
        paths, settings, database = parts.paths, parts.settings, parts.database
        dumper = SqliteDumper(database, paths, _now, settings.dump.keep)
        actions["dump"] = DumpData(dumper)
        # aquarium:begin block example
        files = LocalFileStore(paths)
        actions |= {"dir_file": ListFiles(files), "type_file": ShowFile(files)}
        # aquarium:end block example
        jobs = SqliteJobStore(database, paths.locks, _now)
        output = SqliteJobOutput(database)
        activity = SqliteActivity(database)
        server = ServeStateServer(state_path(paths.data))
        actions["status"] = ShowStatus(
            parts.program,
            parts.live.current,
            paths,
            LocalVolumes(),
            server,
            activity=activity,
            ended_jobs=lambda since: tuple(
                JobHour(hour.hour, hour.finished, hour.failed, hour.stopped)
                for hour in jobs.ended_by_hour(since)
            ),
            now=_now,
        )
        # What goes with a removed job elsewhere (DAT-17); the copies of `undo job`.
        with_jobs: Callable[[tuple[int, ...]], object] = _nothing
        runner = JobRunner(jobs, self._workers(settings), SignalInterruption())
        tasks: dict[str, Task] = {}  # by name
        runs: dict[str, Task] = {}  # by the key of its `run` command
        actions |= {
            "dir_job": ListJobs(jobs),
            "type_job": ShowJob(jobs, jobs, output),
            "stop_job": StopJob(jobs, jobs),
            "resume_job": ResumeJob(tasks, jobs),
            "retry_job": ResumeJob(tasks, jobs),
        }
        # aquarium:begin block data-protection
        undo_log = sqlite_undo_log.SqliteUndoLog(database, _now)
        originals = local_originals.LocalOriginals(settings.protection.originals)
        actions["undo_job"] = UndoJob(undo_log, originals, jobs)
        with_jobs = originals.forget
        # aquarium:end block data-protection
        # aquarium:begin block example
        tool = ToolRunner(settings.tools.timeout_seconds, self._environ)
        checksum = ChecksumFiles(files, Sha256sumTool(tool), ProtectChange(undo_log, originals))
        tasks[checksum.name] = runs["run_checksum"] = checksum
        actions["run_checksum"] = RunJob(checksum, jobs, runner)
        # aquarium:end block example
        running: RunningJobs = program_state.NoRunningJobs()
        running = _OtherJobs(jobs, parts.options.job)
        supported = {paths.program_db.name: database.latest()}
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
            # The identity belongs to the storage the data is on, never to a backup (CTR-13).
            kept_out=(paths.storage_record.name,)
            + (() if settings.web.backup_key else ("web/secret_key",)),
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
            database.migrate,
            DjangoInterface.after_restore,
            # The restored data is migrated to this version now: no update at the next start.
            lambda: write_atomic(paths.program_version, f"{parts.program.version}\n".encode()),
        ]
        maintenance = program_state.MaintenanceFlag(paths.locks)
        admin_commands = frozenset(c.key for c in COMMANDS if c.level is Level.ADMIN)
        submit = SubmitJob(jobs, jobs, runs, admin_commands)
        parts.wired.queue = self._queue(
            parts, jobs, (submit, RunItems(tasks, jobs, runner)), maintenance, output
        )
        restore = RestoreBackup(
            archives,
            data,
            backup,
            parts.program,
            supported=supported,
            jobs=running,
            maintenance=maintenance,
            migrate=lambda: [step() for step in after_restore],
            check=DjangoInterface.check_restored,
        )
        actions |= {
            "backup": backup,
            "dir_backup": ListBackups(archives, str(paths.backups)),
            "verify": VerifyBackup(archives),
            "restore": restore,
        }
        # One backup before migrations per process: the first covers all of /data (DAT-04). While
        # `serve` updates, its backup and copies cover the migrations of its preparing child.
        migration_backup = _once(
            lambda: None if paths.update.is_dir() else backup(reason="migration")
        )
        _wire_web(
            actions,
            sessions,
            parts,
            restoring=maintenance.is_active,
            clock=_wire_schedules(actions, parts, QueueRuns(submit, jobs, lambda: _app(parts))),
            migration_backup=migration_backup,
            figures=jobs.figures,
            clean=_clean_up(
                parts, lambda before: jobs.prune(before, with_jobs), output.prune, dumper.prune
            ),
            activity=(
                RecordActivity(
                    server,
                    lambda: _job_load(jobs.figures()),
                    lambda: _requests_total(parts.database),
                    activity,
                    _now,
                ),
                ShowActivity(activity),
            ),
        )
        # Notifications first, so that a failing backup or migration at the start notifies.
        self._notifications(parts)  # aquarium:block notifications
        if parts.options.prepare_data:
            database = parts.database
            parts.wired.update = ProgramUpdate(
                paths.program_version,
                paths.update,
                (paths.program_db, paths.web_db),
                parts.program.version,
                lambda previous: backup(reason="update", version=previous).name,
                lock=paths.locks / "update.lock",
                too_new=lambda: database.version() > database.latest(),
            )
            _migrate(parts, parts.wired.update, migration_backup)

    def _queue(
        self,
        parts: _Parts,
        jobs: SqliteJobStore,
        use_cases: tuple[SubmitJob, RunItems],
        maintenance: program_state.MaintenanceFlag,
        output: SqliteJobOutput,
    ) -> JobQueue:
        """The queue, and the executor that runs each job as `python -m app.processes job <id>`.

        Args:
            parts: The wired program's parts.
            jobs: The job table.
            use_cases: Queuing a command, and running an item job in its job process.
            maintenance: Tells whether a restore runs; meanwhile no job starts.
            output: Keeps what the job processes write (DAT-10).
        """
        submit, run_items = use_cases
        settings = parts.settings.jobs
        if settings.shutdown_grace >= STOP_SECONDS:
            raise _invalid("jobs.shutdown_grace", f"must be below {STOP_SECONDS:.0f} seconds")
        environ = {**os.environ, **self._environ, PATHS_VARIABLE: paths_variable(parts.paths)}
        policies = {
            command.key: Policy(command.retries, command.exclusive, command.repeatable)
            for command in COMMANDS
            if command.queued
        }

        def executor(console_level: int | None) -> JobExecutor:
            processes = ChildJobProcesses(
                lambda job: job_command(job, console_level), environ, output.append
            )
            return JobExecutor(
                jobs,
                processes,
                policies=policies,
                grace=settings.shutdown_grace,
                capacity=ContainerCapacity(state_path(parts.paths.data)),
                paused=maintenance.is_active,
                now=_now,
            )

        return JobQueue(
            submitter=submit,
            store=jobs,
            request_stop=jobs.request_stop,
            run_items=run_items,
            executor=executor,
            instance_lock=parts.paths.instance_lock,
            ready=lambda: _database_ready(parts.database),
            interruption=SignalInterruption(),
            read_output=ReadOutput(jobs, output),
        )

    def fallback_translator(self) -> Translator | None:
        """Returns English texts for a message when the start failed, if they can be loaded."""
        try:
            return Translator(load_texts(self._paths.config / "frontend" / "i18n"), ENGLISH)
        except AppError:
            return None

    def serve_failed_update(self, error: UpdateFailedError) -> ExitCode:
        """`serve` after a failed update: 503 with the reason on its port until it is stopped."""
        with locks.held(self._paths.instance_lock, wait=False) as mine:
            if not mine:  # another `serve` runs on this data and answers already
                return ExitCode.BLOCKED
            return serve_update_failed(
                self._paths.config / "frontend" / "i18n",
                error,
                self._port,
                state_path(self._paths.data),
            )

    def _settings(
        self,
        config: AppConfig,
        database: Database,
        arguments: Mapping[str, str],
        wired: _Wired,
        program: ProgramInfo,
    ) -> tuple[SqliteSettingsRepository, dict[str, Callable[..., object]]]:
        """The stored settings (FMT-07), and `export setting` and `import setting`."""
        repository = SqliteSettingsRepository(
            config,
            database,
            self._environ,
            arguments,
            role_of=lambda name: _role(wired, name),
            accounts=lambda: _account_names(wired),
        )
        documents = XmlSettingsDocuments(
            self._paths.storage / "exports", self._paths.settings_schema, program, _now
        )
        return repository, {
            "export_setting": ExportSettings(repository, documents, _now),
            "import_setting": ImportSettings(repository, documents),
        }

    def _config(self, backend: Path) -> AppConfig:
        """The configuration: app_config.yaml and the settings definition, both checked.

        The definition is checked without its schema, which the gate and the build check, so
        that no start waits for the schema library (settings_definition.py).
        """
        definition = load_definition(self._paths.settings_definition)
        return load_app_config(backend / "app_config.yaml", definition)

    @staticmethod
    def _arguments(options: StartOptions, definition: Definition) -> dict[str, str]:
        """Settings from the command line; `--lang` with a language not offered is a wrong call."""
        if options.language is None:
            return {}
        try:
            definition.get("ui.language").parse(options.language)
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

    def _prepare_storage(self, options: StartOptions, settings: Settings) -> None:
        """Checks the storage and creates its folders (CTR-13); a mount only outside development."""
        if options.check_volume and not self._paths.development:
            check_storage_mounted(self._paths.storage)
        prepare_storage(
            self._paths.storage,
            settings.storage.folders,
            self._paths.storage_record,
            accept_new=self._environ.get(ACCEPT_NEW_VARIABLE, "").lower() == "true",
        )

    @staticmethod
    def _program_database(paths: AppPaths, meter: Meter) -> Database:
        """Opens the program database; its migrations run once the backup is wired (DAT-04)."""
        reference: Path | None = None
        reference = Bootstrap._reference_database(paths)  # aquarium:block reference-db
        return Database(
            paths.program_db,
            paths.migrations / "program",
            paths.locks,
            reference=reference,
            waits=meter,
        )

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
    @staticmethod
    def _workers(settings: Settings) -> Workers:
        """One item after another, or parallel with the `parallel` block (DAT-11)."""
        workers: Workers = SequentialWorkers()
        cores = measured_cores()[0]  # aquarium:block parallel
        workers = PoolWorkers(settings.jobs.executor, cores)  # aquarium:block parallel
        return workers

    def _config_sources(self, definition: Definition, backend: Path) -> tuple[str, ...]:
        variables = [name for name in definition.environment().values() if name in self._environ]
        return (
            str(backend / "app_config.yaml"),
            str(self._paths.settings_definition),
            str(self._paths.program_db),
            *variables,
        )


APP_CONFIG = "config/backend/app_config.yaml"
# Events the event table keeps at any level; warnings and errors it keeps anyway (LOG-09).
KEPT_EVENTS = (
    Event.JOB_STARTED,
    Event.JOB_FINISHED,
    Event.JOB_STOP_REQUESTED,
    Event.BACKUP_CREATED,
    Event.BACKUP_RESTORED,
    Event.PASSWORD_CHANGED,
    Event.ACCOUNT_CREATED,
)
# Never in the event table, which backups hold: the one-time code of the first setup belongs in the
# container log only (SEC-09).
LEFT_OUT_EVENTS = (Event.WEB_SETUP_CODE,)


def _now() -> datetime:
    return datetime.now(UTC)


def job_command(job: int, console_level: int | None = None) -> list[str]:
    """The command line of the process that runs one job (DAT-10)."""
    command = [sys.executable, "-m", "app.processes", "job", str(job)]
    if console_level is not None:
        command += ["--console-level", str(console_level)]
    return command


def _database_ready(database: Database) -> bool:
    """Whether the program database is at this program's version (DAT-04)."""
    try:
        return database.version() > 0 and not database.pending()
    except AppError:
        return False


class _OtherJobs:
    """The running jobs except this process's own, for the restore that runs as a job."""

    def __init__(self, jobs: RunningJobs, own: int | None) -> None:
        self._jobs = jobs
        self._own = own

    def running(self) -> tuple[int, ...]:
        """The jobs whose process runs now, this one left out."""
        return tuple(job for job in self._jobs.running() if job != self._own)


def _invalid(key: str, detail: str) -> ConfigError:
    """An invalid value in app_config.yaml that only the wiring can tell, for a block's key."""
    return ConfigError("config_key_invalid", file=APP_CONFIG, key=key, detail=detail)


def _shipped(
    database: Database, texts: Mapping[str, Mapping[str, str]]
) -> dict[str, dict[str, str]]:
    """Mirrors the catalog and the texts into the program database, then reads the texts (DAT-15).

    The files stay the source; each mirror is reloaded only when it changed.
    """
    rows = [
        CommandRow(
            key=command.key,
            name=command.name,
            level=command.level.value,
            changes_data=command.changes_data,
            deletes_data=command.deletes_data,
            arguments=tuple((a.name, a.kind.value) for a in command.arguments),
        )
        for command in COMMANDS
    ]
    loaded = []
    if mirror_catalog(database, rows, _now()):
        loaded.append("catalog")
    if mirror_texts(database, texts, _now()):
        loaded.append("texts")
    if loaded:
        logger.info(Event.SHIPPED_LOADED, extra={"loaded": ",".join(loaded)})
    return read_texts(database)


def _record_events(parts: _Parts) -> None:
    """Adds the event table to the root logger, masked like the log (LOG-09, LOG-11)."""
    handler = EventTableHandler(EventTable(parts.database), KEPT_EVENTS, LEFT_OUT_EVENTS)
    handler.addFilter(log.ErrorIdFilter())
    handler.addFilter(log.SecretFilter(parts.registry))
    logging.getLogger().addHandler(handler)


def _upkeep(parts: _Parts) -> Callable[[], None]:
    """The databases checkpointed (DAT-14); also `serve` at its end, which loads no Django."""

    def upkeep() -> None:
        try:
            parts.database.checkpoint()
            checkpoint(parts.paths.web_db)
        except Exception as error:  # the next interval tries again
            logger.warning(Event.UPKEEP_FAILED, extra={"detail": str(error)})

    return upkeep


def _clean_up(
    parts: _Parts,
    jobs: Callable[[datetime], int],
    output: Callable[[datetime], int],
    dumps: Callable[[], int],
) -> Callable[[], dict[str, int]]:
    """Removes what the program keeps only for a while (DAT-17, LOG-09, LOG-14).

    Old events, audit entries, ended jobs (with their items, attempts, output, lock files and
    copies of `undo job`) and before them the output of ended jobs, all but the newest dumps, and
    temporary files a killed process left in /data.
    """
    log, kept = parts.settings.log, parts.settings.jobs.keep_days
    output_kept = parts.settings.jobs.output_keep_days

    def clean() -> dict[str, int]:
        now = _now()
        events = now - timedelta(days=log.events_keep_days)
        audit = now - timedelta(days=log.audit_keep_days)
        return {
            "events": EventTable(parts.database).prune(events),
            "audit": AuditLog(parts.database, _now).prune(audit),
            "job_output": output(now - timedelta(days=output_kept)),
            "jobs": jobs(now - timedelta(days=kept)),
            "dumps": dumps(),
            "leftovers": remove_leftovers(parts.paths.data),
        }

    return clean


def _housekeeping(
    clean: Callable[[], dict[str, int]], sessions: Callable[[], int]
) -> Callable[[], None]:
    """The worker process's clean-up at intervals (DAT-17), with Django's ended sessions."""

    def housekeeping() -> None:
        try:
            removed = {**clean(), "sessions": sessions()}
        except Exception as error:  # Django's errors too; the next interval tries again
            logger.warning(Event.UPKEEP_FAILED, extra={"detail": str(error)})
            return
        if any(removed.values()):
            logger.info(Event.DATA_PRUNED, extra=removed)

    return housekeeping


def _nothing(_jobs: tuple[int, ...]) -> None:
    """Nothing else belongs to a removed job without the block `data-protection`."""


def _migrate(parts: _Parts, update: ProgramUpdate, before: Callable[[], object] | None) -> None:
    """Migrates the program database, guarded by the update when the version changed (DAT-04).

    Raises:
        UpdateFailedError: A migration of an update failed; the databases were put back.
    """
    options = parts.options
    if options.manage_update:
        update.begin()
    try:
        parts.database.migrate(None if update.running else before)
    except UnsupportedVersionError:  # an older version on newer data: no update, a refusal
        if update.running:
            update.fail("older version")
        raise
    except Exception as error:
        if update.running:
            raise update.fail(error) from error
        raise
    if options.manage_update and options.finish_update:
        update.finish()


def _preferences(settings: SqliteSettingsRepository) -> setting_preferences.SettingPreferences:
    """The preferences of the accounts as their settings of scope `user` (FMT-07, UI-08)."""
    return setting_preferences.SettingPreferences(
        lambda name: {entry.key: entry for entry in settings.entries("user", name)},
        lambda name, key, value: settings.store(key, value, scope="user", subject=name),
        lambda name, key: settings.remove(key, scope="user", subject=name),
        settings.forget,
    )


def _account_names(wired: _Wired) -> tuple[str, ...]:
    """The name of every account, for the settings of scope `user` (FMT-07)."""
    return () if wired.accounts is None else tuple(a.name for a in wired.accounts.accounts())


def _role(wired: _Wired, name: str) -> str:
    """The role of an account, for its settings (FMT-07): `admin` or `user`.

    Raises:
        NotFoundError: There is no such account.
    """
    account = None if wired.accounts is None else wired.accounts.get(name)
    if account is None:
        raise NotFoundError("account_unknown", user=name)
    return "admin" if account.admin else "user"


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


def _app(parts: _Parts) -> Application:
    """The wired program, for adapters that need the catalog once a command runs."""
    app = parts.wired.app
    if app is None:  # pragma: no cover - adapters are called only by commands of the program
        unwired = "the program is not wired yet"
        raise RuntimeError(unwired)
    return app


def _wire_schedules(
    actions: dict[str, Callable[..., object]], parts: _Parts, runs: QueueRuns
) -> Callable[[Owners], ScheduleClock]:
    """Adds the schedule commands (DAT-16); returns how to build the clock of the worker process.

    The clock checks the owners' accounts, which live in Django; `_wire_web` has them.
    """
    store = SqliteScheduleStore(parts.database, _now)
    cron = LocalCron(local_zone())
    lines = CatalogLines(lambda: _app(parts))
    actions |= {
        "dir_schedule": ListSchedules(store, runs, cron, _now),
        "new_schedule": CreateSchedule(store, cron, lines, runs, _now),
        "edit_schedule": ChangeSchedule(store, cron, lines, runs, _now),
        "del_schedule": DeleteSchedule(store, runs),
        "run_schedule": RunSchedule(store, lines, runs),
    }
    return lambda owners: ScheduleClock(store, cron, lines, runs, owners=owners, now=_now)


# aquarium:begin block backup-encryption
def _cipher(parts: _Parts) -> AesGcmCipher:
    """Encrypts and decrypts backups with the Docker secret `backup_password` (BAK-07)."""
    return AesGcmCipher(lambda: parts.secrets.read("backup_password"))


# aquarium:end block backup-encryption
def _job_load(figures: QueueFigures) -> tuple[int, int]:
    """The jobs running and waiting, for the measurement of the minute (UI-13)."""
    return figures.running, figures.waiting


def _requests_total(database: Database) -> int:
    """The requests counted for /metrics so far, over every process (LOG-13)."""
    return sum(
        tally.count for (name, _labels), tally in MetricStore(database).read() if name == "request"
    )


def _never() -> bool:
    """No restore runs: a program without the backup block has none."""
    return False


def _never_two_factor(_name: str) -> bool:
    """No account has a second factor without the block `two-factor`."""
    return False


def _wire_web(  # noqa: PLR0913 - what the web part needs of the wiring
    actions: dict[str, Callable[..., object]],
    sessions: dict[str, Session],
    parts: _Parts,
    *,
    restoring: Callable[[], bool] = _never,
    clock: Callable[[Owners], Scheduler] | None = None,
    migration_backup: Callable[[], object] | None = None,
    figures: Callable[[], QueueFigures],
    clean: Callable[[], dict[str, int]],
    activity: tuple[RecordActivity, ShowActivity],
) -> None:
    """Adds `serve`, `manage` and the user commands, whose accounts live in Django (UI-02, UI-04).

    Args:
        actions: Where the use cases of the user and two-factor commands are added.
        sessions: Where `serve`, and Django's `manage`, are added.
        parts: The wired program's parts.
        restoring: Tells whether a restore runs now (BAK-04).
        clock: Builds the clock loop of the schedules with the owners' accounts (DAT-16).
        migration_backup: Makes the backup before Django's database is migrated (DAT-04).
        figures: The length of the queue and the jobs' run times, for `/metrics` (LOG-13).
        clean: Removes the program's old data and counts what went (DAT-17).
        activity: Measures the minute, and reads the last day back (UI-13).
    """
    django = DjangoInterface(migration_backup)

    def ready() -> None:
        app = parts.wired.app
        if app is not None:  # always, once a command runs
            django.ready(app)

    two_factor: Callable[[str], bool] = _never_two_factor
    second_factor: SecondFactorCheck | None = None
    # aquarium:begin block two-factor
    paths, secrets = parts.paths, parts.secrets
    factors = DjangoTwoFactorStore(
        ready, lambda: secret_key(secrets.read("web_secret_key"), paths.web / "secret_key")
    )
    two_factor = factors.enabled
    second_factor = CheckSecondFactor(factors, time.time)
    # aquarium:end block two-factor
    accounts = parts.wired.accounts = DjangoAccountStore(ready, two_factor)
    preferences = _preferences(parts.stored_settings)
    web = WebParts(
        parts.registry,
        restoring,
        None if clock is None else clock(AccountOwners(accounts.get)),
        EventTable(parts.database),
        _upkeep(parts),
        CallLimit(parts.database, _now),
        Flusher(parts.meter, MetricStore(parts.database)),
        figures,
        _housekeeping(clean, lambda: django.forget_sessions(_app(parts))),
        parts.live,
        *activity,
        preferences.get,
        second_factor,
    )
    sessions["manage"] = django.manage
    sessions["serve"] = WebServer(web, django, port=parts.port)
    actions |= {
        "dir_user": ListAccounts(accounts),
        "new_user": CreateAccount(accounts),
        "edit_password": ChangePassword(accounts),
        "del_user": DeleteAccount(accounts, preferences),
        "edit_preference": EditPreferences(accounts, preferences),
    }
    # aquarium:begin block two-factor
    actions |= {
        "new_two-factor": BeginTwoFactor(accounts, factors, parts.program.name, qr_path),
        "edit_two-factor": ConfirmTwoFactor(factors, time.time),
        "del_two-factor": RemoveTwoFactor(accounts, factors),
    }
    # aquarium:end block two-factor
