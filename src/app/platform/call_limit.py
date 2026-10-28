"""How often one account may call an expensive command through the API (UI-18).

The calls are counted per account, command and minute in the program database, so that every
Granian worker sees the same count and a restart keeps it (ARC-01). A command opts in with
`calls_per_minute` in the catalog.
"""

from collections.abc import Callable
from datetime import datetime

from app.platform.database import Database

_MINUTE = 60


class CallLimit:
    """Counts the API calls of the table `api_call`.

    Args:
        database: The program database.
        now: The current time, with time zone.
    """

    def __init__(self, database: Database, now: Callable[[], datetime]) -> None:
        self._database = database
        self._now = now

    def take(self, account: str, command: str, per_minute: int) -> int:
        """Counts one call and tells how long the account must wait if it was one too many.

        Args:
            account: The signed-in account.
            command: The command key.
            per_minute: The calls allowed per minute.

        Returns:
            Seconds until the next minute begins if the limit is reached, else 0.

        Raises:
            DatabaseError: The program database cannot be written.
        """
        seconds = int(self._now().timestamp())
        minute = seconds // _MINUTE
        with self._database.transaction() as connection:
            connection.execute("DELETE FROM api_call WHERE minute < ?", (minute,))
            (calls,) = connection.execute(
                "INSERT INTO api_call (account, command, minute, calls) VALUES (?, ?, ?, 1) "
                "ON CONFLICT (account, command, minute) DO UPDATE SET calls = calls + 1 "
                "RETURNING calls",
                (account, command, minute),
            ).fetchone()
        return 0 if calls <= per_minute else _MINUTE - seconds % _MINUTE
