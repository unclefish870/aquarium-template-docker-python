"""The byte range of a download (RFC 9110, section 14): one range, or the whole file.

A browser that continues a download asks for the rest with `Range: bytes=<start>-`. Only one
range is served: a request for several gets the whole file, which RFC 9110 allows, so that there
is no `multipart/byteranges`. A header that cannot be read is ignored the same way.
"""

import re
from dataclasses import dataclass
from datetime import datetime

from app.kernel.errors import DomainError

# One range of bytes: `<first>-<last>`, `<first>-` or `-<suffix length>`.
_ONE = re.compile(r"bytes=([0-9]{0,18})-([0-9]{0,18})")


class RangeNotSatisfiableError(DomainError):
    """The range lies outside the file (`416 Range Not Satisfiable`)."""


@dataclass(frozen=True, slots=True)
class ByteRange:
    """The bytes from `start` up to `end` (exclusive) of a file of `size` bytes.

    Attributes:
        start: The first byte.
        end: The byte after the last one.
        size: The size of the whole file.
    """

    start: int
    end: int
    size: int

    @property
    def length(self) -> int:
        """How many bytes the range holds."""
        return self.end - self.start

    @property
    def content_range(self) -> str:
        """The value of the `Content-Range` header."""
        return f"bytes {self.start}-{self.end - 1}/{self.size}"


def requested_range(header: str | None, size: int) -> ByteRange | None:
    """The range a `Range` header asks for; `None` for the whole file.

    Args:
        header: The value of the `Range` header, `None` without one.
        size: The size of the file.

    Returns:
        The range, or `None` without a header, for one that cannot be read, for several ranges
        and for an empty file.

    Raises:
        RangeNotSatisfiableError: The range begins behind the end of the file, or asks for the
            last 0 bytes.
    """
    if header is None or size == 0:
        return None
    found = _ONE.fullmatch(header.strip().replace(" ", ""))
    if found is None:
        return None  # several ranges, another unit, or no range at all
    first, last = found.groups()
    if not first:
        if not last:
            return None
        suffix = int(last)
        if suffix == 0:
            raise RangeNotSatisfiableError("download_range_invalid", size=size)
        return ByteRange(max(size - suffix, 0), size, size)
    start = int(first)
    if last and int(last) < start:
        return None  # an invalid range is ignored (RFC 9110, section 14.2)
    if start >= size:
        raise RangeNotSatisfiableError("download_range_invalid", size=size)
    end = min(int(last) + 1, size) if last else size
    return ByteRange(start, end, size)


def entity_tag(size: int, modified: datetime) -> str:
    """A strong `ETag` of a file from its size and its time of change, quoted.

    A download that continues sends it as `If-Range`; when the file changed meanwhile, the tag
    differs and the whole file comes again, so that two versions are never joined.
    """
    return f'"{size:x}-{round(modified.timestamp() * 1_000_000):x}"'
