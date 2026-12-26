"""The steward (DAT-11, CTR-15): a request reaches the program once, the caller only waits longer.

The workers are `httpx2.MockTransport`s; the state of `serve` is a real state file, the marks of
running requests real files.
"""

import asyncio
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx2
import pytest

from app.entrypoints.web import steward as steward_module
from app.entrypoints.web import steward_state  # aquarium:block external-access
from app.entrypoints.web.steward import BODY_LIMIT, InFlight, Message, Steward
from app.entrypoints.web.steward_state import Places, read_counts, waiting_seconds
from app.kernel.events import Event
from app.kernel.paths import AppPaths  # aquarium:block external-access
from app.platform import request_ids
from app.platform.i18n import Translator
from app.platform.serve_state import ServeState
from app.platform.waiting_board import board_path
from app.platform.watcher_state import FROZEN, HARD, MEMORY, STUCK, WatcherState
from conftest import logged

TEXTS = {
    "en": {
        "offline.recovering": "Recovering. Request ID {request_id}",
        "offline.poison": "Poison. Request ID {request_id}",
        "offline.too_large": "Too large.",
    },
    "de": {
        "offline.recovering": "Erholt sich. Anfrage-Kennung {request_id}",
        "offline.poison": "Gift. Anfrage-Kennung {request_id}",
        "offline.too_large": "Zu groß.",
    },
}
MARKED = {"X-Aquarium-Answer": "program", "Content-Type": "application/json"}

type Handler = Callable[[str, httpx2.Request], object]


class _Flowing(httpx2.AsyncByteStream):
    """A body that flows, as a worker's does; the mock's own bodies come already read."""

    def __init__(self, body: bytes) -> None:
        self._body = body

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield self._body


def _answer(
    status: int, headers: dict[str, str] | None = None, body: object = None
) -> httpx2.Response:
    """A worker's answer, marked as the program's unless `headers` say otherwise."""
    content = b"" if body is None else json.dumps(body).encode()
    return httpx2.Response(
        status, headers=MARKED if headers is None else headers, stream=_Flowing(content)
    )


@dataclass
class Workers:
    """The fake workers: one handler for all, told which worker got the request."""

    handler: Handler
    seen: list[tuple[str, httpx2.Request]] = field(default_factory=list)

    def connect(self, socket: Path) -> httpx2.AsyncBaseTransport:
        name = f"web-{socket.stem}"

        async def answer(request: httpx2.Request) -> httpx2.Response:
            self.seen.append((name, request))
            result = self.handler(name, request)
            if asyncio.iscoroutine(result):
                result = await result
            assert isinstance(result, httpx2.Response)
            return result

        return httpx2.MockTransport(answer)


@pytest.fixture
def places(tmp_path: Path) -> Places:
    found = Places(
        role="web",
        sockets=tmp_path / "web",
        in_flight=tmp_path / "requests",
        state=tmp_path / "state.json",
        counts=tmp_path / "steward" / "counts.json",
        complaint=tmp_path / "steward" / "complaint.json",
        spool=tmp_path / "steward" / "events.jsonl",
        watcher=tmp_path / "watcher" / "state.json",
    )
    for folder in (found.sockets, found.in_flight, found.counts.parent):
        folder.mkdir()
    return found


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """Short times, so that a test of a wait waits a moment."""
    monkeypatch.setattr(steward_module, "LOOK_SECONDS", 0.005)
    monkeypatch.setattr(steward_module, "STATE_SECONDS", 0.0)
    monkeypatch.setattr(steward_module, "DELIVERY_SECONDS", 0.2)
    monkeypatch.setattr(steward_module, "DEADLINE_SECONDS", 0.6)
    monkeypatch.setattr(steward_module, "COMPLAIN_SECONDS", 0.1)


def _run_workers(places: Places, pids: dict[str, int], draining: tuple[str, ...] = ()) -> None:
    for name in pids:
        (places.sockets / f"{name.removeprefix('web-')}.sock").touch()
    ServeState(
        pids={**pids, "steward": 1}, draining=list(draining), workers=len(pids) - len(draining)
    ).write(places.state)


def _steward(
    places: Places, workers: Workers, alive: Callable[[int], bool] = lambda _p: True
) -> Steward:
    return Steward(
        places,
        2,
        Translator(TEXTS, "en"),
        connect=workers.connect,
        in_flight=InFlight(places.in_flight, alive),
    )


@dataclass
class Sent:
    """What the steward sent the caller."""

    status: int
    headers: dict[str, str]
    body: bytes

    def json(self) -> dict[str, object]:
        loaded = json.loads(self.body)
        assert isinstance(loaded, dict)
        return loaded


async def _call(  # noqa: PLR0913 - one per part of a request
    steward: Steward,
    *,
    method: str = "POST",
    path: str = "/api/v1/thing",
    body: bytes = b"{}",
    headers: tuple[tuple[str, str], ...] = (),
    pieces: int = 1,
) -> Sent:
    size = len(body) // pieces + 1
    chunks = [body[i : i + size] for i in range(0, len(body), size)] or [b""]
    queue = [
        {"type": "http.request", "body": chunk, "more_body": n < len(chunks) - 1}
        for n, chunk in enumerate(chunks)
    ]
    sent: list[Message] = []

    async def receive() -> Message:
        return queue.pop(0)

    async def send(message: Message) -> None:
        sent.append(message)

    all_headers = [("content-length", str(len(body))), ("host", "example.org"), *headers]
    scope: Message = {
        "type": "http",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(n.encode(), v.encode()) for n, v in all_headers],
        "client": ("192.0.2.7", 51000),
    }
    await steward(scope, receive, send)
    start = sent[0]
    return Sent(
        start["status"],
        {n.decode(): v.decode() for n, v in start["headers"]},
        b"".join(m.get("body", b"") for m in sent[1:]),
    )


def test_a_marked_answer_reaches_the_caller_with_its_request_id_and_without_the_mark(
    places: Places,
) -> None:
    _run_workers(places, {"web-1": 101})
    workers = Workers(lambda _name, _request: _answer(201, body={"ok": 1}))
    steward = _steward(places, workers)
    sent = asyncio.run(
        _call(steward, headers=(("x-request-id", "0" * 15 + "1"), ("x-aquarium-client", "evil")))
    )
    assert (sent.status, sent.json()) == (201, {"ok": 1})
    assert "x-aquarium-answer" not in sent.headers
    ((_, request),) = workers.seen
    key = request_ids.key_of(request.headers["x-request-id"])
    assert key is not None and key != 1  # the steward's own ID, never the caller's
    assert sent.headers["x-request-id"] == request.headers["x-request-id"]
    assert request.headers["x-aquarium-client"] == "192.0.2.7"
    assert (request.headers["host"], request.headers["content-length"]) == ("example.org", "2")


@pytest.mark.parametrize(
    "first",
    [
        _answer(502, {}),  # not the program's: a Granian of its own
        _answer(503, {**MARKED, "Retry-After": "0"}),  # a conflict that lasted
    ],
)
def test_an_answer_that_is_no_answer_of_the_program_is_sent_again_with_the_same_id(
    places: Places, first: httpx2.Response
) -> None:
    _run_workers(places, {"web-1": 101})
    answers = [first, _answer(200, body={})]
    workers = Workers(lambda _name, _request: answers.pop(0))
    steward = _steward(places, workers)
    sent = asyncio.run(_call(steward))
    assert sent.status == 200
    ids = {request.headers["x-request-id"] for _, request in workers.seen}
    assert len(workers.seen) == 2 and len(ids) == 1
    assert steward.counts.resent == 1


def test_a_request_the_program_never_began_is_sent_again_after_the_delivery_wait(
    places: Places,
) -> None:
    _run_workers(places, {"web-1": 101, "web-2": 102})

    async def handler(name: str, _request: httpx2.Request) -> httpx2.Response:
        if name == "web-1":
            await asyncio.sleep(5)  # lost before the program: never marked as running
        return _answer(200, body={})

    workers = Workers(handler)
    steward = _steward(places, workers)
    sent = asyncio.run(_call(steward))
    assert sent.status == 200
    assert [name for name, _ in workers.seen] == ["web-1", "web-2"]
    assert steward.counts.lost == {"undelivered": 1}


def test_a_request_late_at_every_worker_is_sent_again_as_undelivered_only_once(
    places: Places, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A worker short of CPU may begin a request late; more copies would only add to the load."""
    monkeypatch.setattr(steward_module, "DELIVERY_SECONDS", 0.2)
    monkeypatch.setattr(steward_module, "DEADLINE_SECONDS", 2.0)  # it answers before
    _run_workers(places, {"web-1": 101, "web-2": 102})

    async def handler(_name: str, _request: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(0.5)  # late everywhere, never marked as running in time
        return _answer(200, body={})

    workers = Workers(handler)
    steward = _steward(places, workers)
    sent = asyncio.run(_call(steward))
    assert sent.status == 200
    assert [name for name, _ in workers.seen] == ["web-1", "web-2"]
    assert steward.counts.lost == {"undelivered": 1}


def test_a_request_sent_again_that_no_worker_begins_still_ends_at_the_deadline(
    places: Places, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The patient second try waits without the delivery wait, never past the deadline."""
    monkeypatch.setattr(steward_module, "DELIVERY_SECONDS", 0.1)
    monkeypatch.setattr(steward_module, "DEADLINE_SECONDS", 0.6)
    _run_workers(places, {"web-1": 101, "web-2": 102})

    async def handler(_name: str, _request: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(30)  # accepted, never begun, never answered
        return _answer(200, body={})

    workers = Workers(handler)
    steward = _steward(places, workers)
    began = time.monotonic()
    sent = asyncio.run(_call(steward))
    assert sent.status == 503
    assert time.monotonic() - began < 5
    assert steward.counts.gave_up == 1


def test_a_request_the_program_runs_is_not_sent_again_while_it_runs(places: Places) -> None:
    _run_workers(places, {"web-1": 101})

    async def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        (places.in_flight / f"101-7-{request.headers['x-request-id']}").touch()
        await asyncio.sleep(0.4)  # longer than the delivery wait, but begun
        return _answer(200, body={})

    workers = Workers(handler)
    sent = asyncio.run(_call(_steward(places, workers)))
    assert sent.status == 200
    assert len(workers.seen) == 1


def test_a_request_that_ended_a_worker_twice_is_a_poison_request(places: Places) -> None:
    _run_workers(places, {"web-1": 101})

    def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        (places.in_flight / f"999-7-{request.headers['x-request-id']}").touch()
        raise httpx2.RemoteProtocolError("the worker ended", request=request)

    workers = Workers(handler)
    steward = _steward(places, workers, alive=lambda pid: pid != 999)
    sent = asyncio.run(_call(steward))
    assert sent.status == 500
    problem = sent.json()
    assert problem["type"] == "urn:aquarium:poison-request"
    assert problem["request_id"] == sent.headers["x-request-id"]
    assert len(workers.seen) == 2
    assert list(places.in_flight.iterdir()) == []  # the dead worker's marks are gone
    assert steward.counts.poison == 1


def test_a_worker_the_watcher_ended_after_a_freeze_counts_for_no_poison(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    places.watcher.parent.mkdir(parents=True, exist_ok=True)
    tries: list[int] = []

    def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        tries.append(1)
        if len(tries) <= 3:  # three freezes: the watcher ended the worker each time
            pid = 900 + len(tries)
            killed = {str(900 + n): FROZEN for n in range(1, len(tries) + 1)}
            WatcherState(pid=5, generation=len(tries) + 1, killed=killed).write(places.watcher)
            (places.in_flight / f"{pid}-7-{request.headers['x-request-id']}").touch()
            raise httpx2.RemoteProtocolError("the worker ended", request=request)
        return _answer(200, body={})

    steward = _steward(places, Workers(handler), alive=lambda pid: pid < 900)
    sent = asyncio.run(_call(steward))
    assert sent.status == 200
    assert len(tries) == 4
    assert steward.counts.poison == 0
    assert steward.counts.lost == {"recovered": 3}


def test_a_worker_the_watcher_ended_for_a_stuck_request_counts_for_poison(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    places.watcher.parent.mkdir(parents=True, exist_ok=True)

    def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        WatcherState(pid=5, killed={"999": STUCK}).write(places.watcher)
        (places.in_flight / f"999-7-{request.headers['x-request-id']}").touch()
        raise httpx2.RemoteProtocolError("the worker ended", request=request)

    steward = _steward(places, Workers(handler), alive=lambda pid: pid != 999)
    sent = asyncio.run(_call(steward))
    assert sent.status == 500
    assert steward.counts.poison == 1


def _ended_by_memory(
    places: Places, tries: int
) -> Callable[[str, httpx2.Request], httpx2.Response]:
    """Workers the kernel's OOM killer ends under the first `tries` tries, then one answers."""
    places.watcher.parent.mkdir(parents=True, exist_ok=True)
    seen: list[int] = []

    def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        seen.append(1)
        if len(seen) <= tries:
            pid = 900 + len(seen)
            ended = {str(900 + n): MEMORY for n in range(1, len(seen) + 1)}
            WatcherState(pid=5, ended=ended).write(places.watcher)
            (places.in_flight / f"{pid}-7-{request.headers['x-request-id']}").touch()
            raise httpx2.RemoteProtocolError("the worker ended", request=request)
        return _answer(200, body={})

    return handler


def test_a_worker_the_oom_killer_ended_counts_for_no_poison(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    steward = _steward(places, Workers(_ended_by_memory(places, 2)), alive=lambda pid: pid < 900)
    sent = asyncio.run(_call(steward))
    assert sent.status == 200
    assert steward.counts.poison == 0
    assert steward.counts.lost == {"memory": 2}


def test_a_request_whose_worker_the_oom_killer_ended_three_times_is_answered_503(
    places: Places, events: pytest.LogCaptureFixture
) -> None:
    _run_workers(places, {"web-1": 101})
    workers = Workers(_ended_by_memory(places, 5))
    steward = _steward(places, workers, alive=lambda pid: pid < 900)
    sent = asyncio.run(_call(steward))
    assert sent.status == 503
    assert sent.headers["retry-after"]
    assert len(workers.seen) == 3
    assert (steward.counts.poison, steward.counts.gave_up) == (0, 1)
    assert logged(events, Event.STEWARD_GAVE_UP)["why"] == "memory"


def test_the_steward_waits_for_the_watcher_to_tell_how_a_worker_ended(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    places.watcher.parent.mkdir(parents=True, exist_ok=True)
    WatcherState(pid=5).write(places.watcher)  # the watcher runs, and has not heard of it yet
    tries: list[int] = []

    def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        tries.append(1)
        if len(tries) == 1:
            (places.in_flight / f"901-7-{request.headers['x-request-id']}").touch()
            later = WatcherState(pid=5, ended={"901": MEMORY})
            threading.Timer(0.3, later.write, args=(places.watcher,)).start()
            raise httpx2.RemoteProtocolError("the worker ended", request=request)
        return _answer(200, body={})

    steward = _steward(places, Workers(handler), alive=lambda pid: pid < 900)
    sent = asyncio.run(_call(steward))
    assert sent.status == 200
    assert steward.counts.lost == {"memory": 1}


def test_a_worker_that_ends_just_after_its_connection_broke_is_seen_ended_by_memory(
    places: Places,
) -> None:
    # A process closes its connections a moment before it has ended: the steward hears of the break
    # while the worker still seems to run, and must not take its end for a refused connection.
    _run_workers(places, {"web-1": 101})
    places.watcher.parent.mkdir(parents=True, exist_ok=True)
    WatcherState(pid=5, ended={"901": MEMORY}).write(places.watcher)
    broke: list[float] = []

    def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        if not broke:
            (places.in_flight / f"901-7-{request.headers['x-request-id']}").touch()
            broke.append(time.monotonic())
            raise httpx2.RemoteProtocolError("the worker ended", request=request)
        return _answer(200, body={})

    def alive(pid: int) -> bool:  # 901 ends 0.3 s after its connection broke
        return pid < 900 or (pid == 901 and time.monotonic() - broke[0] < 0.3)

    steward = _steward(places, Workers(handler), alive=alive)
    sent = asyncio.run(_call(steward))
    assert sent.status == 200
    assert steward.counts.lost == {"memory": 1}


def test_a_broken_connection_of_a_worker_that_runs_on_is_refused_after_a_moment(
    places: Places, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(steward_module, "ENDING_SECONDS", 0.3)
    _run_workers(places, {"web-1": 101})
    tries: list[float] = []

    def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        tries.append(time.monotonic())
        if len(tries) == 1:
            (places.in_flight / f"101-7-{request.headers['x-request-id']}").touch()
            raise httpx2.RemoteProtocolError("the connection broke", request=request)
        return _answer(200, body={})

    steward = _steward(places, Workers(handler))  # every worker runs on
    sent = asyncio.run(_call(steward))
    assert sent.status == 200
    assert steward.counts.lost == {"refused": 1}
    assert tries[1] - tries[0] >= 0.3


@pytest.mark.texts
def test_a_zombie_is_no_running_worker() -> None:
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        deadline = time.monotonic() + 10
        while steward_module._alive(child.pid) and time.monotonic() < deadline:
            time.sleep(0.01)
        stat = Path(f"/proc/{child.pid}/stat").read_text(encoding="ascii")
        assert stat.rpartition(")")[2].split()[0] == "Z"  # ended, not yet collected
        assert not steward_module._alive(child.pid)
    finally:
        child.wait()
    assert steward_module._alive(os.getpid())


def test_a_crash_the_watcher_saw_counts_for_poison(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    places.watcher.parent.mkdir(parents=True, exist_ok=True)

    def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        WatcherState(pid=5, ended={"999": HARD}).write(places.watcher)
        (places.in_flight / f"999-7-{request.headers['x-request-id']}").touch()
        raise httpx2.RemoteProtocolError("the worker ended", request=request)

    steward = _steward(places, Workers(handler), alive=lambda pid: pid != 999)
    sent = asyncio.run(_call(steward))
    assert sent.status == 500
    assert steward.counts.lost == {"ended": 2}


def test_a_lost_connection_without_a_mark_is_tried_again_and_no_poison(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    tries: list[int] = []

    def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        tries.append(1)
        if len(tries) < 4:
            raise httpx2.ConnectError("restarting", request=request)
        return _answer(200, body={})

    sent = asyncio.run(_call(_steward(places, Workers(handler))))
    assert sent.status == 200
    assert len(tries) == 4


def test_without_a_worker_the_request_is_held_and_the_caller_gets_503_with_its_id_at_last(
    places: Places,
) -> None:
    _run_workers(places, {})
    steward = _steward(places, Workers(lambda _n, _r: _answer(200)))
    sent = asyncio.run(_call(steward))
    assert (sent.status, sent.headers["retry-after"]) == (503, "5")
    assert sent.headers["content-type"] == "application/problem+json"
    problem = sent.json()
    assert problem["type"] == "urn:aquarium:recovering"
    assert problem["detail"] == f"Recovering. Request ID {problem['request_id']}"
    assert (steward.counts.held, steward.counts.gave_up) == (1, 1)


def test_a_browser_page_gets_a_page_in_its_language_that_asks_again(places: Places) -> None:
    _run_workers(places, {})
    steward = _steward(places, Workers(lambda _n, _r: _answer(200)))
    headers = (("accept", "text/html,*/*"), ("accept-language", "de-DE,de;q=0.9,en;q=0.5"))
    sent = asyncio.run(_call(steward, method="GET", body=b"", headers=headers))
    assert sent.status == 503
    page = sent.body.decode()
    assert '<html lang="de">' in page and "Erholt sich." in page
    assert 'http-equiv="refresh"' in page
    assert sent.headers["content-security-policy"] == "default-src 'none'"


@pytest.mark.parametrize(
    ("accept", "language"),
    [
        ("pt-BR,en;q=0.8", "pt-br"),
        ("zh-Hans,en;q=0.8", "zh-hans"),
        ("zh-Hans-CN,en;q=0.8", "zh-hans"),
        ("zh-Hant-TW,de;q=0.5", "de"),
        ("de-DE,en;q=0.8", "de"),
        ("fr-CA,fr;q=0.9", "en"),
    ],
)
def test_a_language_with_a_region_or_a_script_is_found_whole(
    places: Places, accept: str, language: str
) -> None:
    """`pt-BR` finds `pt-br` before `pt`, `zh-Hans-CN` `zh-hans`, `de-DE` falls back to `de`."""
    _run_workers(places, {})
    texts = {code: TEXTS["en"] for code in ("en", "de", "pt-br", "zh-hans")}
    workers = Workers(lambda _n, _r: _answer(200))
    steward = Steward(
        places,
        2,
        Translator(texts, "en"),
        connect=workers.connect,
        in_flight=InFlight(places.in_flight, lambda _p: True),
    )
    headers = (("accept", "text/html,*/*"), ("accept-language", accept))
    sent = asyncio.run(_call(steward, method="GET", body=b"", headers=headers))
    assert f'<html lang="{language}">' in sent.body.decode()


def test_the_requests_wait_for_a_worker_that_comes(places: Places) -> None:
    _run_workers(places, {})
    steward = _steward(places, Workers(lambda _n, _r: _answer(200)))

    async def later() -> Sent:
        call = asyncio.ensure_future(_call(steward))
        await asyncio.sleep(0.1)
        _run_workers(places, {"web-1": 101})
        return await call

    assert asyncio.run(later()).status == 200
    assert steward.counts.held == 1


def test_requests_that_wait_for_a_place_are_served_in_the_order_they_came(places: Places) -> None:
    """A request that comes while others wait never takes a place before them (no starving)."""
    _run_workers(places, {"web-1": 101})  # two threads: one place

    async def handler(_name: str, _request: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(0.01)  # the place is taken longer than a request comes
        return _answer(200)

    workers = Workers(handler)
    steward = _steward(places, workers)
    count = 16

    async def arriving() -> list[Sent]:
        calls = []
        for number in range(count):
            calls.append(asyncio.ensure_future(_call(steward, headers=(("x-test", str(number)),))))
            await asyncio.sleep(0.002)  # faster than a place frees, and than a waiter looks
        return list(await asyncio.gather(*calls))

    assert {sent.status for sent in asyncio.run(arriving())} == {200}
    served = [int(request.headers["x-test"]) for _, request in workers.seen]
    assert served == list(range(count))


def test_a_place_that_frees_goes_to_the_first_waiting_at_once(
    places: Places, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The waiting are woken when a place frees; they do not wait for their next look."""
    monkeypatch.setattr(steward_module, "LOOK_SECONDS", 0.4)  # far longer than the test's wait
    _run_workers(places, {"web-1": 101})
    holding = asyncio.Event()

    async def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        if request.headers["x-test"] == "first":
            await holding.wait()
        return _answer(200)

    steward = _steward(places, Workers(handler))

    async def run() -> float:
        first = asyncio.ensure_future(_call(steward, headers=(("x-test", "first"),)))
        await asyncio.sleep(0.02)
        second = asyncio.ensure_future(_call(steward, headers=(("x-test", "second"),)))
        await asyncio.sleep(0.05)  # it waits for the place
        assert not second.done()
        freed = asyncio.get_running_loop().time()
        holding.set()
        await asyncio.gather(first, second)
        return asyncio.get_running_loop().time() - freed

    assert asyncio.run(run()) < 0.2


def test_a_request_that_gives_up_leaves_the_line_and_the_next_one_goes(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    holding = asyncio.Event()

    async def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        if request.headers["x-test"] == "first":
            await holding.wait()
        return _answer(200)

    steward = _steward(places, Workers(handler))

    async def run() -> int:
        first = asyncio.ensure_future(_call(steward, headers=(("x-test", "first"),)))
        await asyncio.sleep(0.01)
        gone = asyncio.ensure_future(_call(steward, headers=(("x-test", "gone"),)))
        await asyncio.sleep(0.01)
        last = asyncio.ensure_future(_call(steward, headers=(("x-test", "last"),)))
        await asyncio.sleep(0.02)
        assert steward._queue.waiting == 2
        gone.cancel()
        await asyncio.sleep(0.02)
        assert steward._queue.waiting == 1
        holding.set()
        assert (await asyncio.gather(first, last))[1].status == 200
        return steward._queue.waiting

    assert asyncio.run(run()) == 0
    assert steward._queue.seconds(0.0) == 0.0


@pytest.mark.parametrize("pieces", [1, 4])
def test_a_body_over_8_mib_is_refused_with_413_and_never_sent(places: Places, pieces: int) -> None:
    _run_workers(places, {"web-1": 101})
    workers = Workers(lambda _n, _r: _answer(200))
    steward = _steward(places, workers)
    sent = asyncio.run(_call(steward, body=b"x" * (BODY_LIMIT + 1), pieces=pieces))
    assert sent.status == 413
    assert sent.json()["type"] == "urn:aquarium:too-large"
    assert workers.seen == []


def test_a_body_of_8_mib_is_taken_whole(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    workers = Workers(lambda _n, _r: _answer(200))
    sent = asyncio.run(_call(_steward(places, workers), body=b"x" * BODY_LIMIT, pieces=3))
    assert sent.status == 200
    assert len(workers.seen[0][1].content) == BODY_LIMIT


def test_requests_go_to_the_worker_with_the_fewest_open_ones(places: Places) -> None:
    _run_workers(places, {"web-1": 101, "web-2": 102})

    async def handler(_name: str, request: httpx2.Request) -> httpx2.Response:
        (places.in_flight / f"101-1-{request.headers['x-request-id']}").touch()
        await asyncio.sleep(0.05)
        return _answer(200)

    workers = Workers(handler)
    steward = _steward(places, workers)

    async def three() -> None:
        await asyncio.gather(*(_call(steward) for _ in range(4)))

    asyncio.run(three())
    names = sorted(name for name, _ in workers.seen)
    assert names == ["web-1", "web-1", "web-2", "web-2"]


def test_a_worker_being_drained_gets_no_new_request(places: Places) -> None:
    _run_workers(places, {"web-1": 101, "web-2": 102}, draining=("web-2",))
    workers = Workers(lambda _n, _r: _answer(200))
    steward = _steward(places, workers)
    for _ in range(3):
        asyncio.run(_call(steward))
    assert {name for name, _ in workers.seen} == {"web-1"}


def test_a_drained_worker_finishes_what_it_runs_and_the_counts_tell_serve(
    places: Places,
) -> None:
    """The regulator drains a worker; `serve` ends it once nothing is open at it."""
    _run_workers(places, {"web-2": 102})
    release = asyncio.Event()

    async def handler(name: str, request: httpx2.Request) -> httpx2.Response:
        pid = 101 if name == "web-1" else 102
        (places.in_flight / f"{pid}-1-{request.headers['x-request-id']}").touch()
        if name == "web-2":
            await release.wait()
        return _answer(200)

    workers = Workers(handler)
    steward = _steward(places, workers)

    async def drained() -> None:
        first = asyncio.ensure_future(_call(steward))  # to web-2, the only one
        await asyncio.sleep(0.02)
        _run_workers(places, {"web-1": 101, "web-2": 102})
        await _call(steward)  # web-1 has fewer open
        _run_workers(places, {"web-1": 101, "web-2": 102}, draining=("web-2",))
        await _call(steward)  # web-1 again, web-2 gets nothing new
        steward.write()
        counts = read_counts(places.counts)
        assert counts is not None
        assert (counts.draining, counts.open["web-2"]) == (["web-2"], 1)
        release.set()
        assert (await first).status == 200  # it ran to its end on the drained worker
        steward.write()

    asyncio.run(drained())
    assert [name for name, _ in workers.seen] == ["web-2", "web-1", "web-1"]
    counts = read_counts(places.counts)
    assert counts is not None
    assert counts.open == {"web-1": 0, "web-2": 0}
    assert counts.answered == 3


def test_a_drain_is_reported_without_any_request_coming(places: Places) -> None:
    """`serve` ends a drained worker once the counts say so; an idle steward must say it too."""
    _run_workers(places, {"web-1": 101, "web-2": 102})
    steward = _steward(places, Workers(lambda _n, _r: _answer(200)))

    async def idle() -> None:
        steward.write()
        _run_workers(places, {"web-1": 101, "web-2": 102}, draining=("web-2",))
        steward.write()

    asyncio.run(idle())
    counts = read_counts(places.counts)
    assert counts is not None
    assert (counts.draining, counts.open) == (["web-2"], {"web-1": 0, "web-2": 0})


def test_the_queue_and_the_busiest_moment_are_written_for_the_regulator(places: Places) -> None:
    """Requests that wait for a free worker: the regulator adds one after about two seconds."""
    _run_workers(places, {})
    steward = _steward(places, Workers(lambda _n, _r: _answer(200)))

    async def queued() -> None:
        calls = [asyncio.ensure_future(_call(steward)) for _ in range(3)]
        await asyncio.sleep(0.15)
        steward.write()
        counts = read_counts(places.counts)
        assert counts is not None
        assert counts.queue_seconds >= 0.1
        _run_workers(places, {"web-1": 101})
        await asyncio.gather(*calls)
        steward.write()

    asyncio.run(queued())
    counts = read_counts(places.counts)
    assert counts is not None
    assert counts.queue_seconds == 0.0  # none waits now
    assert counts.busy >= 1
    assert counts.short_busy >= 1  # none of them flowed


def test_a_worker_gets_its_short_requests_and_answers_that_flow_take_the_other_places(
    places: Places,
) -> None:
    """Long downloads never shut short requests out; one place stays for the watcher's `/health`."""
    _run_workers(places, {"web-1": 101, "web-2": 102})
    workers = steward_module.Workers(places, 8, Workers(lambda _n, _r: _answer(200)).connect, 2)
    workers.refresh(0.0)
    one, two = sorted(workers.all(), key=lambda w: w.name)
    one.open = 2  # its two short requests
    assert workers.pick(0.0) is two
    two.open = 2
    assert workers.pick(0.0) is None  # each has its short requests: the next one waits
    one.streams = 2  # web-1's two answers flow now: downloads
    assert workers.pick(0.0) is one
    one.open, one.streams = 7, 6  # six downloads and one short request: 7 of 8 threads
    assert workers.pick(0.0) is None  # the last thread stays for `/health`


def test_requests_that_wait_outside_the_program_are_no_short_ones(places: Places) -> None:
    """A worker whose requests wait for another service takes further ones (waiting board)."""
    _run_workers(places, {"web-1": 101, "web-2": 102})
    board = board_path(places.sockets, 101)
    board.write_bytes(b"\x00")
    workers = steward_module.Workers(places, 8, Workers(lambda _n, _r: _answer(200)).connect, 2)
    workers.refresh(0.0)
    one, two = sorted(workers.all(), key=lambda w: w.name)
    one.open, two.open = 3, 1
    assert workers.pick(0.0) is two  # web-1 has three short requests, web-2 one
    board.write_bytes(b"\x03")  # all three of web-1 wait for another service
    assert workers.pick(0.0) is one
    one.open = 7
    board.write_bytes(b"\x07")  # seven wait outside: no short one, but 7 of 8 threads
    assert workers.pick(0.0) is two  # the last thread stays for `/health`
    assert one.board is not None
    one.board.close()


class _Slow(httpx2.AsyncByteStream):
    """A body that flows for a while, as a long download does."""

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for _ in range(4):
            await asyncio.sleep(0.05)
            yield b"x" * 10


def test_an_answer_that_flows_long_is_no_request_that_waits(places: Places) -> None:
    """Only a request without the beginning of its answer waits; a download that flows does not."""
    _run_workers(places, {"web-1": 101})
    steward = _steward(
        places, Workers(lambda _n, _r: httpx2.Response(200, headers=MARKED, stream=_Slow()))
    )

    async def flowing() -> None:
        call = asyncio.ensure_future(_call(steward, method="GET", body=b""))
        await asyncio.sleep(0.15)  # beyond the complaint's 0.1 s, while the answer flows
        steward.write()
        assert not places.complaint.exists()
        assert (await call).body == b"x" * 40

    asyncio.run(flowing())


def test_the_counts_and_the_complaint_are_written_for_serve(places: Places) -> None:
    _run_workers(places, {})
    steward = _steward(places, Workers(lambda _n, _r: _answer(200)))

    async def waiting() -> None:
        call = asyncio.ensure_future(_call(steward))
        await asyncio.sleep(0.2)
        steward.write()
        assert waiting_seconds(places.complaint) >= 0.1
        await call
        steward.write()

    asyncio.run(waiting())
    assert not places.complaint.exists()
    counts = read_counts(places.counts)
    assert counts is not None
    assert (counts.requests, counts.gave_up, counts.held) == (1, 1, 1)


def test_a_cookie_of_one_caller_never_goes_with_the_request_of_another(places: Places) -> None:
    """A client of httpx2 would keep it in its jar; the steward talks to the transport alone."""
    _run_workers(places, {"web-1": 101})
    workers = Workers(lambda _n, _r: _answer(200, {**MARKED, "Set-Cookie": "sessionid=secret"}))
    steward = _steward(places, workers)
    first = asyncio.run(_call(steward))
    assert first.headers["set-cookie"] == "sessionid=secret"  # to its own caller
    asyncio.run(_call(steward))
    assert all("cookie" not in request.headers for _, request in workers.seen)
    source = Path(steward_module.__file__).read_text(encoding="utf-8")
    assert "AsyncClient" not in source


def test_a_worker_a_request_just_failed_on_gets_the_next_ones_only_when_no_other_is_free(
    places: Places,
) -> None:
    _run_workers(places, {"web-1": 101, "web-2": 102})

    async def handler(name: str, _request: httpx2.Request) -> httpx2.Response:
        if name == "web-1":
            await asyncio.sleep(5)  # frozen: nothing it gets ever begins
        return _answer(200)

    workers = Workers(handler)
    steward = _steward(places, workers)
    for _ in range(3):
        assert asyncio.run(_call(steward)).status == 200
    assert [name for name, _ in workers.seen] == ["web-1", "web-2", "web-2", "web-2"]


class _Breaking(httpx2.AsyncByteStream):
    """A body of which the worker sends some pieces, then ends."""

    def __init__(self, pieces: list[bytes], *, breaks: bool) -> None:
        self._pieces = pieces
        self._breaks = breaks

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for piece in self._pieces:
            yield piece
        if self._breaks:
            raise httpx2.RemoteProtocolError("peer closed connection without sending the rest")


FILE = bytes(range(256)) * 4  # 1024 bytes
TAG = '"1024-77"'


def _download(request: httpx2.Request, *, tag: str = TAG, breaks_at: int | None = None) -> object:
    """A worker's download of `FILE`, whole or from the range asked for, of the file `tag`."""
    wanted = request.headers.get("range")
    match = request.headers.get("if-match")
    if match is not None and match != tag:
        return _answer(412)
    first, last = 0, len(FILE) - 1
    headers = {**MARKED, "Accept-Ranges": "bytes", "ETag": tag}
    status = 200
    if wanted is not None:
        start, end = wanted.removeprefix("bytes=").split("-")
        first, last, status = int(start), int(end or last), 206
        headers["Content-Range"] = f"bytes {first}-{last}/{len(FILE)}"
    body = FILE[first : last + 1]
    headers["Content-Length"] = str(len(body))
    cut = len(body) if breaks_at is None else breaks_at
    pieces = [body[i : min(i + 100, cut)] for i in range(0, cut, 100)]
    return httpx2.Response(
        status, headers=headers, stream=_Breaking(pieces, breaks=cut < len(body))
    )


def test_a_download_whose_worker_ended_is_continued_with_range_and_if_match(
    places: Places,
) -> None:
    _run_workers(places, {"web-1": 101, "web-2": 102})
    tries: list[httpx2.Request] = []

    def handler(_name: str, request: httpx2.Request) -> object:
        tries.append(request)
        return _download(request, breaks_at=300 if len(tries) == 1 else None)

    steward = _steward(places, Workers(handler))
    sent = asyncio.run(_call(steward, method="GET", path="/api/v1/downloads/backup/a", body=b""))
    assert (sent.status, sent.body) == (200, FILE)  # the caller saw one answer, whole
    assert [r.headers.get("range") for r in tries] == [None, "bytes=300-1023"]
    assert tries[1].headers["if-match"] == TAG
    assert tries[1].headers["x-request-id"] == tries[0].headers["x-request-id"]
    steward.write()
    counts = read_counts(places.counts)
    assert counts is not None and counts.resumed == 1
    # The bytes the workers delivered, both parts: the watcher takes a worker whose answers flow
    # for alive.
    assert sum(counts.delivered.values()) == len(FILE)


def test_a_continued_range_keeps_the_end_the_caller_asked_for(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    tries: list[httpx2.Request] = []

    def handler(_name: str, request: httpx2.Request) -> object:
        tries.append(request)
        return _download(request, breaks_at=50 if len(tries) == 1 else None)

    steward = _steward(places, Workers(handler))
    sent = asyncio.run(
        _call(
            steward,
            method="GET",
            path="/api/v1/downloads/backup/a",
            body=b"",
            headers=(("range", "bytes=100-499"), ("if-range", TAG)),
        )
    )
    assert (sent.status, sent.body) == (206, FILE[100:500])
    assert tries[1].headers["range"] == "bytes=150-499"
    assert "if-range" not in tries[1].headers


def test_a_download_of_a_file_that_changed_meanwhile_ends_the_callers_connection(
    places: Places,
) -> None:
    _run_workers(places, {"web-1": 101})
    tries: list[httpx2.Request] = []

    def handler(_name: str, request: httpx2.Request) -> object:
        tries.append(request)
        if len(tries) == 1:
            return _download(request, breaks_at=300)
        return _download(request, tag='"1024-78"')  # another version: 412 to `If-Match`

    steward = _steward(places, Workers(handler))
    with pytest.raises(httpx2.TransportError):
        asyncio.run(_call(steward, method="GET", path="/api/v1/downloads/backup/a", body=b""))
    assert len(tries) == 2


def test_an_answer_that_cannot_be_continued_ends_the_callers_connection(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    calls: list[httpx2.Request] = []

    def handler(_name: str, request: httpx2.Request) -> object:
        calls.append(request)
        return httpx2.Response(200, headers=MARKED, stream=_Breaking([b"[1,"], breaks=True))

    steward = _steward(places, Workers(handler))
    with pytest.raises(httpx2.TransportError):
        asyncio.run(_call(steward, method="GET", path="/api/v1/thing", body=b""))
    assert len(calls) == 1  # no `Range`, no events: never asked again


def test_a_bounded_get_answer_whose_worker_dies_before_the_body_is_retried(places: Places) -> None:
    """DAT-11: a worker OOM-killed between headers and body of a bounded GET costs no caller 500."""
    _run_workers(places, {"web-1": 101, "web-2": 102})
    places.watcher.parent.mkdir(parents=True, exist_ok=True)
    calls: list[httpx2.Request] = []

    def handler(_name: str, request: httpx2.Request) -> object:
        calls.append(request)
        headers = {**MARKED, "Content-Length": "10"}
        if len(calls) == 1:
            WatcherState(pid=5, ended={"901": MEMORY}).write(places.watcher)
            (places.in_flight / f"901-7-{request.headers['x-request-id']}").touch()
            return httpx2.Response(200, headers=headers, stream=_Breaking([], breaks=True))
        return httpx2.Response(200, headers=headers, stream=_Flowing(b"0123456789"))

    steward = _steward(places, Workers(handler), alive=lambda pid: pid < 900)
    sent = asyncio.run(_call(steward, method="GET", path="/llms.txt", body=b""))
    assert (sent.status, sent.body) == (200, b"0123456789")
    assert len(calls) == 2
    assert steward.counts.poison == 0
    assert steward.counts.lost[MEMORY] == 1
    assert steward.counts.resent == 1
    assert all(w.open == 0 for w in steward.workers.all())


def test_a_bounded_post_answer_whose_worker_dies_before_the_body_is_not_retried(
    places: Places,
) -> None:
    """DAT-11: a mutation whose headers already arrived may have committed and is never retried."""
    _run_workers(places, {"web-1": 101, "web-2": 102})
    calls: list[httpx2.Request] = []

    def handler(_name: str, request: httpx2.Request) -> object:
        calls.append(request)
        headers = {**MARKED, "Content-Length": "10"}
        return httpx2.Response(200, headers=headers, stream=_Breaking([], breaks=True))

    steward = _steward(places, Workers(handler))
    with pytest.raises(httpx2.TransportError):
        asyncio.run(_call(steward, method="POST", path="/api/v1/thing", body=b"{}"))
    assert len(calls) == 1


def test_a_bounded_get_answer_over_body_limit_is_not_buffered_or_retried(places: Places) -> None:
    _run_workers(places, {"web-1": 101})
    calls: list[httpx2.Request] = []

    def handler(_name: str, request: httpx2.Request) -> object:
        calls.append(request)
        headers = {**MARKED, "Content-Length": str(BODY_LIMIT + 1)}
        return httpx2.Response(200, headers=headers, stream=_Breaking([b"part"], breaks=True))

    steward = _steward(places, Workers(handler))
    with pytest.raises(httpx2.TransportError):
        asyncio.run(_call(steward, method="GET", path="/api/v1/big", body=b""))
    assert len(calls) == 1


def test_a_bounded_get_answer_whose_body_overflows_body_limit_is_retried(places: Places) -> None:
    _run_workers(places, {"web-1": 101, "web-2": 102})
    calls: list[httpx2.Request] = []

    def handler(_name: str, request: httpx2.Request) -> object:
        calls.append(request)
        headers = {**MARKED, "Content-Length": "4"}
        if len(calls) == 1:
            return httpx2.Response(200, headers=headers, stream=_Flowing(b"x" * (BODY_LIMIT + 1)))
        return httpx2.Response(200, headers=headers, stream=_Flowing(b"fine"))

    steward = _steward(places, Workers(handler))
    sent = asyncio.run(_call(steward, method="GET", path="/api/v1/thing", body=b""))
    assert (sent.status, sent.body) == (200, b"fine")
    assert len(calls) == 2


def _events(numbers: range, *, breaks: bool) -> httpx2.Response:
    pieces = [f"id: {n}\ndata: {n}\n\n".encode() for n in numbers]
    if breaks:
        pieces.append(b"id: 99\ndata: ha")  # half an event: it never goes out
    headers = {**MARKED, "Content-Type": "text/event-stream"}
    return httpx2.Response(200, headers=headers, stream=_Breaking(pieces, breaks=breaks))


def test_a_stream_of_events_is_continued_with_last_event_id_and_none_comes_twice(
    places: Places,
) -> None:
    _run_workers(places, {"web-1": 101})
    tries: list[httpx2.Request] = []

    def handler(_name: str, request: httpx2.Request) -> object:
        tries.append(request)
        if len(tries) == 1:
            return _events(range(1, 4), breaks=True)
        return _events(range(2, 6), breaks=False)  # this worker sends 2 and 3 again

    steward = _steward(places, Workers(handler))
    sent = asyncio.run(_call(steward, method="GET", path="/api/v1/events", body=b""))
    assert sent.status == 200
    assert sent.body == b"".join(f"id: {n}\ndata: {n}\n\n".encode() for n in range(1, 6))
    assert tries[1].headers["last-event-id"] == "3"


def test_a_worker_without_requests_keeps_a_place_for_the_watchers_health(tmp_path: Path) -> None:
    """After a peak of `threads` requests at once the steward keeps at most `threads - 1` idle.

    Granian takes at most `threads` connections, idle ones too: the watcher's `/health` needs one.
    """
    threads = 4
    path = tmp_path / "1.sock"
    seen = {"open": 0, "most": 0, "running": 0}

    async def peak() -> int:
        all_in = asyncio.Event()

        async def worker(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            seen["open"] += 1
            seen["most"] = max(seen["most"], seen["open"])
            try:
                while True:
                    await reader.readuntil(b"\r\n\r\n")
                    seen["running"] += 1
                    if seen["running"] == threads:
                        all_in.set()
                    await all_in.wait()  # every request at once, each on a connection of its own
                    writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
                    await writer.drain()
            except asyncio.IncompleteReadError, ConnectionError:
                pass
            finally:
                seen["open"] -= 1
                writer.close()

        server = await asyncio.start_unix_server(worker, path=str(path))
        transport = steward_module._transport(path, threads)

        async def ask() -> None:
            request = httpx2.Request("GET", "http://worker/health")
            answer = await transport.handle_async_request(request)
            await answer.aread()
            await answer.aclose()

        await asyncio.gather(*(ask() for _ in range(threads)))
        await asyncio.sleep(0.1)  # the connections the steward let go reach the worker
        idle = seen["open"]
        await transport.aclose()
        server.close()
        await server.wait_closed()
        return idle

    idle = asyncio.run(peak())
    assert seen["most"] == threads
    assert idle == threads - 1


# aquarium:begin block external-access
def test_mcps_steward_sends_only_to_mcps_granian_on_its_socket(paths: AppPaths) -> None:
    places = steward_state.places_of(paths, steward_state.MCP)
    assert (places.counts.name, places.complaint.name, places.spool.name) == (
        "mcp-counts.json",
        "mcp-complaint.json",
        "mcp-events.jsonl",
    )
    for folder in (places.sockets, places.in_flight, places.counts.parent):
        folder.mkdir(parents=True, exist_ok=True)
    (places.sockets / "mcp.sock").touch()
    (places.sockets / "1.sock").touch()
    ServeState(pids={"web-1": 101, "mcp": 103, "steward": 1}, workers=1).write(places.state)
    reached: list[Path] = []

    def connect(socket: Path) -> httpx2.AsyncBaseTransport:
        reached.append(socket)
        return httpx2.MockTransport(lambda _request: _answer(200, body={"jsonrpc": "2.0"}))

    steward = Steward(places, 2, Translator(TEXTS, "en"), connect=connect)
    sent = asyncio.run(_call(steward, path="/mcp"))
    assert (sent.status, reached) == (200, [places.sockets / "mcp.sock"])
    steward.write()
    assert read_counts(places.counts) is not None
    assert [p.role for p in steward_state.every_place(paths)] == ["web", "mcp", "cli"]


# aquarium:end block external-access
