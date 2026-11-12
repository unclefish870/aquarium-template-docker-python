"""Sizes as people read them (CLI-12)."""

import pytest

from app.platform.sizes import size_text


@pytest.mark.parametrize(
    ("size", "text"),
    [
        (0, "0 B"),
        (999, "999 B"),
        (1000, "1.0 KB"),
        (1_500_000, "1.5 MB"),
        (12_400_000_000, "12.4 GB"),
        (2 * 10**15, "2000.0 TB"),
    ],
)
def test_a_size_is_written_in_decimal_units(size: int, text: str) -> None:
    assert size_text(size) == text
