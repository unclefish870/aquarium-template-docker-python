"""The Django app of the building block `two-factor` (SEC-09)."""

from django.apps import AppConfig


class TwoFactorConfig(AppConfig):
    """The second factors of the accounts."""

    name = "app.modules.accounts.adapters.two_factor"
    label = "two_factor"
    default_auto_field = "django.db.models.BigAutoField"
