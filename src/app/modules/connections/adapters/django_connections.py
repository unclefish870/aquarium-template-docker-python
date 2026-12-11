"""Adapter: connections, webhooks and deliveries in the core database (UI-20, DAT-03).

Every secret read here is registered for the log's mask (LOG-11),
like the Docker secrets the secrets reader reads.
"""

import logging
from collections.abc import Callable
from datetime import datetime

# Any (QUA-02): Django's rows, known only once Django is set up.
from typing import Any, cast

from app.kernel.errors import DomainError
from app.kernel.events import Event
from app.modules.connections.domain.connection import AuthKind, Connection
from app.modules.connections.domain.webhook import Delivery, DeliveryState, Webhook
from app.platform.orm import retried
from app.platform.sealed import Sealer

# Django is imported inside the functions, once `ready` set it up (see django_accounts.py).
# ruff: noqa: PLC0415

logger = logging.getLogger(__name__)


def _open(sealer: Sealer, sealed: bytes, owner: str) -> str | None:
    secret = sealer.open(sealed, owner)
    if secret is None:
        logger.warning(Event.CONNECTION_SECRET_UNREADABLE, extra={"owner": owner})
    return secret


class DjangoConnectionStore:
    """The table `connection`.

    Args:
        ready: Sets Django up, once per process.
        sealer: Encrypts the secrets set in the app.
        register: Registers a secret for the log's mask.
    """

    def __init__(
        self, ready: Callable[[], None], sealer: Sealer, register: Callable[[str], None]
    ) -> None:
        self._ready = ready
        self._sealer = sealer
        self._register = register

    def connections(self) -> tuple[Connection, ...]:
        """Every connection with values, by name."""
        self._ready()
        rows = _model("Connection").objects.order_by("name")
        return tuple(_connection(row, self._opens(row)) for row in rows)

    def get(self, name: str) -> Connection | None:
        """A connection by name; `None` while it is not set up."""
        self._ready()
        row = _model("Connection").objects.filter(name=name).first()
        return None if row is None else _connection(row, self._opens(row))

    def save(self, connection: Connection, *, keep_secret: bool) -> None:
        """Stores the values; without `keep_secret` a secret set in the app goes."""
        self._ready()
        values: dict[str, object] = {
            "need": connection.need,
            "base_url": connection.base_url,
            "auth": connection.auth,
            "header": connection.header,
            "timeout_seconds": connection.timeout_seconds,
            "changed": connection.changed,
            "host_key": connection.host_key,
        }
        if not keep_secret:
            values["sealed_secret"] = None
        retried(
            lambda: _model("Connection").objects.update_or_create(
                name=connection.name, defaults=values
            )
        )

    def add(self, connection: Connection) -> None:
        """Stores a new named connection; one of the same name, also from another process, wins."""
        from django.db import IntegrityError

        self._ready()
        try:
            retried(
                lambda: _model("Connection").objects.create(
                    name=connection.name,
                    need=connection.need,
                    base_url=connection.base_url,
                    auth=connection.auth,
                    header=connection.header,
                    timeout_seconds=connection.timeout_seconds,
                    changed=connection.changed,
                    host_key=connection.host_key,
                    sealed_secret=None,
                )
            )
        except IntegrityError as error:
            raise DomainError("connection_exists", connection=connection.name) from error

    def save_secret(self, name: str, secret: str) -> None:
        """Stores a secret set in the app, encrypted for this connection."""
        self._ready()
        sealed = self._sealer.seal(secret, f"connection:{name}")
        _model("Connection").objects.filter(name=name).update(sealed_secret=sealed)

    def _opens(self, row: Any) -> bool:  # Any (QUA-02): a row of the model
        """Whether the row's secret decrypts: a restore without the backup's key breaks it."""
        sealed = row.sealed_secret
        return (
            sealed is None
            or _open(self._sealer, bytes(sealed), f"connection:{row.name}") is not None
        )

    def secret(self, name: str) -> str | None:
        """The secret set in the app; `None` without one or when it cannot be decrypted."""
        self._ready()
        row = _model("Connection").objects.filter(name=name).first()
        if row is None or row.sealed_secret is None:
            return None
        secret = _open(self._sealer, bytes(row.sealed_secret), f"connection:{name}")
        if secret is not None:
            self._register(secret)
        return secret

    def delete(self, name: str) -> bool:
        """Forgets a connection's values and secret."""
        self._ready()
        deleted, _ = retried(_model("Connection").objects.filter(name=name).delete)
        return int(deleted) > 0


class DjangoWebhookStore:
    """The tables `webhook` and `webhook_delivery`.

    Args:
        ready: Sets Django up, once per process.
        sealer: Encrypts the webhooks' secrets.
        register: Registers a secret for the log's mask.
    """

    def __init__(
        self, ready: Callable[[], None], sealer: Sealer, register: Callable[[str], None]
    ) -> None:
        self._ready = ready
        self._sealer = sealer
        self._register = register

    def webhooks(self) -> tuple[Webhook, ...]:
        """Every webhook, by name."""
        self._ready()
        return tuple(_webhook(row) for row in _model("Webhook").objects.order_by("name"))

    def get(self, name: str) -> Webhook | None:
        """A webhook by name."""
        self._ready()
        row = _model("Webhook").objects.filter(name=name).first()
        return None if row is None else _webhook(row)

    def create(self, webhook: Webhook, secret: str) -> None:
        """Stores a new webhook with its secret, encrypted."""
        self._ready()
        _model("Webhook").objects.create(
            name=webhook.name,
            url=webhook.url,
            events=list(webhook.events),
            sealed_secret=self._sealer.seal(secret, f"webhook:{webhook.name}"),
            created=webhook.created,
        )

    def delete(self, name: str) -> bool:
        """Forgets a webhook; its deliveries go with it."""
        self._ready()
        deleted, _ = retried(_model("Webhook").objects.filter(name=name).delete)
        return int(deleted) > 0

    def secret(self, name: str) -> str | None:
        """A webhook's secret; `None` when it cannot be decrypted."""
        self._ready()
        row = _model("Webhook").objects.filter(name=name).first()
        if row is None:
            return None
        secret = _open(self._sealer, bytes(row.sealed_secret), f"webhook:{name}")
        if secret is not None:
            self._register(secret)
        return secret

    def add(self, delivery: Delivery) -> None:
        """Stores a new delivery."""
        self._ready()
        _model("Delivery").objects.create(
            id=delivery.id,
            webhook_id=delivery.webhook,
            event=delivery.event,
            body=delivery.body,
            created=delivery.created,
            attempts=delivery.attempts,
            state=delivery.state,
            next_try=delivery.next_try,
            status=delivery.status,
        )

    def due(self, now: datetime, limit: int) -> tuple[Delivery, ...]:
        """Waiting deliveries whose next try has come, oldest first."""
        self._ready()
        rows = _model("Delivery").objects.filter(state="waiting", next_try__lte=now)
        return tuple(_delivery(row) for row in rows.order_by("next_try", "created")[:limit])

    def update(
        self,
        delivery_id: str,
        *,
        attempts: int,
        state: DeliveryState,
        next_try: datetime | None,
        status: int | None,
    ) -> None:
        """Records a try of a delivery."""
        self._ready()
        _model("Delivery").objects.filter(id=delivery_id).update(
            attempts=attempts, state=state, next_try=next_try, status=status
        )

    def deliveries(self, webhook: str, limit: int) -> tuple[Delivery, ...]:
        """A webhook's newest deliveries, newest first."""
        self._ready()
        rows = _model("Delivery").objects.filter(webhook_id=webhook).order_by("-created", "-id")
        return tuple(_delivery(row) for row in rows[:limit])

    def counts(self, webhook: str) -> tuple[int, int, datetime | None]:
        """A webhook's waiting and failed deliveries, and when the last one arrived."""
        self._ready()
        rows = _model("Delivery").objects.filter(webhook_id=webhook)
        last = rows.filter(state="delivered").order_by("-created").values_list("created", flat=True)
        return (
            rows.filter(state="waiting").count(),
            rows.filter(state="failed").count(),
            last.first(),
        )

    def forget(self, before: datetime) -> int:
        """Removes ended deliveries created before `before`."""
        self._ready()
        old = _model("Delivery").objects.filter(
            state__in=("delivered", "failed"), created__lt=before
        )
        deleted, _ = retried(old.delete)
        return int(deleted)


def _connection(row: Any, readable: bool) -> Connection:
    return Connection(
        row.name,
        row.base_url,
        cast("AuthKind", row.auth),
        row.header,
        stored_secret=row.sealed_secret is not None,
        timeout_seconds=row.timeout_seconds,
        changed=row.changed,
        secret_readable=readable,
        need=row.need,
        host_key=row.host_key,
    )


def _webhook(row: Any) -> Webhook:  # Any (QUA-02): a row of the model
    return Webhook(row.name, row.url, tuple(row.events), row.created)


def _delivery(row: Any) -> Delivery:  # Any (QUA-02): a row of the model
    return Delivery(
        row.id,
        row.webhook_id,
        row.event,
        row.body,
        row.created,
        row.attempts,
        cast("DeliveryState", row.state),
        row.next_try,
        row.status,
    )


def _model(name: str) -> Any:  # Any (QUA-02): the model is looked up by name, not imported
    """A model of the block's own app."""
    from django.apps import apps

    return apps.get_model("connections", name)
