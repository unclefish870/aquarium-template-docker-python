"""Use case `archive file`: the reference for work a person approves first (DAT-10).

The command is marked `approval` in the catalog and runs as a job. The first time it gets no
approval: it checks what it can, changes nothing, and asks its question by raising
`ApprovalNeededError`. The job then waits, without a process, until somebody answers with
`approve job` or `reject job`, or the time of the question is over. Approved, the use case runs
again from its start and checks everything again, since the file may have changed meanwhile.
"""

from dataclasses import replace
from pathlib import Path

from app.kernel.approval import Approval, ApprovalNeededError
from app.kernel.errors import PathNotAllowedError
from app.kernel.files import FileExistsAlreadyError
from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.application.ports.fingerprint_store import FingerprintStore
from app.modules.example.domain.file_entry import FileArchived, FileMissingError


class MoveFileToArchive:
    """Moves a file of one folder into its archive, once a person typed the file's name.

    Args:
        store: Access to the files.
        fingerprints: The recorded checksums, which follow the file (BAK-08).
        folder: The folder whose files may go into the archive, such as `/data/files`.
        archive: The archive, a folder below it.
    """

    def __init__(
        self, store: FileStore, fingerprints: FingerprintStore, folder: Path, archive: Path
    ) -> None:
        self._store = store
        self._fingerprints = fingerprints
        self._folder = folder
        self._archive = archive

    def __call__(
        self, path: Path | str, *, approval: Approval | None = None, dry_run: bool = False
    ) -> FileArchived:
        """Runs `archive file <path>`.

        Args:
            path: The file; a job's arguments come as text.
            approval: A person's approval, `None` until there is one.
            dry_run: Check only; it asks nobody.

        Raises:
            PathNotAllowedError: The file is not directly in the folder.
            FileMissingError: Nothing exists at the path, or it is a folder.
            FileExistsAlreadyError: The archive has a file of that name already.
            ApprovalNeededError: A person has to approve it; also when they typed another name.
        """
        entry = self._store.entry(Path(path))
        if entry.path.parent != self._folder:
            raise PathNotAllowedError("path_not_allowed", path=str(path))
        if entry.folder:
            raise FileMissingError("file_missing", path=str(path))
        target = self._archive / entry.path.name
        report = FileArchived(entry.path, target, entry.size)
        if self._exists(target):
            raise FileExistsAlreadyError("file_exists", path=str(target))
        if dry_run:
            return report
        if approval is None or approval.input != entry.path.name:
            raise ApprovalNeededError("archive_file", needs_input=True, file=entry.path.name)
        self._store.move(entry.path, target)
        self._fingerprints.move(str(entry.path), str(target))
        return replace(report, changed=True)

    def _exists(self, path: Path) -> bool:
        try:
            self._store.entry(path)
        except FileMissingError:
            return False
        return True
