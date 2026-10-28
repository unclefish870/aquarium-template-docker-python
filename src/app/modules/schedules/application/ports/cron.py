"""Port to the cron rules: reading a schedule's time, finding its next one."""

from datetime import datetime
from typing import Protocol


class Cron(Protocol):
    """Cron strings in the program's local time zone."""

    def normalize(self, text: str) -> str:
        """The cron string of a time given as cron string or short form.

        Raises:
            InvocationError: The text is neither (exit code 2).
        """
        ...

    def next_after(self, cron: str, after: datetime) -> datetime:
        """The first time after `after`, in UTC."""
        ...
