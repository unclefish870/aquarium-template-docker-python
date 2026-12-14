"""The check after a restore: do the files of /data match the restored records (BAK-08)?"""

from collections.abc import Collection, Iterator
from pathlib import Path

from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.application.ports.fingerprint_store import FingerprintStore
from app.modules.example.domain.file_check import RECORD_EXAMPLES, FilesAgainstRecords
from app.modules.example.domain.file_entry import FileMissingError


class CheckAfterRestore:
    """Compares the recorded files with /data quickly, by whether each is there and its size.

    The module's records are restored with the program's database, while /data is backed up on
    its own: after a restore, a file that came in later is unrecorded, and one the backup records
    may be gone or another one. Reading every file whole would take hours for much data; the
    report names `check file`, which reads one and compares its SHA-256.

    Args:
        store: Read access to the files.
        fingerprints: The recorded checksums, as restored.
        folder: Where the files come in, /data/files.
        ignored: Files of the program's own in the folder, such as its marker file, never
            unrecorded.
    """

    name = "example"

    def __init__(
        self,
        store: FileStore,
        fingerprints: FingerprintStore,
        folder: Path,
        ignored: Collection[Path] = (),
    ) -> None:
        self._store = store
        self._fingerprints = fingerprints
        self._folder = folder
        self._ignored = frozenset(str(path) for path in ignored)

    def __call__(self) -> FilesAgainstRecords:
        """What does not match; nothing is changed."""
        checked = missing = changed = 0
        examples: list[str] = []
        known = set(self._ignored)
        for fingerprint in self._fingerprints.recorded():
            checked += 1
            known.add(fingerprint.path)
            try:
                entry = self._store.entry(Path(fingerprint.path))
            except FileMissingError:
                missing += 1
                _note(examples, fingerprint.path)
                continue
            if entry.folder or entry.size != fingerprint.size:
                changed += 1
                _note(examples, fingerprint.path)
        unrecorded = 0
        for path in self._files():
            if str(path) not in known:
                unrecorded += 1
                _note(examples, str(path))
        return FilesAgainstRecords(checked, missing, changed, unrecorded, tuple(examples))

    def _files(self) -> Iterator[Path]:
        """The files of the folder the records belong to; none when it is not there."""
        try:
            yield from self._store.files_below(self._folder)
        except FileMissingError:
            return


def _note(examples: list[str], path: str) -> None:
    if len(examples) < RECORD_EXAMPLES:
        examples.append(path)
