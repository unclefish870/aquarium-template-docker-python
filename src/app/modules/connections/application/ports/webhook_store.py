"""Port of the webhooks and their deliveries (UI-20, block `external-connections`)."""

from datetime import datetime
from typing import Protocol

from app.modules.connections.domain.webhook import Delivery, DeliveryState, Webhook


class WebhookStore(Protocol):
    """The webhooks, their secrets (encrypted) and the deliveries of their events."""

    def webhooks(self) -> tuple[Webhook, ...]:
        """Every webhook, by name."""
        ...

    def get(self, name: str) -> Webhook | None:
        """A webhook by its name; `None` if there is none."""
        ...

    def create(self, webhook: Webhook, secret: str) -> None:
        """Stores a new webhook with its secret, encrypted."""
        ...

    def delete(self, name: str) -> bool:
        """Forgets a webhook with its deliveries; whether there was one."""
        ...

    def secret(self, name: str) -> str | None:
        """A webhook's secret; `None` when it cannot be decrypted."""
        ...

    def add(self, delivery: Delivery) -> None:
        """Stores a new delivery."""
        ...

    def due(self, now: datetime, limit: int) -> tuple[Delivery, ...]:
        """Waiting deliveries whose next try has come, oldest first."""
        ...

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
        ...

    def deliveries(self, webhook: str, limit: int) -> tuple[Delivery, ...]:
        """A webhook's newest deliveries, newest first."""
        ...

    def counts(self, webhook: str) -> tuple[int, int, datetime | None]:
        """A webhook's waiting and failed deliveries, and when the last one arrived."""
        ...

    def forget(self, before: datetime) -> int:
        """Removes ended deliveries created before `before`; how many went (DAT-17)."""
        ...
