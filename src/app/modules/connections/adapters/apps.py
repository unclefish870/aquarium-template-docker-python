"""The Django app of the building block `external-connections` (UI-20, DAT-03).

Its tables lie in the core database beside the accounts: the values of the connections, the
webhooks and their deliveries. They belong to running the program, not to its business data.
"""

from django.apps import AppConfig


class ConnectionsConfig(AppConfig):
    """The connections to services outside the program, and the webhooks."""

    name = "app.modules.connections.adapters"
    label = "connections"
    default_auto_field = "django.db.models.BigAutoField"
