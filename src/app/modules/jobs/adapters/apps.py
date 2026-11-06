"""The Django app of the jobs module (DAT-03), with its models and migrations."""

from django.apps import AppConfig


class JobsConfig(AppConfig):
    """The jobs module's tables: the queue, attempts, items, output (DAT-10)."""

    name = "app.modules.jobs.adapters"
    label = "jobs"
    default_auto_field = "django.db.models.BigAutoField"
