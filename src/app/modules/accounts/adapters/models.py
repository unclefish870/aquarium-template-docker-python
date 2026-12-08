"""The account model and the rights of the roles (UI-04), in the core database.

The accounts are a model of the program's own from the start, as Django recommends: fields a
program needs per account (FMT-13) are added here with a migration. A role is one of Django's
groups; each account has exactly one. The fixed roles `read`, `operate` and `admin` are groups
too, whose commands follow from the catalog's levels; a custom role holds one of Django's
permissions per command it grants.
"""

from datetime import datetime
from typing import Any

from django.contrib.auth.models import AbstractUser, Group
from django.db import models

from app.kernel.requester import ADMIN, DEFAULT_ROLE
from app.platform.constraints import one_of


class Account(AbstractUser):
    """A person who signs in, with exactly one role.

    `is_staff` and `is_superuser` follow the role `admin` (the store sets them with it):
    administrators change the settings, manage accounts and roles and see every account's jobs;
    there is no Django admin (UI-04). Everyone else runs what their role grants and changes their
    own password and preferences (UI-08). Django's own `groups` stay empty.
    """

    role: models.ForeignKey[Group] = models.ForeignKey(
        Group, on_delete=models.PROTECT, related_name="accounts"
    )

    def save(self, *args: Any, **kwargs: Any) -> None:  # Any (QUA-02): Django's signature
        """Gives an account made without a role one, as Django's `create_user` makes it.

        An administrator (`is_staff`) gets `admin`, anyone else the role of a new account.
        """
        if self.role_id is None:  # type: ignore[attr-defined]  # Django's column of `role`
            self.role = Group.objects.get(name=ADMIN if self.is_staff else DEFAULT_ROLE)
        super().save(*args, **kwargs)

    class Meta(AbstractUser.Meta):
        """The table keeps its name (DAT-03); Django's yes/no columns get their limits."""

        db_table = "web_account"
        constraints = (
            one_of("web_account", "is_superuser", (False, True)),
            one_of("web_account", "is_staff", (False, True)),
            one_of("web_account", "is_active", (False, True)),
        )


class CommandRight(models.Model):
    """No table: the owner of the permissions `run_<command key>` that a custom role holds.

    Django ties every permission to a model; this one only gives them their content type. The
    store writes one permission per command a role can grant and removes those of commands that
    are gone, after a pruned block for instance.
    """

    class Meta:
        """Never a table, and none of Django's add, change, delete and view permissions."""

        managed = False
        default_permissions = ()


class RetiredAccount(models.Model):
    """A user name that belonged to a deleted account and may never be used again (SEC-09).

    Modules in the program database or an external database name accounts by text (DAT-03):
    giving a retired name to another person could tie old rows or audit entries to them.
    """

    username: models.CharField[str, str] = models.CharField(max_length=150, primary_key=True)
    retired_at: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        """The table keeps its name and grows only when an account is deleted."""

        db_table = "web_retired_account"


class AccountCleanupDue(models.Model):
    """A module cleanup that has still to run for a deleted account (DAT-03).

    `del user` writes one row per registered cleanup in the transaction that deletes the account;
    a row goes once its cleanup ran. A process that ends before, or a cleanup that fails, leaves
    it for the worker's upkeep, which runs it again.
    """

    username: models.CharField[str, str] = models.CharField(max_length=150)
    cleanup: models.CharField[str, str] = models.CharField(max_length=100)

    class Meta:
        """One row per account and cleanup; empty while every cleanup ran."""

        db_table = "web_account_cleanup"
        constraints = (
            models.UniqueConstraint(
                fields=("username", "cleanup"), name="web_account_cleanup_once"
            ),
        )
