"""The container's offer for the jobs: measured every few seconds, the stage each time."""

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
