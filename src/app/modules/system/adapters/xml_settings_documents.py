"""Adapter: exported settings documents in /data/exports (FMT-07), checked against settings.xsd.

A document is the way settings travel between installations and between the Aquarium variants:
the same schema everywhere. Only file names in the folder are accepted, never paths. A document is
written whole on /config first and then delivered to /data/exports through the file arm (the
outbox, DAT-01); while /data cannot be reached it waits and the worker delivers it later.
"""

import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path, PurePath
from typing import cast

from app.kernel.errors import AdapterError, ConfigError, InvocationError, NotFoundError
from app.kernel.files import FileMissingError
from app.kernel.program import ProgramInfo
from app.kernel.settings import Scope
from app.modules.system.domain.setting import StoredValue
from app.platform.outbox import Outbox
from app.platform.settings_definition import NAMESPACE, load_schema, read_document

_NS = f"{{{NAMESPACE}}}"


class XmlSettingsDocuments:
    """Settings documents in one folder.

    Args:
        outbox: The outbox of the exports, with `/data/exports` as its target.
        folder: The target's path, as messages show it, `/data/exports`.
        schema: The settings schema, config/settings/settings.xsd.
        program: Name and version, recorded in every document.
        now: The current time, in UTC.
    """

    def __init__(
        self,
        outbox: Outbox,
        folder: Path,
        schema: Path,
        program: ProgramInfo,
        now: Callable[[], datetime],
    ) -> None:
        self._outbox = outbox
        self._area = outbox.target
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

    def write(self, name: str, values: Sequence[StoredValue]) -> bool:
        """Writes a document with these values; an existing one is never replaced.

        Returns:
            Whether it was delivered to /data/exports; `False` while it waits in the outbox.

        Raises:
            AdapterError: A document of the name exists, or it cannot be written.
        """
        path = self.path(name)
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
        if self._exists(name):
            raise AdapterError("settings_document_exists", file=str(path))
        try:
            with self._outbox.writing(name, size=len(content)) as file:
                file.write(content)
        except FileExistsError as error:
            raise AdapterError("settings_document_exists", file=str(path)) from error
        except (AdapterError, OSError) as error:
            raise AdapterError("settings_document_unwritable", file=str(path)) from error
        return self._outbox.deliver(name)  # waits for the next round while /data is away

    def read(self, name: str) -> tuple[StoredValue, ...]:
        """Reads a document, checked against the schema.

        Raises:
            NotFoundError: There is no such document.
            ConfigError: It is no valid settings document.
        """
        path = self.path(name)
        try:
            with self._area.read(name) as file:
                content = file.read()
        except (AdapterError, FileMissingError) as error:
            local = self._outbox.local(name)  # it waits for /data, or /data is away
            if local is None:
                raise NotFoundError("settings_document_unknown", name=name) from error
            content = local.read_bytes()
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

    def _exists(self, name: str) -> bool:
        if self._outbox.local(name) is not None:
            return True
        try:
            self._area.info(name)
        except AdapterError, FileMissingError:
            return False
        return True
