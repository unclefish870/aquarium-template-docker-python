"""Ports of exported settings (FMT-07): values out of and into the settings, and their documents."""

from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager
from pathlib import Path
from typing import IO, BinaryIO, Protocol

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

    def owned(self) -> frozenset[str]:
        """The keys every account changes for itself, such as its theme (`change="owner"`)."""
        ...

    def for_people(self) -> frozenset[str]:
        """The keys an AI agent never changes through MCP (`change="person"`, MCP-02)."""
        ...

    def typed(self, key: str, text: str) -> object:
        """A valid value's text form as the definition reads it: a truth value, a number, a list."""
        ...

    def check(
        self, values: Sequence[StoredValue]
    ) -> tuple[tuple[StoredValue, ...], tuple[SkippedValue, ...]]:
        """Splits values into those that may be stored and those that may not, with the reason.

        Values that the definition refuses are left out one by one; then, for each subject, the
        values of a module that do not fit together with the others in effect (the module's
        `check`) are left out together.
        """
        ...

    def load(self, values: Sequence[StoredValue]) -> int:
        """Stores checked values in one change and returns how many stored values changed.

        A value that the scopes below give anyway is stored as none.
        """
        ...


class AccountDocuments(Protocol):
    """What accounts keep beside their settings, of one kind, such as their dashboards' layouts.

    It travels in the section `documents` of a preference document (FMT-07), under `section`, as
    an object of JSON; a module or building block that keeps something per account registers one.
    """

    section: str
    """The kind's name in the document, for example `layouts`."""

    def exported(self, account: str) -> Mapping[str, object] | None:
        """What the account keeps, for its document; `None` while it keeps nothing."""
        ...

    def check(self, given: object) -> None:
        """Refuses what a document holds when it cannot be kept.

        Raises:
            DomainError: Why, with its message key.
        """
        ...

    def replace(self, account: str, given: object) -> bool:
        """Replaces what the account keeps with a document's; whether it changed.

        Raises:
            DomainError: It cannot be kept.
        """
        ...

    def forget(self, account: str) -> None:
        """Removes what the account keeps, when the account is deleted (module accounts)."""
        ...


class DocumentText(Protocol):
    """A settings document as the text of JSON; the parser stays in its loader module (FMT-12)."""

    def dumps(self, document: Mapping[str, object]) -> bytes:
        """The document as UTF-8 JSON, indented for people."""
        ...

    def loads(self, content: bytes) -> object:
        """The parsed document.

        Raises:
            ValueError: It is no UTF-8 JSON.
        """
        ...


class SettingsDocuments(Protocol):
    """Settings documents of administrators in /data/exports, by file name (the outbox, DAT-01)."""

    def path(self, name: str) -> Path:
        """The file of a document.

        Raises:
            InvocationError: The name is no plain file name ending in `.json`.
        """
        ...

    def exists(self, name: str) -> bool:
        """Whether a document of the name is there, or waits on /config to get there."""
        ...

    def write(self, name: str, content: bytes) -> bool:
        """Writes a document; an existing one is never replaced.

        Returns:
            Whether it reached /data/exports; `False` while it waits on /config for the data
            volume, which the worker delivers it to later.

        Raises:
            AdapterError: A document of the name exists, or it cannot be written.
        """
        ...

    def read(self, name: str) -> bytes:
        """Reads a document, at most a little more than the largest one taken.

        Raises:
            NotFoundError: There is no such document.
        """
        ...


class PreferenceFiles(Protocol):
    """Preference documents of accounts on /config, each only for its account (module `transfer`).

    They are never kept: the browser fetches an exported one, an uploaded one is imported, and
    the clean-up removes what is left after a few minutes. The terminal's owner is `None`.
    """

    def writing(self, owner: str | None, name: str) -> AbstractContextManager[IO[bytes]]:
        """A new file of the owner, written atomically.

        Raises:
            FileExistsError: The owner has a file of the name.
        """
        ...

    def reading(self, owner: str | None, name: str) -> AbstractContextManager[BinaryIO]:
        """Opens a file of the owner to read it; it stays.

        Raises:
            NotFoundError: The owner has no such file.
        """
        ...

    def take(self, owner: str | None, name: str) -> AbstractContextManager[BinaryIO]:
        """Opens a file of the owner to read it whole, and removes it afterwards.

        The file is removed when the block ends without an error, and kept for another try
        otherwise.

        Raises:
            NotFoundError: The owner has no such file.
        """
        ...
