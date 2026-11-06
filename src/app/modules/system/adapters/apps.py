"""The Django app of the system module (DAT-03), with its models and migrations."""

from django.apps import AppConfig


class SystemConfig(AppConfig):
    """The system module's tables: settings, audit, activity, metrics (FMT-07, LOG-14)."""

    name = "app.modules.system.adapters"
    label = "system"
    default_auto_field = "django.db.models.BigAutoField"
