"""Use cases of the webhooks (UI-20, block `external-connections`).

`dir webhook`, `type webhook`, `new webhook`, `del webhook` and `run webhook` (a test delivery,
tried once at once) belong to administrators and never come from outside. The worker process
turns the events the program logged into deliveries (`QueueEvents`) and posts them
(`DeliverWebhooks`), every few seconds; a delivery that fails is tried again after the plan of
`DELIVERY_PLAN`, then it counts as failed and says so in the log.
"""

import json
import logging
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from app.kernel.errors import DomainError, NotFoundError
from app.kernel.events import Event
from app.kernel.json_value import JsonValue
from app.kernel.paging import behind, cut, position
from app.modules.connections.application.ports.outside import Outside, Probe
from app.modules.connections.application.ports.webhook_store import WebhookStore
from app.modules.connections.domain.webhook import (
    SHOWN_DELIVERIES,
    TEST_EVENT,
    Delivery,
    DeliverySummary,
    LoggedEvent,
    Webhook,
    WebhookDetails,
    WebhookList,
    WebhookOffer,
    WebhookReport,
    WebhookSummary,
    checked_events,
    checked_webhook_name,
    new_secret,
    next_try,
    signature,
)

logger = logging.getLogger(__name__)
# How long the worker leaves a delivery that `run webhook` tries itself.
OWN_TRY = timedelta(minutes=5)

# The deliveries one round of the worker posts at most.
ROUND = 50


class Webhooks:
    """The webhooks and what every use case of them needs.

    Args:
        store: The webhooks and their deliveries.
        outside: The way to the receivers.
        offered: The events a webhook may get (`connections.webhook_events`).
        now: The current time.
    """

    def __init__(
        self,
        store: WebhookStore,
        outside: Outside,
        offered: tuple[str, ...],
        now: Callable[[], datetime],
    ) -> None:
        self.store = store
        self.outside = outside
        self.offered = offered
        self.now = now

    def get(self, name: str) -> Webhook:
        """A webhook by name.

        Raises:
            NotFoundError: There is none (`webhook_unknown`).
        """
        webhook = self.store.get(name)
        if webhook is None:
            raise NotFoundError("webhook_unknown", webhook=name)
        return webhook

    def summary(self, webhook: Webhook) -> WebhookSummary:
        """A webhook with the counts of its deliveries."""
        waiting, failed, last = self.store.counts(webhook.name)
        return WebhookSummary(
            webhook.name,
            webhook.url,
            webhook.events,
            webhook.created,
            without_tls=webhook.url.startswith("http:"),
            waiting=waiting,
            failed=failed,
            last_delivered=last,
        )

    def send(self, delivery: Delivery, now: datetime) -> Probe:
        """Posts one try of a delivery, signed with the webhook's secret."""
        secret = self.store.secret(delivery.webhook)
        webhook = self.store.get(delivery.webhook)
        if secret is None or webhook is None:
            return Probe(reachable=False, status=None, ms=0, error="webhook_secret_unreadable")
        body = delivery.body.encode()
        timestamp = int(now.timestamp())
        headers = {
            "content-type": "application/json",
            "webhook-id": delivery.id,
            "webhook-timestamp": str(timestamp),
            "webhook-signature": signature(secret, delivery.id, timestamp, body),
        }
        return self.outside.post(webhook.url, body, headers)


def body_of(event: str, at: datetime, fields: Mapping[str, JsonValue]) -> str:
    """The JSON a delivery posts: type, timestamp and the event's fields."""
    payload = {"type": event, "timestamp": at.astimezone(UTC).isoformat(), "data": dict(fields)}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)


def delivery_id() -> str:
    """A new `webhook-id`."""
    return f"msg_{uuid.uuid4().hex}"


def _order(summary: WebhookSummary) -> tuple[str]:
    return (summary.name,)


class ListWebhooks:
    """`dir webhook`: the webhooks by name, with the events a new one may get."""

    def __init__(self, webhooks: Webhooks) -> None:
        self._webhooks = webhooks

    def __call__(self, *, limit: int | None = None, after: str | None = None) -> WebhookList:
        """Returns one page of the webhooks; never a secret.

        Raises:
            InvocationError: The cursor is not valid.
        """
        hooks = self._webhooks
        ordered = [hooks.summary(w) for w in hooks.store.webhooks()]
        start = position(after, str)
        page, following = cut(behind(ordered, _order, start, descending=False), limit, _order)
        return WebhookList(page, following, WebhookOffer(hooks.offered))


class ShowWebhook:
    """`type webhook <name>`: the webhook and its newest deliveries."""

    def __init__(self, webhooks: Webhooks) -> None:
        self._webhooks = webhooks

    def __call__(self, name: str) -> WebhookDetails:
        """Returns the webhook with its newest deliveries, newest first.

        Raises:
            NotFoundError: There is no such webhook.
        """
        hooks = self._webhooks
        webhook = hooks.get(name)
        deliveries = hooks.store.deliveries(name, SHOWN_DELIVERIES)
        return WebhookDetails(
            hooks.summary(webhook), tuple(DeliverySummary.of(d) for d in deliveries)
        )


class CreateWebhook:
    """`new webhook <name> --url <address> --events <events>`: its secret is shown once.

    Args:
        webhooks: The webhooks.
        random: Random bytes for the secret.
    """

    def __init__(self, webhooks: Webhooks, random: Callable[[int], bytes]) -> None:
        self._webhooks = webhooks
        self._random = random

    def __call__(self, name: str, *, url: str, events: str, dry_run: bool = False) -> WebhookReport:
        """Creates the webhook.

        Raises:
            DomainError: The name, the address or an event is not valid, or the name is taken
                (`webhook_exists`).
        """
        hooks = self._webhooks
        plain = checked_webhook_name(name)
        if hooks.store.get(plain) is not None:
            raise DomainError("webhook_exists", webhook=plain)
        webhook = Webhook(
            plain,
            hooks.outside.checked_address(url),
            checked_events(events, hooks.offered),
            hooks.now(),
        )
        if dry_run:
            return WebhookReport(hooks.summary(webhook))
        secret = new_secret(self._random(32))
        hooks.store.create(webhook, secret)
        logger.info(
            Event.WEBHOOK_CREATED,
            # never the path, which often holds the webhook's secret (LOG-11)
            extra={
                "webhook": plain,
                "address": _origin(webhook.url),
                "events": ",".join(webhook.events),
            },
        )
        return WebhookReport(hooks.summary(webhook), changed=True, secret=secret)


class DeleteWebhook:
    """`del webhook <name>`: the webhook and its deliveries go."""

    def __init__(self, webhooks: Webhooks) -> None:
        self._webhooks = webhooks

    def __call__(self, name: str, *, dry_run: bool = False) -> WebhookReport:
        """Deletes the webhook.

        Raises:
            NotFoundError: There is no such webhook.
        """
        hooks = self._webhooks
        summary = hooks.summary(hooks.get(name))
        if not dry_run:
            hooks.store.delete(name)
            logger.info(Event.WEBHOOK_DELETED, extra={"webhook": name})
        return WebhookReport(summary, changed=not dry_run)


class RunWebhook:
    """`run webhook <name>`: sends a test event at once; it is tried again like any other."""

    def __init__(self, webhooks: Webhooks) -> None:
        self._webhooks = webhooks

    def __call__(self, name: str, *, dry_run: bool = False) -> WebhookReport:
        """Sends the test delivery once now; a dry run only finds the webhook.

        Raises:
            NotFoundError: There is no such webhook.
        """
        hooks = self._webhooks
        webhook = hooks.get(name)
        if dry_run:
            return WebhookReport(hooks.summary(webhook))
        now = hooks.now()
        delivery = Delivery(
            delivery_id(),
            webhook.name,
            TEST_EVENT,
            body_of(TEST_EVENT, now, {"webhook": webhook.name}),
            now,
            attempts=0,
            state="waiting",
            # The worker leaves it to this call; only if the call stops before its answer is
            # recorded, the worker tries it after this time (never twice at once).
            next_try=now + OWN_TRY,
            status=None,
        )
        hooks.store.add(delivery)
        _try(hooks, delivery, now)
        return WebhookReport(hooks.summary(webhook), changed=True, delivery=delivery.id)


class QueueEvents:
    """Turns the events the program logged into deliveries, one per webhook that gets the event.

    Args:
        webhooks: The webhooks.
        take: Reads the events logged since the last round.
        forget: Forgets events whose deliveries are stored, so that none is lost in between.
    """

    def __init__(
        self,
        webhooks: Webhooks,
        take: Callable[[], list[LoggedEvent]],
        forget: Callable[[list[LoggedEvent]], None] = lambda _events: None,
    ) -> None:
        self._webhooks = webhooks
        self._take = take
        self._forget = forget

    def __call__(self) -> int:
        """Queues the deliveries; returns how many."""
        hooks = self._webhooks
        logged = self._take()
        if not logged:
            return 0
        targets = hooks.store.webhooks()
        queued = 0
        for event in logged:
            # A webhook's own events never go out through webhooks: they would feed themselves.
            if event.event not in hooks.offered or event.event.startswith("webhook_"):
                continue
            body = body_of(event.event, event.at, event.fields)
            for webhook in targets:
                if event.event in webhook.events:
                    hooks.store.add(
                        Delivery(
                            delivery_id(),
                            webhook.name,
                            event.event,
                            body,
                            event.at,
                            attempts=0,
                            state="waiting",
                            next_try=hooks.now(),
                            status=None,
                        )
                    )
                    queued += 1
        self._forget(logged)
        return queued


class DeliverWebhooks:
    """One round of the worker: queues the logged events, posts what is due, forgets old ones.

    Args:
        webhooks: The webhooks.
        queue: Queues the logged events.
        keep_days: How long ended deliveries stay (DAT-17).
    """

    def __init__(self, webhooks: Webhooks, queue: QueueEvents, keep_days: int) -> None:
        self._webhooks = webhooks
        self._queue = queue
        self._keep = timedelta(days=keep_days)

    def __call__(self) -> int:
        """Posts the due deliveries; returns how many arrived."""
        hooks = self._webhooks
        self._queue()
        now = hooks.now()
        arrived = sum(_try(hooks, d, now) for d in hooks.store.due(now, ROUND))
        hooks.store.forget(now - self._keep)
        return arrived


def _try(hooks: Webhooks, delivery: Delivery, now: datetime) -> bool:
    """Posts one try of a delivery and records how it went; whether it arrived."""
    answer = hooks.send(delivery, now)
    attempts = delivery.attempts + 1
    if answer.reachable:
        hooks.store.update(
            delivery.id, attempts=attempts, state="delivered", next_try=None, status=answer.status
        )
        logger.info(
            Event.WEBHOOK_DELIVERED,
            extra={
                "webhook": delivery.webhook,
                "event": delivery.event,
                "delivery": delivery.id,
                "status": answer.status,
                "attempts": attempts,
            },
        )
        return True
    later = next_try(attempts, now)
    hooks.store.update(
        delivery.id,
        attempts=attempts,
        state="waiting" if later is not None else "failed",
        next_try=later,
        status=answer.status,
    )
    if later is None:
        logger.warning(
            Event.WEBHOOK_FAILED,
            extra={
                "webhook": delivery.webhook,
                "event": delivery.event,
                "delivery": delivery.id,
                "status": answer.status,
                "error": answer.error,
                "attempts": attempts,
            },
        )
    return False


def _origin(url: str) -> str:
    """Scheme, host and port of an address: where it goes, without what its path may hold."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc.rsplit('@', 1)[-1]}"
