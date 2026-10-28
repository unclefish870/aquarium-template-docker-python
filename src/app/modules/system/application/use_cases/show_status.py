"""Use case `status`: the overview of the program's state (CLI-04)."""

from collections.abc import Callable

from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import Settings
from app.modules.system.application.ports.probes import ServerProbe, VolumeProbe
from app.modules.system.domain.status import DataPart, StatusReport, VolumeStatus


class ShowStatus:
    """Collects program facts, settings, the volumes with what `/data` holds, the web server.

    Args:
        program: Name, version and platform.
        settings: The settings in effect now; a language set in another process shows at once.
        paths: The program paths.
        volumes: Facts about the volumes' file systems.
        server: Cores, workers, threads and the memory emergency mode.
    """

    def __init__(
        self,
        program: ProgramInfo,
        settings: Callable[[], Settings],
        paths: AppPaths,
        volumes: VolumeProbe,
        server: ServerProbe,
    ) -> None:
        self._program = program
        self._settings = settings
        self._paths = paths
        self._volumes = volumes
        self._server = server

    def __call__(self) -> StatusReport:
        """Returns the current state."""
        settings = self._settings()
        volumes = tuple(
            VolumeStatus(
                name, path, self._volumes.free_bytes(path), self._volumes.is_writable(path)
            )
            for name, path in (("data", self._paths.data), ("backups", self._paths.backups))
        )
        return StatusReport(
            program=self._program.name,
            version=self._program.version,
            python=self._program.python,
            architecture=self._program.architecture,
            language=settings.ui.language,
            log_files=settings.log.files,
            volumes=volumes,
            same_device=self._volumes.same_device(self._paths.data, self._paths.backups),
            server=self._server.server(),
            data=tuple(
                DataPart(name, size)
                for name, size in self._volumes.part_sizes(self._paths.data).items()
            ),
        )
