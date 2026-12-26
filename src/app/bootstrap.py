"""The composition root (ARC-01): builds settings, paths, logging, adapters and use cases.

Only this module knows every part. Entry points receive the wired `Application`.
"""

import functools
import json
import logging
import os
import sqlite3
import sys
import threading
import time  # aquarium:block two-factor
import typing
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app import wiring
from app.catalog.commands import COMMANDS, DIR_BACKUP, EXPORT_SETTING, RESTORE
from app.catalog.rights import grantable, granted, requester_for
from app.catalog.schema import from_json, to_json
from app.catalog.table import columns, page
from app.entrypoints.application import Application, Session, StartOptions
from app.entrypoints.cli.calls import SCHEDULE, announced, calls_of
from app.entrypoints.jobs import JobQueue, finish_restore
from app.entrypoints.mcp import mcp_session  # aquarium:block external-access
from app.entrypoints.schedules import AccountOwners, CatalogLines, QueueRuns
from app.entrypoints.shell.shell import run_shell
from app.entrypoints.web import protection
from app.entrypoints.web.interface import DjangoInterface
from app.entrypoints.web.serve import (
    MCP_PORT,  # aquarium:block external-access
    PORT,
    STOP_SECONDS,
    WebServer,
)
from app.entrypoints.web.site import Scheduler, SecondFactorCheck, TransferParts, WebParts
from app.entrypoints.web.steward_state import (
    scribe_counts,  # aquarium:variant reef
    serve_spool,
)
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
from app.kernel.exit_codes import ExitCode, ExitStatus
from app.kernel.files import StorageCapabilities
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.kernel.program import ProgramInfo
from app.kernel.requester import ADMIN, FIXED_ROLES, READ, TERMINAL, Requester
from app.kernel.settings import (
    ExternalPath,
    Language,
    LogSettings,
    Settings,
)
from app.kernel.threads import ProgramThread, unit
from app.modules.accounts import (
    NO_HOLDERS,
    AccountCleanup,
    ChangeAccountRole,
    ChangePassword,
    CreateAccount,
    CreateRole,
    DeleteAccount,
    DeleteRole,
    EditRole,
    FinishAccountCleanups,
    ListAccounts,
    ListRoles,
    RenameRole,
    ShowRole,
)

# aquarium:begin block external-access
from app.modules.accounts.accesses import (
    AccessRole,
    ConnectClient,
    CreateAccess,
    ListAccesses,
    RevokeAccess,
)

# aquarium:end block external-access
from app.modules.accounts.adapters import setting_preferences

# aquarium:begin block external-access
from app.modules.accounts.adapters.django_accesses import DjangoAccessStore

# aquarium:end block external-access
from app.modules.accounts.adapters.django_accounts import DjangoAccountStore
from app.modules.accounts.adapters.django_roles import DjangoRoleStore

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
    ArchiveFile,
    CreateBackup,
    DeliverBackups,
    ExternalData,
    ListBackups,
    RestoreBackup,
    RestoreCheck,
    RestoreReport,
    RunningJobs,
    VerifyBackup,
)
from app.modules.backup.adapters import (
    local_data,
    program_state,
    switching,
    tar_archives,
)

# aquarium:begin block external-db
from app.modules.backup.adapters.external_data import ExternalDatabasePart

# aquarium:end block external-db
from app.modules.backup.domain.archive import ENCRYPTED_SUFFIX, SUFFIX
from app.modules.connections import (
    CheckConnection,
    Connections,
    ConnectionsSettings,
    ConnectionSummary,
    CreateConnection,
    CreateWebhook,
    DeleteConnection,
    DeleteWebhook,
    DeliverWebhooks,
    EditConnection,
    EditConnectionSecret,
    ListConnections,
    ListWebhooks,
    Need,
    QueueEvents,
    Reach,
    RunWebhook,
    ShowWebhook,
    Webhooks,
    checked_need,
    checked_ways,
)
from app.modules.connections.adapters.django_connections import (
    DjangoConnectionStore,
    DjangoWebhookStore,
)
from app.modules.connections.adapters.http_outside import HttpOutside, caller_of, sftp_target
from app.modules.connections.adapters.waiting_events import EventStore, WaitingEvents

# aquarium:begin block dashboard
from app.modules.dashboard import AccountLayouts, DeleteLayout, EditLayout, ShowLayout
from app.modules.dashboard.adapters.document_layouts import DocumentLayouts

# aquarium:end block dashboard
from app.modules.jobs import (
    ApproveJob,
    ContJob,
    Counts,
    JobEnding,
    JobExecutor,
    JobRunner,
    JobStart,
    ListJobs,
    Policy,
    QueueFigures,
    ReadOutput,
    RejectJob,
    RunItems,
    ShowJob,
    StopJob,
    SubmitJob,
    Task,
    Workers,
)
from app.modules.jobs.adapters.child_processes import ChildJobProcesses
from app.modules.jobs.adapters.container_capacity import ContainerCapacity
from app.modules.jobs.adapters.django_jobs import INPUT_PURPOSE, DjangoJobStore
from app.modules.jobs.adapters.django_output import DjangoJobOutput
from app.modules.jobs.adapters.signals import SignalInterruption
from app.modules.jobs.application.slots import MAX_JOBS
from app.modules.protection import (
    ProtectChange,
    UndoJob,
)
from app.modules.protection.adapters import django_undo_log, local_originals
from app.modules.schedules import (
    ChangeSchedule,
    CreateSchedule,
    DeleteSchedule,
    HoldSchedule,
    ListSchedules,
    Owners,
    RunSchedule,
    ScheduleClock,
)
from app.modules.schedules.adapters.django_schedules import DjangoScheduleStore
from app.modules.system import (
    AccountDocuments,
    CheckHealth,
    CleanupDue,
    ConnectionListProbe,
    ConnectionProbe,
    ConnectionStatus,
    ExportPreferences,
    ExportSettings,
    HealthProbe,
    ImportPreferences,
    ImportSettings,
    JobHour,
    ManageSettings,
    MigrateExternal,  # aquarium:block external-db
    RecordActivity,
    RecordToolDirectory,
    ShowActivity,
    ShowAudit,
    ShowError,
    ShowEvents,
    ShowMetrics,
    ShowStatus,
    ToolDirectory,
)
from app.modules.system.adapters import json_settings_documents as settings_files
from app.modules.system.adapters.django_activity import DjangoActivity
from app.modules.system.adapters.django_audit import DjangoAuditTrail
from app.modules.system.adapters.django_events import DjangoEventLog
from app.modules.system.adapters.django_metrics import DjangoMetricReader
from app.modules.system.adapters.django_settings import (
    DjangoSettingsRepository,
    peek_system_values,
)
from app.modules.system.adapters.document_tool_directory import DocumentToolDirectory

# aquarium:begin block external-db
from app.modules.system.adapters.external_db_migrations import ExternalDatabaseSchema
from app.modules.system.adapters.external_db_status import ExternalDatabaseConnection

# aquarium:end block external-db
from app.modules.system.adapters.machine import (
    AreaProbe,
    Ceilings,
    DatabaseProbe,
    DataVolumeProbe,
    LocalVolumes,
    ServeProbe,
    ServerFiles,
    ServeStateServer,
    SettingsProbe,
    WebProbe,
    WritableFolderProbe,
    kept_entries,  # aquarium:part rack-cache
)
from app.modules.system.adapters.measured_tool_directory import MeasuredToolDirectory
from app.modules.system.domain.settings_document import MAX_BYTES as MAX_SETTINGS_BYTES
from app.modules.transfer import (
    EXPORT,
    Access,
    AppendToUpload,
    Caller,
    CancelUpload,
    Download,
    DownloadPurpose,
    ExportList,
    OpenDownload,
    Page,
    Purposes,
    ShowUpload,
    StartUpload,
    TakenFile,
    TidyExports,
    TidyUploads,
    UploadPurpose,
)
from app.modules.transfer.adapters.config_exports import FOLDER as EXPORTS
from app.modules.transfer.adapters.config_exports import ConfigExports
from app.modules.transfer.adapters.config_uploads import FOLDER as UPLOADS
from app.modules.transfer.adapters.config_uploads import ConfigUploads
from app.modules.transfer.adapters.django_uploads import DjangoUploadRecords

# aquarium:begin block user-secrets
from app.modules.vault import (
    DeleteUserSecret,
    EditUserSecret,
    ListUserSecrets,
    SecretVault,
    VaultSettings,
    checked_secret_need,
)
from app.modules.vault.adapters.django_user_secrets import DjangoUserSecretStore

# aquarium:end block user-secrets
from app.platform import (
    cache_store,  # aquarium:part rack-cache
    database_engine,
    database_owner,
    django_setup,
    host,
    locks,
    log,
    memory_share,
    once,
    request_ids,
    restore_handover,
    scratch,
    versions,
    watched,
)
from app.platform import reference as reference_db
from app.platform.audit import AuditLog
from app.platform.call_limit import CallLimit
from app.platform.capacity import (
    MIN_WORKERS,  # aquarium:part worker-limit
    ceiling,
    measured_cores,
)
from app.platform.config import AppConfig, load_app_config, resolve, usable_values
from app.platform.config_files import MEGABYTE, ConfigFiles
from app.platform.cron import LocalCron, local_zone
from app.platform.data_volume import (
    ACCEPT_NEW_VARIABLE,
    check_data_volume_mounted,
    prepare_data_volume,
)
from app.platform.database import Database
from app.platform.document_writer import DocumentFiles, writer_of, writers_lock
from app.platform.encryption import AesGcmCipher  # aquarium:block backup-encryption
from app.platform.event_table import (
    KEPT_EVENTS,
    LEFT_OUT_EVENTS,
    EventSink,
    EventSpool,
    EventTable,
    EventTableHandler,
    EventWriter,
)
from app.platform.files import Document, parse_json, read_yaml
from app.platform.gateways.file_gateway import Area, StagedToolFiles, StaleParts
from app.platform.gateways.file_gateway import areas as file_areas
from app.platform.gateways.file_gateway.remote import Backend, RemoteStore, remote_areas
from app.platform.gateways.file_gateway.sftp import CAPABILITIES as SFTP_CAPABILITIES
from app.platform.gateways.file_gateway.sftp import SftpStore
from app.platform.gateways.file_gateway.webdav import CAPABILITIES as WEBDAV_CAPABILITIES
from app.platform.gateways.file_gateway.webdav import WebdavStore

# aquarium:begin block external-db
from app.platform.gateways.relational_gateway.backup import ExternalBackup

# aquarium:begin part database-servers
from app.platform.gateways.relational_gateway.connection import SECRET as EXTERNAL_DB_SECRET

# aquarium:end part database-servers
from app.platform.gateways.relational_gateway.connection import ExternalDatabase
from app.platform.gateways.relational_gateway.health import ExternalDatabaseProbe
from app.platform.gateways.relational_gateway.migration import STAMP as EXTERNAL_DB_STAMP
from app.platform.gateways.relational_gateway.migration import ExternalMigrations

# aquarium:end block external-db
from app.platform.housekeeping import remove_leftovers
from app.platform.i18n import ENGLISH, Translator, load_texts
from app.platform.live_settings import (
    LiveSettings,
)
from app.platform.meter import Meter
from app.platform.metrics import Flusher, MetricStore
from app.platform.notify import NotificationHandler, apprise_sender, notification_urls
from app.platform.outbox import OUTBOX, Outbox
from app.platform.parallel import PoolWorkers
from app.platform.qr import path as qr_path  # aquarium:block two-factor
from app.platform.reference import facts
from app.platform.restore_handover import CALLER
from app.platform.results import FILE as RESULTS_FILE
from app.platform.results import KeptResults
from app.platform.sealed import Sealer
from app.platform.secrets import SecretRegistry, SecretsReader
from app.platform.serve_state import state_path
from app.platform.settings_definition import Definition, load_definition
from app.platform.shipped import CommandRow, mirror_catalog, mirror_texts, read_texts
from app.platform.signing import KEY_FILE, SECRET, SigningKey
from app.platform.system import read_program_info
from app.platform.tools import (
    ToolRunner,
    ToolWrapper,
)
from app.platform.update import ProgramUpdate
from app.platform.volumes import check_config_volume
from app.platform.watcher_state import state_file as watcher_state_file
from app.project_parts import ProjectParts
from app.stewards import children_paths

logger = logging.getLogger(__name__)

# What `KeptResults` keeps was one JSON file each in this folder of /config up to version 1.4.0.
_OLD_RESULTS = "cache"


@dataclass(slots=True)
class _Wired:
    """The wired program, once it exists: Django is set up from it at the first user command.

    Attributes:
        app: The program.
        queue: The queue, once the jobs are wired.
        update: The guard of the migrations of this start (DAT-04).
        accounts: The accounts, once the web is wired; the settings of scope `user` need them.
        switch: The switch of a restore its job handed over to this process (BAK-04), once the
            backup is wired.
        switch_checked: The job's result with what the checks found on /data after that switch
            (BAK-08).
        account_documents: What accounts keep beside their settings, each kind (FMT-07); it
            travels with their preferences and goes with a deleted account.
        account_cleanups: What goes with a deleted account (DAT-03).
        restore_checks: What compares /data with a restored backup's data (BAK-08).
        at_this_version: What a start checks once the databases are at this version, since it
            needs their facts; each raises a `ConfigError`.
        take_overs: What moves the files an older version kept into the databases, at a start and
            after the restore of an older backup.
        waiting_events: The events that wait for a webhook (UI-20), once the connections are wired.
    """

    app: Application | None = None
    queue: JobQueue | None = None
    update: ProgramUpdate | None = None
    accounts: DjangoAccountStore | None = None
    roles: DjangoRoleStore | None = None
    switch: Callable[[str], object | None] | None = None
    switch_checked: Callable[[object], str | None] | None = None
    account_documents: list[AccountDocuments] = field(default_factory=list)
    account_cleanups: list[AccountCleanup] = field(default_factory=list)
    restore_checks: list[RestoreCheck] = field(default_factory=list)
    at_this_version: list[Callable[[], object]] = field(default_factory=list)
    take_overs: list[Callable[[], object]] = field(default_factory=list)
    waiting_events: WaitingEvents | None = None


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
    database: Database  # the core database
    program_database: Database
    wired: _Wired
    port: int
    mcp_port: int  # aquarium:block external-access
    meter: Meter
    live: LiveSettings
    stored_settings: DjangoSettingsRepository
    files: ConfigFiles
    areas: dict[Path, Area]  # the file gateway: /data and the external paths (DAT-01)
    exports: Outbox  # exported settings on their way to /data/exports

    def sealer(self, purpose: str) -> Sealer:
        """Encrypts and decrypts secrets kept in the database for `purpose` (SEC-05)."""
        return Sealer(
            lambda: protection.secret_key(
                self.secrets.read("web_secret_key"), self.paths.web / "secret_key", self.files
            ),
            purpose,
        )


@dataclass(frozen=True, slots=True)
class _Working:
    """Where working data goes: paths, the writer of /config, the file gateway, the outbox."""

    paths: AppPaths
    files: ConfigFiles
    areas: dict[Path, Area]
    exports: Outbox


def kept_out_of_backups(paths: AppPaths, settings: Settings) -> tuple[str, ...]:
    """The files below /config a backup leaves out and a restore keeps (BAK-02).

    The data volume's identity and the signing key belong to this installation, never to a backup
    (CTR-13, BAK-03): anyone who reads an archive could sign with its key. The web interface's
    secret key goes into backups only with `web.backup_key`.
    """
    own: tuple[str, ...] = (paths.data_record.name, str(KEY_FILE))
    # aquarium:begin block external-db
    # What this installation's external database was found up to date with: on another machine,
    # or after `--internal-only`, the next start has to look at the database itself.
    own += (EXTERNAL_DB_STAMP,)
    # aquarium:end block external-db
    own += (str(RESULTS_FILE),)  # computed again; a restore keeps this installation's (DAT-18)
    return own + (() if settings.web.backup_key else ("web/secret_key",))


def paths_from(environ: Mapping[str, str]) -> AppPaths:
    """The paths a parent hands its children, or the container's; only children and tests use it."""
    return children_paths(environ)


class Bootstrap:
    """Wires the program for one process.

    Args:
        paths: The program paths; the container paths unless a child of `serve` or a test passes
            its own.
        environ: The process environment.
        port: The port of the web interface; tests choose a free one.
        mcp_port: The port of MCP (MCP-05); tests choose one.  # aquarium:block external-access
    """

    def __init__(
        self,
        paths: AppPaths | None = None,
        environ: Mapping[str, str] | None = None,
        port: int = PORT,
        mcp_port: int = MCP_PORT,  # aquarium:block external-access
    ) -> None:
        self._environ = os.environ if environ is None else environ
        self._paths = paths or AppPaths.container()
        self._port = port
        self._mcp_port = mcp_port  # aquarium:block external-access

    def _check_before_the_databases(self, options: StartOptions) -> None:
        """Refuses an unsafe host or volume, and a missing or untested SQLite extension.

        CTR-13 for the volume, DAT-11 and DAT-08 for the extensions, the room in `/dev/shm` and one
        container on the databases (platform/host.py, platform/database_owner.py).
        # aquarium:begin part rack-cache
        Then the cache every process shares, DAT-18 (platform/cache_store.py).
        # aquarium:end part rack-cache

        Raises:
            ConfigError: The kernel is older than 5.3, the volume is not local or not writable,
                the SQLite extension and SQLite are not the pair that targets.toml names, the
                extension scratchvfs is missing or does not load, or `/dev/shm` is too small.
            BlockedError: Processes of another container work with the databases.
        """
        # Before anything is written to the volume, in every process.
        if not options.peek_settings:
            host.check_kernel()
            check_config_volume(self._paths.config)
        # Before any database is opened, for every command.
        database_engine.check(self._paths.program / "config" / "build" / "targets.toml")
        scratch.check()
        if not options.peek_settings:
            host.check_shared_memory()
            database_owner.claim(self._paths.locks)
        # aquarium:begin part rack-cache
        # Every process works with the rack cache or not at all, `serve` itself and `health`
        # too; only `--help` and `--version` do no work. Those with Django probe each shard.
        if not options.peek_settings:
            cache_store.check(self._paths.rack_cache)
        if options.django and not options.peek_settings:
            from app.platform import cache_shards  # noqa: PLC0415 - diskcache loads Django

            cache_shards.probe(self._paths.rack_cache)
        # aquarium:end part rack-cache

    def _register(self) -> None:
        """Registers a child of `serve` or of the deputy with the watcher (platform/watched.py).

        Its caches take the memory regulator's budget from then on (platform/memory_share.py).
        """
        registration = watched.register(self._paths.registered, self._environ)
        if registration is not None:
            memory_share.setup(
                watched.memory_path(registration.parent, os.getpid()),
                watcher_state_file(self._paths.watcher),
            )

    def start(self, options: StartOptions) -> Application:
        """Builds the program with the global options of the call.

        Raises:
            AppError: Configuration, settings or texts cannot be loaded, or `--lang` names a
                language the program does not offer.
        """
        backend = self._paths.shipped_config / "backend"
        config = self._config(backend)
        definition = config.definition
        texts = load_texts(self._paths.shipped_config / "frontend" / "i18n")
        arguments = self._arguments(options, definition)
        logging_config = read_yaml(backend / "logging.yaml")
        registry = SecretRegistry()
        # Logging starts with the defaults, so that reading the stored settings can log already.
        self._configure_logging(logging_config, options, config.defaults.log, registry)
        self._check_before_the_databases(options)
        # Before the first database opens: a child of `serve` or of the deputy is watched from now
        # on.
        self._register()
        # Read only and before the migrations, so that the start already works with them (FMT-07).
        known, stored = peek_system_values(self._paths.core_db)
        environ = self._environ
        settings = resolve(
            config,
            stored=usable_values(definition, "system", stored),
            environ=environ,
            arguments=arguments,
        ).settings
        if not options.peek_settings:
            self._configure_logging(logging_config, options, settings.log, registry)
        # Before anything is written to the data volume; also for the backup commands, which work on
        # data of any version; never for `health`, `--help` and `--version`.
        if not options.peek_settings and (options.prepare_data or options.check_volume):
            self._prepare_data_volume(options, settings)
        paths = (working := self._working_data(settings)).paths
        program = read_program_info(
            self._paths.program / "pyproject.toml",
            self._paths.program / "config" / "build" / "targets.toml",
        )
        secrets = SecretsReader(paths.secrets, self._environ, registry)
        meter = Meter()  # what this process measures for /metrics (LOG-13)
        database, program_database = self._databases(paths, meter, options, settings)
        wired = _Wired()
        repository, transfer = self._settings(config, arguments, wired, program, working)

        def effective() -> Settings:
            stored = repository.system_values()
            return resolve(config, stored=stored, environ=environ, arguments=arguments).settings

        live = LiveSettings(
            repository.version, effective, settings, known, pending=versions.in_transaction
        )
        actions: dict[str, Callable[..., object]] = {
            "set": ManageSettings(repository),
            **transfer,
            "dir_audit": ShowAudit(DjangoAuditTrail(AuditLog(_now))),
            "dir_event": ShowEvents(DjangoEventLog(EventTable()), _now),
            "type_error": ShowError(DjangoEventLog(EventTable())),
            "dir_metric": ShowMetrics(DjangoMetricReader(MetricStore())),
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
            program_database,
            wired,
            self._port,
            self._mcp_port,  # aquarium:block external-access
            meter,
            live,
            repository,
            working.files,
            working.areas,
            working.exports,
        )
        sessions: dict[str, Session] = {"shell": run_shell}
        self._wire_blocks(actions, sessions, parts)
        audit: AuditLog | None = None
        if options.prepare_data and options.django:  # migrated now; `serve` after its child
            _at_this_version(repository, wired, database.migration_lock)
            translator = Translator(_shipped(database, texts), settings.ui.language)
            audit = AuditLog(_now, paused=_restoring(parts))
        _record_events(parts)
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
            calls=calls_of(self._environ),
            changes_once=options.django and not options.peek_settings,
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
        # What lies outside the program: `health` shows these probes, but the program's health does
        # not depend on them; the status and /metrics probe the connections to services.
        optional: list[HealthProbe] = [
            AreaProbe(area) for root, area in parts.areas.items() if root != paths.data
        ]
        connections: list[ConnectionProbe | ConnectionListProbe] = []
        # Migrations of databases outside /config: after the SQLite files, under the same update.
        later: list[Callable[[Callable[[], object] | None], object]] = []
        # aquarium:begin block external-db
        external_db = ExternalDatabase(
            settings.external_db,
            # aquarium:begin part database-servers
            # The file or the variable DB_PASSWORD, as the user chose: both are equal (SEC-05).
            lambda: parts.secrets.read(EXTERNAL_DB_SECRET, variable_allowed=True),
            # aquarium:end part database-servers
            # Late: the migrations need the connection, which checks its tables through them.
            ready=lambda connection: external_migrations.require_current(connection),  # noqa: PLW0108 - `external_migrations` is made after this line
        )
        external_migrations = ExternalMigrations(
            external_db, stamp=paths.config / EXTERNAL_DB_STAMP, files=parts.files
        )
        connections.append(ExternalDatabaseConnection(external_db, external_migrations))
        if external_db.configured:
            optional.append(ExternalDatabaseProbe(external_db))
        later.append(external_migrations.at_start)
        # aquarium:end block external-db
        deliver_webhooks, services = _wire_connections(actions, parts, connections)
        remote = remote_areas(
            parts.paths,
            reserve_mb=parts.settings.data.reserve_mb,
            store_of=lambda name, external: _remote_store(services, name, external),
        )
        parts.areas.update(remote)
        optional.extend(AreaProbe(area) for area in remote.values())
        _check_external(paths)
        actions["health"] = CheckHealth(
            [
                WritableFolderProbe("config_volume", paths.config),
                DataVolumeProbe(paths.data, paths.data_record),
                SettingsProbe(paths.core_db),
                DatabaseProbe("program_database", paths.program_db),
                ServeProbe(state_path(paths.config)),
                # A web worker's own /health must not ask the web again.
                *([] if parts.options.web_worker else [WebProbe(state_path(paths.config))]),
            ],
            optional,
        )
        # What may be uploaded and downloaded (module `transfer`); each module adds its purposes.
        # Every list exports as a CSV file, which only the account that exported it downloads.
        exports = ConfigExports(parts.files.below(EXPORTS))
        uploads: list[UploadPurpose] = []
        downloads: list[DownloadPurpose] = [
            DownloadPurpose(EXPORT, Access.ACCOUNT, lambda key, by: exports.download(by.owner, key))
        ]
        _wire_exports(actions, parts, exports)
        document_files = DocumentFiles(paths.documents, parts.files, paths.locks)
        write_documents = writer_of(self._environ, document_files)
        # aquarium:begin block dashboard
        layouts = DocumentLayouts(paths.documents, write_documents)
        parts.wired.account_documents.append(_wire_dashboard(actions, parts, layouts))
        # aquarium:end block dashboard
        _wire_setting_files(actions, parts, exports, uploads, downloads)
        jobs = DjangoJobStore(
            parts.files.below(parts.files.relative(paths.locks)),
            _now,
            parts.sealer(INPUT_PURPOSE),
            parts.registry.add_for_call,
        )
        output = DjangoJobOutput()
        activity = DjangoActivity()
        server = _server(paths, parts.settings)
        # The tool directory (DAT-07): every wrapper of a tool is added here, the start records
        # them with the system profile, and a task that needs a tool checks the record first.
        wrappers: list[ToolWrapper] = []
        directory = DocumentToolDirectory(paths.documents, write_documents)
        starts: dict[str, JobStart] = {}  # what must hold before a job of a task starts
        # Signs every backup; the restore trusts what it signed (BAK-03).
        signing_key = SigningKey(lambda: parts.secrets.read(SECRET), parts.files)
        actions["status"] = ShowStatus(
            parts.program,
            parts.live.current,
            paths,
            LocalVolumes(parts.areas),
            server,
            backup_key=signing_key.fingerprint,
            activity=activity,
            ended_jobs=lambda since: tuple(
                JobHour(hour.hour, hour.finished, hour.failed, hour.stopped)
                for hour in jobs.ended_by_hour(since)
            ),
            now=_now,
            waiting_backups=lambda: len(archives.waiting()),
            cleanups_due=lambda: _cleanups_due(parts.wired),
            connections=connections,
            directory=directory.recorded,
        )
        runner = JobRunner(jobs, self._workers(paths, settings), SignalInterruption())
        tasks: dict[str, Task] = {}  # by name
        runs: dict[str, Task] = {}  # by the key of its `run` command
        endings: dict[str, JobEnding] = {}  # what a task does once a job's items are through
        actions |= {
            "dir_job": ListJobs(jobs),
            "type_job": ShowJob(jobs, jobs, output, parse_json),
            "stop_job": StopJob(jobs, jobs),
            "cont_job": ContJob(tasks, jobs),
            "retry_job": ContJob(tasks, jobs),
            "approve_job": ApproveJob(jobs, jobs, _now),
            "reject_job": RejectJob(jobs, jobs),
        }
        undo_log = django_undo_log.DjangoUndoLog(_now)
        originals = local_originals.LocalOriginals(parts.areas, settings.protection.originals)
        actions["undo_job"] = UndoJob(undo_log, originals, jobs)
        with_jobs = originals.forget  # what goes with a removed job: the copies of `undo job`
        project = ProjectParts(
            actions=actions,
            tasks=tasks,
            runs=runs,
            starts=starts,
            endings=endings,
            uploads=uploads,
            downloads=downloads,
            wrappers=wrappers,
            account_cleanups=parts.wired.account_cleanups,
            restore_checks=parts.wired.restore_checks,
            account_documents=parts.wired.account_documents,
            cleanups={},
            paths=paths,
            areas=parts.areas,
            files=parts.files,
            settings=settings,
            live=parts.live,
            secrets=parts.secrets,
            sealer=parts.sealer,
            mask=parts.registry.add,
            write_documents=write_documents,
            jobs=jobs,
            runner=runner,
            directory=directory,
            tools=ToolRunner(settings.tools.timeout_seconds, self._environ),
            tool_files=StagedToolFiles(scratch.places(paths)),
            protect=ProtectChange(undo_log, originals),
            now=_now,
            connections=services,
            external_db=external_db,  # aquarium:block external-db
            vault=_wire_vault(actions, parts),  # aquarium:block user-secrets
        )
        for wire in wiring.WIRINGS:  # the program's own modules (src/app/wiring.py)
            wire(project)
        running: RunningJobs = program_state.NoRunningJobs()
        running = _OtherJobs(jobs, parts.options.job)
        # The manifest tells no schema version: Django's migrations do (DjangoInterface).
        supported: dict[str, int] = {}
        cipher: tar_archives.StreamCipher | None = None
        cipher = _cipher(parts)  # aquarium:block backup-encryption
        config_files = parts.files
        results = KeptResults(
            paths.documents,
            write_documents,
            DocumentFiles(paths.documents, config_files, paths.locks).discard_damaged,
            settings.cache.files_max_mb,
        )
        record_tools = _recording(
            RecordToolDirectory(
                MeasuredToolDirectory(
                    wrappers,
                    results,
                    parts.program,
                    paths.shipped_config / "build" / "targets.toml",
                ),
                directory,
            )
        )
        outbox = Outbox(
            config_files, "backups", parts.areas[paths.data].below("backups"), keep_sent=1
        )
        archives = tar_archives.TarArchiveStore(
            outbox,
            config_files,
            parts.program.name,
            cipher,
            signer=signing_key,
            checks=results,
            now=_now,
            shown=paths.backups,
            areas=parts.areas,
        )
        # The switch of a restore waits until no process has a database open (BAK-04).
        switch = switching.RestoreSwitching(
            paths.config,
            paths.run,
            paths.instance_lock,
            (paths.core_db, paths.program_db),
            close=django_setup.close_connections,
            encode=_restore_result,
            decode=_restore_report,
            job=parts.options.job,
            held=(writers_lock(paths.locks),),  # no document is written meanwhile
        )
        data = local_data.LocalData(
            config_files,
            paths.config / OUTBOX,
            settings.backup.exclude,
            paths.locks,
            kept_out=kept_out_of_backups(paths, settings),
            handed_over=switch.handed_over,
        )
        if parts.options.prepare_data:
            data.recover()  # before anything reads the data
            config_files.remove_tree(_OLD_RESULTS)  # before the update's backup would hold it
            signing_key.prepare()  # at the first start, so that no reading call writes it
        # The program's own external database is the second part of every backup (BAK-02).
        external: ExternalData | None = None
        # aquarium:begin block external-db
        external = ExternalDatabasePart(ExternalBackup(external_db), paths.config / OUTBOX)
        # aquarium:end block external-db
        backup = CreateBackup(
            data,
            archives,
            parts.program,
            settings.backup.keep,
            _now,
            encrypted=settings.backup.encrypt,  # aquarium:block backup-encryption
            external=external,
        )
        after_restore: list[Callable[[], object]] = [
            lambda: django_setup.migrate_restored(database.migration_lock),
            lambda: _take_over(parts.wired, database.migration_lock),  # files of an older version
            jobs.stop_restored,
            # What the processes keep in memory belonged to the data before (DAT-18).
            versions.jump,
            # The restored data is migrated to this version now: no update at the next start.
            lambda: parts.files.write(
                parts.files.relative(paths.program_version), f"{parts.program.version}\n".encode()
            ),
            # The restored record describes the machine the backup came from.
            record_tools,
        ]
        maintenance = program_state.MaintenanceFlag(
            parts.files.below(parts.files.relative(paths.locks)), _handed_over(paths)
        )
        submit = SubmitJob(jobs, jobs, runs, starts)
        parts.wired.queue = self._queue(
            parts,
            jobs,
            (submit, RunItems(tasks, jobs, runner, endings, starts)),
            maintenance,
            output,
        )
        restore = RestoreBackup(
            archives,
            data,
            backup,
            parts.program,
            supported=supported,
            jobs=running,
            maintenance=maintenance,
            key=signing_key,
            strict=settings.backup.signature == "strict",
            migrate=lambda: [step() for step in after_restore],
            check=DjangoInterface.check_restored,
            external=external,
            switching=switch,
            checks=parts.wired.restore_checks,
        )
        parts.wired.switch = restore.finish_taken
        parts.wired.switch_checked = restore.checked_result
        uploads.append(
            UploadPurpose(
                "backup",
                Access.ADMIN,
                lambda taken: {"backup": archives.adopt(taken.path)},
                suffixes=(SUFFIX, ENCRYPTED_SUFFIX),
                setup=True,
            )
        )
        # Whoever may list the backups may download them (UI-19), also from outside (UI-18).
        downloads.append(
            DownloadPurpose(
                "backup",
                Access.ADMIN,
                lambda name, _by: _archive(archives.download(name)),
                command=DIR_BACKUP.key,
            )
        )
        actions |= {
            "backup": backup,
            "dir_backup": ListBackups(archives, str(paths.backups)),
            "verify": VerifyBackup(archives, signing_key),
            "restore": restore,
        }
        # One backup before migrations per process: the first covers all of /config (DAT-04). While
        # `serve` updates, its backup and copies cover the migrations of its preparing child.
        migration_backup = _once(
            lambda: None if paths.update.is_dir() else backup(reason="migration")
        )
        transfer = _transfer(parts, Purposes(uploads, downloads))
        _wire_web(
            actions,
            sessions,
            parts,
            transfer=transfer[0],
            connections=connections,
            restoring=maintenance.is_active,
            clock=_wire_schedules(
                actions, parts, QueueRuns(submit, jobs, lambda: _app(parts)), maintenance.is_active
            ),
            figures=jobs.figures,
            clean=_clean_up(
                parts,
                (
                    lambda before: jobs.prune(before, with_jobs),
                    lambda most: jobs.cap(most, with_jobs),
                ),
                output.prune,
                lambda: (
                    *DeliverBackups(archives, settings.backup.keep, _now, external)(),
                    *parts.exports.deliver_waiting(),
                ),
                more={"uploads": transfer[1], "results": results.prune, **project.cleanups},
            ),
            tidy_exports=TidyExports(exports, _now),
            deliver_webhooks=deliver_webhooks,
            activity=(
                RecordActivity(
                    server,
                    lambda: _job_load(jobs.figures()),
                    _requests_total,
                    activity,
                    _now,
                ),
                ShowActivity(activity),
            ),
        )
        # Notifications first, so that a failing backup or migration at the start notifies.
        self._notifications(parts)
        # aquarium:begin block external-db
        actions["migrate_external"] = MigrateExternal(
            ExternalDatabaseSchema(external_migrations, migration_backup)
        )
        # aquarium:end block external-db
        if parts.options.prepare_data:
            database = parts.database
            parts.wired.update = ProgramUpdate(
                paths.program_version,
                paths.update,
                (paths.core_db, paths.program_db),
                parts.program.version,
                lambda previous: backup(reason="update", version=previous).name,
                lock=paths.locks / "update.lock",
                too_new=lambda: any(
                    django_setup.unknown_migrations(file)
                    for file in (paths.core_db, paths.program_db)
                ),
                files=parts.files,
                close=django_setup.close_connections,
            )
            _migrate(parts, parts.wired.update, migration_backup, later)
            # The one start of the program, not the children it starts, writes the record (DAT-07).
            if parts.options.django and parts.options.external_migrations:
                _unless(maintenance.is_active, record_tools)()

    def _queue(
        self,
        parts: _Parts,
        jobs: DjangoJobStore,
        use_cases: tuple[SubmitJob, RunItems],
        maintenance: program_state.MaintenanceFlag,
        output: DjangoJobOutput,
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
                capacity=ContainerCapacity(
                    state_path(parts.paths.config), most_jobs=most_jobs(settings.max_parallel)
                ),
                paused=maintenance.is_active,
                now=_now,
                finished=lambda _job: _finish_restore(parts.wired, CALLER),
            )

        return JobQueue(
            submitter=submit,
            store=jobs,
            request_stop=jobs.request_stop,
            run_items=run_items,
            executor=executor,
            instance_lock=parts.paths.instance_lock,
            ready=lambda: _databases_ready(parts.paths.core_db, parts.paths.program_db),
            interruption=SignalInterruption(),
            read_output=ReadOutput(jobs, output),
            requester_of=lambda actor, access: _requester_of(parts.wired, actor, access),
            progress=lambda job: _item_counts(jobs, job),
        )

    def shipped_log(self) -> LogSettings:
        """The shipped log settings, without stored values or the environment.

        Raises:
            AppError: The shipped configuration cannot be loaded.
        """
        return self._config(self._paths.shipped_config / "backend").defaults.log

    def fallback_translator(self) -> Translator | None:
        """Returns English texts for a message when the start failed, if they can be loaded."""
        try:
            return Translator(load_texts(self._paths.shipped_config / "frontend" / "i18n"), ENGLISH)
        except AppError:
            return None

    def serve_failed_update(self, error: UpdateFailedError) -> ExitCode:
        """`serve` after a failed update: 503 with the reason on its port until it is stopped."""
        with locks.held(self._paths.instance_lock, wait=False) as mine:
            if not mine:  # another `serve` runs on this config volume and answers
                return ExitCode.BLOCKED
            return serve_update_failed(
                self._paths.shipped_config / "frontend" / "i18n",
                error,
                self._port,
                state_path(self._paths.config),
            )

    def _settings(
        self,
        config: AppConfig,
        arguments: Mapping[str, str],
        wired: _Wired,
        program: ProgramInfo,
        working: _Working,
    ) -> tuple[DjangoSettingsRepository, dict[str, Callable[..., object]]]:
        """The stored settings (FMT-07), and `export setting` and `import setting` (JSON)."""
        repository = DjangoSettingsRepository(
            config,
            self._environ,
            arguments,
            role_of=lambda name: _role(wired, name),
            accounts=lambda: _account_names(wired),
            custom_roles=lambda: _custom_roles(wired),
        )
        documents = settings_files.JsonSettingsDocuments(
            working.exports, self._paths.data / "exports"
        )
        return repository, {
            "export_setting": ExportSettings(
                repository, documents, settings_files.JsonText(), program, _now
            ),
            "import_setting": ImportSettings(repository, documents, settings_files.JsonText()),
        }

    def _config(self, backend: Path) -> AppConfig:
        """The configuration: app_config.yaml and the settings definition, both checked.

        The definition is checked without its schema, which the gate and the build check, so
        that no start waits for the schema library (settings_definition.py).
        """
        definition = load_definition(self._paths.settings_definition)
        return load_app_config(backend / "app_config.yaml", definition, MODULE_SETTINGS)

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

    def _working_data(self, settings: Settings) -> _Working:
        """The paths with the external ones, the writer of /config, the file gateway, the outbox."""
        paths = self._paths.with_external(settings.external_paths)
        files = ConfigFiles(paths.config, reserve=settings.config.reserve_mb * MEGABYTE)
        areas = file_areas(paths, reserve_mb=settings.data.reserve_mb)
        exports = Outbox(files, "exports", areas[paths.data].below("exports"), keep_sent=0)
        return _Working(paths, files, areas, exports)

    def _prepare_data_volume(self, options: StartOptions, settings: Settings) -> None:
        """Checks the data volume and creates its folders (CTR-13); the mount not in development."""
        if options.check_volume and not self._paths.development:
            check_data_volume_mounted(self._paths.data)
        prepare_data_volume(
            self._paths.data,
            settings.data.folders,
            self._paths.data_record,
            lock=self._paths.locks / "data_volume.lock",
            accept_new=self._environ.get(ACCEPT_NEW_VARIABLE, "").lower() == "true",
        )

    @staticmethod
    def _databases(
        paths: AppPaths, meter: Meter, options: StartOptions, settings: Settings
    ) -> tuple[Database, Database]:
        """Opens the core and the program database, with Django (DAT-03, DAT-04).

        Their migrations run once the backup is wired. Django is set up for every process with
        the databases, `serve` itself, `--help`, `--version` and `health` left out.
        """
        django = options.django and not options.peek_settings
        if django:
            django_setup.setup(_django_core(paths, settings, meter))
        reference = Bootstrap._reference_database(paths, apart=not django)
        core = Database(paths.core_db, paths.locks, reference=reference, waits=meter)
        return core, Database(paths.program_db, paths.locks, waits=meter)

    @staticmethod
    def _reference_database(paths: AppPaths, *, apart: bool) -> Path:
        """The reference database; the dev container builds it when it is missing or outdated.

        A process without the program's Django builds it in a process of its own, so that it
        keeps no Django of the reference database alone for a later start (platform/reference).
        """
        if paths.development:
            reference_db.refresh(paths.seed, paths.reference_db, apart=apart)
        return paths.reference_db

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

    @staticmethod
    def _workers(paths: AppPaths, settings: Settings) -> Workers:
        """The pool that works on a job's items in parallel (DAT-11).

        A worker process of the pool sets Django up like the job's own process.
        """
        cores = measured_cores()[0]
        django = functools.partial(django_setup.setup, _django_core(paths, settings, None))
        return PoolWorkers(settings.jobs.executor, cores, django)

    def _config_sources(self, definition: Definition, backend: Path) -> tuple[str, ...]:
        variables = [name for name in definition.environment().values() if name in self._environ]
        return (
            str(backend / "app_config.yaml"),
            str(self._paths.settings_definition),
            str(self._paths.core_db),
            *variables,
        )


APP_CONFIG = "config/backend/app_config.yaml"
# How many rows an export reads per page of its list: the largest page of the API.
EXPORT_PAGE = 1000


# The settings of the modules (FMT-07): each module's frozen dataclass by module name; its section
# in app_config.yaml and its group in settings.xml have that name, its keys are `<module>.<name>`.
MODULE_SETTINGS: Mapping[str, type] = {
    "connections": ConnectionsSettings,
    "vault": VaultSettings,  # aquarium:block user-secrets
    **wiring.SETTINGS,
}
# The model files of the modules' tables in the external database (DAT-13); a new revision
# compares them with the newest one (scripts/external_migration.py).
# aquarium:begin block external-db
EXTERNAL_MODELS: tuple[str, ...] = wiring.EXTERNAL_MODELS
# aquarium:end block external-db
# The Django apps (DAT-03): one per module with tables, one per building block with tables, the
# platform's shared tables, the web's templates, and Django's own.
DJANGO_APPS: tuple[str, ...] = (
    "app.platform.apps.PlatformConfig",
    "app.platform.answers.apps.AnswersConfig",
    "app.modules.accounts.adapters.apps.AccountsConfig",
    "app.modules.accounts.adapters.two_factor.apps.TwoFactorConfig",  # aquarium:block two-factor
    "app.modules.accounts.adapters.accesses.apps.AccessesConfig",  # aquarium:block external-access
    "oauth2_provider",  # aquarium:block external-access
    "app.modules.connections.adapters.apps.ConnectionsConfig",
    "app.modules.jobs.adapters.apps.JobsConfig",
    "app.modules.schedules.adapters.apps.SchedulesConfig",
    "app.modules.system.adapters.apps.SystemConfig",
    "app.modules.transfer.adapters.apps.TransferConfig",
    "app.modules.protection.adapters.apps.ProtectionConfig",
    "app.modules.vault.adapters.apps.VaultConfig",  # aquarium:block user-secrets
    *wiring.DJANGO_APPS,
    "app.platform.reference.apps.ReferenceConfig",
    "app.entrypoints.web.apps.WebConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
)


def _server(paths: AppPaths, settings: Settings) -> ServeStateServer:
    """The status of `serve`, the caps of the environment and what its helpers counted."""
    files = ServerFiles(
        watcher_state=watcher_state_file(paths.watcher),
        scribe_counts=scribe_counts(paths),  # aquarium:variant reef
        rack_cache=paths.rack_cache,  # aquarium:part rack-cache
    )
    ceilings = Ceilings(
        # aquarium:begin part worker-limit
        workers=ceiling(settings.web.max_workers, least=MIN_WORKERS, most=sys.maxsize),
        # aquarium:end part worker-limit
        jobs=most_jobs(settings.jobs.max_parallel),
        jobs_capped=bool(settings.jobs.max_parallel),
    )
    return ServeStateServer(
        state_path(paths.config),
        files=files,
        ceilings=ceilings,
        entries=kept_entries,  # aquarium:part rack-cache
    )


def most_jobs(max_parallel: str) -> int:
    """The most jobs at a time: the slots' own limit, or less with `JOBS_MAX_PARALLEL` (CTR-16)."""
    capped = ceiling(max_parallel, least=1, most=MAX_JOBS)
    return MAX_JOBS if capped is None else capped


def _now() -> datetime:
    return datetime.now(UTC)


def _wire_exports(
    actions: dict[str, Callable[..., object]], parts: _Parts, store: ConfigExports
) -> None:
    """`export <object>` for every list of the catalog (DAT-06): the list read page by page.

    The use case of the list is looked up at each call, since some lists are wired later.
    """
    preferences = _preferences(parts.stored_settings)

    def language(account: str | None) -> str:
        if account is not None:
            try:
                return preferences.get(account).language
            except NotFoundError:  # the account went meanwhile
                pass
        return parts.live.current().ui.language  # the terminal and MCP: the program's

    def decimal(account: str | None) -> str:
        return parts.translator.text_in(language(account), "export.decimal_mark")

    lists = {command.key: command for command in COMMANDS}
    for command in COMMANDS:
        if command.exports is None or command.object is None:
            continue
        listing = lists[command.exports]

        def pages(
            filters: Mapping[str, object],
            after: str | None,
            requester: Requester,
            key: str = listing.key,
            asks: bool = listing.requester,
        ) -> Page:
            who = {"requester": requester} if asks else {}
            return page(actions[key](**filters, **who, after=after, limit=EXPORT_PAGE))

        actions[command.key] = ExportList(
            command.object,
            columns(listing.result or object),
            pages,
            store,
            decimal,
            parts.program.name,
            _now,
        )


def _wire_setting_files(
    actions: dict[str, Callable[..., object]],
    parts: _Parts,
    files: ConfigExports,
    uploads: list[UploadPurpose],
    downloads: list[DownloadPurpose],
) -> None:
    """Settings documents through `transfer` (FMT-07): an administrator's, and an account's own.

    `export preference` and `import preference` keep the documents of an account beside its CSV
    files, never on /data; the documents of administrators are in /data/exports (purpose
    `setting`), where `import setting` finds an uploaded one.
    """
    repository = parts.stored_settings
    imports = typing.cast("ImportSettings", actions["import_setting"])
    kinds = parts.wired.account_documents
    preferences = ImportPreferences(repository, files, settings_files.JsonText(), kinds)
    actions |= {
        "export_preference": ExportPreferences(
            repository, files, settings_files.JsonText(), parts.program, _now, kinds
        ),
        "import_preference": preferences,
    }
    documents = settings_files.JsonSettingsDocuments(parts.exports, parts.paths.data / "exports")

    def setting(taken: TakenFile) -> Mapping[str, str]:
        with taken.path.open("rb") as file:
            return {"setting": imports.adopt(taken.name, file.read(MAX_SETTINGS_BYTES + 1))}

    def preference(taken: TakenFile) -> Mapping[str, str]:
        with taken.path.open("rb") as file:
            return {"preference": preferences.receive(file, taken.owner, taken.name)}

    def sent(name: str, _by: Caller) -> Download:
        size, modified, read = documents.download(name)
        return Download(name, size, modified, read)

    uploads += [
        UploadPurpose(
            "setting", Access.ADMIN, setting, max_bytes=MAX_SETTINGS_BYTES, suffixes=(".json",)
        ),
        UploadPurpose(
            "preference",
            Access.ACCOUNT,
            preference,
            max_bytes=MAX_SETTINGS_BYTES,
            suffixes=(".json",),
        ),
    ]
    downloads.append(DownloadPurpose("setting", Access.ADMIN, sent, command=EXPORT_SETTING.key))


# aquarium:begin block dashboard
def _wire_dashboard(
    actions: dict[str, Callable[..., object]], parts: _Parts, store: DocumentLayouts
) -> AccountLayouts:
    """The layouts of the accounts' dashboards (UI-14), with the program's documents (DAT-07).

    Returns:
        The layouts as what accounts keep beside their settings (FMT-07).
    """

    def exists(name: str) -> bool:
        accounts = parts.wired.accounts
        return accounts is not None and accounts.get(name) is not None

    actions |= {
        "type_layout": ShowLayout(store, exists),
        "edit_layout": EditLayout(store, exists, parse_json),
        "del_layout": DeleteLayout(store, exists),
    }
    return AccountLayouts(store)


# aquarium:end block dashboard
def _cleanups_due(wired: _Wired) -> tuple[CleanupDue, ...]:
    """The deleted accounts whose module cleanups have not all run yet, for `status` (DAT-03)."""
    if wired.accounts is None:
        return ()
    return tuple(CleanupDue(due.name, due.cleanups) for due in wired.accounts.unclean())


def _item_counts(jobs: DjangoJobStore, job: int) -> Counts | None:
    """The items of a job per state, for the progress bar of the CLI; `None` if there is no job."""
    summary = jobs.summary(job)
    return None if summary is None else summary.counts


def _requester_of(wired: _Wired, actor: str | None, access: str | None = None) -> Requester:
    """Who a job runs for: the terminal, or the account that queued it, with its role of now.

    A job an access from outside queued runs with what the access grants now (UI-18); an access
    that is gone grants nothing.
    """
    if actor is None:
        return TERMINAL
    found = _role_and_rights(wired, actor)
    if found is None:  # the account is gone: it grants nothing
        return Requester(actor, READ, frozenset(), access=access)
    if access is not None:  # a job an access from outside queued
        # aquarium:begin block external-access
        through = _through_access(wired, actor, found, access)
        if through is not None:
            return through
        # aquarium:end block external-access
        return Requester(actor, READ, frozenset(), access=access)  # the access is gone
    return requester_for(actor, *found)


# aquarium:begin block external-access
def _through_access(
    wired: _Wired, actor: str, found: tuple[str, tuple[str, ...]], access: str
) -> Requester | None:
    """The requester of a job an access queued, `None` once the access is gone (UI-18)."""
    from app.catalog.rights import outside_requester  # noqa: PLC0415 - only with the block

    # The job process has Django set up already: its queue is in the core database.
    stored = DjangoAccessStore(lambda: None).find(actor, access)
    if stored is None:
        return None
    return outside_requester(
        actor,
        user_role=found[0],
        user_rights=found[1],
        access_role=stored.role,
        access_rights=_rights_of(wired, stored.role),
        access=access,
    )


# aquarium:end block external-access


def _django_core(paths: AppPaths, settings: Settings, meter: Meter | None) -> dict[str, object]:
    """Django's settings for every process with the databases (DAT-03)."""
    return django_core(
        paths.core_db, paths.program_db, settings.ui.language, meter, paths.reference_db
    )


def django_core(
    database: Path,
    program: Path,
    language: str,
    meter: Meter | None,
    reference: Path | None = None,
) -> dict[str, object]:
    """Django's settings for both databases, with the reference database where it exists."""
    more: dict[str, dict[str, object]] = {}
    if reference is not None:
        more = reference_db.database_settings(reference)
    values = django_setup.core_settings(
        database,
        program=program,
        apps=DJANGO_APPS,
        user_model="accounts.Account",
        tasks_backend="app.entrypoints.web.tasks.QueueBackend",
        language=language,
        languages=typing.get_args(Language.__value__),
        waits=meter,
        more_databases=more,
    )
    # aquarium:begin block external-access
    values["OAUTH2_PROVIDER"] = OAUTH2_PROVIDER
    # The toolkit's own models, which the table `access` points at; Django asks for them by name.
    values["OAUTH2_PROVIDER_APPLICATION_MODEL"] = "oauth2_provider.Application"
    values["OAUTH2_PROVIDER_ACCESS_TOKEN_MODEL"] = "oauth2_provider.AccessToken"  # noqa: S105 - a model's name, no password
    # aquarium:end block external-access
    return values


# aquarium:begin block external-access
# The days an MCP client that came by itself may wait for a user's consent (MCP-05).
UNUSED_CLIENT_DAYS = 7
_CLIENTS = "app.entrypoints.web.outside.clients"
# django-oauth-toolkit for the accesses from outside (UI-18): OAuth 2.1 after RFC 9700. Client
# credentials for a service; the authorization code with PKCE and rotating refresh tokens for MCP
# over the network (MCP-05), whose clients register (RFC 7591) or name their metadata document
# (CIMD) only as far as the settings `mcp.open_registration` and `mcp.client_ids` allow, which the
# permission classes read at each request.
OAUTH2_PROVIDER: dict[str, object] = {
    # The fixed roles below `admin`; a custom role is the scope of its accesses as well, which the
    # validator allows (entrypoints/web/outside/validator.py).
    "SCOPES": {role: role for role in FIXED_ROLES if role != ADMIN},
    "DEFAULT_SCOPES": [READ],
    "OAUTH2_VALIDATOR_CLASS": "app.entrypoints.web.outside.validator.Validator",
    "OAUTH2_GRANT_TYPES_SUPPORTED": ["client_credentials", "authorization_code", "refresh_token"],
    "OAUTH2_RESPONSE_TYPES_SUPPORTED": ["code"],
    "ACCESS_TOKEN_EXPIRE_SECONDS": 3600,
    # `http` only to the user's own computer (RFC 8252), which the validator checks; any port.
    "ALLOWED_REDIRECT_URI_SCHEMES": ["https", "http"],
    "ALLOW_LOCALHOST_LOOPBACK": True,
    "PKCE_REQUIRED": True,
    "ROTATE_REFRESH_TOKEN": True,
    "REFRESH_TOKEN_REUSE_PROTECTION": True,
    "REQUEST_APPROVAL_PROMPT": "force",
    "DCR_ENABLED": True,
    "DCR_REGISTRATION_PERMISSION_CLASSES": (f"{_CLIENTS}.OpenRegistration",),
    "CIMD_ENABLED": True,
    "CIMD_REGISTRATION_PERMISSION_CLASSES": (f"{_CLIENTS}.AllowedClientIds",),
    **{
        f"COMPLIANT_BCP_RFC9700_{part}": True
        for part in (
            "IMPLICIT_GRANT",
            "PASSWORD_GRANT",
            "PKCE_METHOD",
            "PKCE_REQUIRED",
            "ACCESS_TOKEN_TRANSPORT",
            "AUTHZ_RESPONSE_ISS",
            # Only the hash of every token is stored (SEC-09).
            "TOKEN_STORAGE",
            "REFRESH_TOKEN",
            "REDIRECT_URI_MATCHING",
        )
    },
}
# aquarium:end block external-access


def job_command(job: int, console_level: int | None = None) -> list[str]:
    """The command line of the process that runs one job (DAT-10)."""
    command = [sys.executable, "-m", "app.processes", "job", str(job)]
    if console_level is not None:
        command += ["--console-level", str(console_level)]
    return command


def _databases_ready(*databases: Path) -> bool:
    """Whether the core and the program database are at this program's version (DAT-04)."""
    try:
        return django_setup.up_to_date(*databases)
    except OSError, sqlite3.Error:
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


def _check_external(paths: AppPaths) -> None:
    """A `folder` of `external_paths` lies on a server, so it needs its connection (DAT-01).

    Raises:
        ConfigError: An entry has a `folder` without a `connection`.
    """
    for name, external in paths.external.items():
        if external.folder and not external.connection:
            raise _invalid(f"external_paths.{name}.folder", "only with a connection")


def _shipped(
    database: Database, texts: Mapping[str, Mapping[str, str]]
) -> dict[str, dict[str, str]]:
    """Mirrors the catalog and the texts into the core database, then reads the texts (DAT-15).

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
    if mirror_catalog(database.migration_lock, rows, _now()):
        loaded.append("catalog")
    if mirror_texts(database.migration_lock, texts, _now()):
        loaded.append("texts")
    if loaded:
        logger.info(Event.SHIPPED_LOADED, extra={"loaded": ",".join(loaded)})
    return read_texts()


def _at_this_version(repository: DjangoSettingsRepository, wired: _Wired, lock: Path) -> None:
    """What follows the migrations of a start: the settings file, checks, and old files.

    Raises:
        ConfigError: A value of app_config.yaml does not fit the facts in the databases.
    """
    repository.reconcile()
    for step in wired.at_this_version:
        step()
    _take_over(wired, lock)


def _take_over(wired: _Wired, lock: Path) -> None:
    """Moves what an older version kept as files into the databases, one process at a time.

    The processes of `serve` start side by side: without the lock each of them would take over the
    same files.
    """
    with locks.held(lock):
        for step in wired.take_overs:
            step()


def _event_store(parts: _Parts) -> EventSink:
    """Where the events go: the event table, and to a webhook's waiting events those it may get.

    `serve` loads no Django: a writer of its own fills the event table, and what it logs once it
    started goes through a spool (`_spool_events`).
    """
    waiting = parts.wired.waiting_events
    if not parts.options.django or waiting is None:
        return EventWriter(parts.database)
    return EventStore(EventTable(), waiting)


def _stored_events(parts: _Parts) -> tuple[Event, ...]:
    """The events stored at any level: those of the event table, and those a webhook may get."""
    offered = parts.settings.modules.of(ConnectionsSettings).webhook_events
    return (*KEPT_EVENTS, *(Event(name) for name in offered))


def _finish_restore(wired: _Wired, by: str) -> int | None:
    """Switches a restore its job handed over to this process (BAK-04): the job's caller.

    Returns:
        The job's number in the restored data, `None` when no restore was handed over.
    """
    if wired.app is None or wired.switch is None or wired.switch_checked is None:
        return None
    return finish_restore(wired.app, by, wired.switch, wired.switch_checked)


def _handed_over(paths: AppPaths) -> Callable[[], bool]:
    """Tells whether a prepared restore waits for its switch: maintenance (BAK-04)."""
    return lambda: restore_handover.pending(paths.run, paths.instance_lock) is not None


def _restore_result(report: RestoreReport) -> tuple[int, str]:
    """The exit code and result of a restore's job, as the job process stores them (DAT-10)."""
    code = report.exit_status() if isinstance(report, ExitStatus) else ExitCode.SUCCESS
    result = json.dumps(to_json(report, RESTORE.schema_version), separators=(",", ":"))
    return int(code), result


def _restore_report(result: str) -> RestoreReport:
    """The report of a restore's job again from its result, as `_restore_result` wrote it."""
    return from_json(RestoreReport, parse_json(result))


def _restoring(parts: _Parts) -> Callable[[], bool]:
    """Tells whether a restore runs; writers of the core database wait meanwhile (BAK-04)."""
    return program_state.MaintenanceFlag(
        parts.files.below(parts.files.relative(parts.paths.locks)), _handed_over(parts.paths)
    ).is_active


def _record_events(parts: _Parts) -> None:
    """Adds the event table to the root logger, masked like the log (LOG-09, LOG-11).

    Not in `serve`, which hands its events over (`_spool_events`), nor in a call that only peeks.
    A command that works on data of any version, such as `backup`, changes no data to store its
    events: it does so where the databases are at this version.
    """
    options, paths = parts.options, parts.paths
    if options.peek_settings or not options.django:
        return
    if not options.prepare_data and not _databases_ready(paths.core_db, paths.program_db):
        return  # a damaged one neither: `restore` is what mends it
    restoring = _restoring(parts)
    handler = EventTableHandler(
        _event_store(parts), _stored_events(parts), LEFT_OUT_EVENTS, paused=restoring
    )
    handler.addFilter(log.ErrorIdFilter())
    handler.addFilter(log.SecretFilter(parts.registry))
    logging.getLogger().addHandler(handler)


def _spool_events(parts: _Parts) -> None:
    """Adds the spool of `serve`'s events to the root logger, masked like the log (LOG-09).

    `serve` (PID 1) opens no database once it started, so that the watcher may end every process
    that does (CTR-15); the worker process adds the spool to the event table.
    """
    handler = EventTableHandler(
        EventSpool(serve_spool(parts.paths)), _stored_events(parts), LEFT_OUT_EVENTS
    )
    handler.addFilter(log.ErrorIdFilter())
    handler.addFilter(log.SecretFilter(parts.registry))
    logging.getLogger().addHandler(handler)


def _upkeep(parts: _Parts) -> Callable[[], None]:
    """SQLite's statistics of both databases brought up to date (DAT-14), by the worker process."""

    def upkeep() -> None:
        for database in (parts.database, parts.program_database):
            try:
                database.optimize()
            except Exception as error:  # the next interval tries again
                logger.warning(Event.UPKEEP_FAILED, extra={"detail": str(error)})

    return upkeep


def _clean_up(
    parts: _Parts,
    jobs: tuple[Callable[[datetime], int], Callable[[int], int]],
    output: Callable[[datetime], int],
    deliver: Callable[[], tuple[str, ...]],
    *,
    more: Mapping[str, Callable[[], int]],
) -> Callable[[], dict[str, int]]:
    """Removes what the program keeps only for a while (DAT-17, LOG-09, LOG-14).

    Old events, audit entries and answers of requests by their ID (DAT-11), ended jobs (with
    their items, attempts, output, lock files and copies of `undo job`) and before them the output
    of ended jobs, and temporary files a killed process left in /config. `jobs` is the pair of
    how ended jobs go, by their age and by their number. Before that, the backups and exports
    that wait on /config for the data volume are delivered (the outbox). From the working data it
    removes one thing only, once a day: the file gateway's own part files that killed writes left
    behind a day ago. `more` adds the uploads that got no piece for `transfer.unfinished_hours`,
    the oldest kept results beyond `cache.files_max_mb` (DAT-18) and what the program's own
    modules remove (`ProjectParts.cleanups`).

    Events, audit entries and ended jobs have a second bound beside their age, their number
    (`log.events_keep_max`, `log.audit_keep_max`, `jobs.keep_max`): beyond it the oldest go, and
    the event `data_capped` warns that it happened, with the audit log's entries too, which are
    the security trail and never go unnoticed.
    """
    log, kept = parts.settings.log, parts.settings.jobs.keep_days
    jobs_by_age, jobs_by_number = jobs
    most_jobs = parts.settings.jobs.keep_max
    output_kept = parts.settings.jobs.output_keep_days
    part_files = StaleParts(parts.areas)

    def capped(table: str, removed: int, most: int) -> None:
        if removed:
            logger.warning(
                Event.DATA_CAPPED, extra={"table": table, "removed": removed, "most": most}
            )

    def clean() -> dict[str, int]:
        now = _now()
        events = now - timedelta(days=log.events_keep_days)
        audit = now - timedelta(days=log.audit_keep_days)
        try:  # entries a process that ended left in the program database
            AuditLog(_now).move_staged()
        except Exception as error:  # Django's errors too; the rest of the upkeep runs all the same
            logger.warning(Event.UPKEEP_FAILED, extra={"detail": str(error)})
        removed = {
            "delivered": len(deliver()),
            "events": EventTable().prune(events),
            "audit": AuditLog(_now).prune(audit),
            "request_answers": request_ids.forget(now - request_ids.KEEP),
            "job_output": output(now - timedelta(days=output_kept)),
            "jobs": jobs_by_age(now - timedelta(days=kept)),
            "leftovers": remove_leftovers(parts.files),
            "part_files": part_files(),
            "scratch": scratch.remove_unheld(scratch.places(parts.paths)),
        }
        removed |= {name: count() for name, count in more.items()}
        capped("event", EventTable().cap(log.events_keep_max), log.events_keep_max)
        capped("audit", AuditLog(_now).cap(log.audit_keep_max), log.audit_keep_max)
        capped("job", jobs_by_number(most_jobs), most_jobs)
        return removed

    return clean


def _transfer(parts: _Parts, purposes: Purposes) -> tuple[TransferParts, Callable[[], int]]:
    """The use cases of uploads and downloads, and the clean-up of resting uploads."""
    store = ConfigUploads(
        parts.files.below(UPLOADS), DjangoUploadRecords(_django_ready(parts)), _now
    )
    parts.wired.take_overs.append(store.take_over)
    settings = parts.settings.transfer

    def most() -> int:  # read at each upload: the setting takes effect at once
        return parts.live.current().transfer.max_upload_gb * 1_000_000_000

    return (
        TransferParts(
            start=StartUpload(store, purposes, most, _now),
            show=ShowUpload(store),
            append=AppendToUpload(store, store.holding, purposes),
            cancel=CancelUpload(store, store.holding),
            download=OpenDownload(purposes),
            max_bytes=most,
            piece_bytes=settings.chunk_mb * 1024 * 1024,
        ),
        TidyUploads(store, settings.unfinished_hours, _now),
    )


def _archive(archive: ArchiveFile) -> Download:
    return Download(archive.name, archive.size, archive.modified, archive.read)


def _housekeeping(
    clean: Callable[[], dict[str, int]],
    sessions: Callable[[], int],
    cleanups: Callable[[], int] = lambda: 0,
) -> Callable[[], None]:
    """The worker process's clean-up at intervals (DAT-17), with Django's ended sessions.

    It runs the cleanups of deleted accounts still due, too (DAT-03).
    """

    def housekeeping() -> None:
        try:
            ran = cleanups()
        except Exception as error:  # the store refuses: the rest runs, the next interval again
            logger.warning(Event.UPKEEP_FAILED, extra={"detail": str(error)})
            ran = 0
        try:
            removed = {**clean(), "sessions": sessions(), "account_cleanups": ran}
        except Exception as error:  # Django's errors too; the next interval tries again
            logger.warning(Event.UPKEEP_FAILED, extra={"detail": str(error)})
            return
        if any(removed.values()):
            logger.info(Event.DATA_PRUNED, extra=removed)

    return housekeeping


def _recording(record: Callable[[], ToolDirectory]) -> Callable[[], None]:
    """Records the tool directory; a record that cannot be written is logged, the start goes on.

    `status` then shows the last record or none, and a job that needs a tool says so.
    """

    def recording() -> None:
        try:
            record()
        except AppError as error:
            logger.warning(Event.TOOLS_NOT_RECORDED, extra={"error": error.message_key})

    return recording


def _unless(restoring: Callable[[], bool], step: Callable[[], object]) -> Callable[[], None]:
    """The step of the worker process, left out while a restore replaces the database (BAK-04)."""

    def unless() -> None:
        if not restoring():
            step()

    return unless


def _nothing_more() -> None:
    """Every other process has the event table from its start."""


def _migrate(
    parts: _Parts,
    update: ProgramUpdate,
    before: Callable[[], object] | None,
    later: Sequence[Callable[[Callable[[], object] | None], object]] = (),
) -> None:
    """Migrates both databases, guarded by the update when the version changed (DAT-04).

    Django's migrations of every app, after a backup if the data exists; data from a newer
    version is refused. Then the databases outside /config (`later`), such as the external one:
    when one of them fails, the update puts the SQLite files back as well.

    Raises:
        UpdateFailedError: A migration of an update failed; the databases were put back.
    """
    options = parts.options
    if options.manage_update:
        update.begin()
    try:
        if options.django:  # `serve` itself (PID 1) leaves them to its preparing child
            first = None if update.running else before
            django_setup.migrate(parts.database.migration_lock, first)
            for step in later if options.external_migrations else ():
                step(first)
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


def _preferences(
    settings: DjangoSettingsRepository, documents: Sequence[AccountDocuments] = ()
) -> setting_preferences.SettingPreferences:
    """The preferences of the accounts as their settings of scope `user` (FMT-07, UI-08).

    Deleting an account removes its values and what it keeps beside them (`documents`).
    """

    def forget(name: str) -> None:
        settings.forget(name)
        for kind in documents:
            kind.forget(name)

    return setting_preferences.SettingPreferences(
        lambda name: {entry.key: entry for entry in settings.entries("user", name)}, forget
    )


def _custom_roles(wired: _Wired) -> tuple[str, ...]:
    """The names of the custom roles (UI-04), for the settings of scope `role` (FMT-07)."""
    if wired.roles is None:
        return ()
    return tuple(sorted(r.name for r in wired.roles.roles() if not r.fixed))


def _fixed_rights() -> dict[str, tuple[str, ...]]:
    """The commands each fixed role grants, by the levels; `admin` every command (UI-04)."""
    every = tuple(sorted(c.key for c in COMMANDS))
    return {
        role: every if role == ADMIN else tuple(sorted(granted(role) or ())) for role in FIXED_ROLES
    }


def _account_names(wired: _Wired) -> tuple[str, ...]:
    """The name of every account, for the settings of scope `user` (FMT-07)."""
    return () if wired.accounts is None else tuple(a.name for a in wired.accounts.accounts())


def _role(wired: _Wired, name: str) -> str:
    """The role of an account, for its settings (FMT-07).

    Every request reads the settings of its account; the role comes from the process's cache, per
    version of the accounts (DAT-18).

    Raises:
        NotFoundError: There is no such account.
    """
    found = _role_and_rights(wired, name)
    if found is None:
        raise NotFoundError("account_unknown", user=name)
    return found[0]


def _owner(wired: _Wired, name: str) -> Requester | None:
    """A schedule's owner with what its role grants now; `None` if the account is gone (DAT-16)."""
    found = _role_and_rights(wired, name)
    return None if found is None else requester_for(name, *found)


# aquarium:begin block external-access
def _rights_of(wired: _Wired, role: str) -> tuple[str, ...]:
    """The commands a custom role grants, by key; none for a fixed role (UI-04).

    From the process's cache per version of the accounts (DAT-18), like `_role_and_rights`.
    """
    if wired.roles is None or role in FIXED_ROLES:
        return ()
    roles = wired.roles
    return versions.cached(
        versions.ACCOUNTS, f"rights:{role}", lambda: roles.commands(role), restore=tuple
    )


def _with_ended_accesses(
    clean: Callable[[], dict[str, int]], accesses: DjangoAccessStore
) -> Callable[[], dict[str, int]]:
    """The clean-up with what ended of the accesses from outside (MCP-05, DAT-17).

    The MCP clients no user connected within a week of coming, and the tokens and codes that
    expired or were rotated a while ago.
    """

    def cleaned() -> dict[str, int]:
        now = _now()
        before = now - timedelta(days=UNUSED_CLIENT_DAYS)
        return {
            **clean(),
            "mcp_clients": accesses.forget_clients(before),
            "oauth_rows": accesses.forget_tokens(now),  # not `tokens`: the log masks that name
        }

    return cleaned


def _access_offer(wired: _Wired, user: str | None) -> tuple[AccessRole, ...]:
    """The roles a user may give a new access: within their own, never `admin` (UI-18).

    For the terminal (`None`) every role but `admin`, since it names the user only when it creates.
    """
    from app.catalog.rights import access_roles  # noqa: PLC0415 - only with the block

    if wired.roles is None:
        return ()
    role: str | None = None
    rights: tuple[str, ...] = ()
    if user is not None:
        found = _role_and_rights(wired, name=user)
        if found is None:  # the user went meanwhile
            return ()
        role, rights = found
    every = sorted(
        wired.roles.roles(),
        key=lambda r: (FIXED_ROLES.index(r.name) if r.fixed else len(FIXED_ROLES), r.name),
    )
    fitting = access_roles(role, rights, ((r.name, r.commands) for r in every))
    return tuple(AccessRole(name, admin_level) for name, admin_level in fitting)


# aquarium:end block external-access
def _role_and_rights(wired: _Wired, name: str) -> tuple[str, tuple[str, ...]] | None:
    """An account's role and the commands a custom role grants (UI-04); `None` for no such account.

    Every request asks; the answer comes from the process's cache, per version of the accounts,
    which every change of an account or a role raises (DAT-18).
    """

    def read() -> tuple[str, tuple[str, ...]] | None:
        account = None if wired.accounts is None else wired.accounts.get(name)
        if account is None:
            return None
        rights = () if wired.roles is None else wired.roles.commands(account.role)
        return account.role, rights

    def restore(kept: typing.Any) -> tuple[str, tuple[str, ...]] | None:  # Any (QUA-02): JSON
        return None if kept is None else (str(kept[0]), tuple(kept[1]))

    return versions.cached(versions.ACCOUNTS, f"role:{name}", read, restore)


def _once(make: Callable[[], object]) -> Callable[[], object]:
    """Runs `make` at its first call only and returns that result to every later call."""
    done: list[object] = []

    def once() -> object:
        if not done:
            done.append(make())
        return done[0]

    return once


def _app(parts: _Parts) -> Application:
    """The wired program, for adapters that need the catalog once a command runs."""
    app = parts.wired.app
    if app is None:  # pragma: no cover - adapters are called only by commands of the program
        unwired = "the program is not wired yet"
        raise RuntimeError(unwired)
    return app


# A probe of a connection answers the status page and /metrics for this long (UI-20).
_PROBE_KEPT = timedelta(seconds=30)
# The status waits this long for its probes, which run this many at a time; what is not done by
# then shows its last state, or that it is being checked (UI-20).
_PROBE_WAIT = 5.0
_PROBE_THREADS = 8


def _django_ready(parts: _Parts) -> Callable[[], None]:
    """Sets Django up for the stores that need it, once a command of the program runs."""

    def ready() -> None:
        app = parts.wired.app
        if app is not None:  # always, once a command runs
            DjangoInterface.ready(app)

    return ready


# aquarium:begin block user-secrets
def _wire_vault(actions: dict[str, Callable[..., object]], parts: _Parts) -> SecretVault:
    """Adds the users' own secrets (SEC-05); returns the vault the program's modules open.

    Raises:
        ConfigError: A name in `vault.needs` is not valid, or lacks the texts that tell a user
            what it is (`user_secrets.name.<need>`, `user_secrets.purpose.<need>`).
    """
    needs = {}
    for name, need in parts.settings.modules.of(VaultSettings).needs.items():
        try:
            needs[name] = checked_secret_need(name, login=need.login)
        except AppError:
            raise _invalid(f"vault.needs.{name}", "name") from None
        for text in (f"user_secrets.name.{name}", f"user_secrets.purpose.{name}"):
            if not parts.translator.has(text):
                raise _invalid(f"vault.needs.{name}", f"no text {text}")
    store = DjangoUserSecretStore(
        _django_ready(parts), parts.sealer("user-secrets"), parts.registry.add_for_call
    )
    actions |= {
        "dir_user-secret": ListUserSecrets(needs, store),
        "edit_user-secret": EditUserSecret(needs, store, _now),
        "del_user-secret": DeleteUserSecret(needs, store),
    }
    return SecretVault(needs, store)


# aquarium:end block user-secrets
def _wire_connections(
    actions: dict[str, Callable[..., object]],
    parts: _Parts,
    probes: list[ConnectionProbe | ConnectionListProbe],
) -> tuple[Callable[[], object], Connections]:
    """Adds the connections and webhooks (UI-20); returns the worker's round of the webhooks.

    And the connections, from which the adapters of the program's modules reach their needs.

    Every single need and every named instance of a `multiple` need is a connection of the status
    and of /metrics. Every process stores the events a webhook may get with its other events
    (`_event_store`); the worker process turns them into deliveries.
    """
    settings = parts.settings.modules.of(ConnectionsSettings)
    needs = _needs(settings, parts.translator)
    parts.wired.at_this_version.append(lambda: _check_sign_in(needs))
    secrets = parts.secrets
    ready = _django_ready(parts)
    sealer = parts.sealer("connections")
    outside = HttpOutside()
    connections = Connections(
        needs, DjangoConnectionStore(ready, sealer, parts.registry.add), secrets.read
    )
    check = CheckConnection(connections, outside)
    if needs:
        probes.append(_ConnectionStatus(connections, check))
    webhooks = Webhooks(
        DjangoWebhookStore(ready, sealer, parts.registry.add),
        outside,
        settings.webhook_events,
        _now,
    )
    actions |= {
        "dir_connection": ListConnections(connections),
        "type_connection": check,
        "new_connection": CreateConnection(connections, outside, _now),
        "edit_connection": EditConnection(connections, outside, _now),
        "edit_connection-secret": EditConnectionSecret(connections),
        "del_connection": DeleteConnection(connections),
        "dir_webhook": ListWebhooks(webhooks),
        "type_webhook": ShowWebhook(webhooks),
        "new_webhook": CreateWebhook(webhooks, os.urandom),
        "del_webhook": DeleteWebhook(webhooks),
        "run_webhook": RunWebhook(webhooks),
    }
    waiting = parts.wired.waiting_events = WaitingEvents(ready, settings.webhook_events)
    parts.wired.take_overs.append(lambda: waiting.take_over(parts.files))
    deliver = DeliverWebhooks(
        webhooks, QueueEvents(webhooks, waiting.take, waiting.forget), settings.deliveries_keep_days
    )

    def round_of_webhooks() -> None:
        try:
            deliver()
        except Exception as error:  # the database too; the next round tries again
            logger.warning(Event.UPKEEP_FAILED, extra={"detail": str(error)})

    return round_of_webhooks, connections


def _remote_store(
    connections: Connections, name: str, external: ExternalPath
) -> tuple[StorageCapabilities, Backend[Reach]]:
    """What the protocol of a remote area can do, and its store (DAT-01, UI-20).

    The connection's values are read at each use, so that an address or secret changed in the app
    applies at once; the store is built again only when they changed, and reaches the server only
    when the area is used.

    Raises:
        ConfigError: The entry names no file server of `connections.needs`.
    """
    need = connections.needs.get(external.connection)
    if need is None or not need.file_server:
        raise _invalid(
            f"external_paths.{name}.connection",
            f"names no file server of connections.needs: {external.connection}",
        )

    def values() -> Reach:
        return connections.reach(need.name, need=need.name)

    capabilities = WEBDAV_CAPABILITIES if need.kind == "webdav" else SFTP_CAPABILITIES
    return capabilities, Backend(values, functools.partial(_file_server, external.folder))


def _file_server(folder: str, reach: Reach) -> RemoteStore:
    """The store of a folder on a file server, for the values of its connection."""
    if reach.kind == "webdav":
        return WebdavStore(caller_of(reach), reach.base_url, folder)
    return SftpStore(sftp_target(reach), folder)


def _needs(settings: ConnectionsSettings, translator: Translator) -> dict[str, Need]:
    """The needs of `connections.needs`, checked; the events of webhooks, known ones.

    Raises:
        ConfigError: A need or an event is not valid, or a need lacks the text of its name on the
            status page (`status.connection_name.<need>`).
    """
    needs: dict[str, Need] = {}
    for name, need in settings.needs.items():
        try:
            needs[name] = checked_need(
                name, need.purpose, need.auth, need.probe, multiple=need.multiple, kind=need.kind
            )
        except AppError as error:
            raise _invalid(f"connections.needs.{name}", str(error.params.get("detail"))) from None
        if not translator.has(f"status.connection_name.{name}"):
            raise _invalid(f"connections.needs.{name}", f"no text status.connection_name.{name}")
    known = {event.value for event in Event}
    unknown = [name for name in settings.webhook_events if name not in known]
    if unknown:
        raise _invalid("connections.webhook_events", f"names no event: {unknown[0]}")
    return needs


def _check_sign_in(needs: Mapping[str, Need]) -> None:
    """The ways each need may sign in, against those its kind of service allows (UI-20).

    Raises:
        ConfigError: A need names one that its kind does not allow.
    """
    ways = facts.sign_in_ways() if needs else {}
    for name, need in needs.items():
        try:
            checked_ways(need, ways)
        except AppError as error:
            raise _invalid(f"connections.needs.{name}", str(error.params.get("detail"))) from None


class _ConnectionStatus:
    """The program's needs and named instances for the status and `/metrics` (UI-13, UI-20).

    Each ready connection is asked at most every `_PROBE_KEPT`, so that a page that polls the
    status never floods a service. The probes run in threads, `_PROBE_THREADS` at a time, and a
    status waits `_PROBE_WAIT` for them at most: one that is not done by then shows its last
    state, or `reachable` `None` while it is being checked, and its result comes with a later
    status. Many instances, some of them down, never keep the status past its time; never raises.
    """

    def __init__(self, connections: Connections, check: CheckConnection) -> None:
        self._connections = connections
        self._check = check
        self._changed = threading.Condition()
        self._last: dict[str, tuple[datetime, tuple[object, ...], ConnectionStatus]] = {}
        self._probing: set[str] = set()
        self._slots = threading.BoundedSemaphore(_PROBE_THREADS)

    def statuses(self) -> tuple[ConnectionStatus, ...]:
        """The state of every single need and every named instance, probed or cached."""
        try:
            summaries = self._connections.all_summaries()
        except Exception:  # the database too: the status still shows the rest
            return tuple(
                ConnectionStatus(
                    name, None, configured=True, reachable=False, seconds=None, need=name
                )
                for name in sorted(self._connections.needs)
            )
        ready = {summary.name: _fingerprint(summary) for summary in summaries if summary.ready}
        waiting = self._probed(_now(), summaries, ready)
        with self._changed:
            self._changed.wait_for(lambda: not waiting & self._probing, timeout=_PROBE_WAIT)
            for gone in set(self._last) - set(ready):
                self._last.pop(gone, None)
            results = [self._state(summary, ready.get(summary.name)) for summary in summaries]
        by_need = {summary.need for summary in summaries}
        for target in sorted(self._connections.needs.values(), key=lambda item: item.name):
            if target.multiple and target.name not in by_need:
                results.append(
                    ConnectionStatus(
                        target.name,
                        None,
                        configured=False,
                        reachable=None,
                        seconds=None,
                        need=target.name,
                    )
                )
        results.sort(key=lambda item: item.name)
        return tuple(results)

    def _probed(
        self,
        now: datetime,
        summaries: Sequence[ConnectionSummary],
        ready: Mapping[str, tuple[object, ...]],
    ) -> set[str]:
        """Starts a probe for each ready connection whose state is old; returns what it awaits."""
        started = []
        with self._changed:
            for summary in summaries:
                fingerprint = ready.get(summary.name)
                if fingerprint is None or summary.name in self._probing:
                    continue
                cached = self._last.get(summary.name)
                if (
                    cached is not None
                    and cached[1] == fingerprint
                    and now - cached[0] < _PROBE_KEPT
                ):
                    continue
                self._probing.add(summary.name)
                started.append((summary, fingerprint))
            waiting = set(self._probing)
        for summary, fingerprint in started:
            ProgramThread(
                target=self._probe,
                args=(summary, fingerprint),
                name=f"probe-{summary.name}",
                daemon=True,
            ).start()
        return waiting

    def _probe(self, summary: ConnectionSummary, fingerprint: tuple[object, ...]) -> None:
        """Asks one connection, in its own thread, and keeps the answer."""
        state = ConnectionStatus(
            summary.name, None, configured=True, reachable=False, seconds=None, need=summary.need
        )
        try:
            with self._slots:
                unit()
                checked = self._check(summary.name)
            reachable = bool(checked.reachable)
            state = ConnectionStatus(
                summary.name,
                summary.base_url,
                configured=True,
                reachable=reachable,
                seconds=checked.ms / 1000 if reachable and checked.ms is not None else None,
                need=summary.need,
            )
        except Exception:  # noqa: S110 - the database too: it shows as not reachable
            pass
        finally:
            with self._changed:
                self._last[summary.name] = (_now(), fingerprint, state)
                self._probing.discard(summary.name)
                self._changed.notify_all()

    def _state(
        self, summary: ConnectionSummary, fingerprint: tuple[object, ...] | None
    ) -> ConnectionStatus:
        """The state to show: the last answer for these settings, or that it is being checked."""
        if fingerprint is None:
            return ConnectionStatus(
                summary.name,
                None,
                configured=False,
                reachable=None,
                seconds=None,
                need=summary.need,
            )
        cached = self._last.get(summary.name)
        if cached is not None and cached[1] == fingerprint:
            return cached[2]
        return ConnectionStatus(
            summary.name,
            summary.base_url,
            configured=True,
            reachable=None,
            seconds=None,
            need=summary.need,
        )


def _fingerprint(summary: ConnectionSummary) -> tuple[object, ...]:
    """What a probe's answer depends on: another value asks the connection again."""
    return (
        summary.base_url,
        summary.auth,
        summary.header,
        summary.secret,
        summary.timeout_seconds,
        summary.changed,
    )


def _wire_schedules(
    actions: dict[str, Callable[..., object]],
    parts: _Parts,
    runs: QueueRuns,
    restoring: Callable[[], bool],
) -> Callable[[Owners], ScheduleClock]:
    """Adds the schedule commands (DAT-16); returns how to build the clock of the worker process.

    The clock checks the owners' accounts, which live in Django; `_wire_web` has them.
    """
    store = DjangoScheduleStore(_now)
    cron = LocalCron(local_zone(), facts.schedule_forms)
    lines = CatalogLines(lambda: _app(parts))
    actions |= {
        "dir_schedule": ListSchedules(store, runs, cron, _now),
        "new_schedule": CreateSchedule(store, cron, lines, runs, _now),
        "edit_schedule": ChangeSchedule(store, cron, lines, runs, _now),
        "hold_schedule": HoldSchedule(store, cron, runs, _now, held=True),
        "unhold_schedule": HoldSchedule(store, cron, runs, _now, held=False),
        "del_schedule": DeleteSchedule(store, runs),
        "run_schedule": RunSchedule(store, lines, runs),
    }
    return lambda owners: ScheduleClock(
        store,
        cron,
        lines,
        runs,
        owners=owners,
        now=_now,
        paused=restoring,
        announce=lambda what: announced(_app(parts).calls, SCHEDULE, what),
    )


# aquarium:begin block backup-encryption
def _cipher(parts: _Parts) -> AesGcmCipher:
    """Encrypts and decrypts backups with the Docker secret `backup_password` (BAK-07)."""
    return AesGcmCipher(lambda: parts.secrets.read("backup_password"))


# aquarium:end block backup-encryption
def _job_load(figures: QueueFigures) -> tuple[int, int]:
    """The jobs running and waiting, for the measurement of the minute (UI-13)."""
    return figures.running, figures.waiting


def _requests_total() -> int:
    """The requests counted for /metrics so far, over every process (LOG-13)."""
    return sum(tally.count for (name, _labels), tally in MetricStore().read() if name == "request")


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
    figures: Callable[[], QueueFigures],
    clean: Callable[[], dict[str, int]],
    activity: tuple[RecordActivity, ShowActivity],
    transfer: TransferParts | None = None,
    connections: Sequence[ConnectionProbe | ConnectionListProbe] = (),
    tidy_exports: Callable[[], int] = lambda: 0,
    deliver_webhooks: Callable[[], object] = lambda: 0,
) -> None:
    """Adds `serve`, `manage` and the user commands, whose accounts live in Django (UI-02, UI-04).

    Args:
        actions: Where the use cases of the user and two-factor commands are added.
        sessions: Where `serve`, and Django's `manage`, are added.
        parts: The wired program's parts.
        restoring: Tells whether a restore runs now (BAK-04).
        clock: Builds the clock loop of the schedules with the owners' accounts (DAT-16).
        figures: The length of the queue and the jobs' run times, for `/metrics` (LOG-13).
        clean: Removes the program's old data and counts what went (DAT-17).
        activity: Measures the minute, and reads the last day back (UI-13).
        transfer: Uploads and downloads (module `transfer`).
        connections: The connections to services outside the program, for `/metrics`.
        tidy_exports: Removes exported files nobody fetched in time; every minute.
        deliver_webhooks: Posts due webhook deliveries.
    """
    django = DjangoInterface()

    def ready() -> None:
        app = parts.wired.app
        if app is not None:  # always, once a command runs
            django.ready(app)

    two_factor: Callable[[str], bool] = _never_two_factor
    second_factor: SecondFactorCheck | None = None
    # aquarium:begin block two-factor
    factors = DjangoTwoFactorStore(ready, parts.sealer("two-factor"))
    two_factor = factors.enabled
    second_factor = CheckSecondFactor(factors, time.time)
    # aquarium:end block two-factor
    accounts = parts.wired.accounts = DjangoAccountStore(ready, two_factor)
    finish = FinishAccountCleanups(accounts, parts.wired.account_cleanups)
    holders = NO_HOLDERS  # what holds a role besides the accounts
    # aquarium:begin block external-access
    accesses = holders = DjangoAccessStore(ready)
    clean = _with_ended_accesses(clean, accesses)

    def offer(user: str | None) -> tuple[AccessRole, ...]:
        return _access_offer(parts.wired, user)

    # aquarium:end block external-access
    keys = frozenset(c.key for c in grantable())
    roles = parts.wired.roles = DjangoRoleStore(ready, keys)
    preferences = _preferences(parts.stored_settings, parts.wired.account_documents)
    web = WebParts(
        parts.registry,
        restoring,
        None if clock is None else clock(AccountOwners(lambda name: _owner(parts.wired, name))),
        EventTable(),
        _unless(restoring, _upkeep(parts)),
        CallLimit(_now, paused=restoring),
        Flusher(parts.meter, MetricStore(), paused=restoring),
        figures,
        _unless(
            restoring, _housekeeping(clean, lambda: django.forget_sessions(_app(parts)), finish)
        ),
        parts.live,
        _unless(restoring, activity[0]),
        activity[1],
        preferences.get,
        second_factor,
        # `serve` itself (PID 1) writes its events to a spool: it opens no database (CTR-15).
        _nothing_more if parts.options.django else lambda: _spool_events(parts),
        transfer,
        lambda: tuple(
            state
            for probe in connections
            for state in (
                probe.statuses() if isinstance(probe, ConnectionListProbe) else (probe.status(),)
            )
        ),
        lambda: bool(accounts.accounts(limit=1)),
        _unless(restoring, tidy_exports),
        lambda name: _role_and_rights(parts.wired, name),
        lambda: _custom_roles(parts.wired),
        store_events=_event_store(parts).add,
        server=_server(parts.paths, parts.settings).server,
        deliver_webhooks=_unless(restoring, deliver_webhooks),
        # aquarium:begin block external-access
        accesses=accesses,
        role_rights=lambda role: _rights_of(parts.wired, role),
        connect=ConnectClient(accesses, offer, _now),
        # aquarium:end block external-access
    )
    # aquarium:begin block external-access
    actions |= {
        "dir_access": ListAccesses(accesses, offer, _now),
        "new_access": CreateAccess(accesses, accounts, offer, _now),
        "del_access": RevokeAccess(accesses, _now),
    }
    sessions["mcp"] = mcp_session(
        CallLimit(_now, paused=restoring), lambda: parts.live.current().mcp.schedule_changes
    )
    # aquarium:end block external-access
    sessions["manage"] = django.manage
    sessions["serve"] = WebServer(
        web,
        django,
        port=parts.port,
        mcp_port=parts.mcp_port,  # aquarium:block external-access
    )
    actions |= {
        "dir_user": ListAccounts(accounts),
        "new_user": CreateAccount(accounts, lambda: frozenset(r.name for r in roles.roles())),
        "edit_password": ChangePassword(accounts),
        "del_user": DeleteAccount(accounts, preferences, finish, after_commit=once.after_commit),
        "edit_user": ChangeAccountRole(accounts, roles),
        "dir_role": ListRoles(roles),
        "type_role": ShowRole(roles, _fixed_rights()),
        "new_role": CreateRole(roles, keys, _fixed_rights()),
        "edit_role": EditRole(roles, keys),
        "ren_role": RenameRole(roles, parts.stored_settings, holders),
        "del_role": DeleteRole(roles, parts.stored_settings, holders),
    }
    # aquarium:begin block two-factor
    actions |= {
        "new_two-factor": BeginTwoFactor(accounts, factors, parts.program.name, qr_path),
        "edit_two-factor": ConfirmTwoFactor(factors, time.time),
        "del_two-factor": RemoveTwoFactor(accounts, factors),
    }
    # aquarium:end block two-factor
