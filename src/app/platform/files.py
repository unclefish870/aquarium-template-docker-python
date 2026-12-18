"""The only parser of TOML, YAML, JSON and CSV files (FMT-01, FMT-12), and atomic writing."""

import csv
import io
import json
import re
import tomllib
from collections.abc import (
    Iterable,
    Iterator,
    Sequence,
)
from dataclasses import fields, is_dataclass
from datetime import date, time
from enum import Enum
from pathlib import Path
from typing import IO, Any, Literal
from uuid import UUID

import yaml

from app.kernel.errors import ConfigError

# Any (QUA-02): a parsed file holds whatever its author wrote; the loaders validate it before
# use (FMT-09).
type Document = dict[str, Any]

# The program's own JSON (`encode_json`): integers of 64 bits, at most this many levels of
# arrays and objects, so that every reader of the format reads all that is written.
JSON_INT_MIN, JSON_INT_MAX = -(2**63), 2**64 - 1
JSON_DEPTH = 254


def read_toml(path: Path) -> Document:
    """Reads a TOML file (FMT-04).

    Args:
        path: The file.

    Returns:
        The parsed content.

    Raises:
        ConfigError: The file is missing or not valid TOML.
    """
    try:
        return tomllib.loads(_read_text(path))
    except tomllib.TOMLDecodeError as error:
        raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error


def read_yaml(path: Path) -> Document:
    """Reads a YAML mapping with a `schema_version`, with `safe_load` (FMT-05, FMT-12).

    Args:
        path: The file.

    Returns:
        The parsed mapping, `schema_version` included.

    Raises:
        ConfigError: The file is missing, not valid YAML, not a mapping or without an integer
            `schema_version`.
    """
    try:
        content = yaml.safe_load(_read_text(path))
    except yaml.YAMLError as error:
        raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error
    if not isinstance(content, dict):
        raise ConfigError("config_invalid", file=str(path), detail="not a mapping")
    if type(content.get("schema_version")) is not int:
        raise ConfigError(
            "config_invalid", file=str(path), detail="schema_version is missing or not an integer"
        )
    return content


def read_json(path: Path) -> Document:
    """Reads a JSON file that holds an object (FMT-06).

    Args:
        path: The file.

    Returns:
        The parsed object.

    Raises:
        ConfigError: The file is missing, not valid JSON or not an object.
    """
    try:
        content = _loads(_read_text(path), _PLAIN)
    except json.JSONDecodeError as error:
        raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error
    if not isinstance(content, dict):
        raise ConfigError("config_invalid", file=str(path), detail="not an object")
    return content


def read_csv(path: Path) -> Iterator[tuple[str | None, ...]]:
    """Reads a CSV file row by row, the header first (FMT-08); an empty field is `None` (NULL).

    Args:
        path: The file, UTF-8 with or without byte order mark.

    Returns:
        The rows as they are read; the file stays open until the last one.

    Raises:
        ConfigError: The file is missing, not UTF-8, not valid CSV, or a row has another number of
            fields than the header.
    """
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file, strict=True)
            header = next(reader, None)
            if header is None:
                raise ConfigError("config_invalid", file=str(path), detail="no header row")
            yield tuple(header)
            yield from _csv_rows(reader, len(header), path)
    except OSError as error:
        raise ConfigError("config_missing", file=str(path)) from error
    except UnicodeDecodeError as error:
        raise ConfigError("config_invalid", file=str(path), detail="not UTF-8") from error
    except csv.Error as error:
        raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error


def _csv_rows(
    reader: Iterator[list[str]], width: int, path: Path
) -> Iterator[tuple[str | None, ...]]:
    for number, row in enumerate(reader, 2):
        if len(row) != width:
            raise ConfigError(
                "config_invalid",
                file=str(path),
                detail=f"row {number} has {len(row)} fields, not {width}",
            )
        yield tuple(field or None for field in row)


def write_csv(binary: IO[bytes], header: Sequence[str], rows: Iterable[Sequence[object]]) -> int:
    """Writes CSV as Excel and Git like it (FMT-08); `None` becomes empty.

    The file is one the caller opened, so that the volume's writer makes it atomic
    (platform/config_files.py).

    Args:
        binary: The open file.
        header: The column names.
        rows: The rows, written as they come, so that large tables are streamed (DAT-08).

    Returns:
        The number of rows written.
    """
    count = 0
    text = io.TextIOWrapper(binary, encoding="utf-8-sig", newline="")
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow(_csv_field(value) for value in row)
        count += 1
    text.flush()
    text.detach()
    return count


def _csv_field(value: object) -> object:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.hex()
    return value


def parse_json(text: str) -> Any:  # Any (QUA-02): whatever the program stored
    """Parses JSON the program stored itself, for example a job's arguments or a manifest.

    Args:
        text: The JSON text.

    Returns:
        The parsed value.

    Raises:
        ValueError: The text is no valid JSON, or nests deeper than `JSON_DEPTH`.
    """
    return _loads(text, _PLAIN)


def parse_received_json(content: bytes) -> Any:  # Any (QUA-02): whatever a client sent
    """Parses JSON a client sent, for example the body of an API call (UI-18).

    `NaN` and `Infinity`, which JSON does not know, are refused like any other invalid text, and
    so are arrays and objects nested deeper than `JSON_DEPTH`. The bytes are read in the encoding
    JSON allows that they show, as `json.loads` reads them.

    Args:
        content: The bytes as received.

    Returns:
        The parsed value.

    Raises:
        ValueError: The bytes are no valid JSON.
    """
    return _loads(content.decode(json.detect_encoding(content), "surrogatepass"), _RECEIVED)


def encode_json(value: object, *, indented: bool = False) -> bytes:
    """The program's own JSON as UTF-8: documents, the blade cache, the scribe's lines (FMT-03).

    Strict, so that what is written reads back as the same value: keys are text, integers fit
    in 64 bits, floats are finite, texts hold no lone surrogate, and arrays and objects nest at
    most `JSON_DEPTH` levels. Besides JSON's own types it writes a tuple as an array, a date,
    a datetime and a time without zone in ISO 8601, a UUID as text, an enum member as its
    value and a dataclass as an object of its fields without a leading underscore. One walk
    checks the value before Python's C encoder writes it; nothing is copied.

    Args:
        value: The value to write.
        indented: Indented by 2 with sorted keys, as the documents' files are; compact and in
            the value's order otherwise.

    Returns:
        The JSON, UTF-8 encoded, without a last newline.

    Raises:
        TypeError: The value cannot be written as this JSON.
    """
    try:
        _check_json((value,), 0)
        return (_INDENTED if indented else _COMPACT).encode(value).encode()
    except (ValueError, RecursionError) as error:  # NaN or infinity, a lone surrogate
        raise TypeError(str(error)) from error


def decode_json(content: bytes | memoryview) -> Any:  # Any (QUA-02): whatever JSON holds
    """Reads the program's own JSON (`encode_json`), strict UTF-8 without a byte order mark.

    Refuses `NaN` and `Infinity`, numbers beyond a float's range, lone surrogates, invalid
    UTF-8 and arrays and objects nested deeper than `JSON_DEPTH`, the limit of `encode_json`,
    whatever the stack of the computer allows. Integers are read exactly, whatever their size.
    A memoryview is read without a copy; a released one, or one whose bytes are not contiguous,
    is refused like invalid content.

    Args:
        content: The JSON, UTF-8 encoded.

    Returns:
        The parsed value.

    Raises:
        json.JSONDecodeError: The content is no such JSON.
        TypeError: The content is neither bytes nor a memoryview.
    """
    text = ""
    try:
        text = str(content, "utf-8")
        value = _loads(text, _DECODER)
        # Only an escape gives a lone surrogate: UTF-8 cannot hold one.
        if "\\ud" in text or "\\uD" in text:
            _refuse_lone_surrogates(value)
    except json.JSONDecodeError:
        raise
    except (ValueError, RecursionError) as error:  # also UnicodeError
        raise json.JSONDecodeError(str(error), text, 0) from error
    except TypeError as error:  # a memoryview that cannot be read
        if not isinstance(content, memoryview):
            raise
        raise json.JSONDecodeError(str(error), text, 0) from error
    return value


# A bracket or the quote that opens a text of JSON: what `_refuse_deep` looks at. One character
# each, no repetition a search could try again; the end of a text is found by `_text_end`.
_JSON_MARKS = re.compile(r'["\[\]{}]')


def _loads(text: str, decoder: json.JSONDecoder) -> Any:  # Any (QUA-02): whatever JSON holds
    """`text` decoded once its nesting is known to be within `JSON_DEPTH` (FMT-12).

    Every reader of JSON goes through here: the limit holds for what the program stored, for
    what a client sent and for a setting, and the decoder never runs out of stack.
    """
    _refuse_deep(text)
    try:
        return decoder.decode(text)
    except RecursionError as error:  # not with the limit above; a refusal all the same
        raise json.JSONDecodeError(f"JSON nested too deeply: {error}", text, 0) from error


def _refuse_deep(text: str) -> None:
    """Refuses JSON whose arrays and objects nest deeper than `JSON_DEPTH`, before it is read.

    One pass over the brackets outside of texts, without recursion and without building
    anything: Python's decoder would build the tree first and stop at the depth the stack
    allows, which differs from one computer to the next. The limit is the encoder's.
    """
    # Fewer brackets than levels cannot nest too deep; counting them is cheap.
    if text.count("[") + text.count("{") <= JSON_DEPTH:
        return
    depth = 0
    position = 0
    while mark := _JSON_MARKS.search(text, position):
        position = mark.end()
        match mark[0]:
            case '"':
                position = _text_end(text, position)
            case "[" | "{":
                depth += 1
                if depth > JSON_DEPTH:
                    message = f"JSON nested deeper than {JSON_DEPTH} levels"
                    raise json.JSONDecodeError(message, text, mark.start())
            case _:
                depth -= 1


def _text_end(text: str, start: int) -> int:
    """Where the text of JSON that begins at `start`, after its quote, ends: after its quote.

    A quote ends the text unless an odd number of backslashes stands before it; a text left open
    ends with `text`. Every character is looked at once: time that grows with the length.
    """
    while (quote := text.find('"', start)) >= 0:
        before = text[start:quote]
        if (len(before) - len(before.rstrip("\\"))) % 2 == 0:
            return quote + 1
        start = quote + 1
    return len(text)


# Any (QUA-02): any value may come; each item's exact type is looked at before it is used.
def _check_json(value: Iterable[Any], depth: int) -> None:
    """Checks the items of an array or the values of an object, and the object's keys."""
    if depth > JSON_DEPTH:
        raise TypeError(f"JSON nested deeper than {JSON_DEPTH} levels")
    if isinstance(value, dict):
        for key in value:
            if type(key) is not str and not isinstance(key, str):
                raise TypeError(f"JSON key is no text: {type(key).__name__}")
        value = value.values()
    for item in value:
        kind = type(item)
        if kind is str or kind is float or kind is bool or item is None:
            continue
        if kind is int:
            if not JSON_INT_MIN <= item <= JSON_INT_MAX:
                raise TypeError("JSON integer beyond 64 bits")
        elif kind is dict or kind is list or kind is tuple:
            _check_json(item, depth + 1)
        else:
            _check_json_other(item, depth + 1)


# Written as they are or by `_json_special` as a text, nothing inside to check.
_JSON_PLAIN = (str, float, date, UUID)


def _check_json_other(item: object, depth: int) -> None:
    """Checks a subclass of JSON's types or a value that `_json_special` writes.

    `depth` is the level an array or an object in the item's place has: what `_json_special`
    gives takes the item's place, so a time or an enum member adds no level, a dataclass one.
    """
    if item is None or isinstance(item, _JSON_PLAIN):
        return
    if isinstance(item, int):  # such as an IntEnum member or a bool an enum holds
        if not JSON_INT_MIN <= item <= JSON_INT_MAX:
            raise TypeError("JSON integer beyond 64 bits")
    elif type(item) is tuple or isinstance(item, dict | list):
        _check_json(item, depth)
    elif isinstance(item, tuple):  # the C encoder writes it as it is: a namedtuple, a tuple enum
        raise TypeError(f"JSON cannot hold {type(item).__name__}")
    else:  # an enum's value that is an enum again ends at Python's recursion limit
        _check_json_other(_json_special(item), depth)


def _json_special(value: object) -> object:
    """The JSON value of a type beyond JSON's own (the C encoder's `default`)."""
    if isinstance(value, date):  # a datetime too
        return value.isoformat()
    if isinstance(value, time):
        if value.tzinfo is not None:
            raise TypeError("JSON time with a zone")
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        try:
            return {
                f.name: getattr(value, f.name) for f in fields(value) if not f.name.startswith("_")
            }
        except AttributeError as error:  # a field with `init=False` that was never set
            raise TypeError(f"JSON {type(value).__name__} lacks a field: {error}") from error
    raise TypeError(f"JSON cannot hold {type(value).__name__}")


# `_check_json` refuses a cycle as nested too deeply before; the C encoder looks for one as well,
# in case another thread closes one between the check and the writing.
_COMPACT = json.JSONEncoder(
    ensure_ascii=False,
    allow_nan=False,
    separators=(",", ":"),
    default=_json_special,
)
_INDENTED = json.JSONEncoder(
    ensure_ascii=False,
    allow_nan=False,
    indent=2,
    sort_keys=True,
    default=_json_special,
)


def _finite_float(number: str) -> float:
    value = float(number)
    if value - value:  # NaN only for an infinity: the number exceeds a float's range
        raise ValueError(f"not JSON: {number[:40]} exceeds a float")
    return value


def _refuse_lone_surrogates(value: object) -> None:
    """ValueError for a key or a text with a lone surrogate (UnicodeEncodeError)."""
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, str):
            item.encode()
        elif isinstance(item, dict):
            for key in item:
                key.encode()
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)


def unreadable(text: str, language: Literal["json", "yaml", "toml"]) -> str | None:
    """Why a text in JSON, YAML or TOML cannot be read, `None` if it can (FMT-12).

    For a setting that holds such a text (FMT-07); YAML with `safe_load`, JSON without `NaN`.
    """
    try:
        match language:
            case "json":
                _loads(text, _RECEIVED)
            case "yaml":
                yaml.safe_load(text)
            case "toml":
                tomllib.loads(text)
    except (ValueError, yaml.YAMLError) as error:  # JSON's and TOML's errors are ValueErrors
        return " ".join(str(error).split())
    return None


def _no_constant(name: str) -> object:
    raise ValueError(f"not JSON: {name}")


# Built once, as `json.loads` keeps its own: a call with arguments would build one each time.
# The program's own JSON (`decode_json`), JSON from outside without `NaN` and `Infinity`, and
# JSON as Python reads it.
_DECODER = json.JSONDecoder(parse_constant=_no_constant, parse_float=_finite_float)
_RECEIVED = json.JSONDecoder(parse_constant=_no_constant)
_PLAIN = json.JSONDecoder()


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as error:
        raise ConfigError("config_missing", file=str(path)) from error
    except UnicodeDecodeError as error:
        raise ConfigError("config_invalid", file=str(path), detail="not UTF-8") from error
