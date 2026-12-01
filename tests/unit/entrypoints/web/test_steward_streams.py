"""Which answers the steward can continue, and how (DAT-11, entrypoints/web/steward_streams.py)."""

import pytest

from app.entrypoints.web.steward_streams import Download, Events, stream_of

RANGED = (("Accept-Ranges", "bytes"), ("ETag", '"10-1"'), ("Content-Length", "10"))


@pytest.mark.parametrize(
    ("method", "status", "headers"),
    [
        ("POST", 200, RANGED),  # only a `GET` comes again
        ("GET", 200, (("ETag", '"10-1"'), ("Content-Length", "10"))),  # no ranges
        ("GET", 200, (("Accept-Ranges", "bytes"), ("Content-Length", "10"))),  # no tag
        ("GET", 200, (("Accept-Ranges", "bytes"), ("ETag", 'W/"1"'), ("Content-Length", "1"))),
        ("GET", 200, (("Accept-Ranges", "bytes"), ("ETag", '"1"'))),  # no length
        ("GET", 200, (*RANGED, ("Content-Encoding", "gzip"))),  # ranges of other bytes
        ("GET", 206, (("Accept-Ranges", "bytes"), ("ETag", '"1"'))),  # no Content-Range
        ("GET", 404, RANGED),
        ("GET", 200, (("Content-Type", "application/json"),)),
    ],
)
def test_an_answer_without_a_way_to_continue_it_is_no_stream(
    method: str, status: int, headers: tuple[tuple[str, str], ...]
) -> None:
    assert stream_of(method, status, headers) is None


def test_a_download_asks_for_the_rest_of_the_same_file() -> None:
    stream = stream_of("GET", 200, RANGED)
    assert isinstance(stream, Download)
    assert stream.passed(b"abcd") == b"abcd"
    asked = stream.continuation((("host", "x"), ("range", "bytes=0-"), ("if-range", '"10-1"')))
    assert asked == (("host", "x"), ("range", "bytes=4-9"), ("if-match", '"10-1"'))
    assert stream.fits(206, (("Content-Range", "bytes 4-9/10"), ("ETag", '"10-1"')))
    assert not stream.fits(206, (("Content-Range", "bytes 0-9/10"), ("ETag", '"10-1"')))
    assert not stream.fits(206, (("Content-Range", "bytes 4-9/10"), ("ETag", '"10-2"')))
    assert not stream.fits(200, (("ETag", '"10-1"'),))
    assert not stream.fits(412, ())
    stream.passed(b"efghij")
    assert stream.continuation(()) is None  # nothing is missing


def test_a_range_continues_up_to_its_own_end() -> None:
    headers = (("Accept-Ranges", "bytes"), ("ETag", '"9"'), ("Content-Range", "bytes 5-7/9"))
    stream = stream_of("GET", 206, headers)
    assert isinstance(stream, Download)
    stream.passed(b"f")
    assert stream.continuation(())[-2:] == (("range", "bytes=6-7"), ("if-match", '"9"'))  # type: ignore[index]


def test_events_go_out_whole_and_none_twice_after_the_continuation() -> None:
    stream = stream_of("GET", 200, (("Content-Type", "text/event-stream; charset=utf-8"),))
    assert isinstance(stream, Events)
    assert stream.passed(b"id: 1\ndata: a\n\nid: 2\nda") == b"id: 1\ndata: a\n\n"
    assert stream.passed(b"ta: b\r\n\r\n: ping\n\n") == b"id: 2\ndata: b\r\n\r\n: ping\n\n"
    assert stream.passed(b"id: 3\ndata: c") == b""  # half an event waits
    assert stream.continuation((("accept", "text/event-stream"),)) == (
        ("accept", "text/event-stream"),
        ("last-event-id", "2"),
    )
    assert stream.fits(200, (("Content-Type", "text/event-stream"),))
    assert not stream.fits(200, (("Content-Type", "text/plain"),))
    again = stream.passed(b"id: 1\ndata: a\n\nid: 2\ndata: b\n\nid: 3\ndata: c\n\n")
    assert again == b"id: 3\ndata: c\n\n"
    assert stream.passed(b"id: 2\ndata: old\n\n") == b"id: 2\ndata: old\n\n"  # only right after


def test_events_before_any_number_continue_without_last_event_id() -> None:
    stream = Events()
    stream.passed(b": hello\n\n")
    assert stream.continuation((("accept", "text/event-stream"),)) == (
        ("accept", "text/event-stream"),
    )


def test_an_event_without_an_end_never_fills_the_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.entrypoints.web import steward_streams  # noqa: PLC0415

    monkeypatch.setattr(steward_streams, "EVENT_MOST", 1000)
    events = Events()
    assert events.passed(b"id: 1\ndata: a\n\n") == b"id: 1\ndata: a\n\n"
    passed = b"".join(events.passed(b"data: x\n") for _ in range(200))
    assert len(passed) == 1600  # past the most it goes on as it came, and nothing stays
    assert events.passed(b"data: y\n\n") == b"data: y\n\n"
    assert events.continuation(()) is None  # no longer resumed


def test_an_event_end_split_between_two_chunks_is_found() -> None:
    events = Events()
    assert events.passed(b"id: 1\ndata: a\r\n") == b""
    assert events.passed(b"\r\nid: 2\n") == b"id: 1\ndata: a\r\n\r\n"
    assert events.passed(b"data: b\n\n") == b"id: 2\ndata: b\n\n"
