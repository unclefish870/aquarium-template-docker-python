"""The Django app of the vault, building block `user-secrets` (SEC-05, DAT-03).

Its table lies in the core database beside the users it belongs to, so that deleting a user takes
their entries along in the same transaction.
"""

from django.apps import AppConfig


class VaultConfig(AppConfig):
    """What the users store to sign in elsewhere."""

    name = "app.modules.vault.adapters"
    label = "vault"
    default_auto_field = "django.db.models.BigAutoField"
