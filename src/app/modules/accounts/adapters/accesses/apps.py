"""The Django app of the building block `external-access` (UI-18, DAT-03).

Deleting a user deletes their accesses with them (CASCADE): an access never outlives its user
(SEC-09). Each one is logged as revoked, so that the log tells why a token stopped working.
"""

import logging
from typing import Any

from django.apps import AppConfig
from django.db.models.signals import pre_delete

from app.kernel.events import Event

logger = logging.getLogger(__name__)


class AccessesConfig(AppConfig):
    """The accesses from outside, beside the tables of django-oauth-toolkit in the core database."""

    name = "app.modules.accounts.adapters.accesses"
    label = "accesses"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Logs the accesses of a user who is deleted."""
        pre_delete.connect(_user_deleted, sender="accounts.Account", dispatch_uid="user_accesses")


def _user_deleted(*, instance: Any, **_signal: object) -> None:  # Any (QUA-02): the user's row
    from app.modules.accounts.adapters.accesses.models import Access  # noqa: PLC0415 - loaded now

    for name, kind, role in Access.objects.filter(user=instance).values_list(
        "name", "kind", "role"
    ):
        logger.info(
            Event.ACCESS_REVOKED,
            extra={
                "user": instance.username,
                "access": name,
                "kind": kind,
                "role": role,
                "reason": "user_deleted",
            },
        )
