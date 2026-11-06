"""The account model (UI-04), in the program's database.

The accounts are a model of the program's own from the start, as Django recommends: fields a
program needs per account (FMT-13) are added here with a migration.
"""

from django.contrib.auth.models import AbstractUser

from app.platform.constraints import one_of


class Account(AbstractUser):
    """A person who signs in; `is_staff` is the administrator role.

    Administrators change the settings, make and restore backups, continue and stop jobs and
    manage the accounts with the user commands; there is no Django admin (UI-04). Everyone
    else sees the status page and changes their own password and preferences (UI-08).
    """

    class Meta(AbstractUser.Meta):
        """The table keeps its name (DAT-03); Django's yes/no columns get their limits."""

        db_table = "web_account"
        constraints = (
            one_of("web_account", "is_superuser", (False, True)),
            one_of("web_account", "is_staff", (False, True)),
            one_of("web_account", "is_active", (False, True)),
        )
