"""The settings as one frozen object (FMT-11), built once in bootstrap.py (PRI-13).

The fields mirror config/backend/app_config.yaml, which holds every default; the loader rejects
missing and unknown keys (FMT-09). A dotted key such as `log.level` names a field path.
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


@dataclass(frozen=True, slots=True)
class AtLeast:
    """The smallest allowed value of a whole number, for example `Annotated[int, AtLeast(1)]`."""

    minimum: int


type Count = Annotated[int, AtLeast(0)]
type Positive = Annotated[int, AtLeast(1)]


class Source(StrEnum):
    """Where a setting's value comes from, in rising precedence (FMT-11)."""

    DEFAULT = "default"
    USER = "user"
    ENVIRONMENT = "environment"
    ARGUMENT = "argument"


@dataclass(frozen=True, slots=True)
class LogSettings:
    """Logging (LOG-04, LOG-08)."""

    level: LogLevel
    files: bool
    file_max_bytes: Positive
    file_count: Count


@dataclass(frozen=True, slots=True)
class UiSettings:
    """User interface (UI-15)."""

    language: Language


@dataclass(frozen=True, slots=True)
class ExternalPath:
    """A folder of processed data outside the program, mounted by the user (DAT-01, CTR-13)."""

    path: Path
    read_only: bool
    purpose: str


# aquarium:begin block backup
@dataclass(frozen=True, slots=True)
class BackupKeep:
    """Which backups the clean-up keeps (BAK-01)."""

    last: Count
    daily: Count
    weekly: Count
    monthly: Count


@dataclass(frozen=True, slots=True)
class BackupSchedule:
    """The built-in scheduler of web containers (BAK-06)."""

    enabled: bool
    time: str


@dataclass(frozen=True, slots=True)
class BackupSettings:
    """Backups (BAK)."""

    keep: BackupKeep
    exclude: tuple[str, ...]
    schedule: BackupSchedule
    encrypt: bool  # aquarium:block backup-encryption


# aquarium:end block backup
# aquarium:begin block jobs
@dataclass(frozen=True, slots=True)
class JobSettings:
    """Batch jobs (DAT-10, DAT-11)."""

    batch_size: Positive
    workers: Count  # aquarium:block parallel
    executor: Literal["thread", "process"]  # aquarium:block parallel


# aquarium:end block jobs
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
class Settings:
    """All settings of the program."""

    log: LogSettings
    ui: UiSettings
    external_paths: Mapping[str, ExternalPath] = field(hash=False)
    backup: BackupSettings  # aquarium:block backup
    jobs: JobSettings  # aquarium:block jobs
    protection: ProtectionSettings  # aquarium:block data-protection
    tools: ToolSettings  # aquarium:block tool-adapter
    notifications: NotificationSettings  # aquarium:block notifications
