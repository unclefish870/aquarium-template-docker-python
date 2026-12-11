"""SFTP behind the file gateway: the one module that knows sshfs and asyncssh (DAT-01, STK-06).

SFTP is no HTTP and cannot go the one way of `outgoing`, so this
adapter keeps the boundaries of UI-20 itself (STK-06, the record in `docs/security.md`):

- **Only the connection's host.** The host is resolved first, and no address may be one
  `outgoing.refused_address` refuses (the container itself, a cloud's metadata, multicast,
  reserved); the connection then goes to the address that was checked, never to a name resolved
  again.
- **Only the pinned host key.** The server must show the host key set on the connection; there is
  no first-use trust, no `known_hosts` file, no SSH agent and no `~/.ssh/config`.
- **Limits always.** Connecting and signing in within the connection's limits; a connection that
  stops answering is closed by its keepalive.
- **The secret never shows.** The password or the key is registered for the log's mask (LOG-11)
  by the reader of secrets, and asyncssh's own log is kept at warnings.
- **Large transfers are jobs.** A transfer above 10 MiB in a web or MCP worker is refused like one
  of `outgoing` (`outgoing_stream_in_request`, DAT-10).

sshfs is the fsspec backend (listing, reading, writing, folders, removing). What the port needs
beyond it comes from the SFTP client of the same connection, through asyncssh's public API: the
`lstat` that never follows a link, the rename that replaces in one step (`posix-rename`) or never
replaces (plain `rename`), the free space (`statvfs`) and the modification time; sshfs's own `mv`
would copy and delete when a rename fails, which is never atomic.
"""

import logging
import posixpath
import stat
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, BinaryIO, Literal
from urllib.parse import unquote, urlsplit

import asyncssh
from fsspec.asyn import sync  # type: ignore[import-untyped]  # fsspec ships no types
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
_CHUNK = 1024 * 1024

logging.getLogger("asyncssh").setLevel(logging.WARNING)

type SftpAuth = Literal["password", "key"]


@dataclass(frozen=True, slots=True)
class SftpTarget:
    """Where an SFTP server is and how the program signs in.

    Attributes:
        name: The connection's name; in errors.
        url: `sftp://user@host:port/folder`; without a folder the user's home.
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
            query, a fragment or a space (`outgoing_address_invalid`).
    """
    plain = url.strip()
    parts = urlsplit(plain)
    try:
        parts.port  # noqa: B018 - raises on a port that is no number
    except ValueError:
        raise DomainError("outgoing_address_invalid", address=plain) from None
    if (
        parts.scheme != "sftp"
        or not parts.hostname
        or not parts.username
        or parts.password is not None
        or parts.query
        or parts.fragment
        or any(c.isspace() for c in plain)
    ):
        raise DomainError("outgoing_address_invalid", address=plain)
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
    """The folder of an address on its server; `` for the user's home."""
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
        self._root = posixpath.join(folder_of(target.url), folder.strip("/")).rstrip("/")
        self._fs = _connect(target, resolve)
        self._sftp: Any = sync(self._fs.loop, self._fs.client.start_sftp_client)

    def entries(self, folder: str) -> list[RemoteEntry]:
        """The files and folders directly inside a folder, links left out."""
        names: list[Any] = self._call(self._sftp.readdir, self._path(folder))
        return [
            _entry(item.filename, item.attrs)
            for item in names
            if item.filename not in {".", ".."} and _kind(item.attrs) is not None
        ]

    def entry(self, path: str) -> RemoteEntry | None:
        """One file or folder, never through a link; `None` for a link or a missing entry."""
        try:
            attrs = self._call(self._sftp.lstat, self._path(path))
        except FileNotFoundError, NotADirectoryError:
            return None
        if _kind(attrs) is None:
            return None
        return _entry(posixpath.basename(path), attrs)

    def open(self, path: str, start: int) -> BinaryIO:
        """A regular file opened for reading at `start`."""
        opened: BinaryIO = self._fs.open(self._path(path), "rb", block_size=_CHUNK)
        opened.seek(start)
        return opened

    def upload(self, path: str, pieces: Iterable[bytes], size: int) -> None:
        """Writes a part file piece by piece; above 10 MiB only in jobs and the CLI."""
        if size > outgoing.BUFFER_BYTES and waiting_board.is_request_worker():
            raise outgoing.OutgoingRefusedError(
                "outgoing_stream_in_request", connection=self._target.name
            )
        total = 0
        with self._fs.open(self._path(path), "wb", block_size=_CHUNK) as file:
            for piece in pieces:
                total += len(piece)
                if total > outgoing.BUFFER_BYTES and waiting_board.is_request_worker():
                    raise outgoing.OutgoingRefusedError(
                        "outgoing_stream_in_request", connection=self._target.name
                    )
                file.write(piece)

    def rename(self, source: str, target: str, *, replace: bool) -> None:
        """Renames in one step; `posix-rename` replaces, plain `rename` never does."""
        old, new = self._path(source), self._path(target)
        if replace:
            self._call(self._sftp.posix_rename, old, new)
            return
        if self.entry(target) is not None:
            raise FileExistsError(target)
        try:
            self._call(self._sftp.rename, old, new)
        except OSError as error:  # SFTP v3 tells an existing target as a plain failure
            if self.entry(target) is not None:
                raise FileExistsError(target) from error
            raise

    def make_folder(self, path: str) -> None:
        """Creates one folder."""
        try:
            self._call(self._sftp.mkdir, self._path(path))
        except OSError as error:
            if self.entry(path) is not None:
                raise FileExistsError(path) from error
            raise

    def remove(self, path: str) -> None:
        """Removes one file."""
        self._call(self._sftp.remove, self._path(path))

    def free_bytes(self) -> int:
        """The bytes free for the user, from the server's `statvfs`."""
        info = self._call(self._sftp.statvfs, self._root or ".")
        return int(info.bavail) * int(info.frsize)

    def set_modified(self, path: str, when: datetime) -> None:
        """Sets the modification time of a file."""
        moment = int(when.timestamp())
        self._call(self._sftp.utime, self._path(path), (moment, moment))

    def _path(self, path: str) -> str:
        inner = posixpath.normpath(path)
        joined = posixpath.join(self._root, inner) if inner != "." else self._root
        return joined or "."

    def _call(self, method: Callable[..., Any], *args: object) -> Any:
        """Runs a call of the SFTP client within the answer's limit; its errors as `OSError`."""
        try:
            return sync(self._fs.loop, method, *args, timeout=self._target.read_seconds)
        except asyncssh.SFTPNoSuchFile as error:
            raise FileNotFoundError(str(error)) from error
        except asyncssh.SFTPError as error:
            raise OSError(str(error)) from error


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
