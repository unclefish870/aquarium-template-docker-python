"""Adapter: settings documents of administrators in /data/exports (FMT-07), as JSON.

Only file names in the folder are accepted, never paths. A document is written whole on /config
first and then delivered to /data/exports through the file gateway (the outbox, DAT-01); while /data
cannot be reached it waits and the worker delivers it later, and it is read from /config
meanwhile. What a document holds is checked by the use cases (settings_document.py).
"""

import json
import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from datetime import datetime
from pathlib import Path, PurePath
from typing import BinaryIO

from app.kernel.errors import AdapterError, InvocationError, NotFoundError
from app.kernel.files import FileExistsAlreadyError, FileMissingError
from app.modules.system.domain.settings_document import MAX_BYTES
from app.platform.files import parse_json
from app.platform.outbox import Outbox

type Reader = Callable[[int, int | None], AbstractContextManager[BinaryIO]]
"""Opens a document at a position; the caller reads up to the end given (exclusive)."""


class JsonText:
    """A settings document as the text of JSON (FMT-12: read through the loader module)."""

    @staticmethod
    def dumps(document: Mapping[str, object]) -> bytes:
        """The document as UTF-8 JSON, indented for people, ending in a newline."""
        return json.dumps(document, ensure_ascii=False, indent=2).encode() + b"\n"

    @staticmethod
    def loads(content: bytes) -> object:
        """The parsed document; a byte order mark in front is fine.

        Raises:
            ValueError: It is no UTF-8 JSON.
        """
        return parse_json(content.decode("utf-8-sig"))


class JsonSettingsDocuments:
    """Settings documents in one folder.

    Args:
        outbox: The outbox of the exports, with `/data/exports` as its target.
        folder: The target's path, as messages show it, `/data/exports`.
    """

    def __init__(self, outbox: Outbox, folder: Path) -> None:
        self._outbox = outbox
        self._area = outbox.target
        self._folder = folder

    def path(self, name: str) -> Path:
        """The file of a document.

        Raises:
            InvocationError: The name is no plain file name ending in `.json`.
        """
        if PurePath(name).name != name or not name.endswith(".json") or name.startswith("."):
            raise InvocationError("settings_document_name", name=name)
        return self._folder / name

    def exists(self, name: str) -> bool:
        """Whether a document of the name is there, or waits on /config to get there."""
        if self._outbox.local(name) is not None:
            return True
        try:
            self._area.info(name)
        except AdapterError, FileMissingError:
            return False
        return True

    def write(self, name: str, content: bytes) -> bool:
        """Writes a document; an existing one is never replaced.

        Returns:
            Whether it was delivered to /data/exports; `False` while it waits in the outbox.

        Raises:
            FileExistsAlreadyError: A document of the name exists.
            AdapterError: It cannot be written.
        """
        path = self.path(name)
        if self.exists(name):
            raise FileExistsAlreadyError("settings_document_exists", file=str(path))
        try:
            with self._outbox.writing(name, size=len(content)) as file:
                file.write(content)
        except FileExistsError as error:
            raise FileExistsAlreadyError("settings_document_exists", file=str(path)) from error
        except (AdapterError, OSError) as error:
            raise AdapterError("settings_document_unwritable", file=str(path)) from error
        return self._outbox.deliver(name)  # waits for the next round while /data is away

    def read(self, name: str) -> bytes:
        """Reads a document, at most one byte more than the largest one taken.

        Raises:
            NotFoundError: There is no such document.
        """
        self.path(name)
        try:
            with self._area.read(name) as file:
                return file.read(MAX_BYTES + 1)
        except (AdapterError, FileMissingError) as error:
            local = self._outbox.local(name)  # it waits for /data, or /data is away
            if local is None:
                raise NotFoundError("settings_document_unknown", name=name) from error
            with local.open("rb") as file:
                return file.read(MAX_BYTES + 1)

    def download(self, name: str) -> tuple[int, datetime, Reader]:
        """A document to send: its size, when it changed, and how to read it from a position.

        Raises:
            NotFoundError: There is no such document, or the name is none of a document.
        """
        try:
            self.path(name)
        except InvocationError as error:
            raise NotFoundError("settings_document_unknown", name=name) from error
        try:
            info = self._area.info(name)
        except AdapterError, FileMissingError:
            local = self._outbox.local(name)  # it waits for /data, or /data is away
            if local is None:
                raise NotFoundError("settings_document_unknown", name=name) from None
            status = local.stat()
            modified = datetime.fromtimestamp(status.st_mtime).astimezone()
            return status.st_size, modified, lambda start, _end: _opened_at(local, start)
        if info.folder:
            raise NotFoundError("settings_document_unknown", name=name)
        area = self._area
        return info.size, info.modified, lambda start, end: area.read(name, start=start, end=end)


@contextmanager
def _opened_at(path: Path, start: int) -> Iterator[BinaryIO]:
    """A local document opened at `start`, never through a symbolic link."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as file:
        file.seek(start)
        yield file
