"""The tables of the connections and webhooks (UI-20).

A secret set in the app and a webhook's secret are kept only encrypted (`sealed`): AES-GCM under a
key derived from the program's secret key, bound to the row's name (sealed.py).
"""

from datetime import datetime

from django.db import models

from app.modules.connections.domain.connection import AUTH_KINDS, TIMEOUT_MOST
from app.platform.constraints import between, one_of

STATES = ("waiting", "delivered", "failed")


class Connection(models.Model):
    """Where one service the program needs is, and how a call signs in."""

    name: models.TextField[str, str] = models.TextField(primary_key=True)
    need: models.TextField[str, str] = models.TextField()
    base_url: models.TextField[str, str] = models.TextField()
    auth: models.TextField[str, str] = models.TextField()
    header: models.TextField[str | None, str | None] = models.TextField(null=True)
    # the secret set in the app, encrypted; NULL without one
    sealed_secret: models.BinaryField[bytes | None, bytes | memoryview | None] = models.BinaryField(
        null=True
    )
    timeout_seconds: models.IntegerField[int, int] = models.IntegerField()
    changed: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    # the pinned host key of an SFTP server; NULL for every other kind
    host_key: models.TextField[str | None, str | None] = models.TextField(null=True)

    class Meta:
        """The table and its limits."""

        db_table = "connection"
        constraints = (
            one_of("connection", "auth", AUTH_KINDS),
            between("connection", "timeout_seconds", 1, TIMEOUT_MOST),
        )
        indexes = (models.Index(fields=("need",), name="connection_need"),)


class Webhook(models.Model):
    """An address that gets chosen events."""

    name: models.TextField[str, str] = models.TextField(primary_key=True)
    url: models.TextField[str, str] = models.TextField()
    events: models.JSONField[list[str], list[str]] = models.JSONField()
    sealed_secret: models.BinaryField[bytes, bytes] = models.BinaryField()
    created: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        """The table."""

        db_table = "webhook"


class Delivery(models.Model):
    """One event for one webhook, and how its tries went."""

    id: models.TextField[str, str] = models.TextField(primary_key=True)
    webhook: models.ForeignKey[Webhook, Webhook] = models.ForeignKey(
        Webhook, on_delete=models.CASCADE, related_name="deliveries"
    )
    event: models.TextField[str, str] = models.TextField()
    body: models.TextField[str, str] = models.TextField()
    created: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    attempts: models.IntegerField[int, int] = models.IntegerField(default=0)
    state: models.TextField[str, str] = models.TextField()
    next_try: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )
    status: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)

    class Meta:
        """The table, its limits and the index of the worker's round."""

        db_table = "webhook_delivery"
        constraints = (
            one_of("webhook_delivery", "state", STATES),
            between("webhook_delivery", "attempts", 0, None),
            between("webhook_delivery", "status", 100, 599),
        )
        indexes = (models.Index(fields=("state", "next_try"), name="webhook_delivery_due"),)


class WaitingEvent(models.Model):
    """An event the program logged that a webhook may get, until its deliveries are stored."""

    id: models.BigAutoField[int, int] = models.BigAutoField(primary_key=True)
    at: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    event: models.TextField[str, str] = models.TextField()
    fields: models.JSONField[dict[str, object], dict[str, object]] = models.JSONField()

    class Meta:
        """The table; its order is the running ID."""

        db_table = "webhook_event"
