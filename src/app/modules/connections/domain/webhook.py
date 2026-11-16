"""Webhooks: events the program sends to other services (UI-20, block `external-connections`).

Only outgoing: an administrator names an address and the events it gets; the program signs every
delivery after the open specification Standard Webhooks, so that the receiver can check it came
from this program and was not sent twice. A service that wants to control the program uses the
external API (block `external-access`); a webhook opens no door.

Format of a delivery: `POST` of the JSON `{"type": <event>, "timestamp": <ISO time>, "data":
{<fields of the event>}}` with the headers `webhook-id` (the same for every try of one delivery),
`webhook-timestamp` (seconds since 1970) and `webhook-signature` (`v1,<Base64 of HMAC-SHA256 over
"<id>.<timestamp>.<body>">`, keyed with the secret's bytes after `whsec_`).
"""

import base64
import hashlib
import hmac
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.kernel.errors import DomainError
from app.kernel.json_value import JsonValue

type DeliveryState = Literal["waiting", "delivered", "failed"]

# A webhook's name, like the names of other records.
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
SECRET_PREFIX = "whsec_"  # noqa: S105 - the prefix of Standard Webhooks
# The pauses before the second, third … try of a delivery; after the last it failed.
DELIVERY_PLAN: tuple[timedelta, ...] = (
    timedelta(seconds=5),
    timedelta(minutes=5),
    timedelta(minutes=30),
    timedelta(hours=2),
    timedelta(hours=5),
    timedelta(hours=10),
)
# The event a test of a webhook sends (`run webhook`).
TEST_EVENT = "webhook_test"
# The newest deliveries `type webhook` shows.
SHOWN_DELIVERIES = 20


@dataclass(frozen=True, slots=True)
class Webhook:
    """An address that gets chosen events.

    Attributes:
        name: The name.
        url: The address the deliveries are posted to.
        events: The events it gets.
        created: When it was created.
    """

    name: str
    url: str
    events: tuple[str, ...]
    created: datetime


@dataclass(frozen=True, slots=True)
class LoggedEvent:
    """An event the program logged, waiting to become deliveries.

    Attributes:
        event: The event's name.
        at: When it was logged.
        fields: Its fields, as the log has them (LOG-11: never a secret).
        source: Where it waits, the spool's file; it goes once its deliveries are stored.
    """

    event: str
    at: datetime
    fields: Mapping[str, JsonValue]
    source: str = ""


@dataclass(frozen=True, slots=True)
class Delivery:
    """One event for one webhook, and how its tries went.

    Attributes:
        id: The `webhook-id`, the same for every try; the receiver drops a second delivery by it.
        webhook: The webhook's name.
        event: The event.
        body: The JSON that is posted.
        created: When the event happened; the `webhook-timestamp` is the time of each try.
        attempts: The tries so far.
        state: Waiting for its next try, delivered, or failed after the last one.
        next_try: When it is tried next, while it waits.
        status: The HTTP status of the last answer; `None` without one.
    """

    id: str
    webhook: str
    event: str
    body: str
    created: datetime
    attempts: int
    state: DeliveryState
    next_try: datetime | None
    status: int | None


@dataclass(frozen=True, slots=True)
class DeliverySummary:
    """A delivery as `type webhook` shows it; never its body or the answer's."""

    id: str
    event: str
    created: datetime
    attempts: int
    state: DeliveryState
    status: int | None
    next_try: datetime | None

    @classmethod
    def of(cls, delivery: Delivery) -> DeliverySummary:
        """The summary of a delivery."""
        return cls(
            delivery.id,
            delivery.event,
            delivery.created,
            delivery.attempts,
            delivery.state,
            delivery.status,
            delivery.next_try,
        )


@dataclass(frozen=True, slots=True)
class WebhookSummary:
    """A webhook as `dir webhook` lists it; never its secret.

    Attributes:
        name: The name.
        url: The address.
        events: The events it gets.
        created: When it was created.
        without_tls: Whether deliveries travel without TLS.
        waiting: Deliveries waiting for a try.
        failed: Deliveries that failed after their last try, among those kept.
        last_delivered: When the last delivery arrived.
    """

    name: str
    url: str
    events: tuple[str, ...]
    created: datetime
    without_tls: bool
    waiting: int = 0
    failed: int = 0
    last_delivered: datetime | None = None


@dataclass(frozen=True, slots=True)
class WebhookOffer:
    """What a new webhook can get.

    Attributes:
        events: The events a webhook may get (`connections.webhook_events`).
    """

    events: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class WebhookList:
    """The result of `dir webhook`.

    Attributes:
        webhooks: The webhooks of this page, by name.
        next: The cursor of the next page (`--after`), `None` on the last.
        offer: What a new webhook can get, for the form that creates one.
    """

    webhooks: tuple[WebhookSummary, ...]
    next: str | None = None
    offer: WebhookOffer = WebhookOffer(())


@dataclass(frozen=True, slots=True)
class WebhookDetails:
    """The result of `type webhook`: the webhook and its newest deliveries."""

    webhook: WebhookSummary
    deliveries: tuple[DeliverySummary, ...]


@dataclass(frozen=True, slots=True)
class WebhookReport:
    """The result of `new webhook`, `del webhook` and `run webhook`.

    The secret is there once, right after `new webhook`; the program keeps it encrypted and never
    shows it again.

    Attributes:
        webhook: The webhook.
        changed: Whether something was changed; `False` after `--dry-run`.
        secret: The signing secret, after creating the webhook.
        delivery: The test delivery's `webhook-id`, after `run webhook`.
    """

    webhook: WebhookSummary
    changed: bool = False
    secret: str | None = None
    delivery: str | None = None


def checked_webhook_name(name: str) -> str:
    """Returns a webhook's name without surrounding spaces.

    Raises:
        DomainError: The name breaks the pattern (`webhook_name_invalid`).
    """
    plain = name.strip()
    if not NAME.fullmatch(plain):
        raise DomainError("webhook_name_invalid", webhook=plain)
    return plain


def checked_events(events: str, offered: tuple[str, ...]) -> tuple[str, ...]:
    """The events of a new webhook, comma-separated, each one of `offered`.

    Raises:
        DomainError: None is named, or one is not offered (`webhook_event_invalid`).
    """
    chosen = tuple(dict.fromkeys(e.strip() for e in events.split(",") if e.strip()))
    unknown = [e for e in chosen if e not in offered]
    if not chosen or unknown:
        raise DomainError(
            "webhook_event_invalid", event=unknown[0] if unknown else "", offered=", ".join(offered)
        )
    return chosen


def next_try(delivery_attempts: int, now: datetime) -> datetime | None:
    """When a delivery that failed `delivery_attempts` times is tried next; `None` at the end."""
    if delivery_attempts > len(DELIVERY_PLAN):
        return None
    return now + DELIVERY_PLAN[delivery_attempts - 1]


def signature(secret: str, delivery_id: str, timestamp: int, body: bytes) -> str:
    """The header `webhook-signature` of Standard Webhooks for one try.

    Args:
        secret: The webhook's secret, `whsec_<Base64>`.
        delivery_id: The `webhook-id`.
        timestamp: The `webhook-timestamp`, seconds since 1970.
        body: The posted body, exactly as sent.
    """
    key = base64.b64decode(secret.removeprefix(SECRET_PREFIX))
    signed = f"{delivery_id}.{timestamp}.".encode() + body
    digest = hmac.new(key, signed, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()


def new_secret(random: bytes) -> str:
    """A webhook's secret from 24 random bytes or more."""
    if len(random) < 24:  # noqa: PLR2004 - 192 bits at least
        raise ValueError(len(random))
    return SECRET_PREFIX + base64.b64encode(random).decode()
