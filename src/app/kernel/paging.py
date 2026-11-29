"""Pages of a list: every `dir` command takes `--after <cursor>` and `--limit`.

A cursor names the sort key of the last entry of a page, so the next page starts behind it even
when entries were added or removed in between (keyset paging, no offset). It is opaque to the
caller: URL-safe base64 without padding of the key's parts, each as its kind, its length and its
text, valid for the same command with the same sort order.
"""

import base64
import binascii
import re
from collections.abc import Callable, Sequence

from app.kernel.errors import InvocationError

type Key = tuple[str | int | float, ...]
"""The sort key of an entry; the entries of a list are ordered by it, with no two alike."""

# The kind of each part of a key, as one byte, and how its text is read back.
_KINDS: dict[bytes, Callable[[str], str | int | float]] = {b"s": str, b"i": int, b"f": float}
_SIZE = 4  # bytes of a part's length
_LARGEST = 2**63 - 1
# The characters of a cursor this module gives out; `+`, `/` and `=` never appear in one.
_ALPHABET = re.compile(r"[A-Za-z0-9_-]*")


def cursor(key: Key) -> str:
    """Returns the cursor that starts a page behind the entry with this key."""
    data = bytearray()
    for part in key:
        kind = b"s" if isinstance(part, str) else b"f" if isinstance(part, float) else b"i"
        text = (part if isinstance(part, str) else repr(part)).encode()
        data += kind + len(text).to_bytes(_SIZE, "big") + text
    return base64.urlsafe_b64encode(bytes(data)).decode().rstrip("=")


def position(text: str | None, *kinds: type) -> Key | None:
    """Returns the key a cursor names, checked against the kinds of the command's sort key.

    Args:
        text: The cursor of `--after`; `None` for the first page.
        *kinds: The type of each part of the key, for example `int` for a job number.

    Returns:
        The key, or `None` for the first page.

    Raises:
        InvocationError: The cursor is not one this command gave out (exit code 2).
    """
    if text is None:
        return None
    if not _ALPHABET.fullmatch(text):
        raise InvocationError("cursor_invalid")
    try:
        parts = _parts(base64.b64decode(text + "=" * (-len(text) % 4), b"-_", validate=True))
    except binascii.Error, KeyError, ValueError:  # UnicodeDecodeError is a ValueError
        raise InvocationError("cursor_invalid") from None
    if len(parts) != len(kinds) or not all(map(_fits, parts, kinds, strict=True)):
        raise InvocationError("cursor_invalid")
    return tuple(parts)


def behind[T](
    ordered: Sequence[T], key: Callable[[T], Key], start: Key | None, *, descending: bool
) -> list[T]:
    """Returns the entries of an ordered list that come after a key, for lists held in memory.

    Args:
        ordered: The entries, sorted by `key`.
        key: The sort key of an entry.
        start: The key of a cursor; `None` keeps every entry.
        descending: The list is sorted from the largest key down.
    """
    if start is None:
        return list(ordered)
    if descending:
        return [entry for entry in ordered if key(entry) < start]
    return [entry for entry in ordered if key(entry) > start]


def cut[T](
    entries: Sequence[T], limit: int | None, key: Callable[[T], Key]
) -> tuple[tuple[T, ...], str | None]:
    """Takes one page from the entries after the cursor.

    Args:
        entries: The entries after the cursor, in order; a store reads `limit + 1` of them, so
            that one more tells whether a next page exists.
        limit: At most this many; `None` takes all.
        key: The sort key of an entry.

    Returns:
        The page and the cursor of the next page, `None` if this is the last.
    """
    if limit is None or len(entries) <= limit:
        return tuple(entries), None
    page = tuple(entries[:limit])
    return page, cursor(key(page[-1])) if page else None


def _parts(data: bytes) -> list[str | int | float]:
    parts: list[str | int | float] = []
    offset = 0
    while offset < len(data):
        kind = data[offset : offset + 1]
        size = int.from_bytes(data[offset + 1 : offset + 1 + _SIZE], "big")
        start = offset + 1 + _SIZE
        if start + size > len(data):
            raise ValueError  # the part is cut off
        parts.append(_KINDS[kind](data[start : start + size].decode()))
        offset = start + size
    return parts


def _fits(value: object, kind: type) -> bool:
    if kind is float:
        return isinstance(value, int | float)
    if kind is int:  # SQLite stores 64 bits; a larger number would fail the query, not the cursor
        return isinstance(value, int) and -_LARGEST - 1 <= value <= _LARGEST
    return isinstance(value, kind)
