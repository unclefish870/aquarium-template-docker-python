"""Byte ranges, the tus metadata and the rules of an upload (module `transfer`)."""

import base64
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.modules.transfer import (
    ByteRange,
    RangeNotSatisfiableError,
    UploadInvalidError,
    UploadNotFoundError,
    UploadOffsetError,
    UploadState,
    UploadTooLargeError,
    entity_tag,
    parse_metadata,
)
from app.modules.transfer.domain.ranges import requested_range
from app.modules.transfer.domain.uploads import (
    Upload,
    check_length,
    check_piece,
    check_suffix,
    checked_id,
    new_upload_id,
)

MOMENT = datetime(2026, 11, 8, tzinfo=UTC)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("bytes=0-99", ByteRange(0, 100, 1000)),
        ("bytes=500-", ByteRange(500, 1000, 1000)),
        ("bytes=-100", ByteRange(900, 1000, 1000)),
        ("bytes=-5000", ByteRange(0, 1000, 1000)),  # a suffix longer than the file: all of it
        ("bytes=990-5000", ByteRange(990, 1000, 1000)),  # an end past the file is cut
        (" bytes = 10 - 19 ", ByteRange(10, 20, 1000)),
        ("bytes=999-999", ByteRange(999, 1000, 1000)),
    ],
)
def test_one_range_is_read(header: str, expected: ByteRange) -> None:
    assert requested_range(header, 1000) == expected


@pytest.mark.parametrize(
    "header",
    [None, "", "bytes=0-1,5-6", "items=0-5", "bytes=5-2", "bytes=-", "bytes=a-b", "0-5"],
)
def test_no_range_or_one_that_cannot_be_read_sends_everything(header: str | None) -> None:
    assert requested_range(header, 1000) is None


@pytest.mark.parametrize("header", ["bytes=1000-", "bytes=5000-6000", "bytes=-0"])
def test_a_range_outside_the_file_is_refused(header: str) -> None:
    with pytest.raises(RangeNotSatisfiableError) as raised:
        requested_range(header, 1000)
    assert raised.value.params == {"size": 1000}


def test_an_empty_file_is_always_sent_whole() -> None:
    assert requested_range("bytes=0-", 0) is None


@given(size=st.integers(1, 10_000), data=st.data())
def test_every_valid_range_selects_exactly_its_bytes(size: int, data: st.DataObject) -> None:
    content = bytes(i % 251 for i in range(size))
    start = data.draw(st.integers(0, size - 1))
    last = data.draw(st.integers(start, size + 50))
    part = requested_range(f"bytes={start}-{last}", size)
    assert part is not None
    selected = content[part.start : part.end]
    assert selected == content[start : last + 1]
    assert part.length == len(selected)
    assert part.content_range == f"bytes {start}-{start + len(selected) - 1}/{size}"


def test_the_tag_changes_with_size_and_time() -> None:
    tag = entity_tag(10, MOMENT)
    assert tag.startswith('"') and tag.endswith('"')
    assert entity_tag(10, MOMENT) == tag
    assert entity_tag(11, MOMENT) != tag
    assert entity_tag(10, MOMENT + timedelta(microseconds=1)) != tag


def _b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


def test_metadata_holds_keys_with_base64_values() -> None:
    header = f"purpose {_b64('backup')},filename {_b64('Grüße.tar.gz')}, empty"
    assert parse_metadata(header) == {"purpose": "backup", "filename": "Grüße.tar.gz", "empty": ""}
    assert parse_metadata(None) == {}


@pytest.mark.parametrize(
    "header",
    [
        "purpose !!!",  # no Base64
        f"purpose {_b64('a')},purpose {_b64('b')}",  # twice
        f"pür {_b64('a')}",  # a key of other than printable ASCII
        f"name {base64.b64encode(b'\xff').decode()}",  # no UTF-8
        f"name {_b64('x' * 1025)}",  # too long
    ],
)
def test_metadata_that_cannot_be_read_is_refused(header: str) -> None:
    with pytest.raises(UploadInvalidError):
        parse_metadata(header)


def test_an_id_is_new_each_time_and_has_its_form() -> None:
    first, second = new_upload_id(), new_upload_id()
    assert first != second
    assert checked_id(first) == first
    for wrong in ("", "../x", first.upper(), first + "0"):
        with pytest.raises(UploadNotFoundError):
            checked_id(wrong)


def test_the_endings_of_a_purpose_are_checked_without_case() -> None:
    check_suffix("Backup.TAR.GZ", (".tar.gz",))
    check_suffix("anything", ())
    with pytest.raises(UploadInvalidError) as raised:
        check_suffix("photo.jpg", (".tar.gz", ".tar.gz.enc"))
    assert raised.value.params == {"name": "photo.jpg", "allowed": ".tar.gz, .tar.gz.enc"}


def test_the_size_is_checked_against_the_limit() -> None:
    check_length(1000, 1000)
    with pytest.raises(UploadTooLargeError) as raised:
        check_length(1001, 1000)
    assert raised.value.params == {"size": "0.0", "maximum": "0.0"}


def test_a_piece_begins_where_the_upload_stands_and_ends_within_it() -> None:
    state = UploadState(Upload("a" * 32, "backup", "b.tar.gz", 100, "ann", MOMENT), 40)
    check_piece(state, 40, 60)
    with pytest.raises(UploadOffsetError) as raised:
        check_piece(state, 30, 10)
    assert raised.value.params == {"offset": 40}
    with pytest.raises(UploadTooLargeError):
        check_piece(state, 40, 61)
    assert not state.complete
    assert UploadState(state.upload, 100).complete
