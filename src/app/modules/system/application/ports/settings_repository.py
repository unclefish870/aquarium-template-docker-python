"""Port to the stored settings (FMT-07): values by scope and subject, with a version."""

from typing import Protocol

from app.kernel.settings import Scope
from app.modules.system.domain.setting import SettingEntry


class SettingsRepository(Protocol):
    """The settings users change: values in effect, defaults and the stored values.

    A subject is `""` for the scope `system`, the role for `role` and the account name for `user`.
    """

    def entries(self, scope: Scope = "system", subject: str = "") -> tuple[SettingEntry, ...]:
        """Returns every setting that may be stored in the scope, in the order of the definition.

        Raises:
            SettingsError: The subject does not fit the scope (`setting_subject_invalid`).
            NotFoundError: The account of scope `user` does not exist.
        """
        ...

    def describe(self, key: str, scope: Scope = "system", subject: str = "") -> SettingEntry:
        """Returns one setting as the subject sees it.

        Raises:
            SettingsError: The key is unknown (`setting_unknown`), may not be stored in the scope
                (`setting_not_changeable`), or the subject does not fit the scope.
        """
        ...

    def validate(self, key: str, value: str, scope: Scope = "system") -> str:
        """Checks a value for a key and returns it in its canonical text form.

        Raises:
            SettingsError: The key is unknown or may not be stored in the scope, or the value
                does not fit.
        """
        ...

    def preview(
        self, key: str, value: str | None, scope: Scope = "system", subject: str = ""
    ) -> SettingEntry:
        """Returns the setting as it would be after storing a value, or removing it with `None`."""
        ...

    def version(self) -> int:
        """Returns the version of the stored settings; every change raises it."""
        ...

    def store(
        self,
        key: str,
        value: str,
        *,
        scope: Scope = "system",
        subject: str = "",
        version: int | None = None,
    ) -> None:
        """Stores a validated value.

        Args:
            key: The key.
            value: The value, in canonical text form.
            scope: The scope it applies in.
            subject: Who it applies to in that scope.
            version: The version the caller read; `None` stores whatever came before.

        Raises:
            ChangedMeanwhileError: The settings are no longer at `version`.
        """
        ...

    def remove(
        self,
        key: str,
        *,
        scope: Scope = "system",
        subject: str = "",
        version: int | None = None,
    ) -> None:
        """Removes a stored value; the next lower one applies again.

        Raises:
            ChangedMeanwhileError: The settings are no longer at `version`.
        """
        ...
