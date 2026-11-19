"""The container's offer for the jobs: measured every few seconds, the regulator's each time."""

import json
from pathlib import Path

from app.modules.jobs import Supply
from app.modules.jobs.adapters.container_capacity import MEASURE_SECONDS, ContainerCapacity
from app.platform.capacity import Memory
from fakes.jobs import Clock


def test_the_offer_is_measured_every_few_seconds_and_the_stage_every_time(tmp_path: Path) -> None:
    state = tmp_path / "serve.json"
    clock = Clock()
    readings = iter([Memory(10, 100), Memory(50, 100)])
    capacity = ContainerCapacity(
        state,
        clock=clock,
        cores=lambda: (3, "300000 100000"),
        memory=lambda: next(readings),
        pressure=lambda resource: 5.0 if resource == "cpu" else 7.0,
    )
    assert capacity.supply() == Supply(3, 10, 100, 5.0, 7.0, 0)
    state.write_text(json.dumps({"stage": 2, "workers": 3}), encoding="utf-8")
    assert capacity.supply() == Supply(3, 10, 100, 5.0, 7.0, 2)
    clock.now = MEASURE_SECONDS
    assert capacity.supply().memory_used == 50


def test_without_serve_or_a_readable_state_the_stage_is_normal(tmp_path: Path) -> None:
    state = tmp_path / "serve.json"
    capacity = ContainerCapacity(
        state, cores=lambda: (1, None), memory=lambda: None, pressure=lambda _resource: 0.0
    )
    assert capacity.supply() == Supply(1)
    for content in ("{", "[]", '{"stage": "high"}'):
        state.write_text(content, encoding="utf-8")
        assert capacity.supply().stage == 0


def test_the_jobs_get_the_cores_the_web_leaves_and_wait_while_the_web_comes_first(
    tmp_path: Path,
) -> None:
    state = tmp_path / "serve.json"
    capacity = ContainerCapacity(
        state, cores=lambda: (8, None), memory=lambda: None, pressure=lambda _resource: 0.0
    )
    state.write_text(json.dumps({"job_cores": 3, "web_first": True}), encoding="utf-8")
    assert capacity.supply() == Supply(3, web_first=True)
    # Before the regulator decided, the container's cores; never more than those.
    state.write_text(json.dumps({"job_cores": 0}), encoding="utf-8")
    assert capacity.supply().cores == 8
    state.write_text(json.dumps({"job_cores": 99}), encoding="utf-8")
    assert capacity.supply().cores == 8


def test_what_the_caches_could_give_back_counts_as_free_for_a_job(tmp_path: Path) -> None:
    """CTR-16: the memory regulator takes it back from the caches once the job needs it."""
    state = tmp_path / "serve.json"
    capacity = ContainerCapacity(
        state,
        cores=lambda: (4, None),
        memory=lambda: Memory(80, 100),
        pressure=lambda _resource: 0.0,
    )
    state.write_text(json.dumps({"memory_reclaimable": 30}), encoding="utf-8")
    assert capacity.supply().memory_used == 50
    state.write_text(json.dumps({"memory_reclaimable": 300}), encoding="utf-8")
    assert capacity.supply().memory_used == 0
