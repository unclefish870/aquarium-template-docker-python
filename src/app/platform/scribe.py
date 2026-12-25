"""The scribe: the one writer of the program's documents (DAT-07).

Its own process (app/scribing.py): `serve` runs it as a child, the command line's deputy beside its
steward while `serve` does not run. Every process sends its changes over the scribe's Unix socket
(`ScribeClient`): one changeset of one file per request, a line of JSON. The scribe keeps one
queue in the order the changes came (fair: none overtakes another), takes what waits, up to
`BUNDLE_MOST`, and writes each file once for all of them (`DocumentFiles.write`): under the file's
lock (platform/locks.py), read as it is now, every change applied in order, written atomically
with `fsync` (platform/config_files.py). Only then does each sender get its answer.

A change sets or deletes a document under its ID (platform/document_record.py). A changeset that
names a version the document no longer has is left out of the write, and only its sender hears
`changed_meanwhile`; the others of the bundle are written. When the scribe
ends in the middle, its senders get no answer and send the same change again, to the scribe
`serve` starts anew: whether the first one was written or not, the result is the same. Each
changeset carries an ID, the same in every try, and the file notes the IDs written within
`APPLIED_SECONDS` in its table `_scribe` (`JOURNAL`), in the same write: a changeset sent again
that was written already is confirmed without being applied again, so that changesets of one
bundle, sent again in another order, never undo the order in which they were written, and one
with a version that another changed since hears that it was written, not `changed_meanwhile`. A
sender waits at most `HOLD_SECONDS` for a scribe that answers.

A process without a scribe writes itself, through the same code under the same lock: the
preparing child of `serve` (it runs while the scribe does not, also for a restore's switch), a
command line that runs without announcement (app/entrypoints/cli/parent.py), and the tests. Which
way a process writes, its parent says with `SCRIBE_VARIABLE`.

Every write also holds `WRITERS_LOCK` shared, and a restore's switch holds it exclusively while it
moves `documents/` (BAK-04): with `serve` stopped a restore runs beside the deputy of another
command, whose scribe keeps running. A write between the two moves would make a new
`documents/` that stops the restored one from moving in, and one read before the switch and
written after it would put the documents of before into the restored folder.

The scribe is registered for the watcher (platform/watched.py): while it writes, a mark in the
folder of the running requests says since when, and a write beyond `WRITE_LIMIT_SECONDS` has the
watcher log its stacks and end it, as a hanging request. It opens no database. Its counts (the
queue, the size of the bundles, the time of the writes) go to a file for `/metrics`.
"""

import contextlib
import json
import logging
import os
import queue
import secrets
import socket
import socketserver
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Any (QUA-02): documents are schemaless by definition (DAT-07).
from typing import Any

from app.kernel.errors import AppError, ChangedMeanwhileError
from app.kernel.events import Event
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.document_record import Changeset, from_wire
from app.platform.documents import GROUP, DocumentsError, encode, group_file, read_file
from app.platform.files import decode_json, encode_json, parse_json

logger = logging.getLogger(__name__)

# Set by a parent that runs a scribe: its socket.
SCRIBE_VARIABLE = "AQUARIUM_SCRIBE"
# How long a sender waits for a scribe that answers.
HOLD_SECONDS = 60.0
# The table of a file that notes the IDs of the changesets written to it, and how long each stays:
# longer than any sender sends the same changeset again.
JOURNAL = "_scribe"
APPLIED_SECONDS = 5 * HOLD_SECONDS
# The most IDs a file notes; beyond, the oldest go. A changeset sent again after its ID went still
# names the versions it read, so that it is refused instead of written twice.
APPLIED_MOST = 1_000
_JOURNAL_ID = "1"
_ID_MOST = 2**63 - 1
# The largest changeset in one request, as the largest request body the stewards take.
MOST_BYTES = 8 * 1024 * 1024
# The most changesets in one bundle.
BUNDLE_MOST = 256
# A write beyond this has the watcher end the scribe (entrypoints/watcher.py).
WRITE_LIMIT_SECONDS = 10.0
# How often the counts are written.
COUNTS_SECONDS = 1.0
# The socket belongs to the program's group, as the stewards' sockets.
SOCKET_MODE = 0o660
# The kernel's most connections waiting to be accepted, per network namespace: the container's.
SOMAXCONN = Path("/proc/sys/net/core/somaxconn")
_RETRY_SECONDS = 0.05
_LOOK_SECONDS = 0.2
_ANSWER_MOST = 64 * 1024
_MARK = "documents"
# The message of a changeset left out for another version, which its sender raises as such.
_CHANGED = "changed_meanwhile"
# The lock in the lock folder that every write holds shared and a restore's switch exclusively.
WRITERS_LOCK = "documents.lock"

type Write = Callable[[str, Changeset], None]
"""Writes the changeset of one group of documents."""


class DocumentFiles:
    """The code that writes the documents, in the scribe or, without one, in the process itself.

    Args:
        folder: The documents' folder, `AppPaths.documents`.
        config: The writer of the config volume.
        locks: The lock folder, `AppPaths.locks`.
    """

    def __init__(
        self,
        folder: Path,
        config: ConfigFiles,
        locks: Path,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self._folder = folder
        self._config = config
        self._locks = locks
        self._wall = wall

    def write(
        self, group: str, changesets: Sequence[Changeset]
    ) -> list[ChangedMeanwhileError | None]:
        """Applies changesets to a group's file in one write, under the file's lock.

        Returns:
            For each changeset `None`, or why it was left out: a document it names has another
            version (document_record.py). One whose ID the file notes as written is `None`
            without being applied again.

        Raises:
            DocumentsError: `documents_damaged`, the file is damaged; `documents_unwritable`,
                it cannot be written.
            AdapterError: `config_volume_full` and other errors of the writer of /config.
        """
        path = group_file(self._folder, group)
        refused: list[ChangedMeanwhileError | None] = []
        with (
            locks.held(writers_lock(self._locks), shared=True),
            locks.held(self._locks / f"{path.name}.lock"),
        ):
            tables, _ = read_file(path)
            applied = _applied(tables, self._wall())
            changed = False
            for changes in changesets:
                if changes.id is not None and str(changes.id) in applied:
                    refused.append(None)  # written before the scribe ended: confirmed only
                    continue
                try:
                    changes.execute(tables)
                except ChangedMeanwhileError as error:
                    refused.append(error)
                    continue
                refused.append(None)
                changed = True
                if changes.id is not None:
                    applied[str(changes.id)] = self._wall()
            if not changed:
                return refused  # nothing to write
            if applied:
                tables[JOURNAL] = {
                    _JOURNAL_ID: {"applied": _newest(applied)}
                }  # beyond, the oldest go
            else:
                tables.pop(JOURNAL, None)
            content = encode(tables)
            try:
                self._config.write(self._config.relative(path), content)
            except OSError as error:
                raise DocumentsError("documents_unwritable", file=str(path)) from error
        return refused

    def discard_damaged(self, group: str) -> None:
        """Removes a group's file when it is damaged, for documents that can be made again.

        Under the locks of a write, and only while it is damaged: another process may have written
        it anew meanwhile, and a restore may be replacing the documents.
        """
        path = group_file(self._folder, group)
        with (
            locks.held(writers_lock(self._locks), shared=True),
            locks.held(self._locks / f"{path.name}.lock"),
        ):
            try:
                read_file(path)
            except DocumentsError:
                self._config.remove(self._config.relative(path))

    def write_one(self, group: str, changes: Changeset) -> None:
        """Applies one changeset, for a process that writes itself (`Write`).

        Raises:
            ChangedMeanwhileError: A document it names has another version.
        """
        refused = self.write(group, [changes])[0]
        if refused is not None:
            raise refused


def _applied(tables: Mapping[str, Any], now: float) -> dict[str, float]:
    """The IDs of the changesets the file notes as written within `APPLIED_SECONDS`.

    The journal counts by the wall clock, which the file keeps across processes: an entry stays
    while it is less than `APPLIED_SECONDS` away from now either way, so that a clock set back
    keeps no entry longer than that.
    """
    noted = tables.get(JOURNAL, {}).get(_JOURNAL_ID, {}).get("applied")
    if not isinstance(noted, dict):
        return {}
    return {
        key: at
        for key, at in noted.items()
        if isinstance(at, int | float) and abs(now - at) < APPLIED_SECONDS
    }


def _newest(applied: Mapping[str, float]) -> dict[str, float]:
    """The journal to write: the newest `APPLIED_MOST` IDs."""
    return dict(sorted(applied.items(), key=lambda item: item[1])[-APPLIED_MOST:])


def writers_lock(locks: Path) -> Path:
    """The lock every writer of the documents holds shared while it writes (`WRITERS_LOCK`)."""
    return locks / WRITERS_LOCK


def writer_of(environ: Mapping[str, str], files: DocumentFiles) -> Write:
    """How this process writes documents: through the scribe its parent named, or itself."""
    given = environ.get(SCRIBE_VARIABLE)
    return ScribeClient(Path(given)).write if given else files.write_one


class ScribeClient:
    """Sends changesets to the scribe and waits until they are written.

    Args:
        socket: The scribe's socket.
        hold: How long a changeset waits for a scribe that answers.
        clock: Monotonic seconds; tests pass their own.
        sleep: Waits between two tries; tests pass their own.
    """

    def __init__(
        self,
        socket: Path,
        *,
        hold: float = HOLD_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.socket = socket
        self._hold = hold
        self._clock = clock
        self._sleep = sleep

    def write(self, group: str, changes: Changeset) -> None:
        """Sends a changeset of a group; sends it again until the scribe answers.

        Raises:
            DocumentsError: The scribe refused it or could not write it, with its reason; or
                `documents_scribe_unreachable`, no answer within `hold`.
            ChangedMeanwhileError: A document it names has another version.
        """
        if changes.id is None:  # the same in every try: sent again, it is written once
            changes.id = secrets.randbelow(_ID_MOST) + 1
        wired = {"group": group, "changes": changes.wire(), "id": changes.id}
        payload = encode_json(wired) + b"\n"
        deadline = self._clock() + self._hold
        while True:
            answer = self._send(payload, deadline)
            if answer is not None:
                break
            if self._clock() >= deadline:
                raise DocumentsError("documents_scribe_unreachable", socket=str(self.socket))
            self._sleep(_RETRY_SECONDS)
        if answer.get("ok") is True:
            return
        key, params = answer.get("error"), answer.get("params")
        if not isinstance(key, str) or not isinstance(params, dict):
            raise DocumentsError("documents_scribe_unreachable", socket=str(self.socket))
        given = {str(k): str(v) for k, v in params.items()}
        if key == _CHANGED:
            raise ChangedMeanwhileError(key, **given)
        raise DocumentsError(key, **given)

    def _send(self, payload: bytes, deadline: float) -> dict[str, Any] | None:
        """One try: the scribe's answer, `None` without one (not there, ended in the middle)."""
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                connection.settimeout(max(_LOOK_SECONDS, deadline - self._clock()))
                connection.connect(str(self.socket))
                connection.sendall(payload)
                with connection.makefile("rb") as answers:
                    line = answers.readline(_ANSWER_MOST)
        except OSError:
            return None
        if not line.endswith(b"\n"):
            return None
        try:
            answer = decode_json(line)
        except json.JSONDecodeError:
            return None
        return answer if isinstance(answer, dict) else None


@dataclass(slots=True)
class ScribeCounts:
    """What the scribe counted since it started, for `/metrics`.

    Attributes:
        queue: Changesets waiting now.
        changes: Changesets taken.
        bundles: Bundles written.
        writes: Files written.
        failed: Changesets not written, for a damaged or unwritable file.
        last_bundle: Changesets in the last bundle.
        largest_bundle: Changesets in the largest bundle.
        write_seconds: Seconds spent writing files.
        last_write_seconds: Seconds of the last write of a file.
    """

    queue: int = 0
    changes: int = 0
    bundles: int = 0
    writes: int = 0
    failed: int = 0
    last_bundle: int = 0
    largest_bundle: int = 0
    write_seconds: float = 0.0
    last_write_seconds: float = 0.0


def read_scribe_counts(path: Path) -> ScribeCounts | None:
    """The counts of the scribe; `None` while none runs or the file is damaged."""
    try:
        raw = parse_json(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(raw, dict):
        return None
    try:
        return ScribeCounts(**raw)
    except TypeError:
        return None


@dataclass(slots=True)
class _Wish:
    """A changeset waiting for its write."""

    group: str
    changes: Changeset
    done: threading.Event = field(default_factory=threading.Event)
    error: AppError | None = None


class Scribe:
    """Takes the changesets of every process and writes them, bundled per file.

    Args:
        files: The code that writes.
        in_flight: The folder of the running requests' marks, which the watcher reads; `None`
            without a watcher, as in tests.
        counts: The file of its counts; `None` for none.
        clock: Monotonic seconds; tests pass their own.
        wall: Wall seconds for the mark; tests pass their own.
    """

    def __init__(
        self,
        files: DocumentFiles,
        *,
        in_flight: Path | None = None,
        counts: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self._files = files
        self._in_flight = in_flight
        self._counts_file = counts
        self._clock = clock
        self._wall = wall
        self._queue: queue.Queue[_Wish] = queue.Queue()
        self._accepting = threading.Lock()
        self._closing = False
        self.counts = ScribeCounts()
        self._counted = -COUNTS_SECONDS

    def serve(
        self, path: Path, stop: threading.Event, ready: threading.Event | None = None
    ) -> None:
        """Answers on its socket until `stop` is set; then writes what waits and ends.

        Args:
            path: The socket; one a killed scribe left is replaced.
            stop: Set to end.
            ready: Set once the socket takes changesets.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)  # a killed scribe's
        server = _Server(str(path), self)
        try:
            path.chmod(SOCKET_MODE)
            listening = threading.Thread(  # no database: the scribe opens none
                target=server.serve_forever, args=(_LOOK_SECONDS,), name="scribe-socket"
            )
            listening.start()
            if ready is not None:
                ready.set()
            self.run(stop)
            server.shutdown()
            listening.join()
        finally:
            server.server_close()  # waits for the senders' threads, which have their answers
            path.unlink(missing_ok=True)

    def run(self, stop: threading.Event) -> None:
        """Writes the bundles until `stop` is set and nothing waits any more."""
        while True:
            if stop.is_set():
                with self._accepting:
                    self._closing = True  # a later sender gets no answer and sends again
            try:
                first = self._queue.get(timeout=_LOOK_SECONDS)
            except queue.Empty:
                self._write_counts()
                if self._closing:
                    break
                continue
            bundle = [first]
            while len(bundle) < BUNDLE_MOST:
                try:
                    bundle.append(self._queue.get_nowait())
                except queue.Empty:
                    break
            self.write_bundle(bundle)
        self._write_counts(force=True)

    def take(self, group: str, changes: Changeset) -> AppError | bool | None:
        """Queues a changeset and waits for its write; `False` when the scribe ends."""
        wish = _Wish(group, changes)
        with self._accepting:
            if self._closing:
                return False
            self._queue.put(wish)
        wish.done.wait()
        return wish.error

    def write_bundle(self, bundle: Sequence[_Wish]) -> None:
        """Writes each file of a bundle once, in the order its first changeset came."""
        counts = self.counts
        counts.bundles += 1
        counts.changes += len(bundle)
        counts.last_bundle = len(bundle)
        counts.largest_bundle = max(counts.largest_bundle, len(bundle))
        by_group: dict[str, list[_Wish]] = {}
        for wish in bundle:
            by_group.setdefault(wish.group, []).append(wish)
        try:
            for group, wishes in by_group.items():
                self._write_group(group, wishes)
        finally:
            for wish in bundle:
                wish.done.set()
        counts.queue = self._queue.qsize()
        self._write_counts()

    def _write_group(self, group: str, wishes: list[_Wish]) -> None:
        began = self._clock()
        mark = self._mark()
        try:
            refused = self._files.write(group, [wish.changes for wish in wishes])
            for wish, error in zip(wishes, refused, strict=True):
                wish.error = error
        except Exception as error:  # a fault of its own too: the senders never hear "written"
            unexpected = not isinstance(error, AppError)
            known = (
                error
                if isinstance(error, AppError)
                else DocumentsError("documents_unwritable", file=group)
            )
            logger.log(
                logging.ERROR if unexpected else logging.WARNING,
                Event.DOCUMENTS_NOT_WRITTEN,
                extra={"group": group, "error": known.message_key, "changes": len(wishes)},
                exc_info=unexpected,
            )
            self.counts.failed += len(wishes)
            for wish in wishes:
                wish.error = known
        finally:
            if mark is not None:
                mark.unlink(missing_ok=True)  # not /config: the mark in /run
        seconds = self._clock() - began
        self.counts.writes += 1
        self.counts.write_seconds += seconds
        self.counts.last_write_seconds = seconds

    def _mark(self) -> Path | None:
        """The mark of a running write, for the watcher's request watch."""
        if self._in_flight is None:
            return None
        mark = self._in_flight / f"{os.getpid()}-0-{_MARK}"
        content = json.dumps({"limit": WRITE_LIMIT_SECONDS, "since": self._wall()})
        try:
            mark.write_text(content, encoding="utf-8")  # not /config: the mark in /run
        except OSError:
            logger.debug("mark of a write not written", exc_info=True)
            return None
        return mark

    def _write_counts(self, *, force: bool = False) -> None:
        path = self._counts_file
        now = self._clock()
        if path is None or (not force and now - self._counted < COUNTS_SECONDS):
            return
        self._counted = now
        self.counts.queue = self._queue.qsize()
        temporary = path.with_name(f"{path.name}.tmp")
        try:
            temporary.write_text(
                json.dumps(asdict(self.counts)), encoding="utf-8"
            )  # not /config: /run
            temporary.replace(path)  # not /config: the counts in /run
        except OSError:
            logger.debug("scribe counts not written", exc_info=True)


def listen_backlog(somaxconn: Path = SOMAXCONN) -> int:
    """The most senders that may wait to be accepted: as many as the kernel allows.

    Python listens with 5; many senders at once then find the queue full and must try again
    (`EAGAIN`), and which one gets in is chance. The kernel caps a larger number to its own
    limit anyway; the sender's retry stays for what lies beyond it.
    """
    try:
        return max(1, int(somaxconn.read_text(encoding="ascii")))
    except OSError, ValueError:
        return socket.SOMAXCONN


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """The scribe's socket: a thread per sender, which queues its changeset and waits."""

    daemon_threads = False
    block_on_close = True

    def __init__(self, address: str, scribe: Scribe) -> None:
        self.scribe = scribe
        self.request_queue_size = listen_backlog()  # read by `server_activate`'s `listen`
        super().__init__(address, _Sender)


class _Sender(socketserver.StreamRequestHandler):
    """One sender: a line of JSON in, a line of JSON out once its changeset is written."""

    server: _Server

    def handle(self) -> None:
        line = self.rfile.readline(MOST_BYTES + 1)
        try:
            group, changes = _request(line)
        except DocumentsError as error:
            self._answer(error)
            return
        result = self.server.scribe.take(group, changes)
        if result is False:
            return  # the scribe ends: no answer, the sender sends again
        self._answer(result if isinstance(result, AppError) else None)

    def _answer(self, error: AppError | None) -> None:
        if error is None:
            answer: dict[str, Any] = {"ok": True}
        else:
            answer = {
                "error": error.message_key,
                "params": {k: str(v) for k, v in error.params.items()},
            }
        with contextlib.suppress(OSError):  # the sender gave up meanwhile
            self.wfile.write(encode_json(answer) + b"\n")


def _request(line: bytes) -> tuple[str, Changeset]:
    """The group and the changeset of a sender's line.

    Raises:
        DocumentsError: `documents_change_refused`, too large, no JSON or not the scribe's form.
    """
    if not line.endswith(b"\n"):
        raise DocumentsError("documents_change_refused", detail="too large or incomplete")
    try:
        given = decode_json(line)
    except json.JSONDecodeError as error:
        raise DocumentsError("documents_change_refused", detail="no JSON") from error
    if not isinstance(given, dict):
        raise DocumentsError("documents_change_refused", detail="no object")
    group = given.get("group")
    if not isinstance(group, str) or not GROUP.fullmatch(group):
        raise DocumentsError("documents_change_refused", detail="no group")
    changes = from_wire(given.get("changes"))
    key = given.get("id")
    if key is not None and (not isinstance(key, int) or isinstance(key, bool) or key < 1):
        raise DocumentsError("documents_change_refused", detail="no changeset ID")
    changes.id = key
    return group, changes
