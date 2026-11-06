"""All program paths in one object (ARC-12); user paths checked against allowed roots (SEC-03)."""

import hashlib
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from app.kernel.errors import PathNotAllowedError
from app.kernel.settings import ExternalPath


@dataclass(frozen=True, slots=True)
class AppPaths:
    """The fixed program paths and the configured folders of working data (CTR-13).

    Attributes:
        program: The program, read-only in the image.
        data: The volume for program data (DAT-05).
        storage: The storage the user provides (CTR-13): a local named volume or a NAS share, with
            the backups in `backups/` and the folders of `storage.folders`.
        secrets: Docker secrets (SEC-05).
        external: Further folders of working data by name, from YAML.
    """

    program: Path
    data: Path
    storage: Path
    secrets: Path
    external: Mapping[str, ExternalPath] = field(
        default_factory=dict[str, ExternalPath], hash=False
    )

    @classmethod
    def container(cls) -> AppPaths:
        """Returns the paths inside the container, without external folders."""
        return cls(Path("/app"), Path("/data"), Path("/storage"), Path("/run/secrets"))

    def with_external(self, external: Mapping[str, ExternalPath]) -> AppPaths:
        """Returns a copy with the configured folders of processed data."""
        return replace(self, external=external)

    @property
    def backups(self) -> Path:
        """Every backup of the program, the one fixed folder of the storage (BAK-05)."""
        return self.storage / "backups"

    @property
    def storage_record(self) -> Path:
        """The identity of the storage this data belongs to, so another one is noticed (CTR-13)."""
        return self.data / "storage.id"

    @property
    def program_version(self) -> Path:
        """The version that last started on this data; another one means an update (DAT-04)."""
        return self.data / "program.version"

    @property
    def update(self) -> Path:
        """The copies of the databases while an update migrates them (DAT-04)."""
        return self.data / "update"

    @property
    def config(self) -> Path:
        """The shipped configuration (YAML, JSON and the settings definition)."""
        return self.program / "config"

    @property
    def settings_definition(self) -> Path:
        """The settings users change (FMT-07); their values are in the program database."""
        return self.config / "settings" / "settings.xml"

    @property
    def settings_schema(self) -> Path:
        """The schema of the settings definition and of exported settings (FMT-07)."""
        return self.config / "settings" / "settings.xsd"

    @property
    def logs(self) -> Path:
        """The optional log files (LOG-08)."""
        return self.data / "logs"

    @property
    def locks(self) -> Path:
        """Lock files that tell processes sharing the volume apart, for example a running job."""
        return self.data / "locks"

    @property
    def instance_lock(self) -> Path:
        """Held by `serve` as long as it runs: one instance per data volume (CTR-15)."""
        return self.data / ".instance.lock"

    @property
    def development(self) -> bool:
        """The program runs from a Git checkout (the dev container), not from the image."""
        return (self.program / ".git").exists()

    @property
    def program_db(self) -> Path:
        """The program database (DAT-03)."""
        return self.data / "program.sqlite"

    @property
    def file_cache(self) -> Path:
        """The file cache: what is expensive to compute and cheap to keep (DAT-18)."""
        return self.data / "cache"

    @property
    def shared_cache(self) -> Path:
        """The cache every process of the container shares, in memory under `/tmp` (DAT-18)."""
        return shared_cache_for(self.data)

    @property
    def dumps(self) -> Path:
        """The CSV dumps of the databases (DAT-06)."""
        return self.data / "dumps"

    # aquarium:begin block reference-db
    @property
    def reference_db(self) -> Path:
        """The reference database, built from the seeds and read-only at runtime (DAT-09)."""
        return self.program / "data" / "reference.sqlite"

    @property
    def seed(self) -> Path:
        """The reference data as CSV, and TinyDB seeds (DAT-09)."""
        return self.program / "data" / "seed"

    # aquarium:end block reference-db
    # aquarium:begin block tinydb
    @property
    def program_documents(self) -> Path:
        """The program's document-like information (DAT-07)."""
        return self.data / "program.tinydb"

    @property
    def reference_documents(self) -> Path:
        """The shipped schemaless documents, read-only and used as they are (DAT-03)."""
        return self.program / "data" / "seed" / "reference.tinydb"

    # aquarium:end block tinydb
    @property
    def web(self) -> Path:
        """The generated secret key (SEC-08)."""
        return self.data / "web"

    def allowed_roots(self, *, writable: bool) -> tuple[Path, ...]:
        """Returns the roots user paths may lie in (SEC-03).

        Args:
            writable: Only roots the program may write working data to: `/storage` and the
                external folders not marked read-only. Working data never goes to `/data` or
                the backups (DAT-01); `resolve_allowed` refuses those.
        """
        external = (e.path for e in self.external.values() if not (writable and e.read_only))
        if writable:
            return (self.storage, *external)
        return (self.data, self.storage, *external)

    def resolve_allowed(self, path: Path, *, writable: bool = False) -> Path:
        """Resolves a user-supplied path and checks it against the allowed roots.

        Args:
            path: The path as the user gave it; relative paths are rejected.
            writable: The caller wants to write there.

        Returns:
            The resolved path, symbolic links followed.

        Raises:
            PathNotAllowedError: The path is relative or lies outside every allowed root.
        """
        if not path.is_absolute():
            raise PathNotAllowedError("path_not_allowed", path=str(path))
        resolved = path.resolve()
        if not _inside_any(resolved, self.allowed_roots(writable=writable)):
            raise PathNotAllowedError("path_not_allowed", path=str(path))
        if writable and _inside_any(resolved, (self.backups,)):
            raise PathNotAllowedError("path_not_allowed", path=str(path))
        return resolved


def _inside_any(path: Path, roots: Iterable[Path]) -> bool:
    return any(path.is_relative_to(root.resolve()) for root in roots)


def shared_cache_for(data: Path) -> Path:
    """The shared cache of a data folder: in `/tmp` (`TMPDIR`), named after the folder.

    Two programs, or two tests, with different data never share a cache; in the container the
    data is always `/data`.
    """
    digest = hashlib.sha256(str(data).encode()).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"cache-{digest}.sqlite"
