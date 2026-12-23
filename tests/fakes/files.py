"""Fake file store of the example module (QUA-09); the contract tests keep it honest."""

import hashlib
import io
import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import BinaryIO

from app.kernel.errors import PathNotAllowedError
from app.kernel.files import FileExistsAlreadyError, LocalFile
from app.modules.example import FileEntry, FileMissingError, SavedFile


class InMemoryFileStore:
    """Files and folders held in memory, below the given roots.

    Args:
        roots: The allowed roots (SEC-03).
        entries: The files and folders; parent folders must be listed too.
    """

    def __init__(self, roots: Iterable[Path], entries: Iterable[FileEntry]) -> None:
        self._roots = tuple(roots)
        self._entries = {entry.path: entry for entry in entries}
        self.texts: dict[Path, str] = {}
        self.contents: dict[Path, bytes] = {}

    def entry(self, path: Path) -> FileEntry:
        resolved = self._resolve(path)
        if resolved not in self._entries:
            raise FileMissingError("file_missing", path=str(path))
        return self._entries[resolved]

    def children(self, folder: Path) -> list[FileEntry]:
        resolved = self._resolve(folder)
        if resolved not in self._entries or not self._entries[resolved].folder:
            raise FileMissingError("folder_missing", path=str(folder))
        return [entry for path, entry in self._entries.items() if path.parent == resolved]

    def files_below(self, folder: Path) -> Iterator[Path]:
        resolved = self._resolve(folder)
        if resolved not in self._entries or not self._entries[resolved].folder:
            raise FileMissingError("folder_missing", path=str(folder))
        for path in sorted(self._entries):
            if path.is_relative_to(resolved) and not self._entries[path].folder:
                yield path

    def read_text(self, path: Path) -> str | None:
        return self.texts.get(self._resolve(path))

    def write_text(self, path: Path, text: str) -> None:
        resolved = self._resolve(path)
        self.texts[resolved] = text
        template = next(iter(self._entries.values()))
        self._entries[resolved] = replace(
            template, path=resolved, size=len(text.encode()), folder=False
        )

    def save(self, path: Path, content: BinaryIO, size: int) -> SavedFile:  # noqa: ARG002 - the port's signature
        resolved = self._resolve(path)
        if resolved in self._entries:
            raise FileExistsAlreadyError("file_exists", path=str(path))
        data = content.read()
        self.contents[resolved] = data
        template = next(iter(self._entries.values()))
        entry = replace(template, path=resolved, size=len(data), folder=False)
        self._entries[resolved] = entry
        return SavedFile(entry, hashlib.sha256(data).hexdigest())

    def move(self, path: Path, to: Path) -> None:
        source, target = self._resolve(path), self._resolve(to)
        entry = self.entry(source)
        if entry.folder:
            raise FileMissingError("file_missing", path=str(path))
        if target in self._entries:
            raise FileExistsAlreadyError("file_exists", path=str(to))
        self._entries[target] = replace(entry, path=target)
        del self._entries[source]
        if source in self.contents:
            self.contents[target] = self.contents.pop(source)

    @contextmanager
    def reading(self, path: Path, start: int) -> Iterator[BinaryIO]:
        entry = self.entry(path)
        if entry.folder:
            raise FileMissingError("file_missing", path=str(path))
        stream = io.BytesIO(self.contents.get(entry.path, b"\0" * entry.size))
        stream.seek(start)
        yield stream

    @contextmanager
    def for_tool(self, path: Path) -> Iterator[LocalFile]:
        entry = self.entry(path)
        if entry.folder:
            raise FileMissingError("file_missing", path=str(path))
        yield LocalFile(entry.path)

    def _resolve(self, path: Path) -> Path:
        """Resolves `..` lexically; the fake has no symbolic links."""
        if not path.is_absolute():
            raise PathNotAllowedError("path_not_allowed", path=str(path))
        resolved = Path(os.path.normpath(path))
        if not any(resolved.is_relative_to(root) for root in self._roots):
            raise PathNotAllowedError("path_not_allowed", path=str(path))
        return resolved
