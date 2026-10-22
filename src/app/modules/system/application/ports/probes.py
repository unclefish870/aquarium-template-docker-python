"""Ports to the machine: health probes and volume facts."""

from pathlib import Path
from typing import Protocol


class HealthProbe(Protocol):
    """One check of the health check (CTR-10); blocks add their own, for example the web server."""

    @property
    def name(self) -> str:
        """What the probe checks, for example `data_volume`."""
        ...

    def healthy(self) -> bool:
        """Runs the check; never raises."""
        ...


class VolumeProbe(Protocol):
    """Facts about a folder's file system."""

    def free_bytes(self, folder: Path) -> int | None:
        """Returns the free space, or `None` if the folder is missing."""
        ...

    def is_writable(self, folder: Path) -> bool:
        """Tells whether the program can write in the folder."""
        ...

    def same_device(self, first: Path, second: Path) -> bool:
        """Tells whether two folders are on the same file system; `False` if one is missing."""
        ...
