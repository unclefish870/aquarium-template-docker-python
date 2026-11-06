"""The settings as one frozen object (FMT-11), built once in bootstrap.py (PRI-13).

Every field has its default in exactly one place: config/backend/app_config.yaml, or the settings
definition config/settings/settings.xml for those users change (FMT-07). The loader rejects missing
and unknown keys (FMT-09). A dotted key such as `log.level` names a field path.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

type LogLevel = Literal["debug", "info", "warning", "error", "critical"]
# The UI languages users can choose (UI-15); each needs a file in config/frontend/i18n/. English
# texts exist even when English is not offered, because `--help --json` always includes them.
type Language = Literal["en", "de"]
# How the interface looks (UI-11): as the device is set, light or dark.
type ThemeChoice = Literal["system", "light", "dark"]
# Who a stored value applies to (FMT-07): the program, every account of a role, or one account.
type Scope = Literal["system", "role", "user"]


@dataclass(frozen=True, slots=True)
class AtLeast:
    """The smallest allowed value of a whole number, for example `Annotated[int, AtLeast(1)]`."""

    minimum: int


type Count = Annotated[int, AtLeast(0)]
type Positive = Annotated[int, AtLeast(1)]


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
    """

    level: LogLevel
    files: bool
    file_max_bytes: Positive
    file_count: Count
    events_keep_days: Positive
    audit_keep_days: Positive


@dataclass(frozen=True, slots=True)
class UiSettings:
    """User interface (UI-11, UI-15); every account may choose its own."""

    language: Language
    theme: ThemeChoice


@dataclass(frozen=True, slots=True)
class ExternalPath:
    """A folder of processed data outside the program, mounted by the user (DAT-01, CTR-13)."""

    path: Path
    read_only: bool
    purpose: str


@dataclass(frozen=True, slots=True)
class StorageSettings:
    """The folders of `/storage` besides the fixed `backups/`, each with its purpose (CTR-13)."""

    folders: Mapping[str, str] = field(hash=False)


@dataclass(frozen=True, slots=True)
class BackupKeep:
    """Which backups the clean-up keeps (BAK-01)."""

    last: Count
    daily: Count
    weekly: Count
    monthly: Count


@dataclass(frozen=True, slots=True)
class BackupSettings:
    """Backups (BAK)."""

    keep: BackupKeep
    exclude: tuple[str, ...]
    encrypt: bool  # aquarium:block backup-encryption


@dataclass(frozen=True, slots=True)
class JobSettings:
    """The queue and batch jobs (DAT-10, DAT-11, CTR-15).

    How many jobs run at a time, how many items of a job and how many per transaction is not
    set here: the slots and the workers decide it from what the container offers.
    """

    shutdown_grace: Positive
    keep_days: Positive
    output_keep_days: Positive
    executor: Literal["thread", "process"]  # aquarium:block parallel


@dataclass(frozen=True, slots=True)
class DumpSettings:
    """Dumps of the databases (DAT-06); the clean-up keeps the newest `keep` (DAT-17)."""

    keep: Positive


@dataclass(frozen=True, slots=True)
class CacheSettings:
    """The file cache in `/data/cache` (DAT-18): the clean-up keeps it below `files_max_mb`."""

    files_max_mb: Positive


# aquarium:begin block data-protection
@dataclass(frozen=True, slots=True)
class ProtectionSettings:
    """Protection of user data in jobs that change it (DAT-12)."""

    originals: Path


# aquarium:end block data-protection
# aquarium:begin block notifications
@dataclass(frozen=True, slots=True)
class NotificationSettings:
    """Notifications through Apprise (UI-16)."""

    events: tuple[str, ...]
    timeout_seconds: Positive


# aquarium:end block notifications
# aquarium:begin block tool-adapter
@dataclass(frozen=True, slots=True)
class ToolSettings:
    """External programs (SEC-02)."""

    timeout_seconds: Positive


# aquarium:end block tool-adapter
@dataclass(frozen=True, slots=True)
class WebSettings:
    """The web interface (UI-02, SEC-08, SEC-09).

    Attributes:
        password_setup: How the password is set the first time (`password_setup`, PLN-05): in the
            browser with the one-time code from the container log, only in the terminal, or by
            the first visitor.
        allowed_hosts: Host names the interface answers to besides `localhost` and IP addresses,
            comma-separated (DNS rebinding, SEC-08).
        max_request_bytes: The largest request body the server accepts (SEC-08).
        backup_key: Whether backups hold the secret key that signs the logins (`backup_key`,
            PLN-05); whoever can read such a backup could forge a login.
    """

    password_setup: Literal["code", "terminal", "first_visit"]
    allowed_hosts: str
    max_request_bytes: Positive
    backup_key: bool
    two_factor_admins: bool  # aquarium:block two-factor


@dataclass(frozen=True, slots=True)
class Settings:
    """All settings of the program."""

    log: LogSettings
    ui: UiSettings
    external_paths: Mapping[str, ExternalPath] = field(hash=False)
    storage: StorageSettings
    backup: BackupSettings
    jobs: JobSettings
    dump: DumpSettings
    cache: CacheSettings
    protection: ProtectionSettings  # aquarium:block data-protection
    tools: ToolSettings  # aquarium:block tool-adapter
    notifications: NotificationSettings  # aquarium:block notifications
    web: WebSettings
