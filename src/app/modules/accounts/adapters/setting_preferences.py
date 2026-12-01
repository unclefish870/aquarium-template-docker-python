"""Adapter: the preferences as the account's settings of scope `user` (FMT-07, UI-08).

`ui.theme` and `ui.language` are settings of the definition like any other; an account's own
value is stored for it (`set ui.theme dark --user <name>`), and without one its role's or the
program's applies.
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from app.kernel.settings import Language
from app.modules.accounts.domain.account import Preferences, Theme

_KEYS = {"theme": "ui.theme", "language": "ui.language"}


class Described(Protocol):
    """A setting as `set <key> --user <name>` shows it: its value in effect."""

    @property
    def value(self) -> str:
        """The value in effect."""
        ...


class SettingPreferences:
    """The preferences through the stored settings.

    Args:
        read: The settings of an account by key, as `set --user <name>` shows them; one read
            for all, since every request asks for the account's language.
        forget: Removes every value stored for an account.
    """

    def __init__(
        self,
        read: Callable[[str], Mapping[str, Described]],
        forget: Callable[[str], None],
    ) -> None:
        self._read = read
        self._forget = forget

    def get(self, name: str) -> Preferences:
        """Returns what applies to the account."""
        settings = self._read(name)
        language: Language = settings[_KEYS["language"]].value  # type: ignore[assignment]  # the setting allows only the program's languages
        return Preferences(theme=Theme(settings[_KEYS["theme"]].value), language=language)

    def forget(self, name: str) -> None:
        """Removes everything the account chose."""
        self._forget(name)
