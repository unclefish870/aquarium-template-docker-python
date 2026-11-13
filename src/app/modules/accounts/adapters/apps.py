"""The Django app of the accounts module (UI-04): the account model and its migrations.

Every change of an account or a role raises the version `accounts` (DAT-18, platform/versions.py),
whatever saves or deletes it: the processes keep the accounts, their roles and what the roles grant
in their own cache, and an account runs what its changed role grants from its next request on.
"""

import logging

from django.apps import AppConfig
from django.db.models.signals import m2m_changed, post_delete, post_save

from app.kernel.events import Event
from app.platform.versions import ACCOUNTS, raise_version

logger = logging.getLogger(__name__)


class AccountsConfig(AppConfig):
    """The accounts; Django's auth app keeps the groups and permissions."""

    name = "app.modules.accounts.adapters"
    label = "accounts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Logs every new account; every change of an account or a role raises their version."""
        from django.contrib.auth.models import Group  # noqa: PLC0415 - Django's apps are loaded now

        post_save.connect(_account_saved, sender="accounts.Account", dispatch_uid="account_created")
        post_delete.connect(_changed, sender="accounts.Account", dispatch_uid="account_deleted")
        post_save.connect(_changed, sender=Group, dispatch_uid="role_saved")
        post_delete.connect(_changed, sender=Group, dispatch_uid="role_deleted")
        m2m_changed.connect(_changed, sender=Group.permissions.through, dispatch_uid="role_rights")


def _changed(**_signal: object) -> None:
    raise_version(ACCOUNTS)


def _account_saved(*, instance: object, created: bool, **_fields: object) -> None:
    raise_version(ACCOUNTS)
    if created:
        logger.info(
            Event.ACCOUNT_CREATED,
            extra={
                "user": getattr(instance, "username", ""),
                "role": getattr(getattr(instance, "role", None), "name", ""),
            },
        )
