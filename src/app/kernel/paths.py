"""All program paths in one object (ARC-12); working data goes through the file gateway (DAT-01)."""

import hashlib
import json
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from app.kernel.settings import ExternalPath

# The config volume in the container (CTR-13).
CONFIG = Path("/config")
# The tmpfs of the shared cache in the container (DAT-18, compose.yaml).
CACHE_MOUNT = Path("/run/aquarium")
# Where the children of `serve` and of the command line find the program's paths; the program
# itself never reads it, so that a variable set by hand cannot move the data (app/processes.py).
PATHS_VARIABLE = "AQUARIUM_PATHS"


@dataclass(frozen=True, slots=True)
class AppPaths:
    """The fixed program paths and the configured folders of working data (CTR-13).

    Attributes:
        program: The program, read-only in the image.
        config: The config volume `/config`: the program's own data, such as its database,
            keys, logs and locks (DAT-05).
        data: The data volume `/data` the user provides (CTR-13): a local named volume or a NAS
            share, with the backups in `backups/` and the folders of `data.folders`.
        secrets: Docker secrets (SEC-05).
        external: Further folders of working data by name, from YAML.
    """

    program: Path
    config: Path
    data: Path
    secrets: Path
    external: Mapping[str, ExternalPath] = field(
        default_factory=dict[str, ExternalPath], hash=False
    )

    @classmethod
    def container(cls) -> AppPaths:
        """Returns the paths inside the container, without external folders."""
        return cls(Path("/app"), CONFIG, Path("/data"), Path("/run/secrets"))

    def with_external(self, external: Mapping[str, ExternalPath]) -> AppPaths:
        """Returns a copy with the configured folders of processed data."""
        return replace(self, external=external)

    @property
    def backups(self) -> Path:
        """Every backup of the program, the one fixed folder of the data volume (BAK-05)."""
        return self.data / "backups"

    @property
    def data_record(self) -> Path:
        """The identity of the data volume this config volume belongs to (CTR-13).

        So another data volume is noticed.
        """
        return self.config / "data.id"

    @property
    def program_version(self) -> Path:
        """The version that last started on this config volume; another means an update (DAT-04)."""
        return self.config / "program.version"

    @property
    def update(self) -> Path:
        """The copies of the databases while an update migrates them (DAT-04)."""
        return self.config / "update"

    @property
    def shipped_config(self) -> Path:
        """The shipped configuration in the image (YAML, JSON and the settings definition)."""
        return self.program / "config"

    @property
    def settings_definition(self) -> Path:
        """The settings users change (FMT-07); their values are in the core database."""
        return self.shipped_config / "settings" / "settings.xml"

    @property
    def logs(self) -> Path:
        """The optional log files (LOG-08)."""
        return self.config / "logs"

    @property
    def locks(self) -> Path:
        """Lock files that tell processes sharing the volume apart, for example a running job."""
        return self.config / "locks"

    @property
    def instance_lock(self) -> Path:
        """Held by `serve` as long as it runs: one instance per config volume (CTR-15)."""
        return self.config / ".instance.lock"

    @property
    def development(self) -> bool:
        """The program runs from a Git checkout (the dev container), not from the image."""
        return (self.program / ".git").exists()

    @property
    def core_db(self) -> Path:
        """The core database: the program's frame, such as accounts, jobs and settings (DAT-03)."""
        return self.config / "core.sqlite"

    @property
    def program_db(self) -> Path:
        """The program database: the data of the program's own modules (DAT-03)."""
        return self.config / "program.sqlite"

    @property
    def file_cache(self) -> Path:
        """The file cache: what is expensive to compute and cheap to keep (DAT-18)."""
        return self.config / "cache"

    @property
    def shared_cache(self) -> Path:
        """The folder of the cache every process of the container shares, in memory (DAT-18)."""
        return shared_cache_for(self.config)

    @property
    def run(self) -> Path:
        """The folder of what the processes of `serve` share in memory (CTR-15)."""
        return run_folder_for(self.config)

    @property
    def sockets(self) -> Path:
        """The Unix sockets of the web workers, one Granian each, and their waiting boards."""
        return self.run / "web"

    @property
    def in_flight(self) -> Path:
        """The marks of the requests the web workers run, one file each (DAT-11)."""
        return self.run / "requests"

    @property
    def steward(self) -> Path:
        """What the steward leaves for `serve`: its counts, its complaint, its events."""
        return self.run / "steward"

    @property
    def registered(self) -> Path:
        """The processes that use a database, one file each, for the watcher (DAT-11, CTR-15)."""
        return self.run / "processes"

    @property
    def watcher(self) -> Path:
        """What the watcher leaves for the others: its state and its events (CTR-15)."""
        return self.run / "watcher"

    @property
    def reference_db(self) -> Path:
        """The reference database, built from the seeds and read-only at runtime (DAT-09)."""
        return self.program / "reference" / "reference.sqlite"

    @property
    def seed(self) -> Path:
        """The reference data as CSV, and TinyDB seeds (DAT-09)."""
        return self.program / "reference" / "seed"

    @property
    def documents(self) -> Path:
        """The program's document-like information, one TinyDB file per group (DAT-07)."""
        return self.config / "documents"

    @property
    def reference_documents(self) -> Path:
        """The shipped schemaless documents, read-only and used as they are (DAT-03)."""
        return self.program / "reference" / "seed" / "reference.tinydb"

    @property
    def web(self) -> Path:
        """The generated secret key (SEC-08)."""
        return self.config / "web"


def shared_cache_for(config: Path) -> Path:
    """The folder of the shared cache of a config folder (DAT-18).

    In the container (`/config`) on the tmpfs `/run/aquarium`; elsewhere, in the dev container
    and the tests, in `/tmp` (`TMPDIR`), named after the config folder, so that two programs, or
    two tests, never share a cache.
    """
    if config == CONFIG:
        return CACHE_MOUNT / "cache"
    digest = hashlib.sha256(str(config).encode()).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"cache-{digest}"


def run_folder_for(config: Path) -> Path:
    """The folder of what the processes of `serve` share in memory, of a config folder (CTR-15).

    In the container the tmpfs `/run/aquarium`, beside the shared cache; elsewhere, in the dev
    container and the tests, in `/tmp` (`TMPDIR`), named after the config folder, as the cache.
    """
    if config == CONFIG:
        return CACHE_MOUNT
    digest = hashlib.sha256(str(config).encode()).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"run-{digest}"


def paths_variable(paths: AppPaths) -> str:
    """The program's paths for the children, as JSON."""
    return json.dumps(
        {
            "program": str(paths.program),
            "config": str(paths.config),
            "secrets": str(paths.secrets),
            "data": str(paths.data),
        }
    )
