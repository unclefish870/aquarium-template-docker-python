"""The only parser of TOML, YAML and JSON files (FMT-01), and atomic writing."""

import json
import os
import tempfile
import tomllib
from pathlib import Path
from typing import Any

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
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        Path(temporary).replace(path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as error:
        raise ConfigError("config_missing", file=str(path)) from error
    except UnicodeDecodeError as error:
        raise ConfigError("config_invalid", file=str(path), detail="not UTF-8") from error
