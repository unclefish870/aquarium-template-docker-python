"""Adapter: exported settings documents in /storage/exports (FMT-07), checked against settings.xsd.

A document is the way settings travel between installations and between the Aquarium variants:
the same schema everywhere. Only file names in the folder are accepted, never paths.
"""

import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path, PurePath
from typing import cast

from app.kernel.errors import AdapterError, ConfigError, InvocationError, NotFoundError
from app.kernel.program import ProgramInfo
from app.kernel.settings import Scope
from app.modules.system.domain.setting import StoredValue
from app.platform.files import write_atomic
from app.platform.settings_definition import NAMESPACE, load_schema, read_document

_NS = f"{{{NAMESPACE}}}"


class XmlSettingsDocuments:
    """Settings documents in one folder.

    Args:
        folder: The folder, `/storage/exports`.
        schema: The settings schema, config/settings/settings.xsd.
        program: Name and version, recorded in every document.
        now: The current time, in UTC.
    """

    def __init__(
        self, folder: Path, schema: Path, program: ProgramInfo, now: Callable[[], datetime]
    ) -> None:
        self._folder = folder
        self._schema = schema
        self._program = program
        self._now = now

    def path(self, name: str) -> Path:
        """The file of a document.

        Raises:
            InvocationError: The name is no plain file name ending in `.xml`.
        """
        if PurePath(name).name != name or not name.endswith(".xml") or name.startswith("."):
            raise InvocationError("settings_document_name", name=name)
        return self._folder / name

    def write(self, name: str, values: Sequence[StoredValue]) -> Path:
        """Writes a document with these values; an existing one is never replaced.

        Raises:
            AdapterError: A document of the name exists, or it cannot be written.
        """
        path = self.path(name)
        if path.exists():
            raise AdapterError("settings_document_exists", file=str(path))
        root = ET.Element(
            f"{_NS}export",
            program=self._program.name,
            version=self._program.version,
            created=self._now().replace(microsecond=0).isoformat(),
        )
        for value in values:
            attributes = {"scope": value.scope, "key": value.key}
            if value.subject:
                attributes["subject"] = value.subject
            ET.SubElement(root, f"{_NS}value", attributes).text = value.value
        ET.register_namespace("", NAMESPACE)
        ET.indent(root)
        content = ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
        try:
            write_atomic(path, content)
        except OSError as error:
            raise AdapterError("settings_document_unwritable", file=str(path)) from error
        return path

    def read(self, name: str) -> tuple[StoredValue, ...]:
        """Reads a document, checked against the schema.

        Raises:
            NotFoundError: There is no such document.
            ConfigError: It is no valid settings document.
        """
        path = self.path(name)
        try:
            content = path.read_bytes()
        except OSError as error:
            raise NotFoundError("settings_document_unknown", name=name) from error
        root = read_document(content, load_schema(self._schema), str(path))
        if root.tag != f"{_NS}export":
            raise ConfigError("config_invalid", file=str(path), detail="no exported settings")
        return tuple(
            StoredValue(
                cast("Scope", element.get("scope", "")),
                element.get("subject", ""),
                element.get("key", ""),
                element.text or "",
            )
            for element in root.iter(f"{_NS}value")
        )
