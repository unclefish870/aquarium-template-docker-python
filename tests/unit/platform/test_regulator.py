"""The capacity regulator (CTR-16, UI-02) with readings fed in, and `serve` as a small model."""

import itertools
from dataclasses import dataclass, field, replace

from hypothesis import given, settings
from hypothesis import strategies as st

from app.platform.capacity import (
    CHANGE_SECONDS,
    HOLD_SECONDS,
    MIN_WORKERS,
    SHORT_REQUESTS,
    THREADS,
    EmergencyMode,
    Memory,
)
from app.platform.regulator import (
    CPU_FULL,
    CPU_HIGH_SECONDS,
    CPU_PRESSURE_HIGH,
    CPU_UP_PAUSE_SECONDS,
    DOWN_PAUSE_SECONDS,
    DRAINING,
    FULL_SECONDS,
    LIFETIME_SECONDS,
    LOW_SECONDS,
    MEMORY_SHORT,
    MOST,
    PAUSING,
    RENEW_BYTES,
    RENEW_GAP_SECONDS,
    STARTING,
    STEADY,
    UP_PAUSE_SECONDS,
    Reading,
    Regulator,
    Step,
    WebWorker,
)

ROOM = Memory(1 << 30, 8 << 30)  # 1 GiB of 8 in use
SHORT = Memory(7 << 30, 8 << 30)


@dataclass
class Serve:
    """`serve` as the regulator sees it: starts and drains as told; a new worker answers soon."""

    now: float = 0.0
    started: dict[str, float] = field(default_factory=lambda: {"web-1": 0.0, "web-2": 0.0})
    draining: dict[str, float] = field(default_factory=dict)
    rss: dict[str, int] = field(default_factory=dict)
    ready_after: float = 2.0
    drain_after: float = 1.0

    def follow(self, step: Step) -> None:
        for name in step.drain:
            if name in self.started:
                del self.started[name]
                self.draining[name] = self.now
        while len(self.started) < step.target:
            used = {int(n.split("-")[1]) for n in (*self.started, *self.draining)}
            number = next(n for n in itertools.count(1) if n not in used)
            self.started[f"web-{number}"] = self.now
        for name, since in list(self.draining.items()):
            if self.now - since >= self.drain_after:
                del self.draining[name]

    def reading(self, **load: object) -> Reading:
        workers = tuple(
            WebWorker(
                name, self.now - born >= self.ready_after, self.now - born, self.rss.get(name, 0)
            )
            for name, born in sorted(self.started.items())
        )
        fields: dict[str, object] = {"memory": ROOM, **load}
        return Reading(self.now, workers, tuple(self.draining), **fields)  # type: ignore[arg-type]  # keyword arguments from a dict


def _run(
    regulator: Regulator, serve: Serve, seconds: int, **load: object
) -> tuple[Regulator, list[Step]]:
    """One reading a second, `serve` following each step."""
    steps = []
    for _ in range(seconds):
        regulator, step = regulator.observe(serve.reading(**load))
        serve.follow(step)
        steps.append(step)
        serve.now += 1.0
    return regulator, steps


def _changes(steps: list[Step]) -> list[tuple[str, str, str]]:
    return [(s.change, s.reason, s.worker) for s in steps if s.change]


def test_a_queue_adds_one_worker_waits_until_it_answers_and_pauses_before_the_next() -> None:
    serve = Serve()
    regulator, steps = _run(Regulator(most=8, cores=8), serve, 40, queue_seconds=3.0)
    ups = [(index, s) for index, s in enumerate(steps) if s.change == "up"]
    assert [s.reason for _, s in ups][:2] == ["queue", "queue"]
    first, second = ups[0][0], ups[1][0]
    between = [s.status for s in steps[first + 1 : second]]
    assert STARTING in between and PAUSING in between
    # Each new worker answered after two seconds, and the next came the pause after that.
    assert second - first >= 2 + UP_PAUSE_SECONDS
    assert regulator.target == len(serve.started) <= 8


def test_the_first_worker_after_the_start_comes_without_the_pause() -> None:
    """The pause lets a new worker take its share first; at the start no worker is new."""
    serve = Serve()
    _, steps = _run(Regulator(most=8, cores=8), serve, 15, queue_seconds=3.0)
    first = next(index for index, step in enumerate(steps) if step.change == "up")
    assert first == int(serve.ready_after)  # the moment both started workers answered


def test_busy_threads_add_a_worker_as_well() -> None:
    serve = Serve()
    busy = int(0.85 * 2 * (THREADS - 1))
    _, steps = _run(Regulator(most=8, cores=8), serve, 15, busy=busy)
    assert _changes(steps)[0][:2] == ("up", "threads")


def test_busy_short_places_add_a_worker_though_the_threads_have_room() -> None:
    """Two workers take 8 short requests at once: 7 of them busy are more than 80 %."""
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 15, busy=7, short=6)
    assert not _changes(steps)
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 15, busy=7, short=7)
    assert _changes(steps)[0][:2] == ("up", "threads")


def test_answers_that_flow_need_no_worker_while_the_threads_have_room() -> None:
    """Twenty downloads and two short requests: short places and threads both have room."""
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 30, busy=22, short=2)
    assert not _changes(steps)


def test_a_full_cpu_gets_no_worker_and_puts_the_web_first() -> None:
    serve = Serve()
    _, steps = _run(Regulator(most=8, cores=8), serve, 20, queue_seconds=9.0, cpu_pressure=70.0)
    assert not _changes(steps)
    assert steps[-1].status == CPU_FULL
    assert steps[-1].web_first


def test_a_throttling_quota_is_a_full_cpu() -> None:
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 20, queue_seconds=9.0, throttled=0.3)
    assert steps[-1].status == CPU_FULL


def test_without_room_in_the_memory_no_worker_starts() -> None:
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 20, queue_seconds=9.0, memory=SHORT)
    assert not _changes(steps)
    assert steps[-1].status == MEMORY_SHORT
    assert not steps[-1].web_first  # the CPU has room: the jobs may run


def test_a_further_worker_must_leave_the_memory_below_seventy_percent() -> None:
    worker = 160 << 20
    below = Memory(int(0.70 * (8 << 30)) - worker - (1 << 20), 8 << 30)
    above = Memory(int(0.70 * (8 << 30)) - worker + (1 << 20), 8 << 30)
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 20, queue_seconds=9.0, memory=below)
    assert _changes(steps)[0][0] == "up"
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 20, queue_seconds=9.0, memory=above)
    assert steps[-1].status == MEMORY_SHORT


def test_what_the_caches_could_give_back_is_room_for_a_worker() -> None:
    """CTR-16: caches above their least make room; the memory regulator takes it from them."""
    worker = 160 << 20
    above = Memory(int(0.70 * (8 << 30)) - worker + (64 << 20), 8 << 30)
    _, steps = _run(
        Regulator(most=8, cores=8),
        Serve(),
        20,
        queue_seconds=9.0,
        memory=above,
        caches_reclaimable=128 << 20,
    )
    assert _changes(steps)[0][0] == "up"


def test_the_emergency_mode_waits_while_the_caches_still_give() -> None:
    """CTR-16: the caches shrink first; only once they are exhausted does a stage change."""
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 5)})
    regulator = Regulator(most=8, cores=8, target=4)
    seconds = int(HOLD_SECONDS) + 5
    regulator, steps = _run(regulator, serve, seconds, memory=SHORT, caches_exhausted=False)
    assert all(s.emergency is None for s in steps)
    assert regulator.emergency.stage == 0
    regulator, steps = _run(regulator, serve, seconds, memory=SHORT, caches_exhausted=True)
    assert [s.emergency.stage for s in steps if s.emergency is not None] == [1]


def test_one_worker_per_core_is_the_most() -> None:
    serve = Serve()
    _, steps = _run(Regulator(most=3, cores=3), serve, 60, queue_seconds=9.0)
    assert len(serve.started) == 3
    assert steps[-1].status == MOST


def test_a_long_low_load_drains_one_worker_at_a_time_and_never_below_two() -> None:
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 6)})
    regulator = Regulator(most=8, cores=8, target=5)
    regulator, steps = _run(regulator, serve, 200, busy=10)
    downs = [index for index, s in enumerate(steps) if s.change == "down"]
    assert downs[0] >= LOW_SECONDS  # the load fit into one fewer that long
    assert all(b - a >= DOWN_PAUSE_SECONDS for a, b in itertools.pairwise(downs))
    assert len(downs) == 3
    assert len(serve.started) == MIN_WORKERS
    assert all(s.status == DRAINING for s in steps if s.change == "down")


def test_a_worker_ends_only_when_the_others_take_the_load_at_half_their_threads() -> None:
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 4)})
    # 32 requests open: two workers would be busier than half of their 62 places.
    _, steps = _run(Regulator(most=8, cores=8, target=3), serve, 120, busy=32)
    assert not _changes(steps)
    _, steps = _run(Regulator(most=8, cores=8, target=3), serve, 120, busy=31)
    assert _changes(steps)[0][:2] == ("down", "low_load")


def test_a_worker_ends_only_when_the_others_take_the_short_requests_at_half_their_places() -> None:
    """The same measure down as up, so that the regulator does not swing."""
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 4)})
    half = SHORT_REQUESTS * (3 - 1) // 2
    _, steps = _run(Regulator(most=8, cores=8, target=3), serve, 120, busy=half + 1, short=half + 1)
    assert not _changes(steps)
    _, steps = _run(Regulator(most=8, cores=8, target=3), serve, 120, busy=half, short=half)
    assert _changes(steps)[0][:2] == ("down", "low_load")


def test_a_worker_that_ran_its_lifetime_is_replaced_by_a_new_one_first() -> None:
    old = -LIFETIME_SECONDS
    serve = Serve(started={"web-1": old, "web-2": old + 1})
    regulator, steps = _run(Regulator(most=8, cores=8), serve, 30)
    renew = [s for s in steps if s.change == "renew"]
    assert [(s.reason, s.worker, s.status) for s in renew] == [
        ("lifetime", "web-1", STARTING),  # web-3 starts first
        ("lifetime", "web-1", DRAINING),  # then web-1 is drained, once web-3 answers
    ]
    assert set(serve.started) == {"web-2", "web-3"}
    # Never two at once: the next one waits the gap after this one began.
    regulator, later = _run(regulator, serve, int(RENEW_GAP_SECONDS) - 40)
    assert not [s for s in later if s.change == "renew"]
    _, after = _run(regulator, serve, 60)
    assert [s.worker for s in after if s.change == "renew"][:1] == ["web-2"]


def test_a_worker_whose_memory_grew_is_renewed_and_without_room_drained_first() -> None:
    serve = Serve(rss={"web-2": RENEW_BYTES})
    _, steps = _run(Regulator(most=8, cores=8), serve, 10, memory=Memory(13 << 29, 8 << 30))
    renew = [s for s in steps if s.change == "renew"]
    assert [(s.reason, s.worker, s.status, s.target) for s in renew] == [
        ("memory", "web-2", DRAINING, 2)  # no room for a third: drained, then started anew
    ]
    assert len(serve.started) == MIN_WORKERS
    assert set(serve.started) == {"web-1", "web-3"}  # web-2's number was taken while it drained


def test_stage_two_of_the_emergency_mode_drains_a_worker_at_once() -> None:
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 5)})
    regulator = Regulator(
        most=8,
        cores=8,
        target=4,
        emergency=EmergencyMode(stage=1, short_since=0.0, changed_at=-CHANGE_SECONDS),
    )
    # 49 requests open do not fit into three workers: only the emergency mode drains one.
    regulator, steps = _run(regulator, serve, int(HOLD_SECONDS) + 5, memory=SHORT, busy=49)
    staged = [s for s in steps if s.emergency is not None]
    assert [(s.emergency.stage, s.emergency.cap) for s in staged if s.emergency] == [(2, 3)]
    assert ("down", "emergency") in [c[:2] for c in _changes(steps)]
    assert len(serve.started) == 3
    assert regulator.emergency.cap == 3


def test_the_jobs_get_the_cores_the_web_leaves() -> None:
    regulator = Regulator(most=8, cores=8)
    _, step = regulator.observe(Serve().reading(web_cores=2.2))
    assert step.job_cores == 5
    _, step = regulator.observe(Serve().reading(web_cores=20.0))
    assert step.job_cores == 1


def test_a_drain_serve_never_finishes_is_forgotten_after_a_while() -> None:
    serve = Serve(started={"web-1": 0.0, "web-2": 0.0, "web-3": 0.0}, drain_after=1e9)
    regulator, _ = _run(Regulator(most=8, cores=8, target=3), serve, 100, busy=1)
    assert regulator.drain
    regulator, steps = _run(regulator, serve, 200, busy=1)
    assert steps[-1].status != DRAINING or regulator.drain != ()


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.integers(0, 300),  # busy
            st.sampled_from([0.0, 1.0, 3.0, 9.0]),  # queue seconds
            st.sampled_from([0.0, 10.0, 60.0]),  # cpu pressure
            st.sampled_from([ROOM, SHORT]),
        ),
        min_size=1,
        max_size=80,
    ),
    st.integers(2, 16),
)
def test_the_regulator_keeps_its_bounds_whatever_the_load(
    loads: list[tuple[int, float, float, Memory]], cores: int
) -> None:
    serve = Serve()
    regulator = Regulator(most=cores, cores=cores)
    for busy, queue, pressure, memory in loads:
        for _ in range(5):
            reading = serve.reading(
                busy=busy, queue_seconds=queue, cpu_pressure=pressure, memory=memory
            )
            regulator, step = regulator.observe(reading)
            # Never fewer than two, at most one per core and one being renewed beside them.
            assert MIN_WORKERS <= step.target <= cores + 1
            # Never more than one drain at a time; no step while one runs.
            assert len(step.drain) <= 1
            assert 1 <= step.job_cores <= cores
            if step.change == "up":
                assert pressure < CPU_PRESSURE_HIGH and memory is ROOM
            serve.follow(step)
            serve.now += 1.0
        assert len(serve.started) >= MIN_WORKERS


def test_a_steady_load_is_steady() -> None:
    serve = Serve()
    _, steps = _run(Regulator(most=8, cores=8), serve, 30, busy=10)
    assert steps[-1].status == STEADY
    assert not _changes(steps)
    assert replace(steps[-1], job_cores=0).target == MIN_WORKERS


def _run_hot(
    regulator: Regulator, serve: Serve, seconds: int, cores: float, **load: object
) -> tuple[Regulator, list[Step]]:
    """Like `_run`, with the web's cores a fixed total however many workers share it."""
    steps = []
    for _ in range(seconds):
        regulator, step = regulator.observe(serve.reading(web_cores=cores, **load))
        serve.follow(step)
        steps.append(step)
        serve.now += 1.0
    return regulator, steps


def test_hot_workers_get_one_more_slowly_and_the_next_only_after_a_pause() -> None:
    """CTR-16: 0.9 cores per worker for 30 s; then 60 s before the next step for the CPU."""
    serve = Serve()
    steps: list[Step] = []
    regulator = Regulator(most=8, cores=8)
    for _ in range(200):  # every worker stays hot: the load grows with them
        regulator, step = regulator.observe(serve.reading(web_cores=0.95 * len(serve.started)))
        serve.follow(step)
        steps.append(step)
        serve.now += 1.0
    ups = [index for index, s in enumerate(steps) if s.change == "up"]
    assert [steps[i].reason for i in ups] == ["cpu"] * len(ups)
    assert ups[0] >= CPU_HIGH_SECONDS
    assert all(b - a >= CPU_UP_PAUSE_SECONDS for a, b in itertools.pairwise(ups))
    assert len(ups) >= 2


def test_a_steady_cpu_load_settles_between_the_two_marks() -> None:
    """Three cores of load: hot on two and on three workers, settled on four, never swinging."""
    regulator, steps = _run_hot(Regulator(most=8, cores=8), Serve(), 400, 3.0)
    assert [c[:2] for c in _changes(steps)] == [("up", "cpu"), ("up", "cpu")]
    assert regulator.target == 4


def test_a_cpu_that_cooled_off_drains_quickly_one_at_a_time() -> None:
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 6)})
    _, steps = _run_hot(Regulator(most=8, cores=8, target=5), serve, 120, 1.0, busy=4)
    downs = [index for index, s in enumerate(steps) if s.change == "down"]
    assert [steps[i].reason for i in downs] == ["low_load"] * 3
    assert downs[0] >= LOW_SECONDS  # the load fit into one fewer that long
    assert all(b - a >= DOWN_PAUSE_SECONDS for a, b in itertools.pairwise(downs))
    assert len(serve.started) == MIN_WORKERS


def test_the_cpu_never_takes_a_worker_the_places_still_need() -> None:
    """Prio 1 first: an idle CPU but 49 requests open, more than half of three workers' places."""
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 5)})
    _, steps = _run_hot(Regulator(most=8, cores=8, target=4), serve, 120, 0.1, busy=49)
    assert not _changes(steps)


def test_no_worker_ends_while_the_others_could_not_take_its_cpu() -> None:
    """Two cores on four workers: not hot (0.5 each), yet 0.67 each on three is too much."""
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 5)})
    _, steps = _run_hot(Regulator(most=8, cores=8, target=4), serve, 120, 2.0, busy=4)
    assert not _changes(steps)
    assert steps[-1].status == STEADY


def test_the_places_are_at_most_what_the_steward_holds() -> None:
    """CTR-16: 30 of the steward's 32 open are over 80 %, though two workers have 64 threads."""
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 15, busy=30, steward_requests=32)
    assert _changes(steps)[0][:2] == ("up", "threads")
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 15, busy=30)
    assert not _changes(steps)


def test_one_fewer_counts_the_places_the_steward_holds_as_well() -> None:
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 4)})
    _, steps = _run(Regulator(most=8, cores=8, target=3), serve, 60, busy=17, steward_requests=32)
    assert not _changes(steps)
    serve = Serve(started={f"web-{n}": 0.0 for n in range(1, 4)})
    _, steps = _run(Regulator(most=8, cores=8, target=3), serve, 60, busy=16, steward_requests=32)
    assert _changes(steps)[0][:2] == ("down", "low_load")


def test_the_cpu_is_full_only_after_a_while_without_a_free_core() -> None:
    """Less than one core free brakes after 15 s without a pause, and lets go at once."""
    regulator, serve = Regulator(most=8, cores=8), Serve()
    regulator, _ = _run(regulator, serve, int(FULL_SECONDS) - 1, cpu_cores=7.5)
    _, steps = _run(regulator, serve, 1, queue_seconds=9.0, cpu_cores=7.5)
    assert steps[-1].change == "up"  # 14 s without a free core: still room
    regulator, serve = Regulator(most=8, cores=8), Serve()
    regulator, _ = _run(regulator, serve, int(FULL_SECONDS), cpu_cores=7.5)
    regulator, steps = _run(regulator, serve, 1, queue_seconds=9.0, cpu_cores=7.5)
    assert steps[-1].status == CPU_FULL
    assert steps[-1].web_first
    _, steps = _run(regulator, serve, 1, queue_seconds=9.0, cpu_cores=6.5)
    assert steps[-1].change == "up"  # a core is free again


def test_some_pressure_on_the_cpu_is_no_brake_but_much_is() -> None:
    """The pressure is the emergency brake only: 30 % lets a worker start, 61 % does not."""
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 20, queue_seconds=9.0, cpu_pressure=30.0)
    assert _changes(steps)[0][0] == "up"
    _, steps = _run(Regulator(most=8, cores=8), Serve(), 20, queue_seconds=9.0, cpu_pressure=61.0)
    assert steps[-1].status == CPU_FULL


def test_hot_workers_on_a_full_cpu_get_none_and_put_the_web_first() -> None:
    _, steps = _run_hot(
        Regulator(most=8, cores=8), Serve(), int(CPU_HIGH_SECONDS) + 20, 1.9, throttled=0.3
    )
    assert not _changes(steps)
    assert steps[-1].status == CPU_FULL
    assert steps[-1].web_first
