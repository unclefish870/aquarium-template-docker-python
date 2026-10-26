"""The Django models (UI-04): the accounts.

The accounts are a model of the program's own from the start, as Django recommends: fields a
program needs per account (D3, FMT-13) are added here with a migration. The program's other
tables stay in the user database with their SQL migrations (E130).
"""

import logging

from django.contrib.auth.models import AbstractUser

from app.kernel.events import Event

logger = logging.getLogger(__name__)


class Account(AbstractUser):
    """A person who signs in; `is_staff` is the administrator role (D2).

    Administrators change the settings, make and restore backups, continue and stop jobs and
    manage the accounts; there is no Django admin (UI-04). Everyone else sees the status page and
    changes their own password.
    """

    def save(self, *args: object, **kwargs: object) -> None:
        """Saves the account; a new password of an existing one is logged, wherever it was set."""
        # Django keeps a password set but not saved yet in `_password`.
        changed = getattr(self, "_password", None) is not None and not self._state.adding
        super().save(*args, **kwargs)  # type: ignore[arg-type]
        if changed:
            logger.info(Event.PASSWORD_CHANGED, extra={"user": self.username})
