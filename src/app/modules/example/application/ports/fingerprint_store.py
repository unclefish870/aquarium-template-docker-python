"""Port to the recorded checksums of the files that came in: a table in the program database."""

from collections.abc import Collection, Iterator
from typing import Protocol

from app.modules.example.domain.file_check import FileFingerprint


class FingerprintStore(Protocol):
    """The SHA-256 of every file that came in; every method is one transaction (DAT-11)."""

    def get(self, path: str) -> FileFingerprint | None:
        """What was recorded for a file, `None` if nothing was."""
        ...

    def put(self, fingerprint: FileFingerprint) -> None:
        """Records a file, replacing what was recorded for the same path before.

        Only a file that was just written is put: an older record of the same path belonged to a
        file that is gone.
        """
        ...

    def move(self, path: str, to: str) -> None:
        """Lets a record follow its file to a new path, replacing a record there.

        Without a record of the path it does nothing.
        """
        ...

    def recorded(self) -> Iterator[FileFingerprint]:
        """Every recorded file, sorted by path and a few at a time (DAT-08).

        The check after a restore reads them (BAK-08).
        """
        ...

    def known(self, paths: Collection[str]) -> frozenset[str]:
        """Which of these paths are recorded, a few at a time from the caller (DAT-08).

        The check after a restore asks it for the files it finds on /data (BAK-08).
        """
        ...
