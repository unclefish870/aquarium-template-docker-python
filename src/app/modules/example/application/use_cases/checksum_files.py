"""Task `checksum`: a checksum file next to every file below a folder (the example job).

It is the reference for a job's task (DAT-10, ARC-08): items listed one at a time, each processed
atomically and idempotently, an external program through a port (SEC-02), and data protection
before a change (DAT-12). The exclusions (`new exclusion`) leave files out, and so do the
module's settings `example.skip_hidden` and `example.extensions`, read anew for every run (FMT-07).
`run checksum` starts it; wiring.py wires it into the jobs module.
"""

import os
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path, PurePosixPath
from typing import Literal, Protocol

from app.modules.example.application.ports.change_guard import ChangeGuard
from app.modules.example.application.ports.checksummer import Checksummer
from app.modules.example.application.ports.exclusion_store import ExclusionStore
from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.application.settings import ExampleSettings
from app.modules.example.domain.checksum import checksum_line, is_sidecar, sidecar_of
from app.modules.example.domain.exclusion import excluded


class JobContext(Protocol):
    """What the jobs module hands to every item; matched by shape, without importing it."""

    @property
    def job(self) -> int | None:
        """The job; `None` in a dry run."""
        ...

    @property
    def arguments(self) -> Mapping[str, object]:
        """The arguments of `run checksum`."""
        ...

    @property
    def dry_run(self) -> bool:
        """Tell what would happen, change nothing."""
        ...


class ChecksumFiles:
    """Writes `<file>.sha256` for every file below a folder; an up-to-date one is skipped.

    An outdated checksum file is kept by the data protection before it is replaced, so that
    `undo job` restores it.

    Args:
        store: The files.
        checksummer: Computes the checksums.
        guard: The data protection.
        exclusions: The patterns of the files left out.
        settings: The module's settings as they apply now.
    """

    name = "checksum"

    def __init__(
        self,
        store: FileStore,
        checksummer: Checksummer,
        guard: ChangeGuard,
        exclusions: ExclusionStore,
        settings: Callable[[], ExampleSettings],
    ) -> None:
        self._store = store
        self._checksummer = checksummer
        self._guard = guard
        self._exclusions = exclusions
        self._settings = settings

    def items(self, arguments: Mapping[str, object]) -> Iterator[str]:
        """Lists the files below `folder` that a run includes.

        Left out are checksum files, excluded files and what the module's settings leave out.

        Raises:
            PathNotAllowedError: The folder lies outside the allowed roots.
            FileMissingError: The folder does not exist.
        """
        folder = Path(os.path.normpath(str(arguments["folder"])))
        patterns = self._exclusions.patterns()
        settings = self._settings()
        for path in self._store.files_below(folder):
            relative = PurePosixPath(path.relative_to(folder))
            if is_sidecar(path) or excluded(relative, patterns):
                continue
            if settings.includes(relative):
                yield str(path)

    def process(self, item: str, context: JobContext) -> Literal["done", "skipped"]:
        """Writes the checksum file of one file, unless it is up to date.

        Raises:
            ToolExecutionError: The checksum could not be computed.
            PathNotAllowedError: The folder is mounted read-only.
        """
        path = Path(item)
        with self._store.for_tool(path) as file:  # a local copy when the file is remote
            line = checksum_line(self._checksummer.digest(file), path.name)
        sidecar = sidecar_of(path)
        if self._store.read_text(sidecar) == line:
            return "skipped"
        if context.dry_run:
            return "done"
        if context.job is not None:
            self._guard.before_change(sidecar, job=context.job)
        self._store.write_text(sidecar, line)
        if context.job is not None:
            self._guard.after_change(sidecar, job=context.job)
        return "done"
