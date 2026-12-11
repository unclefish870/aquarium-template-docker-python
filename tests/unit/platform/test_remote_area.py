"""A remote area beyond the port's contract, and the SFTP adapter without a server (DAT-01, UI-20).

The contract (tests/contract/test_file_area_contract.py) runs a remote
area against a folder; here: the backend built again only when the connection changed, the half
minute between two health checks, a server that does not tell its free space or take a time, the
clean-up of part files, which entries become areas, and the SFTP adapter's own rules on a client
that answers like a server.
"""

import io
import os
import stat
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import asyncssh
import httpx2
import pytest
import stamina

from app.kernel.errors import AdapterError, DomainError, PathNotAllowedError
from app.kernel.files import FileExistsAlreadyError, FileMissingError, Reach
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
        def entries(self, folder: str) -> list[RemoteEntry]:
            calls.append(folder)
            return super().entries(folder)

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
        def upload(self, path: str, pieces: Any, size: int) -> None:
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
    ],
)
def test_an_sftp_address_that_breaks_the_rules_is_refused(url: str) -> None:
    with pytest.raises(DomainError):
        sftp.checked_url(url)


def test_the_folder_of_an_address_and_a_host_key_the_library_reads() -> None:
    assert sftp.folder_of("sftp://a@nas.lan/scans/in%20box") == "/scans/in box"
    assert sftp.folder_of("sftp://a@nas.lan") == ""
    assert sftp.checked_host_key(KEY, "scans") == KEY
    with pytest.raises(DomainError) as raised:
        sftp.checked_host_key("ssh-ed25519 AAAA", "scans")
    assert raised.value.params == {"connection": "scans"}


class _Client:
    """An SFTP client that answers like a server, on a dictionary of paths."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.folders = {"/home/scans"}
        self.links = {"/home/scans/link"}
        self.renamed: list[tuple[str, str, str]] = []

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
        return SimpleNamespace(bavail=10, frsize=4096)

    def utime(self, path: str, times: tuple[int, int]) -> None:
        del path, times

    def _all(self) -> set[str]:
        return self.files.keys() | self.folders | self.links


def _parent(path: str) -> str:
    return path.rsplit("/", 1)[0]


class _Written(io.BytesIO):
    def __init__(self, client: _Client, path: str) -> None:
        super().__init__()
        self._client, self._path = client, path

    def close(self) -> None:
        self._client.files[self._path] = self.getvalue()
        super().close()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Client]:
    fake = _Client()

    def opened(path: str, mode: str, block_size: int) -> io.BytesIO:
        del block_size
        if "w" in mode:
            return _Written(fake, path)
        return io.BytesIO(fake.files[path])

    filesystem = SimpleNamespace(
        loop=None, client=SimpleNamespace(start_sftp_client=lambda: fake), open=opened
    )
    monkeypatch.setattr(sftp, "_connect", lambda _target, _resolve: filesystem)
    monkeypatch.setattr(sftp, "sync", lambda _loop, method, *args, **_limits: method(*args))
    yield fake


def _store(folder: str = "") -> sftp.SftpStore:
    target = sftp.SftpTarget("scans", "sftp://aquarium@nas.lan/home", "password", "pw", KEY)
    return sftp.SftpStore(target, folder)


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
        store.upload(".b.part", [piece, b"x"], 0)  # a size not told is counted
    monkeypatch.setattr(waiting_board, "_request_worker", False)
    store.upload(".c.part", [piece, b"x"], 0)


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

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.seen.append(request)
        path = unquote(request.url.path).removeprefix("/remote/").strip("/")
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
        if path in self.folders or path in self.files:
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
