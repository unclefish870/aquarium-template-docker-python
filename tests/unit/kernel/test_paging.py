"""Cursors and pages of the `dir` commands."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import InvocationError
from app.kernel.paging import Key, behind, cursor, cut, position

parts = st.one_of(
    st.text(),
    st.integers(-(2**63), 2**63 - 1),
    st.floats(allow_nan=False, allow_infinity=False),
)


@given(st.lists(parts, min_size=1, max_size=4))
def test_a_cursor_gives_back_its_key(key: list[str | int | float]) -> None:
    kinds = [type(part) for part in key]
    assert position(cursor(tuple(key)), *kinds) == tuple(key)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not-a-cursor",
        "!!!",
        "aQAAAAI0",
        "aQAAAAI0Mg==x",
        cursor(("x",)),
        cursor((1, 2)),
        cursor((2**63,)),  # too large for SQLite
        cursor((-(2**63) - 1,)),  # too small for SQLite
    ],
)
def test_a_cursor_that_does_not_fit_is_refused(text: str) -> None:
    with pytest.raises(InvocationError) as refused:
        position(text, int)
    assert refused.value.message_key == "cursor_invalid"


@pytest.mark.parametrize(
    ("key", "given_out", "other"),
    [
        ("??>", "cwAAAAM_Pz4", "cwAAAAM/Pz4"),  # standard base64 has `/` for `_`
        ("~~~", "cwAAAAN-fn4", "cwAAAAN+fn4"),  # and `+` for `-`
        ("~~~", "cwAAAAN-fn4", "cwAAAAN-fn4="),  # a cursor is given out without padding
        ("W", "cwAAAAFX", "cwAAAAFX="),  # only padding goes, not a letter at the end
    ],
)
def test_only_a_cursor_as_it_was_given_out_is_taken(key: str, given_out: str, other: str) -> None:
    """A cursor is URL-safe base64 without padding; Python stops reading `+` and `/` there."""
    assert cursor((key,)) == given_out
    assert position(given_out, str) == (key,)
    with pytest.raises(InvocationError) as refused:
        position(other, str)
    assert refused.value.message_key == "cursor_invalid"


@pytest.mark.parametrize("number", [-(2**63), 2**63 - 1])
def test_the_ends_of_a_whole_number_in_sqlite_are_taken(number: int) -> None:
    assert position(cursor((number,)), int) == (number,)


def test_no_cursor_is_the_first_page() -> None:
    assert position(None, int) is None


def test_a_float_part_takes_a_whole_number_too() -> None:
    assert position(cursor((3,)), float) == (3,)


def _key(number: int) -> Key:
    return (number,)


def test_behind_keeps_what_comes_after_the_key_in_either_order() -> None:
    assert behind([1, 2, 3, 4], _key, (2,), descending=False) == [3, 4]
    assert behind([4, 3, 2, 1], _key, (3,), descending=True) == [2, 1]
    assert behind([1, 2], _key, None, descending=False) == [1, 2]


def test_cut_names_the_next_page_only_when_more_remain() -> None:
    page, following = cut([1, 2, 3], 2, _key)
    assert (page, position(following, int)) == ((1, 2), (2,))
    assert cut([1, 2], 2, _key) == ((1, 2), None)
    assert cut([1, 2], None, _key) == ((1, 2), None)
    assert cut([1], 0, _key) == ((), None)


@given(st.lists(st.integers(0, 1000), unique=True), st.integers(1, 5), st.booleans())
def test_paging_through_a_list_gives_every_entry_once(
    numbers: list[int], limit: int, descending: bool
) -> None:
    ordered = sorted(numbers, reverse=descending)
    seen: list[int] = []
    after: str | None = None
    while True:
        start = position(after, int)
        page, after = cut(behind(ordered, _key, start, descending=descending), limit, _key)
        seen += page
        if after is None:
            break
    assert seen == ordered
