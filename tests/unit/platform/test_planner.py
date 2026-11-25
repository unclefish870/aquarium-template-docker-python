"""The planner: one writer of the documents, bundled per file, its senders wait (DAT-07)."""

import json
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import orjson
import pytest

from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.document_record import Changeset, Delete, Put, transaction
from app.platform.documents import Documents, DocumentsError, encode, group_file
from app.platform.planner import (
    BUNDLE_MOST,
    PLANNER_VARIABLE,
    WRITE_LIMIT_SECONDS,
    DocumentFiles,
    Planner,
    PlannerClient,
    _Server,
    _Wish,
    listen_backlog,
    read_planner_counts,
    writer_of,
    writers_lock,
)


@pytest.fixture
def files(tmp_path: Path) -> DocumentFiles:
    return DocumentFiles(tmp_path / "documents", ConfigFiles(tmp_path), tmp_path / "locks")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "documents"


@pytest.fixture(autouse=True)
def _no_open_files() -> Iterator[None]:
    Documents.forget_all()
    yield
    Documents.forget_all()


@pytest.fixture
def served(files: DocumentFiles, tmp_path: Path) -> Iterator[tuple[Planner, Path]]:
    """A planner on a socket in a thread, until the test ends."""
    path = tmp_path / "run" / "planner.sock"
    planner = Planner(files, in_flight=tmp_path / "run", counts=tmp_path / "run" / "counts.json")
    stop, ready = threading.Event(), threading.Event()
    thread = threading.Thread(target=planner.serve, args=(path, stop, ready))
    thread.start()
    assert ready.wait(5)
    yield planner, path
    stop.set()
    thread.join(10)
    assert not thread.is_alive()


def _stored(folder: Path, group: str) -> dict[str, object]:
    return orjson.loads(group_file(folder, group).read_bytes())  # type: ignore[no-any-return]


# -- the code that writes --------------------------------------------------------------------


def test_changesets_of_several_tables_become_one_write(files: DocumentFiles, folder: Path) -> None:
    files.write(
        "system",
        [Changeset([Put("a", 1, {"n": 1}), Put("b", 2, {})]), Changeset([Delete("a", 1)])],
    )
    assert _stored(folder, "system") == {"b": {"2": {}}}
    assert group_file(folder, "system").read_bytes() == encode({"b": {"2": {}}})
    assert sorted(p.name for p in folder.iterdir()) == ["system.tinydb"]


def test_a_write_waits_for_the_files_lock(files: DocumentFiles, tmp_path: Path) -> None:
    held, released = threading.Event(), threading.Event()

    def hold() -> None:
        with locks.held(tmp_path / "locks" / "system.tinydb.lock"):
            held.set()
            released.wait(5)

    holder = threading.Thread(target=hold)
    holder.start()
    held.wait(5)
    writer = threading.Thread(target=files.write_one, args=("system", Changeset([Put("a", 1, {})])))
    writer.start()
    writer.join(0.3)
    assert writer.is_alive()  # waits
    released.set()
    writer.join(5)
    holder.join()
    assert not writer.is_alive()


def test_a_write_waits_while_a_restore_switches_the_documents(
    files: DocumentFiles, tmp_path: Path
) -> None:
    """BAK-04: the switch holds the writers' lock exclusively; every write holds it shared."""
    locks_folder = tmp_path / "locks"
    locks_folder.mkdir()
    with locks.held(writers_lock(locks_folder)):
        writer = threading.Thread(
            target=files.write_one, args=("system", Changeset([Put("a", 1, {})]))
        )
        writer.start()
        writer.join(0.3)
        assert writer.is_alive()  # waits for the switch
    writer.join(5)
    assert not writer.is_alive()
    with locks.held(writers_lock(locks_folder), shared=True):  # writers never wait for writers
        files.write_one("system", Changeset([Put("a", 2, {})]))


def test_a_damaged_file_is_never_overwritten(files: DocumentFiles, folder: Path) -> None:
    folder.mkdir()
    group_file(folder, "system").write_bytes(b"{")
    with pytest.raises(DocumentsError) as raised:
        files.write_one("system", Changeset([Put("a", 1, {})]))
    assert raised.value.message_key == "documents_damaged"
    assert group_file(folder, "system").read_bytes() == b"{"


def test_an_unwritable_folder_is_reported(files: DocumentFiles, folder: Path) -> None:
    folder.mkdir()
    folder.chmod(0o500)
    try:
        with pytest.raises(DocumentsError) as raised:
            files.write_one("system", Changeset([Put("a", 1, {})]))
    finally:
        folder.chmod(0o700)
    assert raised.value.message_key == "documents_unwritable"


def test_a_process_writes_through_its_planner_or_itself(files: DocumentFiles) -> None:
    through = writer_of({PLANNER_VARIABLE: "/run/aquarium/web/planner.sock"}, files)
    assert isinstance(through.__self__, PlannerClient)  # type: ignore[attr-defined]
    assert through.__self__.socket == Path("/run/aquarium/web/planner.sock")  # type: ignore[attr-defined]
    assert writer_of({}, files) == files.write_one


# -- the planner -----------------------------------------------------------------------------


class _Counted(DocumentFiles):
    """Counts the writes per group; a group named `broken` fails."""

    def __init__(self, files: DocumentFiles) -> None:
        self.inner = files
        self.writes: list[tuple[str, int]] = []
        self.marks: list[list[str]] = []
        self.in_flight: Path | None = None

    def write(self, group: str, changesets: object) -> None:
        if self.in_flight is not None:
            self.marks.append(sorted(p.name for p in self.in_flight.iterdir()))
        given = list(changesets)  # type: ignore[call-overload]
        self.writes.append((group, len(given)))
        if group == "broken":
            raise DocumentsError("documents_damaged", file=group)
        self.inner.write(group, given)


def test_a_bundle_writes_each_file_once_in_the_order_it_came(
    files: DocumentFiles, folder: Path, tmp_path: Path
) -> None:
    counted = _Counted(files)
    counted.in_flight = tmp_path / "requests"
    counted.in_flight.mkdir()
    planner = Planner(counted, in_flight=counted.in_flight, wall=lambda: 1000.0)
    wishes = []
    for group, doc_id in [("b", 1), ("a", 1), ("b", 2), ("broken", 1), ("a", 2)]:
        changeset = Changeset([Put("items", doc_id, {"g": group})])
        wishes.append(_wish(group, changeset))
    planner.write_bundle(wishes)
    assert counted.writes == [("b", 2), ("a", 2), ("broken", 1)]
    assert [w.done.is_set() for w in wishes] == [True] * 5
    assert [w.error is not None for w in wishes] == [False, False, False, True, False]
    assert _stored(folder, "b") == {"items": {"1": {"g": "b"}, "2": {"g": "b"}}}
    assert counted.marks[0][0].endswith("-0-documents")
    assert list(counted.in_flight.iterdir()) == []  # removed after each write
    counts = planner.counts
    assert (counts.bundles, counts.changes, counts.writes, counts.failed) == (1, 5, 3, 1)
    assert (counts.last_bundle, counts.largest_bundle) == (5, 5)


def test_an_unexpected_error_is_never_answered_as_written(tmp_path: Path) -> None:
    class Faulty(DocumentFiles):
        def write(self, group: str, changesets: object) -> None:  # noqa: ARG002
            raise RuntimeError(group)

    planner = Planner(Faulty(tmp_path, ConfigFiles(tmp_path), tmp_path))
    wish = _wish("a", Changeset([Put("t", 1, {})]))
    planner.write_bundle([wish])
    assert wish.done.is_set()
    assert wish.error is not None
    assert wish.error.message_key == "documents_unwritable"
    assert planner.counts.failed == 1


def test_the_mark_tells_the_watcher_the_limit_and_the_start(tmp_path: Path) -> None:
    seen: list[dict[str, float]] = []
    in_flight = tmp_path / "requests"
    in_flight.mkdir()

    class Looking(DocumentFiles):
        def write(self, group: str, changesets: object) -> None:  # noqa: ARG002
            seen.extend(json.loads(p.read_text()) for p in in_flight.iterdir())

    planner = Planner(Looking(tmp_path, ConfigFiles(tmp_path), tmp_path), in_flight=in_flight,
                      wall=lambda: 1234.5)  # fmt: skip
    planner.write_bundle([_wish("a", Changeset([Put("t", 1, {})]))])
    assert seen == [{"limit": WRITE_LIMIT_SECONDS, "since": 1234.5}]


def _wish(group: str, changes: Changeset) -> _Wish:
    return _Wish(group, changes)


def test_senders_get_their_answer_once_written(served: tuple[Planner, Path], folder: Path) -> None:
    _, path = served
    client = PlannerClient(path)
    with transaction(lambda changes: client.write("system", changes)) as change:
        change.put("tools", 1, {"name": "exiftool"})
    assert Documents.of(group_file(folder, "system")).get("tools", 1) == {"name": "exiftool"}


def test_many_senders_at_once_lose_nothing_and_are_bundled(
    served: tuple[Planner, Path], folder: Path
) -> None:
    planner, path = served
    client = PlannerClient(path)

    def send(first: int) -> None:
        for doc_id in range(first, first + 20):
            client.write("system", Changeset([Put("items", doc_id, {"n": doc_id})]))

    senders = [threading.Thread(target=send, args=(n * 100,)) for n in range(1, 9)]
    for sender in senders:
        sender.start()
    for sender in senders:
        sender.join(30)
    assert len(Documents.of(group_file(folder, "system")).all("items")) == 160
    assert planner.counts.changes == 160
    assert planner.counts.bundles <= 160
    assert planner.counts.largest_bundle <= BUNDLE_MOST


def test_the_socket_lets_as_many_senders_wait_as_the_kernel_allows(
    files: DocumentFiles, tmp_path: Path
) -> None:
    """64 senders at once, none accepted yet: each gets in, none is turned away (`EAGAIN`)."""
    path = tmp_path / "planner.sock"
    server = _Server(str(path), Planner(files, in_flight=tmp_path / "run"))
    senders: list[socket.socket] = []
    try:
        for _ in range(min(64, listen_backlog())):
            sender = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            senders.append(sender)
            sender.setblocking(False)
            sender.connect(str(path))  # raises BlockingIOError once the queue is full
    finally:
        for sender in senders:
            sender.close()
        server.server_close()
    assert len(senders) == min(64, listen_backlog())


def test_the_backlog_is_the_kernels_or_pythons_most(tmp_path: Path) -> None:
    limit = tmp_path / "somaxconn"
    limit.write_text("4096\n")
    assert listen_backlog(limit) == 4096
    limit.write_text("garbage")
    assert listen_backlog(limit) == socket.SOMAXCONN
    assert listen_backlog(tmp_path / "none") == socket.SOMAXCONN


def test_a_sender_gets_the_planners_error(served: tuple[Planner, Path], folder: Path) -> None:
    _, path = served
    folder.mkdir(exist_ok=True)
    group_file(folder, "system").write_bytes(b"{")
    with pytest.raises(DocumentsError) as raised:
        PlannerClient(path).write("system", Changeset([Put("a", 1, {})]))
    assert raised.value.message_key == "documents_damaged"
    assert str(raised.value.params["file"]).endswith("system.tinydb")


@pytest.mark.parametrize(
    "line",
    [b"{\n", b"[]\n", b'{"group": "No", "changes": []}\n', b'{"group": "a", "changes": [{}]}\n'],
)
def test_a_request_the_planner_does_not_know_is_refused(
    served: tuple[Planner, Path], line: bytes
) -> None:
    _, path = served
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.connect(str(path))
        connection.sendall(line)
        answer = orjson.loads(connection.makefile("rb").readline())
    assert answer["error"] == "documents_change_refused"


def test_the_counts_are_written_for_metrics(served: tuple[Planner, Path], tmp_path: Path) -> None:
    planner, path = served
    PlannerClient(path).write("system", Changeset([Put("a", 1, {})]))
    planner._write_counts(force=True)
    counts = read_planner_counts(tmp_path / "run" / "counts.json")
    assert counts is not None
    assert (counts.changes, counts.writes, counts.failed) == (1, 1, 0)
    assert read_planner_counts(tmp_path / "missing.json") is None


def test_a_sender_waits_for_a_planner_that_starts_late(
    files: DocumentFiles, folder: Path, tmp_path: Path
) -> None:
    path = tmp_path / "late.sock"
    errors: list[BaseException] = []

    def send() -> None:
        try:
            PlannerClient(path).write("system", Changeset([Put("a", 1, {"late": True})]))
        except BaseException as error:
            errors.append(error)

    sender = threading.Thread(target=send)
    sender.start()
    sender.join(0.3)
    assert sender.is_alive()
    stop, ready = threading.Event(), threading.Event()
    planner = threading.Thread(target=Planner(files).serve, args=(path, stop, ready))
    planner.start()
    sender.join(10)
    stop.set()
    planner.join(10)
    assert errors == []
    assert Documents.of(group_file(folder, "system")).get("a", 1) == {"late": True}


def test_a_sender_gives_up_after_its_hold(tmp_path: Path) -> None:
    now = [0.0]
    client = PlannerClient(
        tmp_path / "nobody.sock",
        hold=1.0,
        clock=lambda: now[0],
        sleep=lambda s: now.__setitem__(0, now[0] + s),
    )
    with pytest.raises(DocumentsError) as raised:
        client.write("system", Changeset([Put("a", 1, {})]))
    assert raised.value.message_key == "documents_planner_unreachable"


def test_an_ending_planner_writes_what_waits_and_answers_no_new_sender(
    files: DocumentFiles, folder: Path
) -> None:
    planner = Planner(files)
    waiting = [threading.Thread(target=planner.take, args=("system", Changeset([Put("a", n, {})])))
               for n in (1, 2)]  # fmt: skip
    for thread in waiting:
        thread.start()
    stop = threading.Event()
    stop.set()
    while planner._queue.qsize() < 2:  # both queued before the end
        time.sleep(0.01)
    planner.run(stop)
    for thread in waiting:
        thread.join(5)
    assert len(Documents.of(group_file(folder, "system")).all("a")) == 2
    assert planner.take("system", Changeset([Put("a", 3, {})])) is False


def test_an_answer_that_never_came_is_sent_again(tmp_path: Path) -> None:
    """The planner ended after it read the change: the sender sends it again, which does no harm."""
    path = tmp_path / "flaky.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(path))
    listener.listen()
    lines: list[bytes] = []

    def first_without_answer() -> None:
        connection, _ = listener.accept()
        with connection:
            lines.append(connection.makefile("rb").readline())
        connection, _ = listener.accept()
        with connection:
            lines.append(connection.makefile("rb").readline())
            connection.sendall(b'{"ok": true}\n')

    thread = threading.Thread(target=first_without_answer)
    thread.start()
    PlannerClient(path).write("system", Changeset([Put("a", 1, {"n": 1})]))
    thread.join(5)
    listener.close()
    assert len(lines) == 2
    assert lines[0] == lines[1]
