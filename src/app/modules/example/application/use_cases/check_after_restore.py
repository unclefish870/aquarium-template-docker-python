"""The check after a restore: do the files of /data match the restored records (BAK-08)?"""

import time
from collections.abc import Callable, Collection, Iterator
from itertools import batched
from pathlib import Path

from app.kernel.errors import PathNotAllowedError
from app.modules.example.application.ports.file_store import FileStore
from app.modules.example.application.ports.fingerprint_store import FingerprintStore
from app.modules.example.domain.file_check import RECORD_EXAMPLES, FilesAgainstRecords
from app.modules.example.domain.file_entry import FileMissingError

# How many files on /data the check asks the records about at once.
GROUP = 500


class CheckAfterRestore:
    """Compares the recorded files with /data quickly, by whether each is there and its size.

    The module's records are restored with the program's database, while /data is backed up on
    its own: after a restore, a file that came in later is unrecorded, and one the backup records
    may be gone or another one. Reading every file whole would take hours for much data; the
    report names `check file`, which reads one and compares its SHA-256. The records and the files
    are both walked a few at a time, never collected (DAT-08): for the files on /data the records
    are asked in groups of `GROUP` paths which of them they know.

    Args:
        store: Read access to the files.
        fingerprints: The recorded checksums, as restored.
        folder: Where the files come in, /data/files.
        ignored: Files of the program's own in the folder, such as its marker file, never
            unrecorded.
        clock: Seconds that only go forward, the clock of the time the check has.
    """

    name = "example"

    def __init__(
        self,
        store: FileStore,
        fingerprints: FingerprintStore,
        folder: Path,
        ignored: Collection[Path] = (),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._store = store
        self._fingerprints = fingerprints
        self._folder = folder
        self._ignored = frozenset(str(path) for path in ignored)
        self._clock = clock

    def __call__(self, until: float = float("inf")) -> FilesAgainstRecords:
        """What does not match; nothing is changed.

        Args:
            until: When the time of the checks is up, in seconds of `clock`.

        Raises:
            TimeoutError: The time was up before every file was compared.
        """
        self._in_time(until)
        checked = missing = changed = 0
        examples: list[str] = []
        for fingerprint in self._fingerprints.recorded():
            self._in_time(until)
            checked += 1
            try:
                entry = self._store.entry(Path(fingerprint.path))
            except FileMissingError, PathNotAllowedError:  # gone, or in no area any more
                missing += 1
                _note(examples, fingerprint.path)
                continue
            if entry.folder or entry.size != fingerprint.size:
                changed += 1
                _note(examples, fingerprint.path)
        unrecorded = 0
        for group in batched(self._paths(until), GROUP, strict=False):
            known = self._fingerprints.known(group)
            for path in group:
                if path not in known and path not in self._ignored:
                    unrecorded += 1
                    _note(examples, path)
        return FilesAgainstRecords(checked, missing, changed, unrecorded, tuple(examples))

    def _in_time(self, until: float) -> None:
        if self._clock() > until:
            raise TimeoutError("the time of the checks after the restore is up")

    def _paths(self, until: float) -> Iterator[str]:
        """The files of the folder as text, each one only while the time is not up."""
        for path in self._files():
            self._in_time(until)
            yield str(path)

    def _files(self) -> Iterator[Path]:
        """The files of the folder the records belong to; none when it is not there."""
        try:
            yield from self._store.files_below(self._folder)
        except FileMissingError:
            return


def _note(examples: list[str], path: str) -> None:
    if len(examples) < RECORD_EXAMPLES:
        examples.append(path)
