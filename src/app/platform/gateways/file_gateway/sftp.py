"""SFTP behind the file gateway: the one module that knows sshfs and asyncssh (DAT-01, STK-06).

SFTP is no HTTP and cannot go the one way of `outgoing`, so this
adapter keeps the boundaries of UI-20 itself (STK-06, the record in `docs/security.md`):

- **Only the connection's host.** The host is resolved first, and no address may be one
  `outgoing.refused_address` refuses (the container itself, a cloud's metadata, multicast,
  reserved); the connection then goes to the address that was checked, never to a name resolved
  again.
- **Only the pinned host key.** The server must show the host key set on the connection; there is
  no first-use trust, no `known_hosts` file, no SSH agent and no `~/.ssh/config`.
- **Limits always.** Connecting and signing in within the connection's limits, and every answer:
  a file goes in pieces, so that a slow line has the limit for each. A connection that stops
  answering is closed by its keepalive. While a thread waits for the server it counts as waiting
  outside (`waiting_board`).
- **The secret never shows.** The password or the key is registered for the log's mask (LOG-11)
  by the reader of secrets, and asyncssh's own log is kept at warnings.
- **Large transfers are jobs.** A transfer above 10 MiB in either direction in a web or MCP worker
  is refused like one of `outgoing` (`outgoing_stream_in_request`, DAT-10).

sshfs is the fsspec backend: it connects. Everything else comes from the SFTP client of the same
connection, through asyncssh's public API, because the port needs more than fsspec: the `lstat`
that never follows a link, the rename that replaces in one step (`posix-rename`) or never replaces
(plain `rename`), the free space (`statvfs`) and the modification time, each within its limit;
sshfs's own `mv` would copy and delete when a rename fails, which is never atomic, and its files
wait for an answer without a limit.

A connection that was lost (the server restarted, the line dropped, the keepalive gave up, only its
SFTP channel ended, an answer did not come) is made again at the next call, with all the checks
above.
"""

import errno
import getpass
import io
import logging
import os
import posixpath
import stat
import threading
from collections.abc import Buffer, Callable, Iterable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, BinaryIO, Literal
from urllib.parse import unquote, urlsplit

import asyncssh
from fsspec.asyn import sync  # type: ignore[import-untyped]  # fsspec ships no types
from fsspec.exceptions import FSTimeoutError  # type: ignore[import-untyped]  # as above
from sshfs import SSHFileSystem  # type: ignore[import-untyped]  # sshfs ships no types

from app.kernel.errors import DomainError
from app.platform import outgoing, waiting_board
from app.platform.gateways.file_gateway.remote import RemoteEntry, remote_capabilities

# Any (QUA-02): asyncssh's SFTP attributes and sshfs's entries are untyped.

CAPABILITIES = remote_capabilities(range_reads=True, free_space=True, set_times=True)
DEFAULT_PORT = 22
# A connection that stops answering is closed after this many seconds without an answer.
KEEPALIVE_SECONDS = 15
KEEPALIVE_MISSED = 3
_PIECE = 1024 * 1024  # what is read or written within one limit of an answer

logging.getLogger("asyncssh").setLevel(logging.WARNING)

type SftpAuth = Literal["password", "key"]


@dataclass(frozen=True, slots=True)
class SftpTarget:
    """Where an SFTP server is and how the program signs in.

    Attributes:
        name: The connection's name; in errors.
        url: `sftp://user@host:port/folder`; `/` alone is the server's root, and without any path
            it is the user's home.
        auth: `password` or `key`.
        secret: The password, or the private key in OpenSSH or PEM form.
        host_key: The server's pinned host key, as `known_hosts` writes it.
        connect_seconds: The limit of connecting and signing in.
        read_seconds: The limit of an answer.
    """

    name: str
    url: str
    auth: SftpAuth
    secret: str = field(repr=False)
    host_key: str
    connect_seconds: float = outgoing.CONNECT_SECONDS
    read_seconds: float = outgoing.READ_SECONDS


def checked_url(url: str) -> str:
    """An SFTP address after its rules: `sftp://user@host[:port][/folder]`.

    Raises:
        DomainError: It is no such address: another scheme, no host or user, a password, a
            query, a fragment or a space (`outgoing_address_invalid`, without the user and the
            password).
    """
    plain = url.strip()
    parts = outgoing.address_parts(plain)
    if (
        parts is None
        or parts.scheme != "sftp"
        or not parts.hostname
        or not parts.username
        or parts.password is not None
        or parts.query
        or parts.fragment
        or any(c.isspace() for c in plain)
    ):
        raise DomainError("outgoing_address_invalid", address=outgoing.shown_address(plain))
    return plain


def checked_host_key(host_key: str, name: str) -> str:
    """A host key asyncssh reads, of the connection `name`.

    Raises:
        DomainError: It is none (`connection_host_key_invalid`).
    """
    try:
        asyncssh.import_public_key(host_key)
    except (asyncssh.KeyImportError, ValueError) as error:
        raise DomainError("connection_host_key_invalid", connection=name) from error
    return host_key


def folder_of(url: str) -> str:
    """The folder of an address on its server; `/` for its root, `` for the user's home."""
    return unquote(urlsplit(url).path)


class SftpStore:
    """A folder of an SFTP server, for a remote area (`remote.RemoteStore`).

    Args:
        target: The server and how to sign in.
        folder: The area's folder below the address's folder (an entry's `folder`).
        resolve: Resolves a host; tests pass their own.
    """

    def __init__(
        self,
        target: SftpTarget,
        folder: str = "",
        resolve: outgoing.Resolver = outgoing.system_resolver,
    ) -> None:
        self._target = target
        self._resolve = resolve
        root = posixpath.join(folder_of(target.url), folder.strip("/"))
        self._root = root.rstrip("/") or root[:1]
        self._lock = threading.Lock()
        self._connection: tuple[SSHFileSystem, Any] | None = None
        self._connected()

    def entries(self, folder: str) -> list[RemoteEntry]:
        """The files and folders directly inside a folder, links left out."""
        try:
            names: list[Any] = self._call("readdir", self._path(folder))
        except FileNotFoundError:
            raise
        except OSError as error:  # SFTP v3 tells a file in place of a folder as a plain failure
            itself = self.entry(folder)
            if itself is not None and not itself.folder:
                raise NotADirectoryError(folder) from error
            raise
        return [
            _entry(item.filename, item.attrs)
            for item in names
            if item.filename not in {".", ".."} and _kind(item.attrs) is not None
        ]

    def entry(self, path: str) -> RemoteEntry | None:
        """One file or folder, never through a link; `None` for a link or a missing entry."""
        try:
            attrs = self._call("lstat", self._path(path))
        except FileNotFoundError, NotADirectoryError:
            return None
        if _kind(attrs) is None:
            return None
        return _entry(posixpath.basename(path), attrs)

    def open(self, path: str, start: int) -> BinaryIO:
        """A regular file opened for reading at `start`; above 10 MiB only in jobs and the CLI."""
        filesystem, client = self._connected()
        file = self._run(filesystem, client.open, self._path(path), "rb")

        def run(method: Callable[..., Any], *args: object) -> Any:
            return self._run(filesystem, method, *args)

        # A `BinaryIO` in all but its name: typeshed's raw files are none.
        return _Reading(file, start, run, self._target.name)  # type: ignore[return-value]

    def upload(self, path: str, pieces: Iterable[bytes], size: int | None) -> None:
        """Writes a part file piece by piece; above 10 MiB only in jobs and the CLI.

        The SFTP client writes: it sends as much in one message as the server told it takes (a
        server closes the connection at a message above 256 KB), and a file that cannot be closed
        leaves nothing that tries again later.
        """
        _require_job(size or 0, self._target.name)
        filesystem, client = self._connected()
        file = self._run(filesystem, client.open, self._path(path), "wb")
        try:
            for piece in self._allowed(pieces):
                self._run(filesystem, file.write, piece)
        except BaseException:
            with suppress(Exception):  # what went wrong before is the error to tell
                self._run(filesystem, file.close)
            raise
        self._run(filesystem, file.close)

    def _allowed(self, pieces: Iterable[bytes]) -> Iterator[bytes]:
        """The pieces, until they are more than a web or MCP worker may send, none too large."""
        total = 0
        for piece in pieces:
            total += len(piece)
            _require_job(total, self._target.name)
            for start in range(0, len(piece), _PIECE):
                yield piece[start : start + _PIECE]

    def rename(self, source: str, target: str, *, replace: bool) -> None:
        """Renames in one step; `posix-rename` replaces, plain `rename` never does."""
        old, new = self._path(source), self._path(target)
        if replace:
            self._call("posix_rename", old, new)
            return
        if self.entry(target) is not None:
            raise FileExistsError(target)
        try:
            self._call("rename", old, new)
        except OSError as error:  # SFTP v3 tells an existing target as a plain failure
            if self.entry(target) is not None:
                raise FileExistsError(target) from error
            raise

    def make_folder(self, path: str) -> None:
        """Creates one folder."""
        try:
            self._call("mkdir", self._path(path))
        except OSError as error:
            if self.entry(path) is not None:
                raise FileExistsError(path) from error
            raise

    def remove(self, path: str) -> None:
        """Removes one file."""
        self._call("remove", self._path(path))

    def free_bytes(self) -> int | None:
        """The bytes free for the user, from the server's `statvfs`; `None` where it has none."""
        try:
            info = self._call("statvfs", self._root or ".")
        except OSError as error:
            if error.errno == errno.EOPNOTSUPP:
                return None
            raise
        if not info.frsize or not info.blocks:  # an answer without a content
            return None
        return int(info.bavail) * int(info.frsize)

    def set_modified(self, path: str, when: datetime) -> None:
        """Sets the modification time of a file."""
        moment = int(when.timestamp())
        self._call("utime", self._path(path), (moment, moment))

    def _path(self, path: str) -> str:
        inner = posixpath.normpath(path)
        joined = posixpath.join(self._root, inner) if inner != "." else self._root
        return joined or "."

    def _connected(self) -> tuple[SSHFileSystem, Any]:
        """The connection and its SFTP client; made anew when the last one was lost."""
        with waiting_board.outside(), self._lock:
            if self._connection is None or self._connection[0].client.is_closed():
                self._connection = None  # a failed try leaves none, and the next call tries again
                filesystem = _connect(self._target, self._resolve)
                try:
                    client = sync(
                        filesystem.loop,
                        filesystem.client.start_sftp_client,
                        timeout=self._target.read_seconds,
                    )
                except BaseException:  # a server that signs in but offers no SFTP
                    _close(filesystem)
                    raise
                self._connection = (filesystem, client)
            return self._connection

    def _call(self, method: str, *args: object) -> Any:
        """Runs a method of the SFTP client within the answer's limit; its errors as `OSError`."""
        filesystem, client = self._connected()
        return self._run(filesystem, getattr(client, method), *args)

    def _run(self, filesystem: SSHFileSystem, method: Callable[..., Any], *args: object) -> Any:
        """As `_call`, for a method of the client or of one of its files on this connection."""
        try:
            with waiting_board.outside(), _as_os_errors():
                return sync(filesystem.loop, method, *args, timeout=self._target.read_seconds)
        except ConnectionError:
            self._forget(filesystem)
            _close(filesystem)  # also when only its SFTP channel ended
            raise
        except TimeoutError:  # another thread may still use it: it ends with its last user
            self._forget(filesystem)
            raise

    def _forget(self, filesystem: SSHFileSystem) -> None:
        with self._lock:
            if self._connection is not None and self._connection[0] is filesystem:
                self._connection = None


class _Reading(io.RawIOBase):
    """A file of the server, read in pieces, each within the limit of an answer.

    Args:
        file: The SFTP client's file.
        start: Where to begin.
        run: Runs one of its methods within the limits.
        connection: The connection's name; in errors.
    """

    def __init__(self, file: Any, start: int, run: Callable[..., Any], connection: str) -> None:
        self._file = file
        self._at = self._start = start
        self._run = run
        self._connection = connection

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Buffer) -> int:
        view = memoryview(buffer).cast("B")[:_PIECE]
        piece = self._run(self._file.read, len(view), self._at)
        self._at += len(piece)
        _require_job(self._at - self._start, self._connection)
        view[: len(piece)] = piece
        return len(piece)

    def close(self) -> None:
        if not self.closed:
            super().close()
            with suppress(Exception):  # everything wanted was read
                self._run(self._file.close)


def _require_job(size: int, connection: str) -> None:
    """Refuses more than 10 MiB of a transfer in a web or MCP worker (DAT-10)."""
    if size > outgoing.BUFFER_BYTES and waiting_board.is_request_worker():
        raise outgoing.OutgoingRefusedError("outgoing_stream_in_request", connection=connection)


def _close(filesystem: SSHFileSystem) -> None:
    filesystem.loop.call_soon_threadsafe(filesystem.client.close)


@contextmanager
def _as_os_errors() -> Iterator[None]:
    """Turns an error of the SFTP client into an `OSError`.

    A missing entry is a `FileNotFoundError`, a lost connection a `ConnectionError`, an answer that
    did not come a `TimeoutError`, and what the server does not offer has the errno `EOPNOTSUPP`.
    """
    try:
        yield
    except asyncssh.SFTPNoSuchFile as error:
        raise FileNotFoundError(str(error)) from error
    except asyncssh.SFTPOpUnsupported as error:
        raise OSError(errno.EOPNOTSUPP, str(error)) from error
    except (
        asyncssh.SFTPConnectionLost,
        asyncssh.SFTPNoConnection,
        asyncssh.ConnectionLost,
    ) as error:
        raise ConnectionError(str(error)) from error
    except asyncssh.SFTPError as error:
        raise OSError(str(error)) from error
    except FSTimeoutError as error:
        raise TimeoutError("no answer within the limit") from error


def _local_user_named() -> None:
    """Gives the local user a name for asyncssh when the system knows none.

    asyncssh asks for the local user's name on every connection, though it reads no SSH
    configuration here. A container may run under any user ID (SEC-10), such as the image's
    10001, with no entry in `/etc/passwd` and no `USER`: `getpass.getuser()` then raises
    `OSError`, which asyncssh does not catch. The name is never sent to the server.
    """
    try:
        getpass.getuser()
    except OSError:
        os.environ.setdefault("LOGNAME", "aquarium")


def _connect(target: SftpTarget, resolve: outgoing.Resolver) -> SSHFileSystem:
    """Connects to the checked address with the pinned host key only.

    Raises:
        OutgoingRefusedError: The host resolves to an address no call may reach
            (`outgoing_host_refused`).
    """
    parts = urlsplit(target.url)
    host, port = parts.hostname or "", parts.port or DEFAULT_PORT
    try:
        addresses = tuple(resolve(host, port))
    except OSError as error:
        raise OSError(f"{host} not resolved") from error
    if not addresses or any(outgoing.refused_address(a) for a in addresses):
        raise outgoing.OutgoingRefusedError("outgoing_host_refused", connection=target.name)
    pinned = asyncssh.import_public_key(target.host_key)
    _local_user_named()
    sign_in: dict[str, Any] = (
        {"password": target.secret, "client_keys": [], "preferred_auth": "password"}
        if target.auth == "password"
        else {
            "client_keys": [asyncssh.import_private_key(target.secret)],
            "preferred_auth": "publickey",
        }
    )
    return SSHFileSystem(
        addresses[0],
        port=port,
        username=unquote(parts.username or ""),
        known_hosts=([pinned], [], []),
        agent_path=None,
        config=[],
        connect_timeout=target.connect_seconds,
        login_timeout=target.connect_seconds,
        keepalive_interval=KEEPALIVE_SECONDS,
        keepalive_count_max=KEEPALIVE_MISSED,
        timeout=target.connect_seconds,
        skip_instance_cache=True,
        **sign_in,
    )


def probe(target: SftpTarget, path: str, resolve: outgoing.Resolver) -> None:
    """Connects once and looks at the folder of the address and `path` below it.

    Raises:
        OSError: The server or the folder cannot be reached.
        OutgoingRefusedError: The host is one no call may reach.
    """
    store = SftpStore(target, path, resolve)
    found = store.entry(".")
    if found is None or not found.folder:
        raise FileNotFoundError(path or ".")


def _kind(attrs: Any) -> bool | None:
    """True for a folder, False for a regular file, `None` for a link or anything else."""
    mode = attrs.permissions or 0
    if stat.S_ISDIR(mode):
        return True
    if stat.S_ISREG(mode):
        return False
    return None


def _entry(name: str, attrs: Any) -> RemoteEntry:
    folder = bool(_kind(attrs))
    return RemoteEntry(
        name=name,
        folder=folder,
        size=0 if folder else int(attrs.size or 0),
        modified=datetime.fromtimestamp(attrs.mtime or 0, tz=UTC).astimezone(),
    )
