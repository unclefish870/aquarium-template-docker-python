"""The counters of `/metrics` (LOG-13): counted per process, summed in the core database."""

import threading
from pathlib import Path
from typing import cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.events import Event
from app.platform.database import Database, DatabaseError
from app.platform.meter import Meter, Tally, labels, parsed_labels
from app.platform.metrics import Flusher, MetricStore
from conftest import logged
from databases import core_database, empty_database, written


@pytest.fixture
def database(tmp_path: Path) -> Database:
    database = core_database(tmp_path / "core.sqlite", tmp_path / "locks")
    return database


def test_labels_are_written_in_order_and_escaped() -> None:
    assert labels(route="api/v1/<verb>", method="GET") == 'route="api/v1/<verb>",method="GET"'
    assert labels(path='a"b\\c\nd') == 'path="a\\"b\\\\c\\nd"'


@given(st.dictionaries(st.from_regex(r"[a-z_][a-z0-9_]{0,8}", fullmatch=True), st.text()))
def test_labels_read_back_as_they_were_written(values: dict[str, str]) -> None:
    assert parsed_labels(labels(**values)) == values


def test_a_meter_hands_over_its_counts_once() -> None:
    meter = Meter()
    meter.add("request", "a", 5.0)
    meter.add("request", "a", 15.0)
    meter.add("request", "b", 1.0)
    assert meter.take() == {
        ("request", "a"): Tally(2, 20.0, 15.0),
        ("request", "b"): Tally(1, 1, 1),
    }
    assert meter.take() == {}


def test_threads_never_lose_a_count() -> None:
    meter = Meter()

    def count() -> None:
        for _ in range(1000):
            meter.add("request", "a", 1.0)

    threads = [threading.Thread(target=count) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert meter.take()[("request", "a")].count == 8000


def test_taking_the_counts_leaves_the_meter_empty() -> None:
    """DAT-17: the meter holds one tally per series since the last flush, never more."""
    meter = Meter()
    meter.add("request", "a", 1.0)
    meter.add("request", "a", 3.0)
    meter.add("request", "b", 2.0)
    taken = meter.take()
    assert {series: tally.count for series, tally in taken.items()} == {
        ("request", "a"): 2,
        ("request", "b"): 1,
    }
    assert meter.take() == {}


@pytest.mark.usefixtures("database")
def test_the_store_adds_the_counts_of_every_process() -> None:
    store = MetricStore()
    store.add({("request", "a"): Tally(2, 20.0, 15.0)})
    store.add({("request", "a"): Tally(1, 30.0, 30.0), ("sqlite_commit", "b"): Tally(1, 2.0, 2.0)})
    assert list(store.read()) == [
        (("request", "a"), Tally(3, 50.0, 30.0)),
        (("sqlite_commit", "b"), Tally(1, 2.0, 2.0)),
    ]


@given(st.lists(st.tuples(st.sampled_from("abc"), st.floats(0, 1e6)), max_size=40))
def test_flushing_in_any_split_sums_to_the_same(
    tmp_path_factory: pytest.TempPathFactory, durations: list[tuple[str, float]]
) -> None:
    folder = tmp_path_factory.mktemp("metrics")
    core_database(folder / "p.sqlite", folder / "locks")
    store, meter = MetricStore(), Meter()
    expected: dict[str, Tally] = {}
    for number, (series, ms) in enumerate(durations):
        meter.add("request", series, ms)
        expected.setdefault(series, Tally()).add(ms)
        if number % 3 == 0:
            store.add(meter.take())
    store.add(meter.take())
    stored = {name[1]: tally for name, tally in store.read()}
    assert stored.keys() == expected.keys()
    for series, tally in expected.items():
        assert stored[series].count == tally.count
        assert stored[series].max_ms == tally.max_ms
        assert stored[series].total_ms == pytest.approx(tally.total_ms)


def test_each_write_transaction_is_counted_but_not_the_flush(tmp_path: Path) -> None:
    meter = Meter()
    database = core_database(tmp_path / "p.sqlite", tmp_path / "l", waits=meter)
    meter.take()  # nothing counted before
    with written(database) as connection:
        connection.execute("SELECT 1")
    flusher = Flusher(meter, MetricStore())
    flusher.flush()
    flusher.flush()  # the first flush wrote, but counted no transaction of its own
    ((series, tally),) = MetricStore().read()
    assert series == ("sqlite_commit", 'database="p"')
    assert tally.count == 1


@pytest.mark.usefixtures("database")
def test_the_flusher_writes_at_intervals_and_when_it_stops() -> None:
    meter = Meter()
    flusher = Flusher(meter, MetricStore(), seconds=0.05)
    flusher.start()
    meter.add("request", "a", 1.0)
    flusher.stop()
    assert [tally.count for _, tally in MetricStore().read()] == [1]


def test_a_store_that_cannot_be_written_keeps_the_counts_and_says_so_once(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    empty_database(tmp_path / "old.sqlite")
    meter = Meter()
    meter.add("request", "a", 1.0)
    flusher = Flusher(meter, MetricStore())
    flusher.flush()
    meter.add("request", "a", 3.0)
    flusher.flush()
    assert "metric" in str(logged(events, Event.METRICS_FAILED)["detail"])  # one record
    assert meter.take() == {("request", "a"): Tally(2, 4.0, 3.0)}  # for the next write


class _Answering:
    """A store that answers each write with the next of `refusals`: refused or stored."""

    def __init__(self, *refusals: bool) -> None:
        self.refusals = list(refusals)
        self.stored: list[object] = []

    def add(self, taken: object) -> None:
        if self.refusals.pop(0):
            raise DatabaseError("database_failed", detail="database is locked")
        self.stored.append(taken)


def test_a_refusal_is_logged_again_once_a_write_succeeded_in_between(
    events: pytest.LogCaptureFixture,
) -> None:
    store = _Answering(True, False, True)
    flusher = Flusher(Meter(), cast("MetricStore", store))
    for _ in store.refusals[:]:
        flusher.meter.add("request", "a", 1.0)
        flusher.flush()
    failed = [record for record in events.records if record.msg is Event.METRICS_FAILED]
    assert len(failed) == 2  # once per stretch of refusals
    assert len(store.stored) == 1


@pytest.mark.usefixtures("database")
def test_during_a_restore_the_counts_wait_in_the_meter() -> None:
    """BAK-04: nothing writes while the database is being replaced."""
    restoring = True
    flusher = Flusher(Meter(), MetricStore(), paused=lambda: restoring)
    flusher.meter.add("request", "a", 5.0)
    flusher.flush()
    assert list(flusher.store.read()) == []
    restoring = False
    flusher.flush()
    assert [(name, tally.count) for (name, _), tally in flusher.store.read()] == [("request", 1)]
