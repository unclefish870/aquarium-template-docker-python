"""The settings as one frozen object (FMT-11), built once in bootstrap.py (PRI-13).

Every field has its default in exactly one place: config/backend/app_config.yaml, or the settings
definition config/settings/settings.xml for those users change (FMT-07). The loader rejects missing
and unknown keys (FMT-09). A dotted key such as `log.level` names a field path.

A module brings its own settings as a frozen dataclass in `application/settings.py`, registered in
wiring.py; its keys are `<module>.<name>` and it reads them with `settings.modules.of(...)`.
This file does not change for a module.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

type LogLevel = Literal["debug", "info", "warning", "error", "critical"]
# The UI languages users can choose (UI-15), English first; each needs a file in
# config/frontend/i18n/, its choice of `ui.language` and its entry in config/build/blocks.toml, as
# a structural test checks. `scripts/setup` wires a language added in the setup step.
type Language = Literal[
    "en",
    # aquarium:begin language de
    "de",
    # aquarium:end language de
]
# How the interface looks (UI-11): as the device is set, light or dark.
type ThemeChoice = Literal["system", "light", "dark"]
# Who a stored value applies to (FMT-07): the program, every account of a role, or one account.
type Scope = Literal["system", "role", "user"]


@dataclass(frozen=True, slots=True)
class AtLeast:
    """The smallest allowed value of a number, for example `Annotated[int, AtLeast(1)]`."""

    minimum: int | float


@dataclass(frozen=True, slots=True)
class AtMost:
    """The largest allowed value of a number, for example `Annotated[float, AtMost(1.0)]`."""

    maximum: int | float


type Count = Annotated[int, AtLeast(0)]
type Positive = Annotated[int, AtLeast(1)]
# The largest request body the steward takes, in MiB: a larger one gets 413 before any worker sees
# it (entrypoints/web/steward.py, `BODY_LIMIT`).
STEWARD_BODY_MB = 8


class Source(StrEnum):
    """Where a setting's value comes from, in rising precedence (FMT-11).

    `system`, `role` and `user` are values stored in that scope; an environment variable fixes the
    value for everyone, so that a stored one has no effect.
    """

    DEFAULT = "default"
    SYSTEM = "system"
    ROLE = "role"
    USER = "user"
    ENVIRONMENT = "environment"
    ARGUMENT = "argument"


@dataclass(frozen=True, slots=True)
class LogSettings:
    """Logging (LOG-04, LOG-08), the event table (LOG-09) and the audit log (LOG-14).

    Attributes:
        events_keep_days: How long the event table keeps an entry.
        audit_keep_days: How long the audit log keeps an entry.
        events_keep_max: How many entries the event table keeps at most; the oldest go first.
        audit_keep_max: How many entries the audit log keeps at most; the oldest go first.
    """

    level: LogLevel
    files: bool
    file_max_bytes: Positive
    file_count: Count
    events_keep_days: Positive
    audit_keep_days: Positive
    events_keep_max: Positive
    audit_keep_max: Positive


@dataclass(frozen=True, slots=True)
class UiSettings:
    """User interface (UI-11, UI-15); every account may choose its own."""

    language: Language
    theme: ThemeChoice
    sounds: bool  # aquarium:block feedback
    speech: bool  # aquarium:block feedback
    notifications: bool  # aquarium:block feedback


@dataclass(frozen=True, slots=True)
class ExternalPath:
    """A folder of processed data outside the program (DAT-01, CTR-13).

    Mounted into the container by the user at `path`; or, when it names a `connection` of the kind
    `webdav` or `sftp` (UI-20), the `folder` below that connection's
    address on its server, which the program sees at `path` without anything there in the
    container.
    """

    path: Path
    read_only: bool
    purpose: str
    connection: str = ""
    folder: str = ""


@dataclass(frozen=True, slots=True)
class ConfigVolumeSettings:
    """The config volume `/config` (CTR-13): a large write leaves `reserve_mb` free (DAT-05)."""

    reserve_mb: Positive


@dataclass(frozen=True, slots=True)
class DataVolumeSettings:
    """The folders of `/data` besides the fixed `backups/`, each with its purpose (CTR-13).

    A large write leaves `reserve_mb` free (DAT-05), so that a full data volume stops one write with
    a message instead of failing in the middle of a backup.
    """

    folders: Mapping[str, str] = field(hash=False)
    reserve_mb: Positive


@dataclass(frozen=True, slots=True)
class BackupSettings:
    """Backups (BAK)."""

    keep: Annotated[int, AtLeast(2)]  # the newest backups the clean-up keeps (BAK-01)
    exclude: tuple[str, ...]
    # How a restore treats a backup another key signed (BAK-03): `soft` restores it with a warning,
    # `strict` needs its fingerprint confirmed. A changed archive is refused in both.
    signature: Literal["soft", "strict"]
    encrypt: bool  # aquarium:block backup-encryption


@dataclass(frozen=True, slots=True)
class JobSettings:
    """The queue and batch jobs (DAT-10, DAT-11, CTR-15).

    How many jobs run at a time, how many items of a job and how many per transaction is not
    set here: the slots and the workers decide it from what the container offers.
    `max_parallel` only caps the jobs at a time below that (`JOBS_MAX_PARALLEL`): empty for no
    cap, a number from 1 to 8 (`capacity.ceiling`).
    """

    shutdown_grace: Positive
    keep_days: Positive
    keep_max: Positive
    output_keep_days: Positive
    executor: Literal["thread", "process"]
    max_parallel: str


@dataclass(frozen=True, slots=True)
class CacheSettings:
    """The kept results (DAT-18): the clean-up keeps them below `files_max_mb`."""

    files_max_mb: Positive


@dataclass(frozen=True, slots=True)
class TransferSettings:
    """Uploads and downloads over HTTP (module `transfer`).

    Attributes:
        max_upload_gb: The largest upload in gigabytes; a purpose may allow less.
        chunk_mb: The largest piece of an upload, the one request body above
            `web.max_request_bytes` (SEC-08); at most what the steward takes.
        unfinished_hours: How long an upload may get no piece before the clean-up removes it.
    """

    max_upload_gb: Positive
    chunk_mb: Annotated[int, AtLeast(1), AtMost(STEWARD_BODY_MB)]
    unfinished_hours: Positive


@dataclass(frozen=True, slots=True)
class ProtectionSettings:
    """Protection of user data in jobs that change it (DAT-12)."""

    originals: Path


@dataclass(frozen=True, slots=True)
class NotificationSettings:
    """Notifications through Apprise (UI-16)."""

    events: tuple[str, ...]
    timeout_seconds: Positive


@dataclass(frozen=True, slots=True)
class ToolSettings:
    """External programs (SEC-02)."""

    timeout_seconds: Positive


# aquarium:begin block external-db
@dataclass(frozen=True, slots=True)
class ExternalDbSettings:
    """The program's own external database (DAT-13), behind the relational database gateway.

    The connection comes from the environment only. Without a database the gateway stays silent:
    nothing connects, and the status says that no external database is set up.
    # aquarium:begin part database-servers
    The password of a server is the Docker secret `db_password` (SEC-05).
    # aquarium:end part database-servers

    Attributes:
        # aquarium:begin part database-servers
        host: The database server; empty when the program has no external database, and with
            SQLite.
        port: Its port; 0 for the database's usual one.
        user: The account the program connects as; never a superuser; unused with SQLite.
        dialect: The database: the SQLAlchemy dialect and driver.
        # aquarium:end part database-servers
        name: The database on a server; with SQLite the absolute path of its file.
        migrate: When the program migrates it: at every `start` (where a failed run is taken
            back), or only on `command` (`migrate external`).
        pool_size: The connections each process keeps open.
        max_overflow: The connections a process may open on top for a moment.
    """

    host: str  # aquarium:part database-servers
    port: Annotated[int, AtLeast(0), AtMost(65535)]  # aquarium:part database-servers
    name: str
    user: str  # aquarium:part database-servers
    # aquarium:begin part database-servers
    dialect: Literal["postgresql+psycopg", "mariadb+pymysql", "mysql+pymysql", "sqlite"]
    # aquarium:end part database-servers
    migrate: Literal["start", "command"]
    pool_size: Positive
    max_overflow: Count


# aquarium:end block external-db
# aquarium:begin block external-access
@dataclass(frozen=True, slots=True)
class McpSettings:
    """The MCP server (MCP-02).

    Attributes:
        schedule_changes: Whether AI agents may create, change and delete schedules through MCP
            (`mcp_schedule_changes`, PLN-05); an administrator changes it, never an agent.
        client_ids: The addresses of the metadata documents of the MCP clients that may come
            over the network by them (MCP-05); empty for none. Only an administrator changes it.
        open_registration: Whether any MCP client may register itself over the network (MCP-05);
            a user's consent stays the gate. Only an administrator changes it.
    """

    schedule_changes: bool
    client_ids: tuple[str, ...]
    open_registration: bool


# aquarium:end block external-access
@dataclass(frozen=True, slots=True)
class WebSettings:
    """The web interface (UI-02, SEC-08, SEC-09).

    Attributes:
        password_setup: How the password is set the first time (`password_setup`, PLN-05): in the
            browser with the one-time code from the container log, only in the terminal, or by
            the first visitor.
        allowed_hosts: Host names the interface answers to besides `localhost` and IP addresses,
            comma-separated (DNS rebinding, SEC-08).
        trusted_proxies: The addresses and networks of the reverse proxies whose
            `X-Forwarded-For` and `X-Forwarded-Proto` name the client and its scheme (SEC-07);
            empty: no proxy is trusted.
        base_path: The path below which a reverse proxy serves the program on a host name it
            shares, for example `/aquarium` (SEC-07); empty: none.
        max_request_bytes: The largest request body the server accepts (SEC-08); at most what
            the steward takes.
        backup_key: Whether backups hold the secret key that signs the logins (`backup_key`,
            PLN-05); whoever can read such a backup could forge a login.
        # aquarium:begin part worker-limit
        max_workers: Caps the web workers the regulator starts (`WEB_MAX_WORKERS`, UI-02): empty
            for no cap, otherwise at least 2 and at most one per core (`capacity.ceiling`).
        # aquarium:end part worker-limit
    """

    password_setup: Literal["code", "terminal", "first_visit"]
    allowed_hosts: str
    trusted_proxies: tuple[str, ...]
    base_path: str
    max_request_bytes: Annotated[int, AtLeast(1), AtMost(STEWARD_BODY_MB * 1024 * 1024)]
    backup_key: bool
    max_workers: str  # aquarium:part worker-limit
    two_factor_admins: bool  # aquarium:block two-factor


@dataclass(frozen=True, slots=True)
class ModuleSettings:
    """The settings of the modules, each the frozen dataclass its module brings, by module name.

    A module's dataclass may define `check(self) -> None`, which raises `SettingsError` when its
    values do not fit together (for example a minimum above its maximum); `set` refuses such a
    change, and the start refuses such defaults.
    """

    by_name: Mapping[str, object] = field(hash=False)

    def of[T](self, kind: type[T]) -> T:
        """Returns the settings of the module whose dataclass is `kind`.

        Raises:
            KeyError: No module registered this dataclass.
        """
        for value in self.by_name.values():
            if type(value) is kind:
                return value
        raise KeyError(kind.__name__)


@dataclass(frozen=True, slots=True)
class Settings:
    """All settings of the program; `modules` holds those of the modules."""

    log: LogSettings
    ui: UiSettings
    external_paths: Mapping[str, ExternalPath] = field(hash=False)
    config: ConfigVolumeSettings
    data: DataVolumeSettings
    backup: BackupSettings
    jobs: JobSettings
    cache: CacheSettings
    transfer: TransferSettings
    protection: ProtectionSettings
    tools: ToolSettings
    notifications: NotificationSettings
    external_db: ExternalDbSettings  # aquarium:block external-db
    mcp: McpSettings  # aquarium:block external-access
    web: WebSettings
    modules: ModuleSettings
