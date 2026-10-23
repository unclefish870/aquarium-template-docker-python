"""The Django apps of the interface: the program's own, and the admin with the program's site."""

import logging

from django.apps import AppConfig
from django.contrib.admin.apps import AdminConfig as DjangoAdminConfig
from django.db.models.signals import post_save

from app.kernel.events import Event

logger = logging.getLogger(__name__)


class WebConfig(AppConfig):
    """The program's app: the account model, the templates, the template tags (UI-04)."""

    name = "app.entrypoints.web_django"
    label = "web"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Logs every new account, whether the setup page, the admin or `manage` made it."""
        post_save.connect(_account_saved, sender="web.Account", dispatch_uid="account_created")


class AdminConfig(DjangoAdminConfig):
    """Django's admin with a site whose login is the program's own (admin_site.py)."""

    default_site = "app.entrypoints.web_django.admin_site.AdminSite"


def _account_saved(*, instance: object, created: bool, **_fields: object) -> None:
    if created:
        logger.info(
            Event.ACCOUNT_CREATED,
            extra={
                "user": getattr(instance, "username", ""),
                "staff": getattr(instance, "is_staff", False),
            },
        )
