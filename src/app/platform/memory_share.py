"""The caches of one process under the memory regulator (DAT-18, CTR-16).

Every cache that holds memory in a process is a `Participant` of one kind
(platform/memory_regulator.py): the process's own cache, the documents' caches, SQLite's page cache
and the cache every process shares. Each says what it holds now (`current_bytes`), for how many
units (`units`: 1 per process, or its open connections), how often it was hit and missed (`hits`),
and takes a new limit per unit (`set_limit`), shrinking at once (`shrink`) when the limit is
smaller; its least, most and priority are its kind's.

A process the watcher watches (platform/watched.py) looks every `LOOK_SECONDS`, in a thread of its
own and whenever it uses a cache (`look`):

- for a new budget in the watcher's state file (platform/watcher_state.py), which the capacity
  regulator in the watcher writes with a generation; a new one is applied to every participant,
  and reported at once;
- every `REPORT_SECONDS` it has each participant drop what lies above its limit (a cache that
  is not bounded on every write), and reports what its caches hold, in a file beside its
  registration (`<pid>.memory`), which the watcher reads; a clean end removes it with the
  registration.

Before the regulator decided, and in a process nobody watches (tests, `health`), each cache has its
kind's start. `look` never waits: while another thread of the process looks, it returns at once.
SQLite's connections take a new page cache in their own thread, at their next use
(platform/sqlite_backend/base.py).
"""

import json
import os
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path

from app.platform.files import parse_json
from app.platform.memory_regulator import KINDS
from app.platform.watcher_state import read_watcher_state

# How often a process that uses its caches looks for a new budget, and how often it reports.
LOOK_SECONDS = 2.0
REPORT_SECONDS = 5.0


class Participant(ABC):
    """A cache under the memory regulator.

    Args:
        kind: Its kind (`memory_regulator.KINDS`).
    """

    def __init__(self, kind: str) -> None:
        self.kind = kind

    @property
    def least(self) -> int:
        """The least it holds per unit."""
        return KINDS[self.kind].least

    @property
    def most(self) -> int:
        """The most it holds per unit."""
        return KINDS[self.kind].most

    @property
    def priority(self) -> int:
        """The lower, the earlier it shrinks."""
        return KINDS[self.kind].priority

    @abstractmethod
    def current_bytes(self) -> int:
        """What it holds now, over every unit."""

    @abstractmethod
    def units(self) -> int:
        """The units it holds them in: 1 for a process's cache, or its open connections."""

    @abstractmethod
    def hits(self) -> tuple[int, int]:
        """Hits and misses since the process started, counted up only."""

    @abstractmethod
    def set_limit(self, limit: int) -> None:
        """Takes a new limit per unit; a smaller one shrinks it at once (`shrink`)."""

    @abstractmethod
    def shrink(self) -> None:
        """Drops what lies above its limit now."""


class _Share:
    """The participants of this process, and where it finds its budget and leaves its report."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.participants: list[Participant] = []
        self.report: Path | None = None
        self.state: Path | None = None
        self.looked = -LOOK_SECONDS
        self.reported = -REPORT_SECONDS
        self.seen: tuple[int, int] | None = None  # the state file's inode and time, read last
        self.applied: tuple[int, int] = (0, 0)  # the watcher's process ID and the generation
        self.budget: dict[str, int] = {}
        self.looking: threading.Thread | None = None
        self.stop = threading.Event()


_share = _Share()


def join[P: Participant](participant: P) -> P:
    """Puts a cache under the regulator; it gets the budget there is already."""
    with _share.lock:
        _share.participants.append(participant)
        limit = _share.budget.get(participant.kind)
    if limit is not None:
        participant.set_limit(limit)
    return participant


def setup(report: Path, state: Path, *, keep_looking: bool = True) -> None:
    """Reports to `report` and reads the budget from the watcher's `state` from now on.

    Called once the process registered with the watcher (platform/watched.py).

    Args:
        report: The process's report beside its registration.
        state: The watcher's state file.
        keep_looking: Looks every `LOOK_SECONDS` in a thread of its own, also while no cache is
            used; tests look themselves.
    """
    with _share.lock:
        _share.report, _share.state = report, state
        _share.looked, _share.reported = -LOOK_SECONDS, -REPORT_SECONDS
        if not keep_looking or _share.looking is not None:
            return
        _share.stop = threading.Event()
        _share.looking = threading.Thread(  # no database
            target=_keep_looking, args=(_share.stop,), name="memory-share", daemon=True
        )
        _share.looking.start()


def _keep_looking(stop: threading.Event) -> None:
    """Looks every `LOOK_SECONDS` until stopped; it holds no database."""
    while not stop.wait(LOOK_SECONDS):
        look()


def reset() -> None:
    """Forgets the budget and the files, as before `setup`, and ends the thread; for the tests."""
    with _share.lock:
        looking, _share.looking = _share.looking, None
        _share.stop.set()
        _share.report = _share.state = _share.seen = None
        _share.applied = (0, 0)
        _share.budget = {}
    if looking is not None:
        looking.join()


def limit(kind: str) -> int:
    """The limit per unit of a kind now: the regulator's budget, else the kind's start."""
    return _share.budget.get(kind, KINDS[kind].start)


def look(clock: float | None = None) -> None:
    """Applies a new budget and reports, at most every `LOOK_SECONDS`; never waits."""
    now = time.monotonic() if clock is None else clock
    if _share.report is None or now - _share.looked < LOOK_SECONDS:
        return
    if not _share.lock.acquire(blocking=False):
        return  # another thread looks now
    try:
        _share.looked = now
        budget = _new_budget()
        participants = list(_share.participants)
    finally:
        _share.lock.release()
    if budget is not None:
        for participant in participants:
            if participant.kind in budget:
                participant.set_limit(budget[participant.kind])
    if budget is not None or now - _share.reported >= REPORT_SECONDS:
        _share.reported = now
        for participant in participants:  # a cache that grows past its limit between two looks
            participant.shrink()
        report(participants)


def _new_budget() -> dict[str, int] | None:
    """The budget of the state file when the watcher decided a new one; under the lock."""
    state_file = _share.state
    if state_file is None:
        return None
    try:
        info = state_file.stat()
    except OSError:
        return None
    seen = (info.st_ino, info.st_mtime_ns)
    if seen == _share.seen:
        return None
    _share.seen = seen
    state = read_watcher_state(state_file)
    if state is None or not state.memory.generation:
        return None
    applied = (state.pid, state.memory.generation)
    if applied == _share.applied:
        return None
    budget = {k: v for k, v in state.memory.budget.items() if k in KINDS}
    _share.applied, _share.budget = applied, budget
    return budget


def report(participants: list[Participant] | None = None) -> None:
    """Writes what the caches of this process hold, atomically; a failure is left out."""
    path = _share.report
    if path is None:
        return
    if participants is None:
        with _share.lock:
            participants = list(_share.participants)
    caches: dict[str, dict[str, int]] = {}
    for participant in participants:
        found = caches.setdefault(participant.kind, {"used": 0, "hits": 0, "misses": 0, "units": 0})
        hits, misses = participant.hits()
        found["used"] += participant.current_bytes()
        found["hits"] += hits
        found["misses"] += misses
        found["units"] += participant.units()
    content = {"pid": os.getpid(), "applied": list(_share.applied), "caches": caches}
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(json.dumps(content, sort_keys=True), encoding="utf-8")
        temporary.replace(path)
    except OSError:
        return


def read_report(path: Path) -> dict[str, tuple[int, int, int, int]] | None:
    """What a report says, by kind: used, hits, misses, units; `None` for none or a damaged one."""
    try:
        raw = parse_json(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    caches = raw.get("caches") if isinstance(raw, dict) else None
    if not isinstance(caches, dict):
        return None
    found: dict[str, tuple[int, int, int, int]] = {}
    for kind, values in caches.items():
        if kind not in KINDS or not isinstance(values, dict):
            continue
        numbers = [values.get(name) for name in ("used", "hits", "misses", "units")]
        if all(type(n) is int and n >= 0 for n in numbers):
            used, hits, misses, units = (int(n) for n in numbers)  # type: ignore[arg-type]  # checked to be `int` just above
            found[kind] = (used, hits, misses, units)
    return found
