"""The fake and the Django store of connections behave the same (QUA-09, UI-20)."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.kernel.errors import DomainError
from app.modules.connections.adapters.django_connections import DjangoConnectionStore
from app.modules.connections.application.ports.connection_store import ConnectionStore
from app.modules.connections.domain.connection import Connection
from app.platform.sealed import Sealer
from databases import core_database
from fakes.connections import FakeConnections

NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> ConnectionStore:
    if request.param == "fake":
        return FakeConnections()
    core_database(tmp_path / "core.sqlite", tmp_path)
    sealer = Sealer(lambda: b"k" * 50, "connections")
    return DjangoConnectionStore(lambda: None, sealer, lambda _secret: None)


def _station(name: str, url: str = "https://station.example/feed") -> Connection:
    return Connection(name, url, "none", None, False, 10, NOW, need="weather")


def test_a_new_connection_is_stored_without_a_secret(store: ConnectionStore) -> None:
    store.add(replace(_station("station_b"), stored_secret=True))
    assert store.get("station_b") == _station("station_b")
    assert store.secret("station_b") is None
    assert store.get("missing") is None


def test_a_second_connection_of_the_same_name_is_refused_and_the_first_stays(
    store: ConnectionStore,
) -> None:
    store.add(_station("station_b"))
    with pytest.raises(DomainError) as twice:
        store.add(_station("station_b", "https://other.example/feed"))
    assert twice.value.message_key == "connection_exists"
    assert store.connections() == (_station("station_b"),)


def test_a_deleted_connection_frees_its_name(store: ConnectionStore) -> None:
    store.add(_station("station_b"))
    store.save_secret("station_b", "pin-1234")
    assert store.get("station_b").stored_secret  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.delete("station_b")
    assert not store.delete("station_b")
    store.add(_station("station_b"))
    assert store.secret("station_b") is None
