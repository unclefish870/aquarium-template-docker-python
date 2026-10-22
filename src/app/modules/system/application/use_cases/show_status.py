"""Use case `status`: the overview of the program's state (CLI-04)."""

from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import Settings
from app.modules.system.application.ports.probes import VolumeProbe
from app.modules.system.domain.status import StatusReport, VolumeStatus


class ShowStatus:
    """Collects program facts, settings and the state of the volumes.

    Args:
        program: Name, version and platform.
        settings: The settings in effect.
        paths: The program paths.
        volumes: Facts about the volumes' file systems.
    """

    def __init__(
        self, program: ProgramInfo, settings: Settings, paths: AppPaths, volumes: VolumeProbe
    ) -> None:
        self._program = program
        self._settings = settings
        self._paths = paths
        self._volumes = volumes

    def __call__(self) -> StatusReport:
        """Returns the current state."""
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
            language=self._settings.ui.language,
            log_files=self._settings.log.files,
            volumes=volumes,
            same_device=self._volumes.same_device(self._paths.data, self._paths.backups),
        )
