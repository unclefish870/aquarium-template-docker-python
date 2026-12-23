"""A remote area beyond the port's contract, and the SFTP adapter without a server (DAT-01, UI-20).

The contract (tests/contract/test_file_area_contract.py) runs a remote
area against a folder; here: the backend built again only when the connection changed, the half
minute between two health checks, a server that does not tell its free space or take a time, the
clean-up of part files, which entries become areas, and the SFTP adapter's own rules on a client
that answers like a server.
"""

import copy
import io
import os
import stat
import time
from collections.abc import Buffer, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import asyncssh
import httpx2
import pytest
import stamina
from fsspec.exceptions import FSTimeoutError  # type: ignore[import-untyped]  # fsspec ships no types

from app.kernel.errors import AdapterError, DomainError, PathNotAllowedError
from app.kernel.files import FileExistsAlreadyError, FileMissingError, Reach
from app.kernel.local_user import name_the_local_user
from app.kernel.paths import AppPaths
from app.kernel.settings import ExternalPath
from app.platform import outgoing, waiting_board
from app.platform.gateways.file_gateway import sftp, webdav
from app.platform.gateways.file_gateway.remote import (
    HEALTH_KEPT,
    Backend,
    RemoteArea,
    RemoteEntry,
    RemoteStore,
    remote_areas,
    remote_capabilities,
)
from fakes.folder_store import FolderStore

KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHNDUHDhftD11sLfzA3msu0la178O8JmXcm4C3GwsopA"
WEBDAV_LIKE = remote_capabilities(range_reads=True, free_space=False, set_times=False)
SFTP_LIKE = remote_capabilities(range_reads=True, free_space=True, set_times=True)
DAY = 86_400


def _area(store: RemoteStore, **options: Any) -> RemoteArea:
    return RemoteArea("external:scans", lambda: store, options.pop("caps", SFTP_LIKE), **options)


def test_the_backend_is_built_again_only_when_the_connection_changed(tmp_path: Path) -> None:
    values = ["sftp://a@nas.lan/"]
    built: list[str] = []

    def build(value: str) -> RemoteStore:
        built.append(value)
        return FolderStore(tmp_path)

    backend = Backend(lambda: values[0], build)
    first = backend()
    assert backend() is first
    values[0] = "sftp://a@other.lan/"
    assert backend() is not first
    assert built == ["sftp://a@nas.lan/", "sftp://a@other.lan/"]


def test_health_is_asked_at_most_every_half_minute_and_a_failure_is_never_raised(
    tmp_path: Path,
) -> None:
    now = [100.0]
    calls: list[str] = []

    class Counting(FolderStore):
        def entry(self, path: str) -> RemoteEntry | None:
            calls.append(path)
            return super().entry(path)

        def entries(self, folder: str) -> list[RemoteEntry]:
            raise AssertionError(folder)  # it may hold very many

    store = Counting(tmp_path)
    area = _area(store, writable=True, clock=lambda: now[0])
    assert area.healthy()
    assert area.healthy()
    assert len(calls) == 1
    store.root = tmp_path / "gone"
    now[0] += HEALTH_KEPT - 1
    assert area.healthy()  # the answer of half a minute ago
    now[0] += 1
    assert area.healthy() is False
    assert area.below("not/yet").healthy() is False  # a part of an area that is away is away

    def away() -> RemoteStore:
        raise ConnectionError("no route")

    unreachable = RemoteArea("external:scans", away, SFTP_LIKE, writable=True)
    assert unreachable.healthy() is False


def test_a_part_is_healthy_before_its_folder_exists_and_never_with_a_file_in_its_place(
    tmp_path: Path,
) -> None:
    (tmp_path / "taken").write_bytes(b"x")
    area = _area(FolderStore(tmp_path), writable=True)
    assert area.below("not/yet").healthy()
    assert area.below("taken").healthy() is False
    assert _area(FolderStore(tmp_path / "taken"), writable=True).healthy() is False


def test_a_part_describes_and_cleans_up_only_itself(tmp_path: Path) -> None:
    area = _area(FolderStore(tmp_path), writable=True)
    area.write("in/a.txt", b"x")
    with pytest.raises(FileMissingError):
        area.below("later").info(".")
    old = time.time() - 2 * DAY
    for name in (".a.0123abcd.part", "in/.b.0123abcd.part"):
        (tmp_path / name).write_bytes(b"x")
        os.utime(tmp_path / name, (old, old))
    assert area.below("in").remove_parts(time.time() - DAY) == 1
    assert (tmp_path / ".a.0123abcd.part").exists()
    assert area.below("later").remove_parts(time.time() - DAY) == 0


def test_a_server_of_a_kind_that_tells_free_space_may_not_do_so(tmp_path: Path) -> None:
    """Unknown is never taken for full, and the status shows it as unknown."""

    class Untold(FolderStore):
        def free_bytes(self) -> int | None:  # type: ignore[override]  # as a store may
            return None

    area = _area(Untold(tmp_path), writable=True, reserve=1 << 62)
    part = area.below("in")
    before = area.capabilities.free_space  # until it was asked
    assert area.write("large.bin", b"x" * (2 << 20)).size == 2 << 20
    assert area.free_bytes() == 0
    told = (before, area.capabilities.free_space, part.capabilities.free_space)
    assert told == (True, False, False)


def test_an_error_names_the_file_that_lies_where_a_folder_is_wanted(tmp_path: Path) -> None:
    area = _area(FolderStore(tmp_path), writable=True)
    area.write("sub/a", b"x")
    for at, path, shown in ((area, "sub/a/b/c.txt", "sub/a"), (area.below("sub"), "a/c.txt", "a")):
        with pytest.raises(AdapterError) as raised:
            at.write(path, b"y")
        assert raised.value.params == {"path": shown}
    with pytest.raises(AdapterError) as itself:
        area.below("sub/a").write("c.txt", b"y")
    assert itself.value.params == {"path": "."}


def test_a_server_that_tells_no_free_space_and_takes_no_time(tmp_path: Path) -> None:
    class Untold(FolderStore):
        def free_bytes(self) -> int:
            raise AssertionError("never asked")

        def set_modified(self, path: str, when: datetime) -> None:
            raise AssertionError((path, when))

    area = _area(Untold(tmp_path), caps=WEBDAV_LIKE, writable=True, reserve=1 << 62)
    assert area.free_bytes() == 0
    area.ensure_space(1 << 40)  # unknown: nothing to check against
    written = area.write("large.bin", b"x" * (2 << 20), modified=datetime(2026, 1, 1, tzinfo=UTC))
    assert written.size == 2 << 20
    assert area.info("large.bin").modified.year >= 2026


def test_a_remote_area_is_never_removed_as_a_tree_and_a_folder_is_no_file(tmp_path: Path) -> None:
    area = _area(FolderStore(tmp_path), writable=True)
    area.write("f/a.txt", b"x")
    with pytest.raises(PathNotAllowedError):
        area.delete_tree("f")
    with pytest.raises(AdapterError) as folder:
        area.delete("f")
    assert folder.value.message_key == "file_unwritable"


def test_the_errors_of_a_server_are_the_ports(tmp_path: Path) -> None:
    class Failing(FolderStore):
        def upload(self, path: str, pieces: Any, size: int | None) -> None:
            del pieces
            raise asyncssh.SFTPFailure(f"quota: {path} {size}")

    store = Failing(tmp_path)
    area = _area(store, writable=True)
    with pytest.raises(AdapterError) as raised:
        area.write("a.txt", b"x")
    assert raised.value.params == {"path": "a.txt"}
    assert list(tmp_path.iterdir()) == []  # the part file went with the failure


def test_only_old_part_files_go_and_a_server_that_is_away_is_left_alone(tmp_path: Path) -> None:
    (tmp_path / "in").mkdir()
    old = tmp_path / "in" / ".a.txt.0123abcd.part"
    fresh = tmp_path / ".b.txt.89abcdef.part"
    kept = tmp_path / "in" / ".c.txt.part"
    for path in (old, fresh, kept):
        path.write_bytes(b"x")
    os.utime(old, (time.time() - 2 * DAY,) * 2)
    os.utime(kept, (time.time() - 2 * DAY,) * 2)
    before = time.time() - DAY
    assert _area(FolderStore(tmp_path), writable=False).remove_parts(before) == 0
    assert _area(FolderStore(tmp_path), writable=True).remove_parts(before) == 1
    assert (old.exists(), fresh.exists(), kept.exists()) == (False, True, True)

    def away() -> RemoteStore:
        raise OSError("no route")

    assert RemoteArea("external:scans", away, SFTP_LIKE, writable=True).remove_parts(before) == 0


def test_one_folder_or_file_a_server_refuses_does_not_end_the_clean_up(tmp_path: Path) -> None:
    """Whatever the backend raises: its own errors are no `OSError`."""

    class Refusing(FolderStore):
        away = False

        def entries(self, folder: str) -> list[RemoteEntry]:
            if folder.endswith("closed") or self.away:
                raise asyncssh.SFTPPermissionDenied(folder)
            return super().entries(folder)

        def entry(self, path: str) -> RemoteEntry | None:
            if self.away:
                raise asyncssh.SFTPConnectionLost(path)
            return super().entry(path)

        def remove(self, path: str) -> None:
            if "kept" in path:
                raise asyncssh.SFTPFailure(path)
            super().remove(path)

    old = time.time() - 2 * DAY
    for name in ("a/.x.0123abcd.part", "closed/.x.0123abcd.part", "z/.kept.0123abcd.part"):
        path = tmp_path / name
        path.parent.mkdir()
        path.write_bytes(b"x")
        os.utime(path, (old, old))
    store = Refusing(tmp_path)
    assert _area(store, writable=True).remove_parts(time.time() - DAY) == 1
    store.away = True
    assert _area(store, writable=True).remove_parts(time.time() - DAY) == 0


def test_only_the_entries_that_name_a_connection_become_remote_areas(tmp_path: Path) -> None:
    external = {
        "photos": ExternalPath(Path("/media/photos"), read_only=True, purpose="p"),
        "scans": ExternalPath(Path("/mnt/scans"), False, "s", connection="nas", folder="in"),
        "old": ExternalPath(Path("/mnt/old"), True, "o", connection="nas"),
    }
    paths = AppPaths(tmp_path, tmp_path / "c", tmp_path / "d", tmp_path / "s").with_external(
        external
    )
    asked: list[tuple[str, str]] = []

    def store_of(name: str, entry: ExternalPath) -> tuple[Any, Any]:
        asked.append((name, entry.folder))
        return SFTP_LIKE, lambda: FolderStore(tmp_path)

    found = remote_areas(paths, reserve_mb=2, store_of=store_of)
    assert sorted(found) == [Path("/mnt/old"), Path("/mnt/scans")]
    assert asked == [("scans", "in"), ("old", "")]
    scans, old = found[Path("/mnt/scans")], found[Path("/mnt/old")]
    assert (scans.name, scans.writable, old.writable) == ("external:scans", True, False)
    assert scans.capabilities.reach is Reach.REMOTE

    def refusing(_name: str, entry: ExternalPath) -> tuple[Any, Any]:
        raise DomainError("connection_need_invalid", connection=entry.connection)

    with pytest.raises(DomainError):
        remote_areas(paths, reserve_mb=2, store_of=refusing)


# The SFTP adapter


@pytest.mark.parametrize(
    "url",
    [
        "sftp://aquarium@nas.lan/scans",
        "sftp://aquarium@nas.lan:2222/",
        "sftp://aquarium@nas.lan",
        "sftp://my%20user@192.168.1.5/x",
    ],
)
def test_an_sftp_address_has_a_user_and_nothing_else(url: str) -> None:
    assert sftp.checked_url(f" {url} ") == url


@pytest.mark.parametrize(
    "url",
    [
        "https://nas.lan/",
        "sftp://nas.lan/",
        "sftp://a:pw@nas.lan/",
        "sftp://a@nas.lan/?x=1",
        "sftp://a@nas.lan/#x",
        "sftp://a@nas.lan:port/",
        "sftp://a@/x",
        "sftp://a@nas.lan/a b",
        "sftp://a:pw@nas.lan:port/",
        "sftp://a:x/pw@nas.lan/",
        "sftp://a:pw@[::1",
    ],
)
def test_an_sftp_address_that_breaks_the_rules_is_refused(url: str) -> None:
    with pytest.raises(DomainError) as raised:
        sftp.checked_url(url)
    assert "pw" not in repr(raised.value.params)


def test_the_folder_of_an_address_and_a_host_key_the_library_reads() -> None:
    assert sftp.folder_of("sftp://a@nas.lan/scans/in%20box") == "/scans/in box"
    assert sftp.folder_of("sftp://a@nas.lan/") == "/"
    assert sftp.folder_of("sftp://a@nas.lan") == ""
    assert sftp.checked_host_key(KEY, "scans") == KEY
    with pytest.raises(DomainError) as raised:
        sftp.checked_host_key("ssh-ed25519 AAAA", "scans")
    assert raised.value.params == {"connection": "scans"}


@pytest.mark.parametrize("logname", [None, ""])
def test_a_connection_is_made_under_a_user_id_without_a_name(
    monkeypatch: pytest.MonkeyPatch, logname: str | None
) -> None:
    """The program names the user once at its start (`name_the_local_user`), also over ""."""
    # Any user ID (SEC-10), like the image's 10001: not in /etc/passwd and no USER.
    for name in ("LOGNAME", "USER", "LNAME", "USERNAME"):
        monkeypatch.delenv(name, raising=False)
    if logname is not None:
        monkeypatch.setenv("LOGNAME", logname)

    def unknown(uid: int) -> None:
        raise KeyError(f"getpwuid(): uid not found: {uid}")

    monkeypatch.setattr("pwd.getpwuid", unknown)

    def connect(*_args: object, **_kwargs: object) -> None:
        # What asyncssh does first on every connection, before it reaches the server.
        asyncssh.SSHClientConnectionOptions(config=[], known_hosts=None)

    monkeypatch.setattr(sftp, "SSHFileSystem", connect)
    target = sftp.SftpTarget("scans", "sftp://aquarium@nas.lan/", "password", "pw", KEY)
    with pytest.raises(OSError, match="No username"):  # what asyncssh does not catch
        sftp._connect(target, lambda _host, _port: ["192.0.2.7"])
    name_the_local_user()
    assert os.environ["LOGNAME"] == "aquarium"
    sftp._connect(target, lambda _host, _port: ["192.0.2.7"])
    monkeypatch.setenv("LOGNAME", "someone")
    name_the_local_user()  # a name the environment gives stays
    assert os.environ["LOGNAME"] == "someone"


class _Client:
    """An SFTP client that answers like a server, on a dictionary of paths."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.folders = {"/home/scans"}
        self.links = {"/home/scans/link"}
        self.renamed: list[tuple[str, str, str]] = []
        self.connections: list[_Connection] = []
        self.space: int | Exception = 4096
        self.failing: Exception | None = None  # looking something up ends with it
        self.writing: Exception | None = None  # ... writing a piece
        self.closing: Exception | None = None  # ... closing a written file

    def _attrs(self, path: str) -> SimpleNamespace:
        if path in self.links:
            mode = stat.S_IFLNK
        elif path in self.folders:
            mode = stat.S_IFDIR
        elif path in self.files:
            mode = stat.S_IFREG
        else:
            raise asyncssh.SFTPNoSuchFile(path)
        return SimpleNamespace(permissions=mode, size=len(self.files.get(path, b"")), mtime=0)

    def lstat(self, path: str) -> SimpleNamespace:
        if self.failing is not None:
            raise self.failing
        return self._attrs(path)

    def readdir(self, path: str) -> list[SimpleNamespace]:
        names = [".", "..", *{p.rsplit("/", 1)[1] for p in self._all() if _parent(p) == path}]
        return [
            SimpleNamespace(filename=name, attrs=self._attrs(f"{path}/{name}"))
            if name not in {".", ".."}
            else SimpleNamespace(filename=name, attrs=SimpleNamespace(permissions=stat.S_IFDIR))
            for name in sorted(names)
        ]

    def rename(self, old: str, new: str) -> None:
        if new in self.files:
            raise asyncssh.SFTPFailure("exists")
        self.renamed.append(("rename", old, new))
        self.files[new] = self.files.pop(old)

    def posix_rename(self, old: str, new: str) -> None:
        self.renamed.append(("posix", old, new))
        self.files[new] = self.files.pop(old)

    def mkdir(self, path: str) -> None:
        if path in self._all():
            raise asyncssh.SFTPFailure("exists")
        self.folders.add(path)

    def remove(self, path: str) -> None:
        if path not in self.files:
            raise asyncssh.SFTPNoSuchFile(path)
        del self.files[path]

    def statvfs(self, path: str) -> SimpleNamespace:
        del path
        if isinstance(self.space, Exception):
            raise self.space
        return SimpleNamespace(bavail=10, frsize=self.space, blocks=100)

    def utime(self, path: str, times: tuple[int, int]) -> None:
        del path, times

    def open(self, path: str, mode: str) -> _Written | _Read:
        return _Written(self, path) if mode == "wb" else _Read(self.files[path])

    def _all(self) -> set[str]:
        return self.files.keys() | self.folders | self.links


def _parent(path: str) -> str:
    return path.rsplit("/", 1)[0]


class _Written(io.BytesIO):
    def __init__(self, client: _Client, path: str) -> None:
        super().__init__()
        self._client, self._path = client, path

    def write(self, piece: Buffer) -> int:
        if self._client.writing is not None:
            raise self._client.writing
        return super().write(piece)

    def close(self) -> None:
        self._client.files[self._path] = self.getvalue()
        super().close()
        if self._client.closing is not None:
            raise self._client.closing


class _Read(io.BytesIO):
    def read(self, size: int | None = -1, offset: int = 0) -> bytes:
        self.seek(offset)
        return super().read(size)


class _Connection:
    """A connection to the server of a client, which a test can cut."""

    def __init__(self, client: _Client) -> None:
        self._client = client
        self.lost = False

    def start_sftp_client(self) -> _Client:
        return self._client

    def is_closed(self) -> bool:
        return self.lost

    def close(self) -> None:
        self.lost = True


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Client]:
    fake = _Client()

    def connect(_target: sftp.SftpTarget, _resolve: outgoing.Resolver) -> SimpleNamespace:
        fake.connections.append(_Connection(fake))
        loop = SimpleNamespace(call_soon_threadsafe=lambda call: call())
        return SimpleNamespace(loop=loop, client=fake.connections[-1])

    def sync(_loop: object, method: Any, *args: object, timeout: float) -> object:
        assert timeout == outgoing.READ_SECONDS  # nothing waits without a limit
        return method(*args)

    monkeypatch.setattr(sftp, "_connect", connect)
    monkeypatch.setattr(sftp, "sync", sync)
    yield fake


def _store(folder: str = "", path: str = "/home") -> sftp.SftpStore:
    target = sftp.SftpTarget("scans", f"sftp://aquarium@nas.lan{path}", "password", "pw", KEY)
    return sftp.SftpStore(target, folder)


@pytest.mark.parametrize(
    ("path", "folder", "itself", "file"),
    [
        ("", "", ".", "a.txt"),  # the user's home
        ("", "scans", "scans", "scans/a.txt"),
        ("/", "", "/", "/a.txt"),  # the server's root
        ("/", "scans", "/scans", "/scans/a.txt"),
        ("/home/", "/scans/", "/home/scans", "/home/scans/a.txt"),
    ],
)
def test_an_address_means_the_home_the_root_or_a_folder(
    client: _Client, path: str, folder: str, itself: str, file: str
) -> None:
    del client
    store = _store(folder, path)
    assert store._path(".") == itself
    assert store._path("./a.txt") == file


def test_the_sftp_store_never_follows_a_link_and_renames_in_one_step(client: _Client) -> None:
    store = _store("scans")
    store.upload(".a.part", [b"ab", b"c"], 3)
    store.rename(".a.part", "a.txt", replace=False)
    assert client.files == {"/home/scans/a.txt": b"abc"}
    store.upload(".b.part", [b"new"], 3)
    with pytest.raises(FileExistsError):
        store.rename(".b.part", "a.txt", replace=False)
    store.rename(".b.part", "a.txt", replace=True)
    assert [kind for kind, _, _ in client.renamed] == ["rename", "posix"]
    assert [e.name for e in store.entries(".")] == ["a.txt"]  # no link, no dots
    assert store.entry("link") is None
    assert store.entry("missing") is None
    assert store.entry(".") is not None
    with pytest.raises(FileExistsError):
        store.make_folder("a.txt")
    with pytest.raises(FileNotFoundError):
        store.remove("missing")
    assert store.free_bytes() == 40960
    with store.open("a.txt", 1) as file:
        assert file.read() == b"ew"


def test_only_a_server_with_links_is_asked_for_every_folder_on_the_way(tmp_path: Path) -> None:
    class Asked(FolderStore):
        def __init__(self, root: Path, *, links: bool) -> None:
            super().__init__(root)
            self.links = links
            self.seen: list[str] = []

        def entry(self, path: str) -> RemoteEntry | None:
            self.seen.append(path)
            return super().entry(path)

    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "c.txt").write_bytes(b"x")
    with_links, without = Asked(tmp_path, links=True), Asked(tmp_path, links=False)
    for store in (with_links, without):
        area = _area(store, writable=False)
        area.info("a/b/c.txt")
        assert [str(found.path) for found in area.files_below("a")] == ["a/b/c.txt"]
    # The walk asks for its first folder only: what a listing showed is no link.
    assert with_links.seen == ["./a", "./a/b", "./a/b/c.txt", "./a"]
    assert without.seen == ["./a/b/c.txt"]
    assert (sftp.SftpStore.links, webdav.WebdavStore.links) == (True, False)


def test_a_lost_connection_is_made_again_at_the_next_call(client: _Client) -> None:
    store = _store("scans")
    store.upload("a.txt", [b"abc"], 3)
    assert len(client.connections) == 1
    client.connections[0].lost = True  # the server restarted
    assert [e.name for e in store.entries(".")] == ["a.txt"]
    client.connections[1].lost = True
    with store.open("a.txt", 0) as file:
        assert file.read() == b"abc"
    client.connections[2].lost = True
    store.upload("b.txt", [b"b"], 1)
    assert len(client.connections) == 4


@pytest.mark.parametrize(
    ("failure", "closed"),
    [
        (asyncssh.SFTPConnectionLost("channel closed"), True),
        (asyncssh.SFTPNoConnection("not open"), True),
        (FSTimeoutError(), False),  # another thread may still get its answer
    ],
)
def test_a_connection_whose_sftp_channel_ended_is_made_again_too(
    client: _Client, failure: Exception, *, closed: bool
) -> None:
    """The connection itself still stands then, and would be used for good."""
    store = _store("scans")
    client.failing = failure
    with pytest.raises(OSError, match=r".+"):
        store.entry(".")
    client.failing = None
    assert client.connections[0].lost is closed
    assert store.entry(".") is not None
    assert len(client.connections) == 2


def test_a_server_that_offers_no_sftp_leaves_no_connection_open(
    client: _Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuses(_connection: _Connection) -> None:
        raise asyncssh.ChannelOpenError(1, "subsystem refused")

    monkeypatch.setattr(_Connection, "start_sftp_client", refuses)
    with pytest.raises(asyncssh.ChannelOpenError):
        _store()
    assert [connection.lost for connection in client.connections] == [True]


def test_an_sftp_server_may_not_tell_its_free_space(client: _Client) -> None:
    store = _store()
    client.space = asyncssh.SFTPOpUnsupported("no statvfs")
    assert store.free_bytes() is None
    client.space = 0
    assert store.free_bytes() is None
    client.space = asyncssh.SFTPFailure("broken")
    with pytest.raises(OSError, match="broken"):
        store.free_bytes()


def test_the_error_of_a_failed_upload_is_told_not_the_one_of_closing_after_it(
    client: _Client,
) -> None:
    client.closing = asyncssh.SFTPFailure("closing")
    with pytest.raises(OSError, match="closing"):
        _store().upload(".a.part", [b"x"], 1)  # what was sent may not have arrived
    client.writing = asyncssh.SFTPFailure("no space")
    with pytest.raises(OSError, match="no space"):
        _store().upload(".a.part", [b"x"], 1)


def test_a_thread_waits_outside_while_the_server_works(
    client: _Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The steward does not count a request whose thread waits for the server as a short one."""
    inside: list[str] = []
    monkeypatch.setattr(waiting_board, "entered", lambda: inside.append("in"))
    monkeypatch.setattr(waiting_board, "left", inside.pop)
    real = client.lstat
    seen: list[int] = []

    def lstat(path: str) -> SimpleNamespace:
        seen.append(len(inside))
        return real(path)

    client.lstat = lstat  # type: ignore[method-assign]  # the test looks in between
    assert _store("scans").entry(".") is not None
    assert seen == [1]
    assert inside == []


def test_more_than_ten_mebibytes_go_to_sftp_only_in_jobs_and_the_cli(
    client: _Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    del client
    store = _store()
    piece = b"x" * outgoing.BUFFER_BYTES
    monkeypatch.setattr(waiting_board, "_request_worker", True)
    with pytest.raises(outgoing.OutgoingRefusedError) as told:
        store.upload(".a.part", [b"x"], outgoing.BUFFER_BYTES + 1)
    assert told.value.message_key == "outgoing_stream_in_request"
    with pytest.raises(outgoing.OutgoingRefusedError):
        store.upload(".b.part", [piece, b"x"], None)  # a size not told is counted
    monkeypatch.setattr(waiting_board, "_request_worker", False)
    store.upload(".c.part", [piece, b"x"], None)


def test_more_than_ten_mebibytes_come_from_sftp_only_in_jobs_and_the_cli(
    client: _Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = bytes(range(256)) * 4 * (10 * 1024 + 1)
    client.files["/home/scans/large.bin"] = content
    area = _area(_store("scans"), writable=True)
    with area.read("large.bin") as file:
        assert file.read() == content
    monkeypatch.setattr(waiting_board, "_request_worker", True)
    with area.read("large.bin", start=1024) as file:
        assert file.read() == content[1024:]  # exactly ten
    with area.read("large.bin") as file, pytest.raises(outgoing.OutgoingRefusedError) as told:
        file.read()
    assert told.value.message_key == "outgoing_stream_in_request"


def test_a_remote_area_on_the_sftp_store_writes_atomically(client: _Client) -> None:
    area = _area(_store("scans"), writable=True)
    area.write("in/a.txt", b"abc", modified=datetime.now(UTC) - timedelta(days=1))
    assert client.files == {"/home/scans/in/a.txt": b"abc"}
    assert "/home/scans/in" in client.folders
    assert area.free_bytes() == 40960


# The WebDAV adapter, through the one way


class _Dav:
    """A WebDAV server in memory below `/remote/`, as `rclone serve webdav` answers."""

    STAMP = "Wed, 25 Nov 2026 08:00:00 GMT"

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.folders = {""}
        self.seen: list[httpx2.Request] = []
        self.ranges = True
        self.locked = 0  # how many changes are still refused because another one is under way
        self.refuses_folders = False

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.seen.append(request)
        if self.locked and request.method in {"MOVE", "MKCOL", "DELETE"}:
            self.locked -= 1
            return httpx2.Response(423)
        path = request.url.path.removeprefix("/remote/").strip("/")
        handler = getattr(self, f"_{request.method.lower()}")
        answer: httpx2.Response = handler(request, path)
        return answer

    def _propfind(self, request: httpx2.Request, path: str) -> httpx2.Response:
        if path not in self.files and path not in self.folders:
            return httpx2.Response(404)
        found = [path]
        if request.headers.get("depth") == "1" and path in self.folders:
            found += sorted(p for p in self.files.keys() | self.folders if p and _up(p) == path)
        return httpx2.Response(207, text=_multistatus([self._response(p) for p in found]))

    def _response(self, path: str) -> str:
        folder = path in self.folders
        href = quote(f"/remote/{path}" + ("/" if folder and path else ""))
        kind = "<d:collection/>" if folder else ""
        size = "" if folder else f"<d:getcontentlength>{len(self.files[path])}</d:getcontentlength>"
        return (
            f"<d:response><d:href>{href}</d:href><d:propstat><d:prop>"
            f"<d:resourcetype>{kind}</d:resourcetype>{size}"
            f"<d:getlastmodified>{self.STAMP}</d:getlastmodified>"
            "</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
        )

    def _put(self, request: httpx2.Request, path: str) -> httpx2.Response:
        if _up(path) not in self.folders:
            return httpx2.Response(409)
        self.files[path] = request.read()
        return httpx2.Response(201)

    def _get(self, request: httpx2.Request, path: str) -> httpx2.Response:
        if path not in self.files:
            return httpx2.Response(404)
        content = self.files[path]
        wanted = request.headers.get("range", "")
        if not self.ranges or not wanted.startswith("bytes="):
            ranges = {"accept-ranges": "bytes"} if self.ranges else {}
            return httpx2.Response(200, content=content, headers=ranges)
        first, _, last = wanted.removeprefix("bytes=").partition("-")
        end = int(last) + 1 if last else len(content)
        return httpx2.Response(206, content=content[int(first) : end])

    def _move(self, request: httpx2.Request, path: str) -> httpx2.Response:
        target = unquote(urlsplit(request.headers["destination"]).path)
        target = target.removeprefix("/remote/").strip("/")
        if path not in self.files:
            return httpx2.Response(404)
        if target in self.files and request.headers.get("overwrite") == "F":
            return httpx2.Response(412)
        self.files[target] = self.files.pop(path)
        return httpx2.Response(201)

    def _mkcol(self, _request: httpx2.Request, path: str) -> httpx2.Response:
        if path in self.folders or path in self.files or self.refuses_folders:
            return httpx2.Response(405)
        if _up(path) not in self.folders:
            return httpx2.Response(409)
        self.folders.add(path)
        return httpx2.Response(201)

    def _delete(self, _request: httpx2.Request, path: str) -> httpx2.Response:
        if self.files.pop(path, None) is None:
            return httpx2.Response(404)
        return httpx2.Response(204)


def _up(path: str) -> str:
    return path.rpartition("/")[0]


def _multistatus(responses: list[str]) -> str:
    return (
        f'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">{"".join(responses)}</d:multistatus>'
    )


@pytest.fixture
def dav(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[_Dav, RemoteArea]]:
    monkeypatch.setattr(waiting_board, "_board", None)
    monkeypatch.setattr(waiting_board, "_request_worker", False)
    server = _Dav()
    target = outgoing.Target("dav", "https://dav.lan/remote/", "basic", "anna:pw")
    caller = outgoing.Outgoing(
        target, transport=httpx2.MockTransport(server), resolve=lambda _h, _p: ("10.0.0.7",)
    )
    store = webdav.WebdavStore(caller, "https://dav.lan/remote", "scans")
    server.folders.add("scans")
    with stamina.set_testing(True, attempts=1):
        yield server, _area(store, caps=webdav.CAPABILITIES, writable=True)


def test_a_webdav_area_writes_through_a_part_file_and_moves_it_in_one_step(
    dav: tuple[_Dav, RemoteArea],
) -> None:
    server, area = dav
    written = area.write("in/a.txt", b"abc")
    area.write("in/b.txt", iter([b"stream", b"ed"]), size=999)  # a stream: its size is a guess
    assert server.files == {"scans/in/a.txt": b"abc", "scans/in/b.txt": b"streamed"}
    assert written.size == 3
    moves = [r for r in server.seen if r.method == "MOVE"]
    assert [m.headers["overwrite"] for m in moves] == ["T", "T"]
    assert ".part" in str(moves[0].url)
    assert all(r.headers["authorization"].startswith("Basic ") for r in server.seen)
    with pytest.raises(FileExistsAlreadyError):
        area.write("in/a.txt", b"other", new_only=True)
    assert [r.headers["overwrite"] for r in server.seen if r.method == "MOVE"][-1] == "F"
    assert server.files["scans/in/a.txt"] == b"abc"
    assert sorted(server.files) == ["scans/in/a.txt", "scans/in/b.txt"]  # no part file stays


def test_a_webdav_area_lists_reads_ranges_moves_and_deletes(dav: tuple[_Dav, RemoteArea]) -> None:
    server, area = dav
    area.write("in/a.txt", b"0123456789")
    assert [str(e.path) for e in area.children()] == ["in"]
    assert [str(e.path) for e in area.files_below()] == ["in/a.txt"]
    info = area.info("in/a.txt")
    assert (info.size, info.folder, info.modified.year) == (10, False, 2026)
    with area.read("in/a.txt", start=6, end=8) as file:
        assert file.read() == b"67"
    area.move("in/a.txt", "done/a.txt")
    assert sorted(server.files) == ["scans/done/a.txt"]
    area.delete("done/a.txt")
    area.delete("done/a.txt")
    assert server.files == {}
    with pytest.raises(FileMissingError):
        area.info("in/missing.txt")
    assert area.healthy()
    assert area.free_bytes() == 0


def test_a_change_a_webdav_server_refuses_as_locked_is_tried_again(
    dav: tuple[_Dav, RemoteArea],
) -> None:
    server, area = dav
    with stamina.set_testing(True, attempts=3):
        for change in (
            lambda: area.make_folder("in"),
            lambda: area.write("in/a.txt", b"abc", new_only=True),
            lambda: area.delete("in/a.txt"),
        ):
            server.locked = 2
            change()
            assert server.locked == 0
        assert server.files == {}
        server.locked = 3
        with pytest.raises(AdapterError):
            area.make_folder("later")


@pytest.mark.parametrize("name", ["a#1.txt", "100%.txt", "a%20b.txt", "a+b;c&d=e.txt", "50%2e"])
def test_a_webdav_name_is_never_read_as_a_part_of_an_address(
    dav: tuple[_Dav, RemoteArea], name: str
) -> None:
    server, area = dav
    area.write(f"in %41#/{name}", b"abc")
    assert server.files == {f"scans/in %41#/{name}": b"abc"}
    assert [str(entry.path) for entry in area.files_below()] == [f"in %41#/{name}"]
    area.move(f"in %41#/{name}", name)
    with area.read(name) as file:
        assert file.read() == b"abc"
    area.delete(name)
    assert server.files == {}


def test_an_empty_file_goes_to_a_webdav_server_with_its_length(
    dav: tuple[_Dav, RemoteArea],
) -> None:
    """A server may refuse a body without one (411); only a stream's is not known before."""
    server, area = dav
    area.write("empty", b"")
    area.write("none", iter([]))
    sent = [r.headers for r in server.seen if r.method == "PUT"]
    assert sent[0]["content-length"] == "0"
    assert "transfer-encoding" not in sent[0]
    assert server.files == {"scans/empty": b"", "scans/none": b""}


def test_a_large_webdav_file_in_a_request_tells_that_it_needs_a_job(
    dav: tuple[_Dav, RemoteArea], monkeypatch: pytest.MonkeyPatch
) -> None:
    server, area = dav
    server.files["scans/large.bin"] = b"x" * (outgoing.BUFFER_BYTES + 1)
    monkeypatch.setattr(waiting_board, "_request_worker", True)
    with pytest.raises(outgoing.OutgoingRefusedError) as told, area.read("large.bin") as file:
        file.read()
    assert told.value.message_key == "outgoing_stream_in_request"


def test_a_folder_a_webdav_server_only_says_exists_is_an_error(
    dav: tuple[_Dav, RemoteArea],
) -> None:
    server, area = dav
    server.refuses_folders = True
    with pytest.raises(AdapterError) as told:
        area.make_folder("new")
    assert told.value.message_key == "file_unwritable"


def test_a_webdav_server_never_lists_a_folder_that_is_only_looked_up(
    dav: tuple[_Dav, RemoteArea],
) -> None:
    server, area = dav
    area.write("in/a.txt", b"abc")
    area.info("in")
    assert {r.headers.get("depth") for r in server.seen if r.method == "PROPFIND"} == {"0"}


def test_a_webdav_server_without_ranges_is_read_from_its_start(
    dav: tuple[_Dav, RemoteArea],
) -> None:
    server, area = dav
    server.ranges = False
    content = bytes(range(200)) * 30_000
    area.write("a.bin", content)
    with area.read("a.bin", start=5_000_000, end=5_000_004) as file:
        assert file.read() == content[5_000_000:5_000_004]
    assert all("range" not in r.headers for r in server.seen if r.method == "GET")


# A task of a job whose workers are processes of their own gets a copy (`jobs.executor`, DAT-11);
# tests/e2e/storage runs one against real servers.


def test_a_copy_for_a_worker_process_keeps_the_values_of_its_moment(tmp_path: Path) -> None:
    (tmp_path / "a").write_bytes(b"content")
    values, built = [str(tmp_path)], []

    def build(root: str) -> RemoteStore:
        built.append(root)
        return FolderStore(Path(root))

    backend = Backend(lambda: values[0], build)
    backend()
    handed = copy.copy(backend)  # by the same two methods as the way to a process
    values[0] = "/gone"
    with RemoteArea("external:scans", handed, SFTP_LIKE, writable=True).read("a") as file:
        assert file.read() == b"content"
    assert built == [str(tmp_path)] * 2  # a store of its own
    assert str(tmp_path) not in repr(backend.__getstate__())  # the values may hold a secret


def test_a_copy_for_a_worker_process_keeps_the_refusal_of_a_connection_not_set_up() -> None:
    def values() -> str:
        raise DomainError("connection_not_ready", connection="scans")

    handed = copy.copy(Backend(values, lambda _value: FolderStore(Path("/"))))
    with pytest.raises(DomainError) as refused:
        handed()
    assert (refused.value.message_key, refused.value.params) == (
        "connection_not_ready",
        {"connection": "scans"},
    )
