"""Adapter: the recorded checksums of the files that came in, in the program database (DAT-03).

A table of a program app next to the exclusions: one row per file, written with one statement
that runs again whole after a conflict (DAT-11).
"""

from collections.abc import Collection, Iterator
from typing import Any

from app.modules.example.domain.file_check import FileFingerprint
from app.platform.orm import retrying, translated
from app.platform.routers import PROGRAM

# How many rows `recorded` reads at a time.
_CHUNK = 500

# Django is imported inside the functions, once it is set up in this process.
# ruff: noqa: PLC0415


class DjangoFingerprintStore:
    """Fingerprints in the table `file_fingerprint`."""

    def get(self, path: str) -> FileFingerprint | None:
        """What was recorded for a file, `None` if nothing was."""
        with translated(PROGRAM):
            row = _rows().filter(path=path).first()
        return None if row is None else _fingerprint(row)

    def recorded(self) -> Iterator[FileFingerprint]:
        """Every recorded file, sorted by path, read `_CHUNK` rows at a time (DAT-08).

        Each chunk is one query after the last path: no cursor stays open while the caller works
        on the rows.
        """
        after = ""
        while True:
            with translated(PROGRAM):
                chunk = tuple(
                    map(_fingerprint, _rows().filter(path__gt=after).order_by("path")[:_CHUNK])
                )
            yield from chunk
            if len(chunk) < _CHUNK:
                return
            after = chunk[-1].path

    def known(self, paths: Collection[str]) -> frozenset[str]:
        """Which of these paths are recorded, in one query of at most `_CHUNK` of them each."""
        found: set[str] = set()
        ordered = sorted(paths)
        for start in range(0, len(ordered), _CHUNK):
            chunk = ordered[start : start + _CHUNK]
            with translated(PROGRAM):
                found.update(_rows().filter(path__in=chunk).values_list("path", flat=True))
        return frozenset(found)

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

    def move(self, path: str, to: str) -> None:
        """Lets a record follow its file to a new path, replacing a record there."""
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                if _rows().filter(path=path).exists():
                    _rows().filter(path=to).delete()
                    _rows().filter(path=path).update(path=to)


def _rows() -> Any:  # Any (QUA-02): Django's manager, known once Django is set up
    from app.modules.example.adapters.models import RecordedFile

    return RecordedFile.objects


def _fingerprint(row: Any) -> FileFingerprint:  # Any (QUA-02): Django's model
    return FileFingerprint(row.path, row.sha256, row.size, row.recorded)
