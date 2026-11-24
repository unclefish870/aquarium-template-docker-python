"""Each process's caches under the memory regulator: budget in, report out (CTR-16, DAT-18)."""

import json
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.platform import memory_share
from app.platform.memory_regulator import DOCUMENTS, KINDS, LOCAL
from app.platform.memory_share import LOOK_SECONDS, REPORT_SECONDS, Participant, read_report
from app.platform.watcher_state import MemoryState, WatcherState


class _Cache(Participant):
    """A cache that holds what it is told."""

    def __init__(self, kind: str, used: int = 100) -> None:
        super().__init__(kind)
        self.limits: list[int] = []
        self.used = used
        self.shrunk = 0

    def current_bytes(self) -> int:
        return self.used

    def units(self) -> int:
        return 1

    def hits(self) -> tuple[int, int]:
        return 7, 3

    def set_limit(self, limit: int) -> None:
        self.limits.append(limit)

    def shrink(self) -> None:
        self.shrunk += 1


@pytest.fixture(autouse=True)
def alone(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Only the test's caches take part; the program's own keep their size."""
    monkeypatch.setattr(memory_share._share, "participants", [])
    memory_share.reset()
    yield
    memory_share.reset()


def _state(path: Path, pid: int, generation: int, budget: dict[str, int]) -> None:
    WatcherState(pid=pid, memory=MemoryState(generation=generation, budget=budget)).write(path)


def test_without_setup_nothing_is_read_or_written(tmp_path: Path) -> None:
    cache = memory_share.join(_Cache(LOCAL))
    memory_share.look(100.0)
    assert cache.limits == []
    assert memory_share.limit(LOCAL) == KINDS[LOCAL].start
    assert list(tmp_path.iterdir()) == []


def test_a_new_budget_is_applied_once_and_reported_at_once(tmp_path: Path) -> None:
    local, documents = memory_share.join(_Cache(LOCAL)), memory_share.join(_Cache(DOCUMENTS, 40))
    second = memory_share.join(_Cache(LOCAL, 60))
    report, state = tmp_path / "7.memory", tmp_path / "state.json"
    memory_share.setup(report, state, keep_looking=False)
    _state(state, 11, 1, {LOCAL: 4 << 20, DOCUMENTS: 2 << 20, "unknown": 5})
    memory_share.look(100.0)
    assert (local.limits, documents.limits, second.limits) == ([4 << 20], [2 << 20], [4 << 20])
    assert memory_share.limit(LOCAL) == 4 << 20
    assert local.shrunk == 1  # before each report
    raw = json.loads(report.read_text(encoding="utf-8"))
    assert raw["applied"] == [11, 1]
    assert read_report(report) == {LOCAL: (160, 14, 6, 2), DOCUMENTS: (40, 7, 3, 1)}
    # The same generation again: nothing to apply; a new watcher counts from 1 anew.
    state.write_text(state.read_text(encoding="utf-8") + " ", encoding="utf-8")
    memory_share.look(100.0 + LOOK_SECONDS)
    assert local.limits == [4 << 20]
    _state(state, 12, 1, {LOCAL: 3 << 20})
    memory_share.look(100.0 + 2 * LOOK_SECONDS)
    assert local.limits == [4 << 20, 3 << 20]
    assert documents.limits == [2 << 20]


def test_it_looks_at_most_every_few_seconds_and_reports_every_five(tmp_path: Path) -> None:
    cache = memory_share.join(_Cache(LOCAL))
    report, state = tmp_path / "7.memory", tmp_path / "state.json"
    memory_share.setup(report, state, keep_looking=False)
    memory_share.look(100.0)
    assert report.is_file()  # the first report at once
    report.unlink()
    _state(state, 11, 1, {LOCAL: 4 << 20})
    memory_share.look(100.0 + LOOK_SECONDS / 2)
    assert cache.limits == []
    memory_share.look(100.0 + LOOK_SECONDS)
    assert cache.limits == [4 << 20]
    report.unlink()
    memory_share.look(100.0 + 2 * LOOK_SECONDS)
    assert not report.exists()  # nothing new, and not five seconds yet
    memory_share.look(100.0 + LOOK_SECONDS + REPORT_SECONDS)
    assert report.is_file()


def test_a_budget_before_the_first_decision_is_none(tmp_path: Path) -> None:
    cache = memory_share.join(_Cache(LOCAL))
    state = tmp_path / "state.json"
    memory_share.setup(tmp_path / "7.memory", state, keep_looking=False)
    _state(state, 11, 0, {})
    memory_share.look(100.0)
    assert cache.limits == []


def test_a_cache_that_joins_later_gets_the_budget_there_is(tmp_path: Path) -> None:
    memory_share.join(_Cache(LOCAL))
    state = tmp_path / "state.json"
    memory_share.setup(tmp_path / "7.memory", state, keep_looking=False)
    _state(state, 11, 3, {LOCAL: 5 << 20})
    memory_share.look(100.0)
    late = memory_share.join(_Cache(LOCAL))
    assert late.limits == [5 << 20]


@pytest.mark.parametrize(
    "content",
    [
        "no json",
        "[]",
        '{"caches": []}',
        '{"caches": {"local": {"used": -1, "hits": 0, "misses": 0, "units": 1}}}',
        '{"caches": {"local": {"used": true, "hits": 0, "misses": 0, "units": 1}}}',
        '{"caches": {"local": {"used": 1, "hits": 0, "misses": 0}}}',
    ],
)
def test_a_damaged_report_says_nothing(tmp_path: Path, content: str) -> None:
    path = tmp_path / "7.memory"
    path.write_text(content, encoding="utf-8")
    assert read_report(path) in (None, {})
    assert read_report(tmp_path / "none.memory") is None


def test_a_report_of_an_unknown_kind_is_left_out(tmp_path: Path) -> None:
    path = tmp_path / "7.memory"
    values = {"used": 1, "hits": 2, "misses": 3, "units": 1}
    path.write_text(json.dumps({"caches": {"local": values, "other": values}}), encoding="utf-8")
    assert read_report(path) == {LOCAL: (1, 2, 3, 1)}


def test_least_most_and_priority_are_the_kinds() -> None:
    cache = _Cache(DOCUMENTS)
    kind = KINDS[DOCUMENTS]
    assert (cache.least, cache.most, cache.priority) == (kind.least, kind.most, kind.priority)


def test_a_process_looks_on_its_own_while_no_cache_is_used(tmp_path: Path) -> None:
    """CTR-16: an idle process gives its caches back too."""
    cache = memory_share.join(_Cache(LOCAL))
    state = tmp_path / "state.json"
    _state(state, 11, 1, {LOCAL: 6 << 20})
    memory_share.setup(tmp_path / "7.memory", state)
    report = tmp_path / "7.memory"
    for _ in range(int(3 * LOOK_SECONDS * 10)):
        if cache.limits and report.is_file():  # the look sets the limits first, then reports
            break
        time.sleep(0.1)
    assert cache.limits == [6 << 20]
    assert report.is_file()
