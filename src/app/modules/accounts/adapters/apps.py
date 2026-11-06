"""The Django app of the accounts module (UI-04): the account model and its migrations.

Every change of an account raises the version `accounts` (DAT-18, platform/versions.py), whatever
saves or deletes it: the processes keep the accounts and their roles in their own cache.
"""

import logging

from django.apps import AppConfig
from django.db.models.signals import post_delete, post_save

from app.kernel.events import Event
from app.platform.versions import ACCOUNTS, raise_version

logger = logging.getLogger(__name__)


class AccountsConfig(AppConfig):
    """The accounts; Django's auth app keeps the groups and permissions."""

    name = "app.modules.accounts.adapters"
    label = "accounts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Logs every new account, whether the setup page, a command or `manage` made it."""
        post_save.connect(_account_saved, sender="accounts.Account", dispatch_uid="account_created")
        post_delete.connect(_changed, sender="accounts.Account", dispatch_uid="account_deleted")


def _changed(**_signal: object) -> None:
    raise_version(ACCOUNTS)


def _account_saved(*, instance: object, created: bool, **_fields: object) -> None:
    raise_version(ACCOUNTS)
    if created:
        logger.info(
            Event.ACCOUNT_CREATED,
            extra={
                "user": getattr(instance, "username", ""),
                "staff": getattr(instance, "is_staff", False),
            },
        )
