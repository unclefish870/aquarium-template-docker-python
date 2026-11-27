"""Ports to the machine: health probes and volume facts."""

from pathlib import Path
from typing import Protocol, runtime_checkable

from app.kernel.files import StorageCapabilities
from app.modules.system.domain.status import ConnectionStatus, ServerStatus


class HealthProbe(Protocol):
    """One check of the health check (CTR-10); blocks add their own, for example the web server."""

    @property
    def name(self) -> str:
        """What the probe checks, for example `config_volume`."""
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

    def part_sizes(self, folder: Path) -> dict[str, int]:
        """Returns the bytes of each top-level entry of the folder, largest first."""
        ...

    def capabilities(self, folder: Path) -> StorageCapabilities | None:
        """What the file gateway's area in the folder can do; `None` where there is no area."""
        ...


class ServerProbe(Protocol):
    """What the web server and the container have now."""

    def server(self) -> ServerStatus:
        """Reads the state of `serve`, or measures the container when `serve` does not run."""
        ...


class ConnectionProbe(Protocol):
    """A connection to a service outside the program, for the status (CLI-04, UI-13)."""

    def status(self) -> ConnectionStatus:
        """Probes the connection once, without trying again; never raises."""
        ...


@runtime_checkable
class ConnectionListProbe(Protocol):
    """A dynamic set of connections to services outside the program (UI-13, UI-20)."""

    def statuses(self) -> tuple[ConnectionStatus, ...]:
        """Probes every current connection once, without trying again; never raises."""
        ...
