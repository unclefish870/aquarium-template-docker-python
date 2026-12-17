"""A test marked `serial` never runs beside other tests (QUA-09, tests/conftest.py)."""

from typing import cast

import pytest

import conftest


class _Item:
    """What the hook reads of a collected test: its markers."""

    def __init__(self, *markers: str) -> None:
        self.markers = list(markers)
        self.added: list[pytest.MarkDecorator] = []

    def get_closest_marker(self, name: str) -> str | None:
        return name if name in self.markers else None

    def add_marker(self, marker: pytest.MarkDecorator) -> None:
        self.added.append(marker)


def _config() -> pytest.Config:
    return cast("pytest.Config", None)  # the hook reads the config only to deselect core tests


def _items(*items: _Item) -> list[pytest.Item]:
    return cast("list[pytest.Item]", list(items))  # the hook reads only the markers


def test_a_serial_test_is_skipped_in_a_worker_and_runs_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serial, other = _Item("serial"), _Item()
    monkeypatch.delenv("AQUARIUM_PROJECT_TESTS_ONLY", raising=False)
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw3")
    conftest.pytest_collection_modifyitems(_config(), _items(serial, other))
    assert [marker.name for marker in serial.added] == ["skip"]
    assert other.added == []
    monkeypatch.delenv("PYTEST_XDIST_WORKER")
    alone = _Item("serial")
    conftest.pytest_collection_modifyitems(_config(), _items(alone))
    assert alone.added == []
