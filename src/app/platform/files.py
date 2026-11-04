"""The only parser of TOML, YAML, JSON and CSV files (FMT-01, FMT-12), and atomic writing."""

import csv
import io
import json
import os
import tempfile
import tomllib
from collections.abc import (
    Iterable,
    Iterator,
    Sequence,
)
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Any, Literal

import yaml

from app.kernel.errors import ConfigError

# Any (QUA-02): a parsed file holds whatever its author wrote; the loaders validate it before
# use (FMT-09).
type Document = dict[str, Any]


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
        content = json.loads(_read_text(path))
    except json.JSONDecodeError as error:
        raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error
    if not isinstance(content, dict):
        raise ConfigError("config_invalid", file=str(path), detail="not an object")
    return content


def write_atomic(path: Path, content: bytes, *, mode: int = 0o660) -> None:
    """Writes a file so that readers see either the old or the new content, never a part (FMT-07).

    The content goes to a temporary file in the same folder, which then replaces the target. Missing
    folders are created.

    Args:
        path: The file.
        content: The new content.
        mode: The file's permissions; by default readable and writable for its group too, so that
            any user ID in group 0 can work with the volume (CTR-13).
    """
    with atomic_file(path, mode=mode) as file:
        file.write(content)


@contextmanager
def atomic_file(path: Path, *, mode: int = 0o660, exclusive: bool = False) -> Iterator[IO[bytes]]:
    """Opens a temporary file that becomes `path` when the block ends without an error.

    For content that is written piece by piece, for example a large dump; see `write_atomic`.

    Args:
        path: The file.
        mode: The file's permissions.
        exclusive: Never replace an existing file, also not one another process created in the
            meantime: the file is linked into place, which fails if the name exists.

    Returns:
        A context with the open binary file; on an error the temporary file is removed.

    Raises:
        FileExistsError: `exclusive` and the file exists.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as file:
            yield file
            file.flush()
            os.fsync(file.fileno())
        if exclusive:
            os.link(temporary, path)
            Path(temporary).unlink()
        else:
            Path(temporary).replace(path)
        _sync_folder(path.parent)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _sync_folder(folder: Path) -> None:
    """Makes the new name itself survive a power loss, not only the content."""
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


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


def write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> int:
    """Writes a CSV file atomically, as Excel and Git like it (FMT-08); `None` becomes empty.

    Args:
        path: The file.
        header: The column names.
        rows: The rows, written as they come, so that large tables are streamed (DAT-08).

    Returns:
        The number of rows written.
    """
    count = 0
    with atomic_file(path) as binary:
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
        ValueError: The text is no valid JSON.
    """
    return json.loads(text)


def parse_received_json(content: bytes) -> Any:  # Any (QUA-02): whatever a client sent
    """Parses JSON a client sent, for example the body of an API call (UI-18).

    `NaN` and `Infinity`, which JSON does not know, are refused like any other invalid text.

    Args:
        content: The bytes as received.

    Returns:
        The parsed value.

    Raises:
        ValueError: The bytes are no valid JSON.
    """
    return json.loads(content, parse_constant=_no_constant)


def unreadable(text: str, language: Literal["json", "yaml", "toml"]) -> str | None:
    """Why a text in JSON, YAML or TOML cannot be read, `None` if it can (FMT-12).

    For a setting that holds such a text (FMT-07); YAML with `safe_load`, JSON without `NaN`.
    """
    try:
        match language:
            case "json":
                json.loads(text, parse_constant=_no_constant)
            case "yaml":
                yaml.safe_load(text)
            case "toml":
                tomllib.loads(text)
    except (ValueError, yaml.YAMLError) as error:  # JSON's and TOML's errors are ValueErrors
        return " ".join(str(error).split())
    return None


def _no_constant(name: str) -> object:
    raise ValueError(f"not JSON: {name}")


# aquarium:begin block tinydb
def read_json_document(path: Path) -> Document | None:
    """Reads a JSON object the program wrote itself, for example TinyDB documents (DAT-07).

    Args:
        path: The file.

    Returns:
        The object, or `None` if the file does not exist or is empty.

    Raises:
        OSError: The file cannot be read.
        ValueError: The file is not UTF-8 JSON or holds no object.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    if not text.strip():
        return None
    content = json.loads(text)
    if not isinstance(content, dict):
        raise ValueError(str(path))  # holds no object
    return content


# aquarium:end block tinydb
def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as error:
        raise ConfigError("config_missing", file=str(path)) from error
    except UnicodeDecodeError as error:
        raise ConfigError("config_invalid", file=str(path), detail="not UTF-8") from error
