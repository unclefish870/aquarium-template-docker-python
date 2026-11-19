"""The slots: fair order and room for the next job, as pure decisions (DAT-10)."""

from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.modules.jobs import JobState, QueuedJob
from app.modules.jobs.application.slots import (
    MAX_JOBS,
    MEMORY_SHARE,
    MIN_CORES,
    SCHEDULE_PATIENCE,
    Demand,
    Head,
    Load,
    Supply,
    admit,
    fair_order,
    learned,
)

NOW = datetime(2026, 10, 28, 12, tzinfo=UTC)


def _job(  # noqa: PLR0913 - one value per field the order looks at
    number: int,
    actor: str | None = None,
    way: str = "cli",
    *,
    priority: int = 0,
    created: datetime = NOW,
    state: JobState = JobState.QUEUED,
) -> QueuedJob:
    return QueuedJob(
        number, "backup", None, {}, actor, way, state, priority=priority, created=created
    )


def _head(job: QueuedJob, last: datetime | None = None) -> Head:
    return Head(job, last)


def _ids(jobs: tuple[QueuedJob, ...]) -> list[int]:
    return [job.id for job in jobs]


def test_interactive_work_goes_before_a_fresh_schedule() -> None:
    heads = [_head(_job(1, way="schedule")), _head(_job(2, "anna", "web"))]
    assert _ids(fair_order(heads, [], NOW)) == [2, 1]


def test_a_schedule_that_waited_long_counts_as_interactive() -> None:
    waited = NOW - SCHEDULE_PATIENCE
    heads = [_head(_job(2, "anna", "web")), _head(_job(1, way="schedule", created=waited))]
    assert _ids(fair_order(heads, [], NOW)) == [1, 2]


def test_priority_goes_before_the_shares() -> None:
    heads = [_head(_job(1, "anna", "web")), _head(_job(2, "ben", "web", priority=10))]
    assert _ids(fair_order(heads, [], NOW)) == [2, 1]


def test_the_share_with_the_fewest_running_jobs_goes_first() -> None:
    heads = [_head(_job(1, "anna", "web")), _head(_job(5, "ben", "web"))]
    running = [_job(3, "anna", "web", state=JobState.RUNNING)]
    assert _ids(fair_order(heads, running, NOW)) == [5, 1]


def test_between_equals_the_share_that_waited_longest_since_its_start_goes_first() -> None:
    heads = [
        _head(_job(1, "anna", "web"), NOW - timedelta(seconds=5)),
        _head(_job(2, "ben", "web"), NOW - timedelta(minutes=5)),
        _head(_job(3, None, "cli")),
    ]
    assert _ids(fair_order(heads, [], NOW)) == [3, 2, 1]


def test_the_terminal_and_the_schedules_are_shares_of_their_own() -> None:
    assert _job(1).share == "terminal"
    assert _job(1, "anna", "schedule").share == "schedule"
    assert _job(1, "anna", "web").share == _job(2, "anna", "api").share == "account:anna"


def test_with_nothing_running_the_next_job_starts_unless_jobs_are_stopped() -> None:
    huge = Load(Demand(cores=64.0, memory=10**12))
    short = Supply(1, memory_used=95, memory_limit=100, cpu_pressure=99.0, io_pressure=99.0)
    assert admit(huge, [], short) is None
    assert admit(huge, [], Supply(1, stage=1)) is None
    assert admit(huge, [], Supply(1, stage=3)) == "emergency"


def test_each_reason_keeps_a_job_waiting() -> None:
    one = Load(Demand(cores=1.0, memory=10))
    running = [one]
    assert admit(one, running, Supply(4, stage=1)) == "emergency"
    assert admit(Load(Demand(), exclusive=True), running, Supply(4)) == "exclusive"
    assert admit(one, [Load(Demand(), exclusive=True)], Supply(4)) == "exclusive"
    assert admit(one, [one] * MAX_JOBS, Supply(64)) == "limit"
    assert admit(one, [one] * 2, Supply(64, most_jobs=2)) == "limit"  # JOBS_MAX_PARALLEL
    assert admit(one, [one] * 2, Supply(64, most_jobs=3)) is None
    assert admit(one, [one] * MAX_JOBS, Supply(64, most_jobs=12)) == "limit"  # never above 8
    assert admit(one, running, Supply(4, web_first=True)) == "web_first"
    assert admit(one, [], Supply(4, web_first=True)) is None  # nothing runs: it starts anyway
    assert admit(Load(Demand(cores=3.5)), running, Supply(4)) == "cores"
    assert admit(one, running, Supply(4, memory_used=65, memory_limit=100)) == "memory"
    assert admit(one, running, Supply(4, cpu_pressure=30.0)) == "cpu_pressure"
    assert admit(one, running, Supply(4, io_pressure=30.0)) == "io_pressure"
    assert admit(one, running, Supply(4, memory_used=10, memory_limit=100)) is None


def test_a_command_without_runs_counts_as_one_core_and_a_tenth_of_the_memory() -> None:
    running = [Load(Demand(cores=1.0, memory=0))]
    assert admit(Load(Demand()), running, Supply(2, memory_used=59, memory_limit=100)) is None
    assert admit(Load(Demand()), running, Supply(2, memory_used=61, memory_limit=100)) == "memory"
    assert admit(Load(Demand()), running, Supply(1)) == "cores"


def test_the_demand_is_the_median_of_the_cores_and_the_largest_peak() -> None:
    assert learned([]) == Demand()
    assert learned([(10.0, 5, 10.0), (30.0, 9, 10.0), (20.0, 7, 10.0)]) == Demand(2.0, 9)
    assert learned([(1.0, 0, 10.0), (3.0, 0, 10.0)]) == Demand(0.2, None)
    assert learned([(0.0, 3, 10.0)]).cores == MIN_CORES  # a job that mostly waits
    assert learned([(5.0, 3, 0.0)]).cores == 1.0  # no wall time: as an unknown command


_demands = st.builds(
    Demand,
    cores=st.floats(min_value=0.0, max_value=16.0),
    memory=st.one_of(st.none(), st.integers(min_value=0, max_value=10**9)),
)
_loads = st.builds(Load, demand=_demands, exclusive=st.booleans())
_supplies = st.builds(
    Supply,
    cores=st.integers(min_value=1, max_value=16),
    memory_used=st.one_of(st.none(), st.integers(min_value=0, max_value=10**9)),
    memory_limit=st.one_of(st.none(), st.integers(min_value=1, max_value=10**9)),
    cpu_pressure=st.floats(min_value=0.0, max_value=100.0),
    io_pressure=st.floats(min_value=0.0, max_value=100.0),
    stage=st.integers(min_value=0, max_value=3),
)


@given(_loads, st.lists(_loads, max_size=10), _supplies)
def test_a_job_started_next_to_others_never_overbooks_the_container(
    candidate: Load, running: list[Load], supply: Supply
) -> None:
    if not running or admit(candidate, running, supply) is not None:
        return
    loads = [*running, candidate]
    assert sum(max(MIN_CORES, load.demand.cores) for load in loads) <= supply.cores
    assert len(loads) <= MAX_JOBS
    assert not any(load.exclusive for load in loads)
    assert supply.stage == 0
    if supply.memory_limit and supply.memory_used is not None and candidate.demand.memory:
        assert supply.memory_used + candidate.demand.memory <= MEMORY_SHARE * supply.memory_limit


@given(_loads, _supplies)
def test_an_empty_executor_always_starts_a_job_outside_the_last_stage(
    candidate: Load, supply: Supply
) -> None:
    assert (admit(candidate, [], supply) is None) == (supply.stage < 3)


@given(
    st.lists(
        st.tuples(
            st.sampled_from([None, "anna", "ben", "carl"]),
            st.sampled_from(["cli", "web", "schedule"]),
            st.integers(min_value=-100, max_value=100),
        ),
        min_size=1,
        max_size=8,
        unique_by=lambda entry: (entry[0], entry[1] == "schedule"),
    ),
    st.lists(st.sampled_from([None, "anna", "ben"]), max_size=4),
)
def test_the_fair_order_holds_every_head_once_and_is_stable(
    shares: list[tuple[str | None, str, int]], busy: list[str | None]
) -> None:
    heads = [
        _head(_job(n, actor, way, priority=priority), NOW - timedelta(seconds=n))
        for n, (actor, way, priority) in enumerate(shares, 1)
    ]
    running = [_job(100 + n, actor, "web" if actor else "cli") for n, actor in enumerate(busy)]
    order = fair_order(heads, running, NOW)
    assert sorted(_ids(order)) == sorted(head.job.id for head in heads)
    assert fair_order(list(reversed(heads)), running, NOW) == order
    interactive = [head.job for head in heads if head.job.way != "schedule"]
    if interactive:  # every schedule here is fresh: interactive work, then priority, then fewest
        first = order[0]
        top = max(job.priority for job in interactive)
        candidates = [job for job in interactive if job.priority == top]
        busy_of = {
            job.share: sum(other.share == job.share for other in running)
            for job in heads_jobs(heads)
        }
        assert first in candidates
        assert busy_of[first.share] == min(busy_of[job.share] for job in candidates)


def heads_jobs(heads: list[Head]) -> list[QueuedJob]:
    return [head.job for head in heads]
