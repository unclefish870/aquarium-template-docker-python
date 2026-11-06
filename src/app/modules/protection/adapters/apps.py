"""The Django app of the protection module (DAT-03), with its models and migrations."""

from django.apps import AppConfig


class ProtectionConfig(AppConfig):
    """The undo log of the building block `data-protection` (DAT-12)."""

    name = "app.modules.protection.adapters"
    label = "protection"
    default_auto_field = "django.db.models.BigAutoField"
