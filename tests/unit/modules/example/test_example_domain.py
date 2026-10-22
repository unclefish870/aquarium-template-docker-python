"""Order and limit of file lists (example module)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.modules.example import FileEntry, SortKey
from app.modules.example.domain.file_entry import arrange


def _entry(name: str, size: int = 0, day: int = 1) -> FileEntry:
    return FileEntry(Path("/data") / name, size, datetime(2026, 10, day, tzinfo=UTC), folder=False)


A = _entry("a.txt", size=30, day=2)
B = _entry("B.txt", size=10, day=3)
C = _entry("c.txt", size=20, day=1)


def _names(entries: tuple[FileEntry, ...]) -> list[str]:
    return [entry.path.name for entry in entries]


def test_name_order_ignores_case() -> None:
    assert _names(arrange([C, B, A], SortKey.NAME, reverse=False, limit=None)) == [
        "a.txt",
        "B.txt",
        "c.txt",
    ]


def test_name_order_reversed() -> None:
    assert _names(arrange([A, B, C], SortKey.NAME, reverse=True, limit=None)) == [
        "c.txt",
        "B.txt",
        "a.txt",
    ]


def test_names_equal_but_for_case_have_a_stable_order() -> None:
    upper, lower = _entry("X.txt"), _entry("x.txt")
    assert _names(arrange([lower, upper], SortKey.NAME, reverse=False, limit=None)) == [
        "X.txt",
        "x.txt",
    ]


def test_date_order_shows_the_newest_first() -> None:
    assert _names(arrange([A, B, C], SortKey.DATE, reverse=False, limit=None)) == [
        "B.txt",
        "a.txt",
        "c.txt",
    ]


def test_date_order_reversed_shows_the_oldest_first() -> None:
    assert _names(arrange([A, B, C], SortKey.DATE, reverse=True, limit=None)) == [
        "c.txt",
        "a.txt",
        "B.txt",
    ]


def test_size_order_shows_the_largest_first() -> None:
    assert _names(arrange([A, B, C], SortKey.SIZE, reverse=False, limit=None)) == [
        "a.txt",
        "c.txt",
        "B.txt",
    ]


def test_size_order_reversed_shows_the_smallest_first() -> None:
    assert _names(arrange([A, B, C], SortKey.SIZE, reverse=True, limit=None)) == [
        "B.txt",
        "c.txt",
        "a.txt",
    ]


@pytest.mark.parametrize(
    ("limit", "expected"),
    [(0, []), (1, ["a.txt"]), (2, ["a.txt", "B.txt"]), (9, ["a.txt", "B.txt", "c.txt"])],
)
def test_limit_keeps_the_first_entries(limit: int, expected: list[str]) -> None:
    assert _names(arrange([C, B, A], SortKey.NAME, reverse=False, limit=limit)) == expected


names = st.text(st.characters(codec="utf-8", exclude_characters="/\x00"), min_size=1, max_size=12)


@given(
    st.lists(st.tuples(names, st.integers(0, 10**9)), max_size=20),
    st.sampled_from(SortKey),
    st.booleans(),
)
def test_arrange_keeps_every_entry_once(
    items: list[tuple[str, int]], sort: SortKey, reverse: bool
) -> None:
    entries = [_entry(name, size) for name, size in items]
    assert sorted(arrange(entries, sort, reverse=reverse, limit=None), key=id) == sorted(
        entries, key=id
    )
