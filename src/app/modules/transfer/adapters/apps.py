"""The Django app of the uploads (DAT-03, DAT-05).

Its table lies in the core database: what was announced belongs to running the program, not to
its business data.
"""

from django.apps import AppConfig


class TransferConfig(AppConfig):
    """The uploads that are not finished, and the results of finished ones."""

    name = "app.modules.transfer.adapters"
    label = "transfer"
    default_auto_field = "django.db.models.BigAutoField"
