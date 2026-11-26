"""The memory regulator: the budget of every cache, from readings alone (CTR-16, DAT-18)."""

from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from app.platform.memory_regulator import (
    DOCUMENTS,
    GROW,
    GROW_SECONDS,
    GROW_SHARE,
    KINDS,
    LOCAL,
    SHARED,
    SHARED_UNMEASURED,
    SHRINK,
    SHRINK_SECONDS,
    SQLITE,
    CacheReading,
    MemoryReading,
    MemoryRegulator,
    shared_most,
)

MIB = 1024 * 1024
GIB = 1024 * MIB
LIMIT = GIB  # the least step down, 2.5 % of it, then takes some caches, not all


def _full(budget: dict[str, int] | None = None, units: int = 2) -> dict[str, CacheReading]:
    """Every kind holds its whole budget: `units` processes or connections, the shared one once."""
    budget = budget or {name: kind.start for name, kind in KINDS.items()}
    return {
        name: CacheReading(
            budget[name] * (1 if name == SHARED else units), 0, 0, 1 if name == SHARED else units
        )
        for name in KINDS
    }


def _reading(now: float, need: int, **kwargs: object) -> MemoryReading:
    kwargs.setdefault("caches", _full())
    return MemoryReading(now, need, LIMIT, **kwargs)  # type: ignore[arg-type]


def test_in_the_band_between_75_and_80_percent_nothing_changes() -> None:
    regulator, step = MemoryRegulator().observe(_reading(0.0, int(0.77 * LIMIT)))
    assert (step.change, step.generation) == ("", 0)
    assert step.budget == {name: kind.start for name, kind in KINDS.items()}
    assert step.aim == int(0.775 * LIMIT)
    assert not step.exhausted
    assert regulator.generation == 0


def test_above_80_percent_the_caches_shrink_at_once_down_to_the_aim() -> None:
    need = int(0.80 * LIMIT) + 5 * MIB
    _, step = MemoryRegulator().observe(_reading(0.0, need))
    assert step.change == SHRINK
    assert step.generation == 1
    freed = need - int(0.775 * LIMIT)
    # The process's own caches (2 processes of 16 MiB) go first, down to their least (28 MiB) …
    assert step.budget[LOCAL] == KINDS[LOCAL].least
    # … then the documents give the rest; SQLite and the shared cache keep theirs.
    assert step.budget[DOCUMENTS] < KINDS[DOCUMENTS].start
    assert step.budget[SQLITE] == KINDS[SQLITE].start
    assert step.budget[SHARED] == KINDS[SHARED].start
    taken = sum((KINDS[n].start - step.budget[n]) * 2 for n in (LOCAL, DOCUMENTS))
    assert freed - 2 <= taken <= freed + 2  # rounding over the units
    assert abs(step.freed - freed) <= 1  # the aim lies between two bytes
    assert not step.exhausted


def test_the_order_is_own_documents_sqlite_shared() -> None:
    order = sorted(KINDS, key=lambda name: KINDS[name].priority)
    assert order == [LOCAL, DOCUMENTS, SQLITE, SHARED]
    # Just above the mark: only the first gives.
    need = int(0.80 * LIMIT) + MIB
    _, step = MemoryRegulator().observe(_reading(0.0, need))
    assert step.budget[LOCAL] < KINDS[LOCAL].start
    assert step.budget[DOCUMENTS] == KINDS[DOCUMENTS].start
    assert step.budget[SHARED] == KINDS[SHARED].start


def test_when_every_cache_holds_its_least_the_caches_are_exhausted() -> None:
    _, step = MemoryRegulator().observe(_reading(0.0, int(0.95 * LIMIT)))
    assert step.change == SHRINK
    assert all(step.budget[name] == kind.least for name, kind in KINDS.items())
    assert step.exhausted
    assert step.reclaimable == 0


def test_after_a_step_down_it_waits_until_the_processes_applied_it() -> None:
    """Else it would take the same bytes twice, before the reports show them freed."""
    need = int(0.805 * LIMIT)
    regulator, first = MemoryRegulator().observe(_reading(0.0, need))
    assert first.generation == 1
    regulator, waiting = regulator.observe(_reading(SHRINK_SECONDS - 0.1, need))
    assert (waiting.change, waiting.generation, waiting.budget) == ("", 1, first.budget)
    _, again = regulator.observe(_reading(SHRINK_SECONDS, need, caches=_full(dict(first.budget))))
    assert again.generation == 2


def test_exhausted_stays_while_it_waits_and_ends_once_the_memory_is_back() -> None:
    regulator, step = MemoryRegulator().observe(_reading(0.0, int(0.95 * LIMIT)))
    assert step.exhausted
    regulator, step = regulator.observe(_reading(1.0, int(0.95 * LIMIT)))
    assert step.exhausted  # the emergency mode needs it without a gap
    _, step = regulator.observe(_reading(2.0, int(0.77 * LIMIT)))
    assert not step.exhausted


def test_pressure_shrinks_the_caches_also_below_the_mark() -> None:
    _, step = MemoryRegulator().observe(_reading(0.0, int(0.5 * LIMIT), pressure=12.0))
    assert step.change == SHRINK
    assert step.freed == int(0.02 * LIMIT)


def test_the_reserve_of_the_steward_counts_as_used() -> None:
    reserve = 32 * 8 * MIB
    need = int(0.80 * LIMIT) - reserve + MIB
    _, step = MemoryRegulator().observe(_reading(0.0, need, reserve=reserve))
    assert step.change == SHRINK
    _, step = MemoryRegulator().observe(_reading(0.0, need))
    assert step.change == GROW


def test_below_75_percent_full_caches_grow_slowly_by_their_hits_per_byte() -> None:
    caches = _full()
    caches[LOCAL] = replace(caches[LOCAL], hits=1000)
    caches[SHARED] = replace(caches[SHARED], hits=1000)
    regulator, first = MemoryRegulator().observe(_reading(0.0, LIMIT // 2, caches=caches))
    assert first.change == GROW  # no hits counted yet: each the same
    caches = _full(dict(first.budget))
    caches[LOCAL] = replace(caches[LOCAL], hits=1000 + 9000)  # 9000 hits on twice its budget
    caches[SHARED] = replace(caches[SHARED], hits=1000 + 100)
    regulator, step = regulator.observe(_reading(GROW_SECONDS, LIMIT // 2, caches=caches))
    assert step.change == GROW
    grown = {name: step.budget[name] - first.budget[name] for name in KINDS}
    assert grown[LOCAL] > grown[SHARED] >= 0
    assert grown[DOCUMENTS] == grown[SQLITE] == 0  # no hits: no share of the room
    room = GROW_SHARE * LIMIT
    total = sum(grown[n] * (1 if n == SHARED else 2) for n in KINDS)
    assert 0 < total <= room


def test_it_grows_at_most_every_ten_seconds_and_never_a_cache_that_is_not_full() -> None:
    regulator, step = MemoryRegulator().observe(_reading(0.0, LIMIT // 2))
    assert step.change == GROW
    regulator, step = regulator.observe(_reading(GROW_SECONDS - 1, LIMIT // 2))
    assert step.change == ""
    half = {
        name: CacheReading(cache.used // 4, 0, 0, cache.units)
        for name, cache in _full(dict(step.budget)).items()
    }
    _, step = regulator.observe(_reading(GROW_SECONDS * 2, LIMIT // 2, caches=half))
    assert step.change == ""  # they would not use more


def test_a_cache_grows_at_most_half_again_at_once_and_never_beyond_its_most() -> None:
    _, step = MemoryRegulator().observe(_reading(0.0, 0))
    for name, kind in KINDS.items():
        assert step.budget[name] <= max(kind.start * 3 // 2, kind.start + MIB)
    most = {name: kind.most for name, kind in KINDS.items()}
    most[SHARED] = 64 * MIB
    _, step = MemoryRegulator(budget=most).observe(
        _reading(0.0, 0, caches=_full(most), shared_most=64 * MIB)
    )
    assert step.change == ""  # every cache at its most
    assert step.budget == most


def test_the_shared_cache_holds_at_most_half_its_tmpfs() -> None:
    assert shared_most(None) == SHARED_UNMEASURED
    assert shared_most(GIB) == 512 * MIB
    assert shared_most(48 * GIB) == 24 * GIB  # no fixed most: a third of the host, halved
    assert shared_most(64 * MIB) == 32 * MIB
    assert shared_most(4 * MIB) == KINDS[SHARED].least


def test_what_the_caches_hold_above_their_least_is_reclaimable() -> None:
    _, step = MemoryRegulator().observe(_reading(0.0, int(0.77 * LIMIT)))
    expected = sum(
        (kind.start - kind.least) * (1 if name == SHARED else 2) for name, kind in KINDS.items()
    )
    assert step.reclaimable == expected


def test_a_kind_without_a_reading_keeps_its_budget() -> None:
    caches = {LOCAL: CacheReading(16 * MIB * 2, 0, 0, 2)}
    _, step = MemoryRegulator().observe(_reading(0.0, int(0.95 * LIMIT), caches=caches))
    assert step.budget[LOCAL] == KINDS[LOCAL].least
    assert step.budget[SHARED] == KINDS[SHARED].start
    assert step.exhausted


def test_without_a_limit_nothing_changes() -> None:
    _, step = MemoryRegulator().observe(MemoryReading(0.0, LIMIT, 0, caches=_full()))
    assert (step.change, step.generation) == ("", 0)


@given(
    st.lists(
        st.tuples(
            st.floats(0.0, 1.2),
            st.floats(0.0, 30.0),
            st.integers(0, 3),
            st.integers(0, 10_000),
        ),
        min_size=1,
        max_size=40,
    )
)
def test_every_budget_stays_between_least_and_most(
    steps: list[tuple[float, float, int, int]],
) -> None:
    """Hypothesis: whatever the readings, no cache leaves its bounds; the generation only grows."""
    regulator = MemoryRegulator()
    now, hits = 0.0, 0
    generation = 0
    for share, pressure, units, more in steps:
        now += 3.0
        hits += more
        caches = {
            name: CacheReading(regulator.budget[name] * max(1, units), hits, 0, units)
            for name in KINDS
        }
        regulator, step = regulator.observe(
            MemoryReading(now, int(share * LIMIT), LIMIT, pressure, caches=caches)
        )
        assert step.generation >= generation
        generation = step.generation
        for name, kind in KINDS.items():
            assert kind.least <= step.budget[name] <= kind.most
