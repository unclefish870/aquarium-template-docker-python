"""Adapter: the tool directory as one document in `/config/documents/system.tinydb` (DAT-07).

The reference for a program's own documents in TinyDB (ARC-08): its group of documents in a file of
its own, read in every process through the one open instance of the file, written through the
planner (platform/planner.py) as one document set under its ID, so that a reader sees the old or the
new record, never a part, and a change sent again changes nothing more (BAK-02).
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path

from app.modules.system.domain.tool_directory import (
    SystemProfile,
    ToolDirectory,
    ToolEntry,
    ToolState,
)
from app.platform.document_record import transaction
from app.platform.documents import Documents, group_file
from app.platform.planner import Write

GROUP = "system"
TABLE = "tool_directory"
_RECORD = 1  # the table holds this one document


class TinyDbToolDirectory:
    """Keeps the record of the start with the program's documents.

    Args:
        folder: The documents' folder, `AppPaths.documents`.
        write: How this process writes documents (platform/planner.py).
    """

    def __init__(self, folder: Path, write: Write) -> None:
        self._documents = Documents.of(group_file(folder, GROUP))
        self._write = write

    def recorded(self) -> ToolDirectory | None:
        """The record; `None` without one, or when it has another form than this version writes.

        Raises:
            DocumentsError: The file is damaged or cannot be read.
        """
        found = self._documents.get(TABLE, _RECORD)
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
        with transaction(lambda changes: self._write(GROUP, changes)) as change:
            change.put(TABLE, _RECORD, record)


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
