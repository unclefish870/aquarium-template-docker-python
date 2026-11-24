"""Fake and real store of the sign-in throttle behave alike (QUA-09) and forget old addresses
(SEC-09, DAT-17): the table `web_signinthrottle` never keeps an address for good."""

from contextlib import closing
from pathlib import Path

import pytest

from app.entrypoints.web.protection import LoginThrottle, ThrottleStore
from app.entrypoints.web.throttle_store import DatabaseThrottleStore
from databases import core_database, live
from fakes.throttle import MemoryThrottleStore

HOUR = 3600.0


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> ThrottleStore:
    if request.param == "fake":
        return MemoryThrottleStore()
    core_database(tmp_path / "core.sqlite", tmp_path)
    return DatabaseThrottleStore()


def _addresses(store: ThrottleStore, *addresses: str) -> list[str]:
    """The addresses the store holds an entry for (read only, as `get` belongs to a block)."""
    return [address for address in addresses if store.change(address, lambda e: (e, e is not None))]


def test_a_failure_forgets_the_addresses_idle_for_an_hour(store: ThrottleStore) -> None:
    clock = [1000.0]
    throttle = LoginThrottle(store, clock=lambda: clock[0])
    for number in range(5):
        throttle.failed(f"10.0.0.{number}")
    names = tuple(f"10.0.0.{number}" for number in range(5))
    assert _addresses(store, *names) == list(names)
    clock[0] += HOUR - 1
    throttle.failed("10.0.1.1")  # the others failed less than an hour ago
    assert _addresses(store, *names) == list(names)
    clock[0] += 10
    throttle.failed("10.0.1.2")  # now they are over an hour old: nothing waits, nothing counts
    assert _addresses(store, *names, "10.0.1.1", "10.0.1.2") == ["10.0.1.1", "10.0.1.2"]


def test_an_address_that_still_waits_stays(store: ThrottleStore) -> None:
    clock = [1000.0]
    throttle = LoginThrottle(store, clock=lambda: clock[0], longest=100 * int(HOUR))
    for _ in range(14):  # a wait of 2^13 s, longer than an hour
        throttle.failed("slow")
    clock[0] += HOUR + 1
    throttle.failed("other")
    assert _addresses(store, "slow", "other") == ["slow", "other"]
    clock[0] += 3 * HOUR  # its wait is over for more than an hour
    throttle.failed("last")
    assert _addresses(store, "slow", "other", "last") == ["last"]


def _count(path: Path) -> int:
    with closing(live(path)) as connection:
        ((count,),) = connection.execute("SELECT count(*) FROM web_signinthrottle").fetchall()
    return int(count)


def test_the_real_store_deletes_the_rows(tmp_path: Path) -> None:
    core_database(tmp_path / "core.sqlite", tmp_path)
    store = DatabaseThrottleStore()
    throttle = LoginThrottle(store, clock=lambda: 1000.0)
    throttle.failed("a")
    throttle.failed("b")
    assert _count(tmp_path / "core.sqlite") == 2
    store.forget(1000.0 + HOUR)
    assert _count(tmp_path / "core.sqlite") == 0
