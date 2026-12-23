"""Fake of the example module's fingerprint store (QUA-09); the contract test keeps it honest."""

from collections.abc import Collection, Iterator
from dataclasses import replace

from app.modules.example import FileFingerprint


class InMemoryFingerprintStore:
    """The recorded checksums in memory, by path."""

    def __init__(self) -> None:
        self._fingerprints: dict[str, FileFingerprint] = {}

    def get(self, path: str) -> FileFingerprint | None:
        return self._fingerprints.get(path)

    def put(self, fingerprint: FileFingerprint) -> None:
        self._fingerprints[fingerprint.path] = fingerprint

    def move(self, path: str, to: str) -> None:
        if path in self._fingerprints:
            self._fingerprints[to] = replace(self._fingerprints.pop(path), path=to)

    def recorded(self) -> Iterator[FileFingerprint]:
        yield from (self._fingerprints[path] for path in sorted(self._fingerprints))

    def known(self, paths: Collection[str]) -> frozenset[str]:
        return frozenset(path for path in paths if path in self._fingerprints)
