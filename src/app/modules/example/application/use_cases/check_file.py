"""Use case `check file`: is a file still the original that came in (BAK-08)?"""

from pathlib import Path

from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.application.ports.fingerprint_store import FingerprintStore
from app.modules.example.domain.file_check import FileCheck, judge, sha256_of
from app.modules.example.domain.file_entry import FileMissingError


class CheckFile:
    """Reads a file and compares its SHA-256 with the one recorded when it came in.

    Args:
        store: Read access to the files.
        fingerprints: The recorded checksums.
    """

    def __init__(self, store: FileStore, fingerprints: FingerprintStore) -> None:
        self._store = store
        self._fingerprints = fingerprints

    def __call__(self, path: Path | str) -> FileCheck:
        """Returns what the check found; it changes nothing.

        It runs as a job (DAT-10): reading a large file whole can take longer than a request.
        A job's arguments come as text, so the path may be one.

        Raises:
            PathNotAllowedError: The path lies outside the allowed roots.
            FileMissingError: Nothing exists at the path, or it is a folder.
        """
        path = Path(path)
        entry = self._store.entry(path)
        if entry.folder:
            raise FileMissingError("file_missing", path=str(path))
        with self._store.reading(entry.path, 0) as source:
            digest = sha256_of(source)
        return judge(entry.path, digest, self._fingerprints.get(str(entry.path)))
