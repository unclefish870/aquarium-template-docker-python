"""Real file servers behind a remote area, for the contract of the file gateway (DAT-01, UI-20).

The end-to-end script tests/e2e/storage starts a WebDAV and an SFTP server on one folder, which the
tests see as well, and sets these variables; without them the tests of the servers are skipped:
`AQUARIUM_TEST_WEBDAV` and `AQUARIUM_TEST_SFTP` (the addresses without a secret), then
`AQUARIUM_TEST_SERVER_SECRETS`, a folder with the files `password`, `client_key` and
`host_key.pub`, and `AQUARIUM_TEST_SERVED`, the folder the servers serve. The servers run as the
user of the tests, so that a right taken away in the folder is taken away from them as well.
"""

import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

import pytest

from app.kernel.files import StorageCapabilities
from app.modules.connections.adapters.http_outside import caller_of, sftp_target
from app.modules.connections.application.ports.outside import Reach
from app.platform.gateways.file_gateway import sftp, webdav
from app.platform.gateways.file_gateway.remote import RemoteEntry, RemoteStore

USER = "aquarium"


@dataclass(frozen=True)
class Server:
    """A server of the tests: what its protocol can do, and where `rclone serve` is its own way.

    Attributes:
        capabilities: What the protocol can do.
        tells_refusals: It tells that a right to read is missing; rclone shows the entry as
            missing and the folder as empty, or as it read the folder last when it cannot read
            it again.
        keeps_on_rename: A plain rename never replaces. The SFTP protocol asks for it and OpenSSH
            keeps it; rclone's SFTP server replaces.
    """

    capabilities: StorageCapabilities
    tells_refusals: bool = False
    keeps_on_rename: bool = True


SERVERS = {
    "webdav": Server(webdav.CAPABILITIES),
    "sftp with a password": Server(sftp.CAPABILITIES, keeps_on_rename=False),
    "sftp with a key": Server(sftp.CAPABILITIES, keeps_on_rename=False),
}


def served() -> Path:
    """The folder the servers serve; skips the test without them."""
    folder = os.environ.get("AQUARIUM_TEST_SERVED", "")
    if not folder:
        pytest.skip("needs the file servers: AQUARIUM_TEST_SERVED")
    return Path(folder)


def reach(server: str) -> Reach:
    """The connection to a server, as an administrator sets it up."""
    secrets = Path(os.environ["AQUARIUM_TEST_SERVER_SECRETS"])
    if server == "webdav":
        return Reach(
            name="cloud",
            base_url=os.environ["AQUARIUM_TEST_WEBDAV"],
            auth="basic",
            header=None,
            secret=f"{USER}:{(secrets / 'password').read_text().strip()}",
            timeout_seconds=30,
            kind="webdav",
        )
    key = server == "sftp with a key"
    return Reach(
        name="scans",
        # One by the server's root, the other by the user's home: both are the folder here.
        base_url=os.environ["AQUARIUM_TEST_SFTP"].rstrip("/") + "/" * (not key),
        auth="key" if key else "password",
        header=None,
        secret=(secrets / ("client_key" if key else "password")).read_text().strip() + "\n" * key,
        timeout_seconds=30,
        kind="sftp",
        host_key=(secrets / "host_key.pub").read_text().strip(),
    )


def store(server: str, folder: str) -> RemoteStore:
    """The store of a folder on a server, made from its connection as the wiring makes it."""
    found = reach(server)
    if found.kind == "webdav":
        return webdav.WebdavStore(caller_of(found), found.base_url, folder)
    return sftp.SftpStore(sftp_target(found), folder)


class WatchedStore:
    """A store that knows which files read through it are still open."""

    def __init__(self, inner: RemoteStore) -> None:
        self._inner = inner
        self._opened: list[tuple[str, BinaryIO]] = []

    @property
    def links(self) -> bool:
        """As the store."""
        return self._inner.links

    def held(self) -> list[str]:
        """The files opened for reading and not closed."""
        return sorted(path for path, file in self._opened if not file.closed)

    def open(self, path: str, start: int) -> BinaryIO:
        """Opens a file and remembers it."""
        file = self._inner.open(path, start)
        self._opened.append((path, file))
        return file

    def entries(self, folder: str) -> list[RemoteEntry]:
        """As the store."""
        return self._inner.entries(folder)

    def entry(self, path: str) -> RemoteEntry | None:
        """As the store."""
        return self._inner.entry(path)

    def upload(self, path: str, pieces: Iterable[bytes], size: int | None) -> None:
        """As the store."""
        self._inner.upload(path, pieces, size)

    def rename(self, source: str, target: str, *, replace: bool) -> None:
        """As the store."""
        self._inner.rename(source, target, replace=replace)

    def make_folder(self, path: str) -> None:
        """As the store."""
        self._inner.make_folder(path)

    def remove(self, path: str) -> None:
        """As the store."""
        self._inner.remove(path)

    def free_bytes(self) -> int | None:
        """As the store."""
        return self._inner.free_bytes()

    def set_modified(self, path: str, when: datetime) -> None:
        """As the store."""
        self._inner.set_modified(path, when)
