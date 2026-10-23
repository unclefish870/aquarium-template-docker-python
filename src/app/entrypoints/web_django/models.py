"""The Django models (UI-04): the accounts, and the reference data through the router.

The accounts are a model of the program's own from the start, as Django recommends: fields a
program needs per account (D3, FMT-13) are added here with a migration. The program's other
tables stay in the user database with their SQL migrations (E130).
"""

import logging

from django.contrib.auth.models import AbstractUser
from django.db import models

from app.kernel.events import Event

logger = logging.getLogger(__name__)


class Account(AbstractUser):
    """A person who signs in; `is_staff` is the administrator role (D2).

    Administrators change the settings, make and restore backups, continue and stop jobs and
    manage the accounts in the admin. Everyone else sees the status page and changes their own
    password.
    """

    def has_perm(self, perm: str, obj: models.Model | None = None) -> bool:
        """Administrators may do everything in the admin, without Django's model permissions."""
        return (self.is_active and self.is_staff) or super().has_perm(perm, obj)

    def has_module_perms(self, app_label: str) -> bool:
        """Administrators see every app of the admin."""
        return (self.is_active and self.is_staff) or super().has_module_perms(app_label)

    def save(self, *args: object, **kwargs: object) -> None:
        """Saves the account; a new password of an existing one is logged, wherever it was set."""
        # Django keeps a password set but not saved yet in `_password`.
        changed = getattr(self, "_password", None) is not None and not self._state.adding
        super().save(*args, **kwargs)  # type: ignore[arg-type]
        if changed:
            logger.info(Event.PASSWORD_CHANGED, extra={"user": self.username})


# aquarium:begin block reference-db
class MediaType(models.Model):
    """A row of the template's sample reference table (DAT-09), read through the router.

    The table belongs to the reference database and its SQL migrations; Django only reads it,
    the dev container also writes it through the admin (`managed = False`).
    """

    database = "reference"

    extension: models.TextField[str, str] = models.TextField(primary_key=True)
    media_type: models.TextField[str, str] = models.TextField()

    class Meta:
        """A table of the reference database, never migrated by Django."""

        managed = False
        db_table = "media_type"
        ordering = ("extension",)

    def __str__(self) -> str:
        """The extension, as the admin lists it."""
        return self.extension


# aquarium:end block reference-db
