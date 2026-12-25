"""Connections to services outside the program, and webhooks (UI-20).

What the program needs is fixed when it is built (`connections.needs` in app_config.yaml); where
each service is and its secret belong to the installation and are set by an administrator in the
app, the secret also as the Docker secret `connection_<name>`. Every call goes the one way of
`app.platform.outgoing`; the composition root hands a business module's adapter the caller of its
need. Webhooks send chosen events, signed after Standard Webhooks, to other services; they open no
door into the program. The names below are its public interface (ARC-04).
"""

from app.modules.connections.application.ports.connection_store import ConnectionStore
from app.modules.connections.application.ports.outside import Outside, Probe, Reach
from app.modules.connections.application.ports.webhook_store import WebhookStore
from app.modules.connections.application.settings import ConnectionsSettings, NeedSettings
from app.modules.connections.application.use_cases.manage_connections import (
    CheckConnection,
    Connections,
    CreateConnection,
    DeleteConnection,
    EditConnection,
    EditConnectionSecret,
    ListConnections,
    docker_name,
)
from app.modules.connections.application.use_cases.manage_webhooks import (
    CreateWebhook,
    DeleteWebhook,
    DeliverWebhooks,
    ListWebhooks,
    QueueEvents,
    RunWebhook,
    ShowWebhook,
    Webhooks,
)
from app.modules.connections.domain.connection import (
    AUTH_KINDS,
    AuthKind,
    Connection,
    ConnectionCheck,
    ConnectionList,
    ConnectionOffer,
    ConnectionReport,
    ConnectionSummary,
    Need,
    NeedOffer,
    checked_connection_name,
    checked_need,
    checked_ways,
)
from app.modules.connections.domain.webhook import (
    DeliverySummary,
    LoggedEvent,
    WebhookDetails,
    WebhookList,
    WebhookOffer,
    WebhookReport,
    WebhookSummary,
    signature,
)

__all__ = [
    "AUTH_KINDS",
    "AuthKind",
    "CheckConnection",
    "Connection",
    "ConnectionCheck",
    "ConnectionList",
    "ConnectionOffer",
    "ConnectionReport",
    "ConnectionStore",
    "ConnectionSummary",
    "Connections",
    "ConnectionsSettings",
    "CreateConnection",
    "CreateWebhook",
    "DeleteConnection",
    "DeleteWebhook",
    "DeliverWebhooks",
    "DeliverySummary",
    "EditConnection",
    "EditConnectionSecret",
    "ListConnections",
    "ListWebhooks",
    "LoggedEvent",
    "Need",
    "NeedOffer",
    "NeedSettings",
    "Outside",
    "Probe",
    "QueueEvents",
    "Reach",
    "RunWebhook",
    "ShowWebhook",
    "WebhookDetails",
    "WebhookList",
    "WebhookOffer",
    "WebhookReport",
    "WebhookStore",
    "WebhookSummary",
    "Webhooks",
    "checked_connection_name",
    "checked_need",
    "checked_ways",
    "docker_name",
    "signature",
]
