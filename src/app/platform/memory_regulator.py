"""The memory regulator: how much memory each cache of the container may hold (CTR-16, DAT-18).

Part of the capacity regulator in the watcher (platform/regulator.py), which feeds it one reading a
second. Every cache that holds memory is a participant, of these kinds:

- `blade`: Halo 1, the blade cache, each process's own (platform/cache_blade.py), per process;
- `documents`: the query caches and indexes of the documents (platform/documents.py), per process;
- `sqlite`: SQLite's page cache (platform/sqlite_backend/base.py), per connection;
# aquarium:begin part rack-cache
- `rack`: Halo 2, the rack cache all processes share on the tmpfs (platform/cache_backend.py), once.
# aquarium:end part rack-cache

Each process reports what its caches hold and how often they were hit (platform/memory_share.py);
the regulator answers with a budget per unit of each kind, which each process applies itself.

- **The need** is the memory the container cannot give back: `anon` and `shmem` of its cgroup
  (`capacity.read_memory`); what the program keeps on a tmpfs and the database engine's files in
  `/dev/shm` count in full, the page cache of files does not.
- **The aim** lies between `GROW_BELOW` (75%) and `SHRINK_ABOVE` (80%) of the limit, less the
  reserve of the stewards, which may hold that much at once (`steward_requests`).
- **Shrinking is fast:** above the aim, or while tasks wait for memory, it frees at once what lies
  above it, from the caches in their order (`ORDER`: the blade cache first), each down to its least;
  the next step only after `SHRINK_SECONDS`, by when the processes applied the budget and reported
  again (otherwise it would free the same bytes twice).
- **Growing is slow:** below `GROW_BELOW`, every `GROW_SECONDS` at most `GROW_SHARE` of the limit,
  only to caches that are full, shared by their hits per byte, smoothed over time, each up to its
  most, and never more than half again of what a cache has.
- **The limit** is the container's; without one, what it needs and what the host has available,
  so that the other services of the host come first (`capacity.read_memory`).
- **When every cache holds its least** and the memory is still short, the caches are exhausted:
  then the stages of the emergency mode follow (`capacity.EmergencyMode`): jobs one at a time, one
  web worker fewer, never fewer than 2, no new jobs.

What the caches could give back (`reclaimable`) does not count against the room of one more web
worker or job: they would make room for it. It is pure: no clock, no files.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

# The kinds of caches, in the order they shrink: the blade cache first.
BLADE = "blade"
DOCUMENTS = "documents"
SQLITE = "sqlite"
RACK = "rack"  # aquarium:part rack-cache
ORDER = (
    BLADE,
    DOCUMENTS,
    SQLITE,
    RACK,  # aquarium:part rack-cache
)
# The caches that are levels of Halo (DAT-18), by kind: `/metrics` names their level as `halo`.
HALO = {
    BLADE: "1",
    RACK: "2",  # aquarium:part rack-cache
}

_MIB = 1024 * 1024
# Above this share of the limit the caches shrink at once, down to between the two marks.
SHRINK_ABOVE = 0.80
# Below this share they may grow.
GROW_BELOW = 0.75
# Tasks that wait for memory this long (PSI "some", percent over 60 s) shrink the caches as well,
# by `SHRINK_SHARE` of the limit, also below the mark.
PRESSURE_HIGH = 10.0
SHRINK_SHARE = 0.02
# The time between two steps down: the processes look for a new budget every few seconds.
SHRINK_SECONDS = 5.0
# At most this share of the limit is given to the caches at once, and not more often than this.
GROW_SHARE = 0.01
GROW_SECONDS = 10.0
# A cache that holds this share of its budget wants more; one that holds less gets none.
FULL_SHARE = 0.90
# How much of a new rate of hits counts against the rates before (smoothing).
RATE_WEIGHT = 0.2
# A cache gets at most half again of what it has at once, and at least this much.
GROW_LEAST = _MIB
# aquarium:begin part rack-cache
# The cache every process shares holds at most half its tmpfs, whose size is a third of the host's
# memory (compose.yaml), with room for the logs of its shards and the counts; this much while the
# tmpfs cannot be measured.
RACK_TMPFS_SHARE = 0.5
RACK_UNMEASURED = 512 * _MIB
# aquarium:end part rack-cache
# Why the budget changed.
GROW = "grow"
SHRINK = "shrink"


@dataclass(frozen=True, slots=True)
class Kind:
    """One kind of cache.

    Attributes:
        name: One of `ORDER`.
        unit: What its budget is for: `process`, `connection`, or `container` for one in all.
        least: The least it holds, per unit.
        most: The most it holds, per unit.
        start: What it holds until the regulator decided, per unit.
        priority: The lower, the earlier it shrinks.
    """

    name: str
    unit: str
    least: int
    most: int
    start: int
    priority: int


KINDS: Mapping[str, Kind] = {
    BLADE: Kind(BLADE, "process", 2 * _MIB, 256 * _MIB, 16 * _MIB, 1),
    DOCUMENTS: Kind(DOCUMENTS, "process", _MIB, 64 * _MIB, 8 * _MIB, 2),
    SQLITE: Kind(SQLITE, "connection", 512 * 1024, 64 * _MIB, 2 * _MIB, 3),
    # aquarium:begin part rack-cache
    RACK: Kind(RACK, "container", 4 * _MIB, RACK_UNMEASURED, 32 * _MIB, 4),
    # aquarium:end part rack-cache
}


# aquarium:begin part rack-cache
def rack_most(tmpfs: int | None) -> int:
    """The most the rack cache may hold: half its tmpfs, `RACK_UNMEASURED` without a size."""
    if not tmpfs:
        return RACK_UNMEASURED
    return max(KINDS[RACK].least, int(tmpfs * RACK_TMPFS_SHARE))


# aquarium:end part rack-cache
@dataclass(frozen=True, slots=True)
class CacheReading:
    """What the caches of one kind hold, over every process.

    Attributes:
        used: Bytes they hold now.
        hits: Hits since the watcher started, counted up only.
        misses: Misses since the watcher started, counted up only.
        units: Processes or connections that hold one; 1 for a cache all share.
    """

    used: int = 0
    hits: int = 0
    misses: int = 0
    units: int = 0


@dataclass(frozen=True, slots=True)
class MemoryReading:
    """One reading of the memory and the caches.

    Attributes:
        now: Monotonic seconds.
        need: `anon` and `shmem` of the container, in bytes.
        limit: The limit of the container or the machine.
        pressure: PSI "some" of memory, percent over 60 seconds.
        reserve: What the stewards may hold at once, kept free.
        caches: What each kind holds, by its name; a kind without a reading keeps its budget.
        # aquarium:begin part rack-cache
        rack_most: The most the rack cache may hold (`rack_most`).
        tmpfs: The size of the rack cache's tmpfs, `None` when unknown.
        # aquarium:end part rack-cache
    """

    now: float
    need: int
    limit: int
    pressure: float = 0.0
    reserve: int = 0
    caches: Mapping[str, CacheReading] = field(default_factory=dict)
    # aquarium:begin part rack-cache
    rack_most: int = RACK_UNMEASURED
    tmpfs: int | None = None
    # aquarium:end part rack-cache


@dataclass(frozen=True, slots=True)
class MemoryStep:
    """What the regulator decided in one reading.

    Attributes:
        budget: The budget per unit of each kind.
        generation: Counts up with every change of the budget.
        change: `grow`, `shrink`, or empty without a change.
        aim: The need it aims at, in bytes.
        reclaimable: What the caches hold above their least: they give it back when needed.
        exhausted: Memory is short and every cache holds its least: the emergency mode may step.
        freed: What a shrinking step took from the caches.
    """

    budget: Mapping[str, int]
    generation: int
    change: str = ""
    aim: int = 0
    reclaimable: int = 0
    exhausted: bool = False
    freed: int = 0


def _starts() -> dict[str, int]:
    return {name: kind.start for name, kind in KINDS.items()}


@dataclass(frozen=True, slots=True)
class MemoryRegulator:
    """The state of the memory regulator between two readings, immutable.

    Attributes:
        budget: The budget per unit of each kind.
        generation: Counts up with every change.
        grown_at: When it last let the caches grow.
        shrunk_at: When it last shrank them.
        exhausted: At the last step down every cache held its least and memory stayed short.
        rates: The smoothed hits per second of each kind.
        counted: The hits of each kind at the last reading, with its time.
    """

    budget: Mapping[str, int] = field(default_factory=_starts)
    generation: int = 0
    grown_at: float = -math.inf
    shrunk_at: float = -math.inf
    exhausted: bool = False
    rates: Mapping[str, float] = field(default_factory=dict)
    counted: Mapping[str, tuple[float, int]] = field(default_factory=dict)

    def observe(self, reading: MemoryReading) -> tuple[MemoryRegulator, MemoryStep]:
        """Takes one reading and returns the new state and the budget."""
        state = self._rated(reading)
        if not reading.limit:
            return state, state._step(reading)
        high = SHRINK_ABOVE * reading.limit - reading.reserve
        low = GROW_BELOW * reading.limit - reading.reserve
        aim = (high + low) / 2
        pressed = reading.pressure >= PRESSURE_HIGH
        if reading.need > high or pressed:
            if reading.now - state.shrunk_at < SHRINK_SECONDS:
                # Between two steps down: exhausted as at the last one, or while every cache holds
                # its least, also after a reading below the mark in between. Read anew each
                # time and never kept: a cache that fills again has memory to give back.
                step = state._step(reading, aim=aim)
                return state, replace(step, exhausted=state.exhausted or step.reclaimable == 0)
            need = max(reading.need - aim, SHRINK_SHARE * reading.limit if pressed else 0.0)
            return state._shrink(reading, int(need), aim)
        state = replace(state, exhausted=False)
        if reading.need < low and reading.now - state.grown_at >= GROW_SECONDS:
            room = min(aim - reading.need, GROW_SHARE * reading.limit)
            return state._grow(reading, int(room), aim)
        return state, state._step(reading, aim=aim)

    def _rated(self, reading: MemoryReading) -> MemoryRegulator:
        """The smoothed hits per second of each kind, from the hits since the last reading."""
        rates, counted = dict(self.rates), dict(self.counted)
        for name, cache in reading.caches.items():
            before = counted.get(name)
            counted[name] = (reading.now, cache.hits)
            if before is None or reading.now <= before[0]:
                continue
            rate = max(0, cache.hits - before[1]) / (reading.now - before[0])
            old = rates.get(name)
            rates[name] = rate if old is None else old + RATE_WEIGHT * (rate - old)
        return replace(self, rates=rates, counted=counted)

    def _shrink(
        self, reading: MemoryReading, need: int, aim: float
    ) -> tuple[MemoryRegulator, MemoryStep]:
        """Frees `need` bytes from the caches in their order, each down to its least."""
        budget = dict(self.budget)
        left = need
        for name in ORDER:
            cache = reading.caches.get(name)
            if cache is None or left <= 0:
                continue
            units = max(1, cache.units)
            held = min(budget[name] * units, cache.used)
            least = KINDS[name].least * units
            new = max(least, held - left)
            if new >= budget[name] * units:
                continue  # it holds less than its budget and less than it may keep: nothing
            left -= max(0, held - new)
            budget[name] = max(KINDS[name].least, new // units)
        exhausted = left > 0  # the caches could not free what was needed
        state = replace(self._changed(budget), shrunk_at=reading.now, exhausted=exhausted)
        change = SHRINK if state.generation != self.generation else ""
        step = state._step(reading, aim=aim, change=change)
        return state, replace(step, exhausted=exhausted, freed=need - max(0, left))

    def _grow(
        self, reading: MemoryReading, room: int, aim: float
    ) -> tuple[MemoryRegulator, MemoryStep]:
        """Gives `room` bytes to the caches that are full, by their hits per byte."""
        wanting = {
            name: cache
            for name, cache in reading.caches.items()
            if name in KINDS
            and cache.units
            and cache.used >= FULL_SHARE * self.budget[name] * max(1, cache.units)
            and self.budget[name] < self._most(name, reading)
        }
        if not wanting or room <= 0:
            return self, self._step(reading, aim=aim)
        weights = {
            name: self.rates.get(name, 0.0) / max(cache.used, _MIB)
            for name, cache in wanting.items()
        }
        total = sum(weights.values())
        if total <= 0:  # no hits counted yet: each the same
            weights, total = dict.fromkeys(wanting, 1.0), float(len(wanting))
        budget = dict(self.budget)
        for name, cache in wanting.items():
            units = max(1, cache.units)
            held = budget[name] * units
            grant = min(room * weights[name] / total, max(held / 2, GROW_LEAST))
            budget[name] = min(self._most(name, reading), budget[name] + int(grant // units))
        state = replace(self._changed(budget), grown_at=reading.now)
        change = GROW if state.generation != self.generation else ""
        return state, state._step(reading, aim=aim, change=change)

    def _most(self, name: str, reading: MemoryReading) -> int:
        # aquarium:begin part rack-cache
        if name == RACK:
            return reading.rack_most
        # aquarium:end part rack-cache
        # aquarium:without rack-cache del reading  # each kind has one most, whatever is measured
        return KINDS[name].most

    def _changed(self, budget: dict[str, int]) -> MemoryRegulator:
        if budget == dict(self.budget):
            return self
        return replace(self, budget=budget, generation=self.generation + 1)

    def _step(self, reading: MemoryReading, *, aim: float = 0.0, change: str = "") -> MemoryStep:
        return MemoryStep(
            dict(self.budget),
            self.generation,
            change,
            int(aim),
            reclaimable=self.reclaimable(reading),
        )

    def reclaimable(self, reading: MemoryReading) -> int:
        """What the caches hold above their least, over every unit."""
        total = 0
        for name, cache in reading.caches.items():
            kind = KINDS.get(name)
            if kind is None or not cache.units:
                continue
            units = max(1, cache.units)
            held = min(self.budget[name] * units, cache.used)
            total += max(0, held - kind.least * units)
        return total
