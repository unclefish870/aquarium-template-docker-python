"""The settings as one frozen object (FMT-11), built once in bootstrap.py (PRI-13).

The fields mirror config/backend/app_config.yaml, which holds every default; the loader rejects
missing and unknown keys (FMT-09). A dotted key such as `log.level` names a field path.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Literal

type LogLevel = Literal["debug", "info", "warning", "error", "critical"]
# The UI languages users can choose (UI-15); each needs a file in config/frontend/i18n/. English
# texts exist even when English is not offered, because `--help --json` always includes them.
type Language = Literal["en", "de"]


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
    file_max_bytes: int
    file_count: int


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


@dataclass(frozen=True, slots=True)
class Settings:
    """All settings of the program."""

    log: LogSettings
    ui: UiSettings
    external_paths: Mapping[str, ExternalPath] = field(hash=False)
