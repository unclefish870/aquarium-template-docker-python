"""The command line's steward and its client (DAT-11, CTR-15): calls announced, marked, restarted.

The steward's answers are called directly, and through its HTTP over a real Unix socket served by
the standard library, as the client sees Granian.
"""

import asyncio
import http.server
import json
import logging
import socketserver
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.entrypoints.cli import steward as steward_module
from app.entrypoints.cli.calls import (
    CALL_VARIABLE,
    CALLS_VARIABLE,
    COMMAND,
    JOB,
    LINE,
    Call,
    Calls,
    CallsError,
    announced,
    call_of,
    calls_of,
)
from app.entrypoints.cli.steward import CallSteward, Message
from app.entrypoints.web.steward_state import Places, read_counts
from app.kernel.events import Event
from app.platform import request_ids
from app.platform.serve_state import ServeState
from app.platform.watcher_state import FROZEN, MEMORY, WatcherState


@pytest.fixture
def places(tmp_path: Path) -> Places:
    found = Places(
        role="cli",
        sockets=tmp_path / "web",
        in_flight=tmp_path / "requests",
        state=tmp_path / "state.json",
        counts=tmp_path / "steward" / "cli-counts.json",
        complaint=tmp_path / "steward" / "cli-complaint.json",
        spool=tmp_path / "steward" / "cli-events.jsonl",
        watcher=tmp_path / "watcher" / "state.json",
    )
    for folder in (found.sockets, found.in_flight, found.counts.parent):
        folder.mkdir()
    return found


class _Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def _marks(places: Places) -> dict[str, dict[str, object]]:
    return {
        mark.name: json.loads(mark.read_text(encoding="utf-8"))
        for mark in places.in_flight.iterdir()
    }


def test_a_call_gets_a_request_id_and_its_process_marks_it_until_it_ends(places: Places) -> None:
    steward = CallSteward(places, wall=lambda: 1234.5)
    key = steward.begin({"kind": COMMAND, "what": "new user", "restartable": True})
    assert steward.counts.requests == 1
    assert _marks(places) == {}  # no process yet
    steward.running(key, 4711)
    mark = f"4711-0-{request_ids.text(key)}"
    # Until its work begins it waits for the person at the terminal: no limit.
    assert _marks(places) == {mark: {"kind": COMMAND, "limit": None, "since": None}}
    steward.working(key, 10.0)
    assert _marks(places) == {mark: {"kind": COMMAND, "limit": 10.0, "since": 1234.5}}
    assert steward.ended(key, signal=None) is False
    assert _marks(places) == {}
    assert key not in steward.calls


def test_a_call_of_a_running_process_is_marked_at_once(places: Places) -> None:
    steward = CallSteward(places)
    key = steward.begin({"kind": JOB, "what": "job 3", "pid": 99})
    assert list(_marks(places)) == [f"99-0-{request_ids.text(key)}"]


def test_a_restartable_call_starts_again_once_then_it_is_a_poison_call(
    places: Places, caplog: pytest.LogCaptureFixture
) -> None:
    steward = CallSteward(places)
    key = steward.begin({"kind": COMMAND, "what": "new user", "restartable": True})
    steward.running(key, 10)
    with caplog.at_level(logging.WARNING):
        assert steward.ended(key, signal=9) is True
    assert [r.msg for r in caplog.records] == [Event.STEWARD_CALL_RESTARTED]
    assert caplog.records[0].__dict__["request_id"] == request_ids.text(key)
    assert _marks(places) == {}  # the next process marks it anew
    steward.running(key, 11)
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        assert steward.ended(key, signal=9) is False
    assert [r.msg for r in caplog.records] == [Event.STEWARD_CALL_POISON]
    assert (steward.counts.resent, steward.counts.poison, steward.counts.lost) == (
        1,
        1,
        {"ended": 2},
    )
    assert key not in steward.calls
    assert _marks(places) == {}


def test_a_call_the_watcher_ended_after_a_freeze_starts_again_and_is_no_poison(
    places: Places, caplog: pytest.LogCaptureFixture
) -> None:
    steward = CallSteward(places)
    key = steward.begin({"kind": COMMAND, "what": "new user", "restartable": True})
    places.watcher.parent.mkdir()
    for pid in (10, 11, 12):  # three freezes in a row
        steward.running(key, pid)
        WatcherState(pid=5, killed={str(pid): FROZEN}).write(places.watcher)
        with caplog.at_level(logging.WARNING):
            assert steward.ended(key, signal=9) is True
    assert [r.msg for r in caplog.records] == [Event.STEWARD_CALL_RESTARTED] * 3
    assert (steward.counts.poison, steward.counts.lost) == (0, {"recovered": 3})
    assert steward.calls[key].ends == 0


def test_a_call_the_oom_killer_ended_starts_again_and_the_third_time_not_but_is_no_poison(
    places: Places, caplog: pytest.LogCaptureFixture
) -> None:
    steward = CallSteward(places)
    key = steward.begin({"kind": COMMAND, "what": "new user", "restartable": True})
    places.watcher.parent.mkdir()
    for pid, again in ((10, True), (11, True), (12, False)):
        steward.running(key, pid)
        WatcherState(pid=5, ended={str(pid): MEMORY}).write(places.watcher)
        with caplog.at_level(logging.WARNING):
            assert steward.ended(key, signal=9) is again
    assert [r.msg for r in caplog.records] == [Event.STEWARD_CALL_RESTARTED] * 2 + [
        Event.STEWARD_CALL_NOT_RESTARTED
    ]
    assert caplog.records[-1].__dict__["why"] == MEMORY
    assert (steward.counts.poison, steward.counts.lost) == (0, {"memory": 3})


def test_the_steward_waits_for_the_watcher_to_tell_how_a_call_s_process_ended(
    places: Places,
) -> None:
    steward = CallSteward(places)
    key = steward.begin({"kind": COMMAND, "what": "new user", "restartable": True})
    steward.running(key, 10)
    places.watcher.parent.mkdir()
    WatcherState(pid=5).write(places.watcher)  # the watcher runs, and has not heard of it yet
    later = WatcherState(pid=5, ended={"10": MEMORY})
    threading.Timer(0.3, later.write, args=(places.watcher,)).start()
    path = f"/calls/{request_ids.text(key)}/ended"
    status, body = asyncio.run(_asgi(steward, "POST", path, b'{"signal": 9}'))
    assert (status, json.loads(body)) == (200, {"again": True})
    assert steward.counts.lost == {"memory": 1}


def test_a_call_that_read_the_standard_input_is_not_started_again(
    places: Places, caplog: pytest.LogCaptureFixture
) -> None:
    steward = CallSteward(places)
    key = steward.begin({"kind": COMMAND, "what": "restore", "restartable": False})
    with caplog.at_level(logging.WARNING):
        assert steward.ended(key, signal=9) is False
    assert [r.msg for r in caplog.records] == [Event.STEWARD_CALL_NOT_RESTARTED]
    assert steward.counts.resent == 0


def test_a_call_whose_process_ended_without_a_word_is_given_up(
    places: Places, caplog: pytest.LogCaptureFixture
) -> None:
    clock = _Clock()
    alive = {7: True}
    steward = CallSteward(places, clock=clock, alive=lambda pid: alive[pid])
    key = steward.begin({"kind": LINE, "what": "dir user", "pid": 7})
    steward.sweep()
    alive[7] = False
    steward.sweep()  # noticed now, given up only after LOST_SECONDS
    assert key in steward.calls
    clock.now += steward_module.LOST_SECONDS
    with caplog.at_level(logging.WARNING):
        steward.sweep()
    assert key not in steward.calls
    assert [r.msg for r in caplog.records] == [Event.STEWARD_CALL_LOST]
    assert _marks(places) == {}
    assert steward.counts.lost == {"ended": 1}


def test_a_call_whose_announcer_ended_before_its_process_ran_is_given_up(places: Places) -> None:
    """The parent announced the call and was killed before it started the command (`docker exec`
    lost its connection): the call must not count as a worker for as long as `serve` runs."""
    clock = _Clock()
    alive = {40: True}
    steward = CallSteward(places, clock=clock, alive=lambda pid: alive[pid])
    key = steward.begin({"kind": COMMAND, "what": "new user", "parent": 40})
    steward.sweep()
    assert key in steward.calls  # its announcer lives: it may start the process yet
    alive[40] = False
    steward.sweep()
    clock.now += steward_module.LOST_SECONDS
    steward.sweep()
    assert key not in steward.calls
    assert steward.counts.lost == {"ended": 1}


def test_a_call_whose_process_ended_waits_for_its_living_announcer(places: Places) -> None:
    """BAK-04, DAT-11: `serve` ended the call's process for a restore's switch; its parent asks
    to start it again and gets 503 until the switch is over, however long that takes. The call
    stays while the parent lives, and goes once the parent is gone too."""
    clock = _Clock()
    alive = {7: True, 40: True}
    steward = CallSteward(places, clock=clock, alive=lambda pid: alive[pid])
    key = steward.begin(
        {"kind": COMMAND, "what": "restore", "pid": 7, "parent": 40, "restartable": True}
    )
    alive[7] = False
    for _ in range(3):  # a long switch
        steward.sweep()
        clock.now += steward_module.LOST_SECONDS
    assert key in steward.calls
    assert steward.ended(key, signal=15) is True  # the switch is over: it starts again
    steward.running(key, 8)
    alive[8] = False
    alive[40] = False
    steward.sweep()
    clock.now += steward_module.LOST_SECONDS
    steward.sweep()
    assert key not in steward.calls
    assert steward.counts.lost == {"ended": 2}


def test_the_counts_name_the_calls_that_run_as_workers(places: Places) -> None:
    steward = CallSteward(places)
    steward.begin({"kind": COMMAND, "what": "status"})
    steward.begin({"kind": COMMAND, "what": "dir user"})
    steward.write()
    counts = read_counts(places.counts)
    assert counts is not None
    assert (counts.requests, counts.workers) == (2, 2)


async def _asgi(steward: CallSteward, method: str, path: str, body: bytes) -> tuple[int, bytes]:
    queue = [{"type": "http.request", "body": body, "more_body": False}]
    sent: list[Message] = []

    async def receive() -> Message:
        return queue.pop(0)

    async def send(message: Message) -> None:
        sent.append(message)

    await steward({"type": "http", "method": method, "path": path}, receive, send)
    return sent[0]["status"], b"".join(m.get("body", b"") for m in sent[1:])


@pytest.mark.parametrize(
    ("method", "path", "body", "status"),
    [
        ("GET", "/ready", b"", 204),
        ("POST", "/calls", b'{"kind": "command", "what": "status"}', 200),
        ("POST", "/calls", b'{"kind": "other", "what": "status"}', 400),
        ("POST", "/calls", b'{"kind": "command"}', 400),
        ("POST", "/calls", b"[1]", 400),
        ("POST", "/calls", b"no json", 400),
        ("POST", "/calls", b" " * (steward_module.BODY_LIMIT + 1), 413),
        ("POST", "/calls/0123456789abcdef/ended", b'{"code": 0}', 404),
        ("POST", "/elsewhere", b"{}", 404),
        ("GET", "/calls", b"", 404),
    ],
)
def test_the_steward_answers_what_fits_and_refuses_the_rest(
    places: Places, method: str, path: str, body: bytes, status: int
) -> None:
    assert asyncio.run(_asgi(CallSteward(places), method, path, body))[0] == status


def test_an_ending_needs_an_exit_code_or_a_signal(places: Places) -> None:
    steward = CallSteward(places)
    key = request_ids.text(steward.begin({"kind": COMMAND, "what": "status"}))
    refused = asyncio.run(_asgi(steward, "POST", f"/calls/{key}/ended", b"{}"))
    assert refused[0] == 400
    assert asyncio.run(_asgi(steward, "POST", f"/calls/{key}/running", b'{"pid": 0}'))[0] == 400
    working = asyncio.run(_asgi(steward, "POST", f"/calls/{key}/working", b'{"limit": -1}'))
    assert working[0] == 400


class _Handler(http.server.BaseHTTPRequestHandler):
    """Serves the steward's answers over a Unix socket, as Granian serves its ASGI application."""

    steward: CallSteward

    def do_GET(self) -> None:
        self._answer("GET")

    def do_POST(self) -> None:
        self._answer("POST")

    def _answer(self, method: str) -> None:
        size = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(size) if size else b""
        status, answer = self.steward.answer(method, self.path, json.loads(raw) if raw else {})
        content = b"" if status == 204 else json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def address_string(self) -> str:
        return "socket"

    def log_message(self, *_args: object) -> None:
        return


class _UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


@pytest.fixture
def served(places: Places, tmp_path: Path) -> Iterator[tuple[CallSteward, Path]]:
    steward = CallSteward(places)
    handler = type("Handler", (_Handler,), {"steward": steward})
    socket = tmp_path / "steward-cli.sock"
    server = _UnixServer(str(socket), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield steward, socket
    finally:
        server.shutdown()
        server.server_close()


def test_the_client_announces_runs_and_ends_a_call_over_the_socket(
    served: tuple[CallSteward, Path], places: Places
) -> None:
    steward, socket = served
    calls = Calls(socket)
    assert calls.ready()
    key = calls.begin(COMMAND, "new user", restartable=True)
    calls.running(key, 4711)
    calls.working(key, 10.0)
    assert list(_marks(places)) == [f"4711-0-{request_ids.text(key)}"]
    assert calls.ended(key, signal=9) is True  # restartable: once
    calls.running(key, 4712)
    assert calls.ended(key, code=0) is False
    assert steward.calls == {}


def test_a_block_announces_a_call_of_this_process_and_its_end(
    served: tuple[CallSteward, Path], places: Places
) -> None:
    steward, socket = served
    with announced(Calls(socket), "schedule", "schedule") as key:
        assert key in steward.calls
        assert next(iter(_marks(places).values()))["limit"] == 10.0
    assert steward.calls == {}
    with announced(None, "schedule", "schedule") as nothing:
        assert nothing is None


def test_the_client_waits_for_a_steward_that_is_not_there_and_then_gives_up(
    tmp_path: Path,
) -> None:
    waited: list[float] = []
    now = [0.0]

    def sleep(seconds: float) -> None:
        waited.append(seconds)
        now[0] += seconds

    calls = Calls(tmp_path / "nobody.sock", hold=0.2, clock=lambda: now[0], sleep=sleep)
    assert not calls.ready()
    with pytest.raises(CallsError, match="no steward"):
        calls.begin(COMMAND, "status")
    assert sum(waited) >= 0.2


def test_the_child_finds_its_call_and_nothing_else_counts_as_one(tmp_path: Path) -> None:
    call = Call(request_ids.new_key(), 2, tmp_path / "steward-cli.sock", "poison", 9)
    assert call_of({CALL_VARIABLE: call.variable()}) == call
    assert call_of({}) is None
    for broken in ("no json", "[1]", '{"id": "x", "attempt": 1, "socket": "/s"}'):
        assert call_of({CALL_VARIABLE: broken}) is None
    zero = json.dumps({"id": request_ids.text(call.key), "attempt": 0, "socket": "/s"})
    assert call_of({CALL_VARIABLE: zero}) is None
    found = calls_of({CALLS_VARIABLE: str(tmp_path / "s.sock")})
    assert found is not None
    assert found.socket == tmp_path / "s.sock"
    assert calls_of({}) is None


def test_while_a_restore_switches_no_call_begins_or_starts_again(
    served: tuple[CallSteward, Path], places: Places
) -> None:
    """BAK-04: the steward answers 503 and the client waits; a call that ends is answered."""
    steward, socket = served
    calls = Calls(socket)
    key = calls.begin(COMMAND, "restore", restartable=True)
    calls.running(key, 4711)
    ServeState(restoring="stopping").write(places.state)
    with pytest.raises(steward_module._RefusedError):
        steward.answer("POST", "/calls", {"kind": COMMAND, "what": "status"})
    began: list[int] = []
    waiting = threading.Thread(target=lambda: began.append(calls.begin(COMMAND, "status")))
    waiting.start()
    time.sleep(0.3)
    assert began == []  # it waits for the end of the switch
    ServeState(restoring="").write(places.state)
    waiting.join(10)
    assert len(began) == 1
    ServeState(restoring="switching").write(places.state)
    assert calls.ended(began[0], code=0) is False  # an end is no start
    restarted: list[bool] = []
    again = threading.Thread(target=lambda: restarted.append(calls.ended(key, signal=9)))
    again.start()
    time.sleep(0.3)
    assert restarted == []
    places.state.unlink()
    again.join(10)
    assert restarted == [True]
