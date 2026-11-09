"""Ports of `export setting` and `import setting` (FMT-07): values out of and into the settings."""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from app.kernel.settings import Scope
from app.modules.system.domain.setting import SkippedValue, StoredValue


class SettingsTransfer(Protocol):
    """The stored settings, as whole sets of values."""

    def scopes(self) -> tuple[Scope, ...]:
        """The scopes the program knows."""
        ...

    def subjects(self, scope: Scope) -> tuple[str, ...]:
        """Whom values of a scope apply to: `""`, every role, or every account."""
        ...

    def effective(self, scope: Scope, subject: str) -> tuple[StoredValue, ...]:
        """The value in effect of every setting of the scope for the subject.

        The options of the running call, such as `--lang`, do not count.
        """
        ...

    def check(
        self, values: Sequence[StoredValue]
    ) -> tuple[tuple[StoredValue, ...], tuple[SkippedValue, ...]]:
        """Splits values into those that may be stored and those that may not, with the reason."""
        ...

    def load(self, values: Sequence[StoredValue]) -> int:
        """Stores checked values in one change and returns how many stored values changed.

        A value that the scopes below give anyway is stored as none.
        """
        ...


class SettingsDocuments(Protocol):
    """Settings documents in one folder, by file name."""

    def path(self, name: str) -> Path:
        """The file of a document.

        Raises:
            InvocationError: The name is no plain file name ending in `.xml`.
        """
        ...

    def write(self, name: str, values: Sequence[StoredValue]) -> bool:
        """Writes a document with these values; an existing one is never replaced.

        Returns:
            Whether it reached /data/exports; `False` while it waits on /config for the data
            volume, which the worker delivers it to later.

        Raises:
            AdapterError: A document of the name exists, or it cannot be written.
        """
        ...

    def read(self, name: str) -> tuple[StoredValue, ...]:
        """Reads a document, checked against the schema.

        Raises:
            NotFoundError: There is no such document.
            ConfigError: It is no valid settings document.
        """
        ...
