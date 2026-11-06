"""The Django app of the schedules module (DAT-03), with its models and migrations."""

from django.apps import AppConfig


class SchedulesConfig(AppConfig):
    """The schedules module's table (DAT-16)."""

    name = "app.modules.schedules.adapters"
    label = "schedules"
    default_auto_field = "django.db.models.BigAutoField"
