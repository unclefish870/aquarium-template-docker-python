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

    def check_change(
        self, key: str, value: str | None, scope: Scope = "system", subject: str = ""
    ) -> None:
        """Refuses a change after which the values of the key's module no longer fit together.

        Args:
            key: The key.
            value: The validated value to store, or `None` to remove the stored one.
            scope: The scope.
            subject: Who it applies to in that scope.

        Raises:
            SettingsError: The module's `check` refuses the values; its message says why.
        """
        ...

    def owned(self) -> frozenset[str]:
        """The keys every account changes for itself, such as its theme (`change="owner"`)."""
        ...

    def for_people(self) -> frozenset[str]:
        """The keys an AI agent never changes through MCP (`change="person"`, MCP-02)."""
        ...

    def version(self) -> int:
        """Returns the version of the stored settings; every change raises it."""
        ...

    def token(self, scope: Scope = "system", subject: str = "") -> int:
        """Returns the token of one subject's own values; every change of them raises it.

        A change names it (`version`), so that it fails only when the same subject changed
        meanwhile, never for a change of another.
        """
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
            version: The subject's token the caller read (`token`); `None` stores whatever came
                before.

        Raises:
            ChangedMeanwhileError: The subject's values are no longer at the token `version`.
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
            ChangedMeanwhileError: The subject's values are no longer at the token `version`.
        """
        ...
