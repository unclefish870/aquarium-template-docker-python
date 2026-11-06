"""The Django app of the reference database (DAT-09), building block `reference-db`."""

from django.apps import AppConfig


class ReferenceConfig(AppConfig):
    """The shipped reference data; its own database, read only at runtime."""

    name = "app.platform.reference"
    label = "reference"
    default_auto_field = "django.db.models.BigAutoField"
