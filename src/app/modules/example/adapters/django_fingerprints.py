"""Adapter: the recorded checksums of the files that came in, in the program database (DAT-03).

A table of a program app next to the exclusions: one row per file, written with one statement
that runs again whole after a conflict (DAT-11).
"""

from typing import Any

from app.modules.example.domain.file_check import FileFingerprint
from app.platform.orm import retrying, translated
from app.platform.routers import PROGRAM

# Django is imported inside the functions, once it is set up in this process.
# ruff: noqa: PLC0415


class DjangoFingerprintStore:
    """Fingerprints in the table `file_fingerprint`."""

    def get(self, path: str) -> FileFingerprint | None:
        """What was recorded for a file, `None` if nothing was."""
        with translated(PROGRAM):
            row = _rows().filter(path=path).first()
        return None if row is None else _fingerprint(row)

    def put(self, fingerprint: FileFingerprint) -> None:
        """Records a file, replacing what was recorded for the same path before."""
        from app.modules.example.adapters.models import RecordedFile

        row = RecordedFile(
            path=fingerprint.path,
            sha256=fingerprint.sha256,
            size=fingerprint.size,
            recorded=fingerprint.recorded,
        )
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                RecordedFile.objects.bulk_create(
                    [row],
                    update_conflicts=True,
                    unique_fields=["path"],
                    update_fields=["sha256", "size", "recorded"],
                )


def _rows() -> Any:  # Any (QUA-02): Django's manager, known once Django is set up
    from app.modules.example.adapters.models import RecordedFile

    return RecordedFile.objects


def _fingerprint(row: Any) -> FileFingerprint:  # Any (QUA-02): Django's model
    return FileFingerprint(row.path, row.sha256, row.size, row.recorded)
