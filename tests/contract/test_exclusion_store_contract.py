"""The fake and the SQLite exclusion store behave the same (QUA-09, DAT-03)."""

from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.modules.example import (
    Exclusion,
    ExclusionExistsError,
    ExclusionNotFoundError,
    ExclusionStore,
)
from app.modules.example.adapters.django_exclusions import DjangoExclusionStore
from databases import core_database, live, program_beside
from fakes.exclusions import InMemoryExclusionStore

NOW = datetime(2026, 11, 8, 12, tzinfo=UTC)


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> ExclusionStore:
    if request.param == "fake":
        return InMemoryExclusionStore()
    core_database(tmp_path / "core.sqlite", tmp_path)
    return DjangoExclusionStore()


def _exclusion(name: str = "raw", pattern: str = "*.raw", owner: str | None = "anna") -> Exclusion:
    return Exclusion(name, pattern, owner, NOW)


def test_a_new_exclusion_is_stored_as_given(store: ExclusionStore) -> None:
    assert store.add(_exclusion()) == _exclusion()
    assert store.get("raw") == _exclusion()
    assert store.get("missing") is None
    assert store.add(_exclusion("cache", "cache/**", None)).owner is None
    with pytest.raises(ExclusionExistsError):
        store.add(_exclusion(pattern="*.cr3"))
    assert store.get("raw") == _exclusion()


def test_the_exclusions_are_listed_by_name_in_pages(store: ExclusionStore) -> None:
    for name in ("c", "a", "b"):
        store.add(_exclusion(name, f"*.{name}"))
    assert [e.name for e in store.page(None)] == ["a", "b", "c"]
    assert [e.name for e in store.page(2)] == ["a", "b"]
    assert [e.name for e in store.page(2, "b")] == ["c"]
    assert store.patterns() == ("*.a", "*.b", "*.c")


def test_a_deleted_exclusion_is_gone(store: ExclusionStore) -> None:
    store.add(_exclusion())
    store.remove("raw")
    assert store.get("raw") is None
    assert store.patterns() == ()
    with pytest.raises(ExclusionNotFoundError):
        store.remove("raw")


def test_forgetting_an_owner_clears_only_that_accounts_exclusions(store: ExclusionStore) -> None:
    """DAT-03: deleting an account clears its name from exclusions without removing the rules."""
    store.add(_exclusion("raw", "*.raw", "anna"))
    store.add(_exclusion("tmp", "*.tmp", "anna"))
    store.add(_exclusion("bak", "*.bak", "ben"))
    store.add(_exclusion("sys", "*.sys", None))
    assert store.forget_owner("anna") == 2
    assert store.forget_owner("anna") == 0
    assert store.get("raw") == _exclusion("raw", "*.raw", None)
    assert store.get("tmp") == _exclusion("tmp", "*.tmp", None)
    assert store.get("bak") == _exclusion("bak", "*.bak", "ben")
    assert store.get("sys") == _exclusion("sys", "*.sys", None)


def test_the_rows_lie_in_the_program_database(tmp_path: Path) -> None:
    """DAT-03: a program app's table is in `program.sqlite`, never in the core database."""
    core = tmp_path / "core.sqlite"
    core_database(core, tmp_path)
    DjangoExclusionStore().add(_exclusion())
    with closing(live(program_beside(core))) as program:
        assert program.execute("SELECT name, pattern FROM exclude_pattern").fetchall() == [
            ("raw", "*.raw")
        ]
    with closing(live(core)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    assert "exclude_pattern" not in tables
