"""The capacity regulator: how many web workers run, which one ends, and what is left for the jobs.

The watcher (entrypoints/watcher.py) feeds it one reading a second and writes what it decided to
its state file; `serve` starts and drains the web workers by it (entrypoints/web/supervisor.py),
and the job slots read the cores it leaves them (CTR-16, UI-02). It is pure: no clock, no files, no
processes, so that its rules are tested with readings alone.

- Between `MIN_WORKERS` (2) and one web worker per usable core, each with `THREADS` (32) threads.
- **Up**, one worker at a time, for one of two reasons. First, the places: requests have waited
  for a free worker longer than `QUEUE_SECONDS`, or more than `BUSY_HIGH` of the places are busy,
  by either of two measures. The short places are `SHORT_REQUESTS` (4) per worker, the requests
  whose answers do not flow yet and that do not wait outside the program for another service
  (platform/waiting_board.py): the steward sends a worker no more, as a worker runs Python one
  thread at a time. All places are its threads less one, for the answers that flow too, long
  downloads and streams of events, which take the places the short ones leave. Either way at most
  as many as the steward holds at once (`steward_requests`), whose further requests wait in the
  kernel where no count sees them. Second,
  the CPU, slow to rise: the web workers used `CPU_HIGH` cores each for `CPU_HIGH_SECONDS` without
  a pause; then the next step for the CPU waits `CPU_UP_PAUSE_SECONDS`. A worker runs Python one
  thread at a time, so it is full long before its threads are. Either way only while the CPU has
  room **and** the memory stays below `WEB_MEMORY_SHARE` (70 %) with one more worker, the mark of
  the job slots too, so that the jobs and the caches keep room; there is no fixed number beyond
  one per core. Then it waits until the new worker answers and `UP_PAUSE_SECONDS` more; only the
  first step after the start needs no such pause, since no worker is new then.
- **A full CPU** gets no further worker; it would only wait for the CPU as well (`cpu_full`): less
  than `FREE_CORES_LOW` core is free for `FULL_SECONDS` without a pause (the usable cores less
  those the container used), or the quota throttles, or as an emergency brake the pressure on
  the CPU is above `CPU_PRESSURE_HIGH`. It lets go as soon as a core is free and the pressure is
  below that again.
- **Down**, one worker at a time and quickly: the load fits into one worker fewer by every
  measure, its short and all its open requests at `BUSY_LOW` of the others' places of each kind
  with none waiting, and the cores
  of the web below `CPU_LOW` per worker on one fewer, for `LOW_SECONDS` without a pause, and
  `DOWN_PAUSE_SECONDS` after the last step. The CPU thus never takes a worker the places still
  need. The gap between `CPU_HIGH` and `CPU_LOW` keeps it from swinging. The oldest
  worker is drained: the steward sends it nothing new, `serve` ends it once its requests are done,
  and the answers that flow continue on another worker (entrypoints/web/steward_streams.py).
- **Renewal:** a worker that ran `LIFETIME_SECONDS`, or whose memory grew beyond `RENEW_BYTES`, is
  replaced: a new one starts first and the old one is drained once the new one answers, one at a
  time and `RENEW_GAP_SECONDS` apart, so that workers started together are renewed one after the
  other. Without room in the memory for one more, it is drained first and started anew.
- **The memory emergency mode** (`EmergencyMode`, CTR-16) runs inside: its stage 2 caps the
  workers, and every step up waits for room in the memory. It steps down only once the memory
  regulator (platform/memory_regulator.py) has nothing left to take from the caches; what the
  caches hold above their least counts as room, since they give it back for a worker.
- **The web first:** the jobs get the cores the web does not use now, and none beside those that
  run while the web wants more workers and the CPU is full (`web_first`).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from app.platform.capacity import (
    MIN_WORKERS,
    PRESSURE_HIGH,
    SHORT_REQUESTS,
    THREADS,
    Decision,
    EmergencyMode,
    Memory,
)

# Requests that waited for a free worker this long, without a pause, ask for one more.
QUEUE_SECONDS = 2.0
# More than this share of the places busy asks for one more.
BUSY_HIGH = 0.80
# One less only when the load fits into the others at this share of their places.
BUSY_LOW = 0.50
# The cores each web worker uses on average that ask for one more, for this long without a pause,
# and the pause after such a step before the next one for the CPU.
CPU_HIGH = 0.9
CPU_HIGH_SECONDS = 30.0
CPU_UP_PAUSE_SECONDS = 60.0
# One less only when the cores of the web stay below this per worker on one fewer.
CPU_LOW = 0.6
# How long the load must fit into one fewer before one worker ends, and the time between two steps.
LOW_SECONDS = 15.0
DOWN_PAUSE_SECONDS = 15.0
# The pause after a new worker answers, before the next one may start.
UP_PAUSE_SECONDS = 10.0
# The CPU has no room while less than this is free (cores) for this long without a pause, while the
# quota throttles more than this share of its periods, or above this pressure (PSI "some", percent
# over 10 s), the emergency brake; the job slots keep their own, lower mark (platform/parallel.py).
FREE_CORES_LOW = 1.0
FULL_SECONDS = 15.0
THROTTLED_HIGH = 0.10
CPU_PRESSURE_HIGH = 60.0
# A worker is renewed after this long, or when its memory grew beyond this (below Granian's own
# limit, which replaces it without draining), and never sooner than this after the last renewal.
LIFETIME_SECONDS = 24 * 3600.0
RENEW_BYTES = 768 * 1024 * 1024
RENEW_GAP_SECONDS = 300.0
# One more web worker only while the memory stays below this share of the limit with it: the mark
# at which the job slots admit (CTR-16), below the 85 % of the emergency mode.
WEB_MEMORY_SHARE = 0.70
# What one more worker takes as long as none was measured: about 150 MB under load in the image.
WORKER_BYTES = 160 * 1024 * 1024
# A drain `serve` did not finish within this long is forgotten, so that the regulator goes on.
DRAIN_FORGET_SECONDS = 120.0

# What the regulator does now, for `status`, the log and `/metrics`.
STEADY = "steady"  # nothing to do
STARTING = "starting"  # waits until the workers answer
DRAINING = "draining"  # waits until the drained worker ended
PAUSING = "pausing"  # the pause after a step
MOST = "most"  # the load wants more, but the most workers run (the cores, or stage 2)
CPU_FULL = "cpu_full"  # the load wants more, but the CPU has no room
MEMORY_SHORT = "memory_short"  # the load wants more, but the memory has no room
# Why a step happened.
UP = "up"
DOWN = "down"
RENEW = "renew"
QUEUE = "queue"
THREADS_BUSY = "threads"
CPU = "cpu"
LOW_LOAD = "low_load"
LIFETIME = "lifetime"
# What asks for one more worker: the places, or the CPU (`CPU`).
_PLACES = "places"
MEMORY = "memory"
EMERGENCY = "emergency"


@dataclass(frozen=True, slots=True)
class WebWorker:
    """A web worker that takes requests (not one being drained).

    Attributes:
        name: `web-<n>`.
        ready: It answered since it started.
        age: Seconds since it started.
        rss: Its memory in bytes (its Granian with the worker), 0 when unknown.
    """

    name: str
    ready: bool
    age: float
    rss: int = 0


@dataclass(frozen=True, slots=True)
class Reading:
    """What the watcher measured in one second.

    Attributes:
        now: Monotonic seconds.
        workers: The web workers that take requests.
        draining: The web workers `serve` drains now.
        busy: The most requests open at the steward at once in the last second.
        short: Of those, the most short requests, whose answers did not flow yet.
        steward_requests: The most requests the steward holds at once; 0 when unknown.
        queue_seconds: How long requests have waited for a free worker without a pause; 0 now
            while none waits.
        cpu_pressure: PSI "some" of the CPU, percent over 10 seconds.
        throttled: The share of the quota's periods the container was held back in.
        cpu_cores: The cores the whole container used in the last second; `None` when unknown.
        memory: The memory, `None` when it cannot be read.
        web_cores: The cores the web workers used in the last second.
        caches_reclaimable: What the caches hold above their least: room they give back.
        caches_exhausted: Every cache holds its least and memory stays short; without the memory
            regulator, as before it, always.
    """

    now: float
    workers: tuple[WebWorker, ...]
    draining: tuple[str, ...] = ()
    busy: int = 0
    short: int = 0
    steward_requests: int = 0
    queue_seconds: float = 0.0
    cpu_pressure: float = 0.0
    throttled: float = 0.0
    cpu_cores: float | None = None
    memory: Memory | None = None
    web_cores: float = 0.0
    caches_reclaimable: int = 0
    caches_exhausted: bool = True


@dataclass(frozen=True, slots=True)
class Step:
    """What the regulator decided in one reading.

    Attributes:
        target: The web workers that take requests `serve` keeps running.
        drain: The web workers `serve` drains and ends.
        status: What it does now: `steady`, `starting`, `draining`, `pausing`, `most`,
            `cpu_full` or `memory_short`.
        change: `up`, `down`, `renew`, or empty without a step.
        reason: Why: `queue`, `threads`, `cpu`, `low_load`, `lifetime`, `memory` or
            `emergency`.
        worker: The worker a step drains or renews.
        emergency: The emergency mode's decision when its stage changed, else `None`.
        stage: The emergency mode's stage.
        job_cores: The cores the jobs may use now.
        web_first: The web wants more workers and the CPU is full: no job starts beside those
            that run.
    """

    target: int
    drain: tuple[str, ...]
    status: str
    change: str = ""
    reason: str = ""
    worker: str = ""
    emergency: Decision | None = None
    stage: int = 0
    job_cores: int = 1
    web_first: bool = False


@dataclass(frozen=True, slots=True)
class Regulator:
    """The state of the regulator between two readings, immutable.

    Attributes:
        most: The most web workers, one per usable core (`capacity.most_workers`).
        cores: The usable cores, for the jobs.
        target: The web workers that take requests it wants.
        drain: The workers it asked `serve` to drain, with when.
        renewing: The worker a new one replaces once that one answers; empty while none.
        settled_at: Since when every wanted worker runs and answered; `None` while not.
        stepped_at: When it last stepped up or down.
        low_since: Since when the load fits into one worker fewer; `None` while it does not.
        hot_since: Since when the web workers have used `CPU_HIGH` cores each; `None` while not.
        cpu_up_at: When it last stepped up for the CPU.
        full_since: Since when less than `FREE_CORES_LOW` core has been free; `None` while not.
        renewed_at: When it last renewed a worker.
        emergency: The memory emergency mode.
    """

    most: int
    cores: int
    target: int = MIN_WORKERS
    drain: tuple[tuple[str, float], ...] = ()
    renewing: str = ""
    settled_at: float | None = None
    stepped_at: float = -math.inf
    low_since: float | None = None
    hot_since: float | None = None
    cpu_up_at: float = -math.inf
    full_since: float | None = None
    renewed_at: float = -math.inf
    emergency: EmergencyMode = field(default_factory=EmergencyMode)

    def observe(self, reading: Reading) -> tuple[Regulator, Step]:
        """Takes one reading and returns the new state and what to do."""
        now, active = reading.now, reading.workers
        state, decision = self._emergency(reading)
        state = state._forget_drains(reading)
        settled = len(active) >= state.target and all(w.ready for w in active)
        state = replace(
            state,
            settled_at=(state.settled_at if state.settled_at is not None else now)
            if settled
            else None,
        )
        state = state._track(reading)
        cpu_room = state._cpu_room(reading)
        wants = _PLACES if _wants_more(reading) else CPU if state._cpu_wants(now) else ""
        web_first = bool(wants) and len(active) < state._limit() and not cpu_room
        state, step = state._step(reading, settled=settled, wants=wants, cpu_room=cpu_room)
        return state, replace(
            step,
            emergency=decision if decision is not None and decision.reason else None,
            stage=state.emergency.stage,
            job_cores=max(1, state.cores - math.ceil(reading.web_cores)),
            web_first=web_first,
        )

    def _emergency(self, reading: Reading) -> tuple[Regulator, Decision | None]:
        if reading.memory is None:
            return self, None
        workers = len(reading.workers) or self.target
        mode, decision = self.emergency.observe(
            reading.memory, reading.now, workers, caches_exhausted=reading.caches_exhausted
        )
        return replace(self, emergency=mode), decision

    def _forget_drains(self, reading: Reading) -> Regulator:
        """Forgets a drain once its worker ended, or when `serve` did not finish it in time."""
        running = {w.name for w in reading.workers} | set(reading.draining)
        kept = tuple(
            (name, at)
            for name, at in self.drain
            if name in running and reading.now - at < DRAIN_FORGET_SECONDS
        )
        return replace(self, drain=kept)

    def _track(self, reading: Reading) -> Regulator:
        """Since when the load fits into one fewer, the CPU is hot, and the CPU is full."""
        now = reading.now

        def since(start: float | None, *, holds: bool) -> float | None:
            return (start if start is not None else now) if holds else None

        free = None if reading.cpu_cores is None else self.cores - reading.cpu_cores
        return replace(
            self,
            low_since=since(self.low_since, holds=_fits_one_fewer(reading)),
            hot_since=since(self.hot_since, holds=_hot(reading)),
            full_since=since(self.full_since, holds=free is not None and free < FREE_CORES_LOW),
        )

    def _cpu_room(self, reading: Reading) -> bool:
        """The CPU has room: a core free for a while, the quota does not throttle, no emergency."""
        full = self.full_since is not None and reading.now - self.full_since >= FULL_SECONDS
        return (
            not full
            and reading.throttled < THROTTLED_HIGH
            and reading.cpu_pressure < CPU_PRESSURE_HIGH
        )

    def _cpu_wants(self, now: float) -> bool:
        """The web workers were hot long enough, and the pause after the last such step is over."""
        return (
            self.hot_since is not None
            and now - self.hot_since >= CPU_HIGH_SECONDS
            and now - self.cpu_up_at >= CPU_UP_PAUSE_SECONDS
        )

    def _limit(self) -> int:
        """The most workers now: one per core, fewer while the emergency mode caps them."""
        cap = self.emergency.cap
        return min(self.most, cap) if cap else self.most

    def _step(
        self, reading: Reading, *, settled: bool, wants: str, cpu_room: bool
    ) -> tuple[Regulator, Step]:
        active = reading.workers
        if self.drain:
            return self, self._plain(DRAINING)
        if not settled:
            return self, self._plain(STARTING)
        if self.renewing:  # the new worker answers: now the old one is drained
            return self._drained(reading, self.renewing, RENEW, self._renew_reason(reading))
        if len(active) > self._limit():  # the emergency mode lowered the cap
            return self._drained(reading, _oldest(active).name, DOWN, EMERGENCY)
        if wants:
            return self._up(reading, wants, cpu_room=cpu_room)
        return self._down(reading)

    def _down(self, reading: Reading) -> tuple[Regulator, Step]:
        """One worker fewer once the load fit into one fewer long enough, else perhaps a renewal."""
        now, low_since = reading.now, self.low_since
        if (
            low_since is not None
            and now - low_since >= LOW_SECONDS
            and now - self.stepped_at >= DOWN_PAUSE_SECONDS
        ):
            return self._drained(reading, _oldest(reading.workers).name, DOWN, LOW_LOAD)
        return self._renew(reading)

    def _up(self, reading: Reading, wants: str, *, cpu_room: bool) -> tuple[Regulator, Step]:
        """One worker more, for the places or for the CPU (`wants`), while there is room."""
        now, active = reading.now, reading.workers
        state = self
        if len(active) >= self._limit():
            return state, state._plain(MOST)
        if not cpu_room:
            return state, state._plain(CPU_FULL)
        if not self._memory_room(reading):
            return state, state._plain(MEMORY_SHORT)
        settled_at = self.settled_at if self.settled_at is not None else now
        # The pause lets a new worker take its share before the next step; the workers a start
        # brings are no new ones, and no step came before, so the first one needs no pause.
        stepped = self.stepped_at > -math.inf or self.renewed_at > -math.inf
        if stepped and (
            now - settled_at < UP_PAUSE_SECONDS or now - self.stepped_at < UP_PAUSE_SECONDS
        ):
            return state, state._plain(PAUSING)
        if wants == CPU:
            why = CPU
            state = replace(state, cpu_up_at=now, hot_since=None)
        else:
            why = QUEUE if reading.queue_seconds > QUEUE_SECONDS else THREADS_BUSY
        state = replace(state, target=len(active) + 1, stepped_at=now, settled_at=None)
        return state, Step(state.target, state._draining(), STARTING, UP, why)

    def _renew(self, reading: Reading) -> tuple[Regulator, Step]:
        """Replaces the oldest worker that ran long enough or grew too large, one at a time."""
        now, active = reading.now, reading.workers
        due = [w for w in active if w.ready and _renew_reason(w)]
        if not due or now - self.renewed_at < RENEW_GAP_SECONDS:
            return self, self._plain(STEADY)
        worker = _oldest(due)
        why = _renew_reason(worker)
        if self._memory_room(reading):
            state = replace(
                self, target=len(active) + 1, renewing=worker.name, renewed_at=now, settled_at=None
            )
            return state, Step(state.target, state._draining(), STARTING, RENEW, why, worker.name)
        # No room for one more: drained first; `serve` starts the new one once it ended.
        state = replace(self, renewed_at=now)
        state = replace(state, drain=(*state.drain, (worker.name, now)))
        return state, Step(state.target, state._draining(), DRAINING, RENEW, why, worker.name)

    def _drained(
        self, reading: Reading, name: str, change: str, why: str
    ) -> tuple[Regulator, Step]:
        """One worker fewer: `name` is drained, and the others keep running."""
        now = reading.now
        state = replace(
            self,
            target=max(MIN_WORKERS, len(reading.workers) - 1),
            drain=(*self.drain, (name, now)),
            renewing="",
            stepped_at=now if change == DOWN else self.stepped_at,
        )
        return state, Step(state.target, state._draining(), DRAINING, change, why, name)

    def _renew_reason(self, reading: Reading) -> str:
        worker = next((w for w in reading.workers if w.name == self.renewing), None)
        return (_renew_reason(worker) if worker is not None else "") or LIFETIME

    def _memory_room(self, reading: Reading) -> bool:
        """Whether the memory has room for one more worker, as large as the largest now.

        What the caches hold above their least is room: the memory regulator takes it from them
        once the worker uses it.
        """
        memory = reading.memory
        if memory is None or not memory.limit:
            return True
        if self.emergency.stage >= 2:  # noqa: PLR2004 - the stage of fewer web workers
            return False
        one = max((w.rss for w in reading.workers), default=0) or WORKER_BYTES
        used = max(0, memory.used - reading.caches_reclaimable)
        room = (used + one) / memory.limit < WEB_MEMORY_SHARE
        return room and memory.pressure < PRESSURE_HIGH

    def _draining(self) -> tuple[str, ...]:
        return tuple(name for name, _ in self.drain)

    def _plain(self, status: str) -> Step:
        return Step(self.target, self._draining(), status)


def _places(reading: Reading, workers: int, each: int = THREADS - 1) -> int:
    """The requests so many workers take at once, `each` per worker, at most what the steward holds.

    All requests: their threads less the one left for the watcher's `/health`; short requests:
    `SHORT_REQUESTS` each.
    """
    places = workers * each
    return min(places, reading.steward_requests) if reading.steward_requests > 0 else places


def _wants_more(reading: Reading) -> bool:
    """Requests wait for a free worker, or most short places or most of all places are busy."""
    workers = len(reading.workers)
    return (
        reading.queue_seconds > QUEUE_SECONDS
        or reading.short > BUSY_HIGH * _places(reading, workers, SHORT_REQUESTS)
        or reading.busy > BUSY_HIGH * _places(reading, workers)
    )


def _hot(reading: Reading) -> bool:
    """The web workers use `CPU_HIGH` cores each on average."""
    workers = len(reading.workers)
    return workers > 0 and reading.web_cores >= CPU_HIGH * workers


def _fits_one_fewer(reading: Reading) -> bool:
    """The load fits into one worker fewer by the places and by the CPU, and none is too many."""
    fewer = len(reading.workers) - 1
    if fewer < MIN_WORKERS:
        return False
    return (
        reading.queue_seconds == 0
        and reading.short <= BUSY_LOW * _places(reading, fewer, SHORT_REQUESTS)
        and reading.busy <= BUSY_LOW * _places(reading, fewer)
        and reading.web_cores < CPU_LOW * fewer
    )


def _renew_reason(worker: WebWorker) -> str:
    """Why a worker is due for renewal: `memory`, `lifetime`, or empty while it is not."""
    if worker.rss >= RENEW_BYTES:
        return MEMORY
    return LIFETIME if worker.age >= LIFETIME_SECONDS else ""


def _oldest(workers: Sequence[WebWorker]) -> WebWorker:
    return max(workers, key=lambda w: (w.age, w.name))
