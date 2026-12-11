"""WebDAV behind the file gateway: the one module that knows webdav4 (DAT-01, UI-20, STK-06).

webdav4 is the fsspec backend; it speaks through classic `httpx`,
whose client gets the transport of the one way (`outgoing_httpx.routed_client`): every request
of the area passes the checks of `outgoing` (only the connection's host, its time limits, the
certificate, the secret in its header and masked, transfers above 10 MiB only in jobs and the CLI,
tries again only what does no harm twice). webdav4's own tries are switched off, so that a request
is never tried twice over.

What the port needs beyond fsspec comes from webdav4's client of the same file system: `MOVE`
with `Overwrite: T` replaces in one step of the server, with `Overwrite: F` never (the server
answers 412). WebDAV has no links. A server does not have to tell its free space, and the
modification time of a file is the server's: a remote WebDAV area has neither (`CAPABILITIES`).
"""

import posixpath
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from typing import Any, BinaryIO

from webdav4.client import (  # type: ignore[import-untyped]  # webdav4 ships no types
    Client,
    ResourceAlreadyExists,
    ResourceNotFound,
)
from webdav4.fsspec import WebdavFileSystem  # type: ignore[import-untyped]  # webdav4 ships no types

from app.platform.gateways.file_gateway.remote import RemoteEntry, remote_capabilities
from app.platform.outgoing import Outgoing
from app.platform.outgoing_httpx import routed_client

# Any (QUA-02): webdav4's entries are untyped dictionaries.

CAPABILITIES = remote_capabilities(range_reads=True, free_space=False, set_times=False)
_CHUNK = 1024 * 1024


class WebdavStore:
    """A folder of a WebDAV server, for a remote area (`remote.RemoteStore`).

    Args:
        caller: The one way to the connection, `caller_of(reach)`.
        base_url: The connection's address.
        folder: The area's folder below it (an entry's `folder`).
    """

    def __init__(self, caller: Outgoing, base_url: str, folder: str = "") -> None:
        base = base_url if base_url.endswith("/") else f"{base_url}/"
        http = routed_client(caller, base_url=base)
        self._client = Client(base, http_client=http, retry=False, chunk_size=_CHUNK)
        self._fs = WebdavFileSystem(base, client=self._client, skip_instance_cache=True)
        self._root = folder.strip("/")

    def entries(self, folder: str) -> list[RemoteEntry]:
        """The files and folders directly inside a folder."""
        found: list[dict[str, Any]] = self._fs.ls(self._path(folder), detail=True)
        if not found and not self._fs.isdir(self._path(folder)):
            raise NotADirectoryError(folder)
        return [_entry(item) for item in found]

    def entry(self, path: str) -> RemoteEntry | None:
        """One file or folder; `None` while it is missing."""
        try:
            found: dict[str, Any] = self._fs.info(self._path(path))
        except FileNotFoundError, NotADirectoryError:
            return None
        return _entry(found)

    def open(self, path: str, start: int) -> BinaryIO:
        """A file opened for reading at `start`; a range request skips what lies before.

        A server without ranges sends the file from its start, and what lies before is read and
        dropped piece by piece.
        """
        opened: BinaryIO = self._fs.open(self._path(path), "rb", block_size=_CHUNK)
        try:
            opened.seek(start)
        except ValueError:  # webdav4: "server does not support ranges"
            left = start
            while left > 0 and (piece := opened.read(min(left, _CHUNK))):
                left -= len(piece)
        return opened

    def upload(self, path: str, pieces: Iterable[bytes], size: int) -> None:
        """Writes a part file with one `PUT`, piece by piece; chunked where the size is unknown."""
        self._client.upload_fileobj(
            _Pieces(iter(pieces)), self._path(path), overwrite=True, size=size or None
        )

    def rename(self, source: str, target: str, *, replace: bool) -> None:
        """`MOVE` in one step of the server; without `replace` an existing target stays."""
        try:
            self._client.move(self._path(source), self._path(target), overwrite=replace)
        except ResourceAlreadyExists as error:
            raise FileExistsError(target) from error
        except ResourceNotFound as error:
            raise FileNotFoundError(source) from error

    def make_folder(self, path: str) -> None:
        """`MKCOL` for one folder."""
        try:
            self._client.mkdir(self._path(path))
        except ResourceAlreadyExists as error:
            raise FileExistsError(path) from error

    def remove(self, path: str) -> None:
        """`DELETE` of one file."""
        try:
            self._client.remove(self._path(path))
        except ResourceNotFound as error:
            raise FileNotFoundError(path) from error

    def free_bytes(self) -> int:
        """Never asked: a WebDAV area does not tell its free space (`CAPABILITIES`)."""
        raise NotImplementedError

    def set_modified(self, path: str, when: datetime) -> None:
        """Never asked: a WebDAV area keeps the server's time (`CAPABILITIES`)."""
        raise NotImplementedError

    def _path(self, path: str) -> str:
        inner = posixpath.normpath(path)
        return posixpath.join(self._root, inner) if inner != "." else self._root


class _Pieces:
    """The pieces of a write as a file object, which webdav4 reads in chunks."""

    def __init__(self, pieces: Iterator[bytes]) -> None:
        self._pieces = pieces
        self._rest = b""

    def read(self, size: int = -1) -> bytes:
        while size < 0 or len(self._rest) < size:
            piece = next(self._pieces, None)
            if piece is None:
                break
            self._rest += piece
        if size < 0:
            data, self._rest = self._rest, b""
        else:
            data, self._rest = self._rest[:size], self._rest[size:]
        return data


def _entry(item: dict[str, Any]) -> RemoteEntry:
    folder = item.get("type") == "directory"
    modified = item.get("modified")
    when = modified if isinstance(modified, datetime) else datetime.fromtimestamp(0, tz=UTC)
    return RemoteEntry(
        name=posixpath.basename(str(item.get("name", "")).rstrip("/")),
        folder=folder,
        size=0 if folder else int(item.get("size") or 0),
        modified=when.astimezone(),
    )
