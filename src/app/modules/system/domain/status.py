"""The overview of the program's state, as `status` and the status page show it (CLI-04, UI-13)."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class VolumeStatus:
    """One volume of the container.

    Attributes:
        name: `data` or `backups`.
        path: Where it is mounted.
        free_bytes: Free space, `None` if the folder is missing.
        writable: Whether the program can write there.
    """

    name: str
    path: Path
    free_bytes: int | None
    writable: bool


@dataclass(frozen=True, slots=True)
class StatusReport:
    """The program's state.

    Attributes:
        same_device: `/backups` is on the same disk as `/data`, so a failing disk takes the
            backups with it (BAK-05).
    """

    program: str
    version: str
    python: str
    architecture: str
    language: str
    log_files: bool
    volumes: tuple[VolumeStatus, ...]
    same_device: bool
