"""The user settings file (FMT-07): created, migrated, read with defusedxml, written atomically.

The root element counts every change in `revision`, the version of the settings: a change
that names the revision it read is refused when another change came first.
"""

import logging
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

from defusedxml import DefusedXmlException  # type: ignore[import-untyped]
from defusedxml.ElementTree import fromstring  # type: ignore[import-untyped]

from app.kernel.errors import ChangedMeanwhileError, SettingsError, UnsupportedVersionError
from app.kernel.events import Event
from app.platform import locks
from app.platform.files import write_atomic

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
NOTICE = " Managed by the program. Change settings with `set` or on the settings page (FMT-10). "

type Migration = Callable[[ET.Element], None]
"""Changes a settings tree of one schema version in place into the next version."""

# Schema version n -> the step from n to n + 1. A new step comes with every SCHEMA_VERSION increase.
MIGRATIONS: Mapping[int, Migration] = {}


class UserSettingsFile:
    """Reads and writes /data/settings/user_settings.xml.

    Args:
        path: The user settings file.
        template: The shipped template, copied when the file does not exist yet.
        lock: The lock file every change holds, so that changes from several processes never
            overwrite each other; next to the file unless given.
        migrations: The migration chain; tests pass their own.
        version: The schema version this program writes.
    """

    def __init__(
        self,
        path: Path,
        template: Path,
        *,
        lock: Path | None = None,
        migrations: Mapping[int, Migration] = MIGRATIONS,
        version: int = SCHEMA_VERSION,
    ) -> None:
        self._path = path
        self._template = template
        self._lock = lock or path.with_name(f".{path.name}.lock")
        self._migrations = migrations
        self._version = version

    @property
    def path(self) -> Path:
        """The settings file."""
        return self._path

    def read(self) -> dict[str, str]:
        """Returns the stored values by dotted key.

        Creates the file from the template on first use and migrates an older file, keeping a copy
        of the old one. A file that cannot be parsed, or whose version has no migration path, is
        kept under a new name and replaced by the template, so that the program stays usable.

        Returns:
            The stored values; keys and values are not validated here.

        Raises:
            UnsupportedVersionError: The file was written by a newer program version.
            SettingsError: The file cannot be read or written.
        """
        if not self._path.exists():
            self._create()
        root = self._parse_or_none(self._read_bytes())
        if root is None:
            root = self._replace_damaged()
        version = int(root.get("schemaVersion", ""))
        if version > self._version:
            raise UnsupportedVersionError("settings_too_new", file=str(self._path), version=version)
        if version < self._version:
            root = self._migrate(root, version)
        return _values(root)

    def revision(self) -> int:
        """Returns how often the settings were changed: their version.

        Raises:
            UnsupportedVersionError: The file was written by a newer program version.
            SettingsError: The file cannot be read or written.
        """
        self.read()  # creates, repairs or migrates the file first
        root = self._parse_or_none(self._read_bytes())
        return _revision(root)

    def update(
        self, change: Callable[[dict[str, str]], Mapping[str, str]], *, expected: int | None = None
    ) -> int:
        """Reads the stored values, changes them and writes them back, as one step.

        Args:
            change: Returns the new values from the stored ones.
            expected: The revision the caller read; `None` changes whatever came before.

        Returns:
            The new revision.

        Raises:
            ChangedMeanwhileError: The revision is no longer `expected`.
            SettingsError: A value cannot be stored, or the file cannot be read or written.
            AdapterError: The lock cannot be taken.
        """
        with locks.held(self._lock):
            current = self.revision()
            if expected is not None and expected != current:
                raise ChangedMeanwhileError("changed_meanwhile", version=expected, current=current)
            self._write(change(self.read()), current + 1)
        return current + 1

    def peek(self) -> dict[str, str] | None:
        """Reads the stored values without creating, repairing or migrating anything.

        Returns:
            The stored values, or `None` if the file is missing, unreadable, damaged or of another
            schema version.
        """
        try:
            root = self._parse_or_none(self._path.read_bytes())
        except OSError:
            return None
        if root is None or int(root.get("schemaVersion", "")) != self._version:
            return None
        return _values(root)

    def write(self, values: Mapping[str, str]) -> None:
        """Replaces all stored values.

        Raises:
            SettingsError: A key or value holds a character XML cannot store, such as a control
                character, or the file cannot be written.
        """
        self.update(lambda _stored: values)

    def _write(self, values: Mapping[str, str], revision: int) -> None:
        for key, value in values.items():
            if not (_storable(key) and _storable(value)):
                raise SettingsError("setting_unstorable", key=key)
        root = ET.Element("settings", schemaVersion=str(self._version), revision=str(revision))
        root.append(ET.Comment(NOTICE))
        for key in sorted(values):
            ET.SubElement(root, "setting", key=key).text = values[key]
        self._store(root)

    def _create(self) -> None:
        try:
            write_atomic(self._path, self._template.read_bytes())
        except OSError as error:
            raise SettingsError("settings_unwritable", file=str(self._path)) from error
        logger.info(Event.SETTINGS_CREATED, extra={"file": str(self._path)})

    def _replace_damaged(self) -> ET.Element:
        kept = self._path.with_name(f"{self._path.name}.damaged-{_stamp()}")
        try:
            self._path.replace(kept)
        except OSError as error:
            raise SettingsError("settings_unwritable", file=str(self._path)) from error
        logger.warning(
            Event.SETTINGS_DAMAGED, extra={"file": str(self._path), "kept_as": str(kept)}
        )
        self._create()
        root = self._parse_or_none(self._read_bytes())
        if root is None:
            raise SettingsError("settings_unreadable", file=str(self._template))
        return root

    def _migrate(self, root: ET.Element, version: int) -> ET.Element:
        backup = self._path.with_name(f"{self._path.name}.v{version}-{_stamp()}")
        try:
            shutil.copy2(self._path, backup)
        except OSError as error:
            raise SettingsError("settings_unwritable", file=str(self._path)) from error
        for step in range(version, self._version):
            self._migrations[step](root)
        root.set("schemaVersion", str(self._version))
        self._store(root)
        logger.info(
            Event.SETTINGS_MIGRATED,
            extra={"file": str(self._path), "from_version": version, "backup": str(backup)},
        )
        return root

    def _read_bytes(self) -> bytes:
        try:
            return self._path.read_bytes()
        except OSError as error:
            raise SettingsError("settings_unreadable", file=str(self._path)) from error

    def _parse_or_none(self, content: bytes) -> ET.Element | None:
        """Parses the file; `None` if it is damaged, or older without a migration path."""
        try:
            root: ET.Element = fromstring(content, forbid_dtd=True)
        except ET.ParseError, DefusedXmlException, ValueError:
            return None
        version = root.get("schemaVersion", "")
        if root.tag != "settings" or not version.isdecimal():
            return None
        missing = [
            step for step in range(int(version), self._version) if step not in self._migrations
        ]
        return None if missing else root

    def _store(self, root: ET.Element) -> None:
        ET.indent(root)
        try:
            write_atomic(
                self._path, ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
            )
        except OSError as error:
            raise SettingsError("settings_unwritable", file=str(self._path)) from error


def _revision(root: ET.Element | None) -> int:
    text = "" if root is None else root.get("revision", "")
    return int(text) if text.isdecimal() else 0


def _values(root: ET.Element) -> dict[str, str]:
    return {
        element.get("key", ""): element.text or ""
        for element in root.iter("setting")
        if element.get("key")
    }


def _storable(text: str) -> bool:
    """Whether XML 1.0 can hold the text unchanged: tab, line feed and the printable ranges."""
    return all(
        char in "\t\n"
        or "\x20" <= char <= "\ud7ff"
        or "\ue000" <= char <= "\ufffd"
        or char >= "\U00010000"
        for char in text
    )


def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H-%M-%SZ")


def schema_version_of(path: Path) -> int | None:
    """Returns the schema version of a settings file, for the backup manifest (BAK-03).

    Args:
        path: A settings file, for example the copy in a backup.

    Returns:
        The version, or `None` if the file cannot be read or has none.
    """
    try:
        root = fromstring(path.read_bytes())
        return int(root.get("schemaVersion", ""))
    except OSError, ValueError, ET.ParseError, DefusedXmlException:
        return None
