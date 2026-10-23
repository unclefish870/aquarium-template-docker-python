"""Use case `edit password`: set or replace the password of the web interface (UI-03)."""

import logging

from app.kernel.events import Event
from app.modules.access.application.ports.password_store import PasswordStore
from app.modules.access.domain.password import PasswordReport, check_new

logger = logging.getLogger(__name__)


class SetPassword:
    """Stores a new password as a salted hash.

    Args:
        store: The stored hash.
    """

    def __init__(self, store: PasswordStore) -> None:
        self._store = store

    def __call__(self, password: str, *, dry_run: bool = False) -> PasswordReport:
        """Runs `edit password`.

        Args:
            password: The new password, asked without echo by the CLI (SEC-09).
            dry_run: Check the password, store nothing.

        Returns:
            Whether the password was stored.

        Raises:
            PasswordRejectedError: The password does not meet the rules.
        """
        check_new(password)
        if dry_run:
            return PasswordReport(changed=False)
        replaced = self._store.stored() is not None
        self._store.store(password)
        logger.info(Event.PASSWORD_CHANGED, extra={"replaced": replaced})
        return PasswordReport(changed=True)
