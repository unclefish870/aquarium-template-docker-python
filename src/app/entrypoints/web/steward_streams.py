"""Answers that flow, and how the steward continues one on another worker (DAT-11).

A worker may end in the middle of an answer it streams. The steward then continues it from another
worker, and the caller notices nothing but a pause (entrypoints/web/steward.py):

- A download (`GET`, `200` or `206` with `Accept-Ranges: bytes`, a strong `ETag` and a length):
  the steward counts the bytes it passed on and asks for the rest with `Range: bytes=<next>-<last>`
  and `If-Match` with the `ETag`. Only a `206` of exactly that range continues it; a file that
  changed meanwhile answers `412`, and the caller's connection ends as it would have.
- A stream of events (`GET`, `200`, `text/event-stream`): the steward passes on whole events only,
  remembers the number (`id:`) of the last one and asks again with `Last-Event-ID`; the events it
  passed on already, by their number, it leaves out of the new stream.

Every other answer ends with the caller's connection when its worker ends. That is why every
answer that flows must allow one of the two, a structural test keeps it so (tests/structure/
test_streams.py); what cannot, an export made while it is sent, becomes a job that writes a file,
which is then downloaded.
"""

import re
from collections.abc import Sequence
from http import HTTPStatus

# Headers that would ask the worker for another part than the one the steward continues with.
_ASKING = frozenset({"range", "if-range", "if-match", "if-none-match", "last-event-id"})
_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")
# The end of an event: an empty line, with any of the three line ends of the format.
_EVENT_END = re.compile(rb"\r\n\r\n|\n\n|\r\r")
_EVENT_ID = re.compile(rb"^id:[ ]?(\d+)\r?$", re.MULTILINE)
# The most bytes of one event the steward holds; a stream with a longer one is passed on as it
# comes and is not resumed, so that a stream without blank lines never fills the memory.
EVENT_MOST = 1024 * 1024

type Headers = Sequence[tuple[str, str]]


class Stream:
    """An answer that flows and can be continued; what of it went out already."""

    def passed(self, chunk: bytes) -> bytes:
        """Takes a chunk of the worker's answer and returns what goes to the caller now."""
        raise NotImplementedError

    def continuation(self, headers: Headers) -> tuple[tuple[str, str], ...] | None:
        """The request headers that ask for the rest; `None` when nothing is missing."""
        raise NotImplementedError

    def fits(self, status: int, headers: Headers) -> bool:
        """Whether the answer to the continuation continues this one."""
        raise NotImplementedError


def stream_of(method: str, status: int, headers: Headers) -> Stream | None:
    """The stream an answer is, when the steward can continue it; `None` otherwise."""
    if method != "GET":
        return None
    found = {name.lower(): value for name, value in headers}
    if status == HTTPStatus.OK and _is_events(found):
        return Events()
    return _download(status, found)


def _is_events(headers: dict[str, str]) -> bool:
    return headers.get("content-type", "").startswith("text/event-stream")


def _download(status: int, headers: dict[str, str]) -> Download | None:
    """A download the steward can continue: whole bytes of one version of a file."""
    tag = headers.get("etag", "")
    if (
        headers.get("accept-ranges", "").strip().lower() != "bytes"
        or not tag
        or tag.startswith("W/")
        or headers.get("content-encoding", "identity") != "identity"
    ):
        return None
    if status == HTTPStatus.OK:
        length = headers.get("content-length", "")
        return Download(tag, 0, int(length) - 1) if length.isdigit() else None
    part = _RANGE.fullmatch(headers.get("content-range", "").strip())
    if status != HTTPStatus.PARTIAL_CONTENT or part is None:
        return None
    return Download(tag, int(part.group(1)), int(part.group(2)))


class Download(Stream):
    """Bytes `first` to `last` of a file with the `ETag` `tag`.

    Args:
        tag: The file's `ETag`.
        first: The first byte the answer holds.
        last: The last byte it holds.
    """

    def __init__(self, tag: str, first: int, last: int) -> None:
        self.tag = tag
        self.next = first
        self.last = last

    def passed(self, chunk: bytes) -> bytes:
        """Counts the bytes; they all go out."""
        self.next += len(chunk)
        return chunk

    def continuation(self, headers: Headers) -> tuple[tuple[str, str], ...] | None:
        """The same request for the bytes still missing, of the same file only."""
        if self.next > self.last:
            return None
        kept = tuple((name, value) for name, value in headers if name.lower() not in _ASKING)
        return (*kept, ("range", f"bytes={self.next}-{self.last}"), ("if-match", self.tag))

    def fits(self, status: int, headers: Headers) -> bool:
        """A `206` of exactly the missing bytes of the same file."""
        found = {name.lower(): value for name, value in headers}
        part = _RANGE.fullmatch(found.get("content-range", "").strip())
        return (
            status == HTTPStatus.PARTIAL_CONTENT
            and found.get("etag") == self.tag
            and part is not None
            and (int(part.group(1)), int(part.group(2))) == (self.next, self.last)
        )


class Events(Stream):
    """A stream of events (`text/event-stream`), passed on whole event by whole event.

    An event longer than `EVENT_MOST` ends that: the rest is passed on as it comes, and the
    stream is no longer resumed after its worker ended.
    """

    def __init__(self) -> None:
        self.last: int | None = None
        self._skip_to: int | None = None
        self._buffer = b""
        self._looked = 0  # the bytes of the buffer that hold no event end
        self._plain = False  # an event was too long: pass the bytes on as they come

    def passed(self, chunk: bytes) -> bytes:
        """The whole events the chunk completes; those passed on before are left out."""
        if self._plain:
            return chunk
        self._buffer += chunk
        out: list[bytes] = []
        # An end of an event is at most four bytes; it may begin in the part looked at before.
        while (end := _EVENT_END.search(self._buffer, max(0, self._looked - 3))) is not None:
            event, self._buffer = self._buffer[: end.end()], self._buffer[end.end() :]
            self._looked = 0
            number = _EVENT_ID.search(event)
            if number is not None:
                found = int(number.group(1))
                if self._skip_to is not None and found <= self._skip_to:
                    continue  # passed on before the worker ended
                self._skip_to = None
                self.last = found
            out.append(event)
        self._looked = len(self._buffer)
        if len(self._buffer) > EVENT_MOST:
            self._plain = True
            out.append(self._buffer)
            self._buffer = b""
        return b"".join(out)

    def continuation(self, headers: Headers) -> tuple[tuple[str, str], ...] | None:
        """The same request with the number of the last event passed on; `None` once plain."""
        if self._plain:
            return None
        self._buffer = b""  # half an event: it comes again whole
        self._looked = 0
        self._skip_to = self.last
        kept = tuple((name, value) for name, value in headers if name.lower() not in _ASKING)
        if self.last is None:
            return kept
        return (*kept, ("last-event-id", str(self.last)))

    def fits(self, status: int, headers: Headers) -> bool:
        """Another stream of events."""
        found = {name.lower(): value for name, value in headers}
        return status == HTTPStatus.OK and _is_events(found)
