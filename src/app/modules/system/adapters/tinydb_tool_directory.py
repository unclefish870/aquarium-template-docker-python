"""Adapter: the tool directory as one document in `/config/program.tinydb` (DAT-07).

The reference for a program's own documents in TinyDB (ARC-08): one table, opened for one use,
written by one way only (the start) under the file's lock, read without it. The record is one
document, so that a reader sees the old or the new record, never a part (BAK-02).
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path

from tinydb.table import Document

from app.modules.system.domain.tool_directory import (
    SystemProfile,
    ToolDirectory,
    ToolEntry,
    ToolState,
)
from app.platform import documents

TABLE = "tool_directory"
_RECORD = 1  # the table holds this one document


class TinyDbToolDirectory:
    """Keeps the record of the start with the program's documents.

    Args:
        path: The file, `AppPaths.program_documents`.
        locks: The lock folder, `AppPaths.locks`.
    """

    def __init__(self, path: Path, locks: Path) -> None:
        self._path = path
        self._locks = locks

    def recorded(self) -> ToolDirectory | None:
        """The record; `None` without one, or when it has another form than this version writes.

        Raises:
            DocumentsError: The file is damaged or cannot be read.
        """
        with documents.opened(self._path, read_only=True) as database:
            found = database.table(TABLE).get(doc_id=_RECORD)
        if not isinstance(found, Mapping):
            return None
        try:
            return _directory(found)
        except KeyError, TypeError, ValueError:
            return None

    def record(self, directory: ToolDirectory) -> None:
        """Replaces the record in one write.

        Raises:
            DocumentsError: The file is damaged or cannot be written.
        """
        record = {
            "system": asdict(directory.system),
            "tools": [
                {**asdict(tool), "path": str(tool.path), "state": tool.state.value}
                for tool in directory.tools
            ],
        }
        with documents.opened(self._path, self._locks) as database:
            database.table(TABLE).upsert(Document(record, doc_id=_RECORD))


def _directory(found: Mapping[str, object]) -> ToolDirectory:
    system, tools = found["system"], found["tools"]
    if not isinstance(system, Mapping) or not isinstance(tools, list):
        raise TypeError(TABLE)
    return ToolDirectory(_system(system), tuple(_tool(tool) for tool in tools))


def _system(found: Mapping[str, object]) -> SystemProfile:
    return SystemProfile(
        _text(found["architecture"]),
        _number(found["cores"]),
        _optional(found["cpu_quota"], _text),
        _optional(found["memory_limit"], _number),
        _text(found["python"]),
        _text(found["django"]),
        _text(found["granian"]),
        _text(found["base_image"]),
    )


def _tool(found: object) -> ToolEntry:
    if not isinstance(found, Mapping):
        raise TypeError(found)
    capabilities = found["capabilities"]
    if not isinstance(capabilities, list):
        raise TypeError(capabilities)
    return ToolEntry(
        _text(found["name"]),
        Path(_text(found["path"])),
        ToolState(found["state"]),
        _optional(found["version"], _text),
        _optional(found["sha256"], _text),
        tuple(_text(capability) for capability in capabilities),
    )


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError(value)
    return value


def _number(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(value)
    return value


def _optional[T](value: object, kind: Callable[[object], T]) -> T | None:
    return None if value is None else kind(value)
