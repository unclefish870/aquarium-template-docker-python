"""The deliveries of webhooks in their table: ended ones go after their days (DAT-17)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.modules.connections.adapters.django_connections import DjangoWebhookStore
from app.modules.connections.domain.webhook import Delivery, DeliveryState, Webhook
from app.platform.sealed import Sealer
from databases import core_database

NOW = datetime(2026, 11, 24, 12, tzinfo=UTC)


@pytest.fixture
def store(tmp_path: Path) -> DjangoWebhookStore:
    core_database(tmp_path / "core.sqlite", tmp_path)
    store = DjangoWebhookStore(
        lambda: None, Sealer(lambda: b"k" * 50, "connections"), lambda _secret: None
    )
    store.create(Webhook("hook", "http://localhost/hook", ("job_finished",), NOW), "whsec_x")
    return store


def _delivery(number: int, state: DeliveryState, days: int) -> Delivery:
    return Delivery(
        f"msg_{number}",
        "hook",
        "job_finished",
        "{}",
        NOW - timedelta(days=days),
        1,
        state,
        NOW if state == "waiting" else None,
        None,
    )


def test_ended_deliveries_older_than_their_days_go_and_waiting_ones_stay(
    store: DjangoWebhookStore,
) -> None:
    cases: list[tuple[DeliveryState, int]] = [
        ("delivered", 10),
        ("failed", 10),
        ("waiting", 10),
        ("delivered", 1),
    ]
    for number, (state, days) in enumerate(cases):
        store.add(_delivery(number, state, days))
    assert store.forget(NOW - timedelta(days=7)) == 2
    assert sorted(d.id for d in store.deliveries("hook", 10)) == ["msg_2", "msg_3"]
    assert store.forget(NOW - timedelta(days=7)) == 0


def test_an_unreadable_webhook_secret_returns_none_and_logs(
    store: DjangoWebhookStore, events: pytest.LogCaptureFixture
) -> None:
    assert store.secret("hook") == "whsec_x"
    other = DjangoWebhookStore(
        lambda: None, Sealer(lambda: b"x" * 50, "connections"), lambda _secret: None
    )
    assert other.secret("hook") is None
    assert [
        (r.msg, getattr(r, "owner", None))
        for r in events.records
        if r.msg == Event.CONNECTION_SECRET_UNREADABLE
    ] == [(Event.CONNECTION_SECRET_UNREADABLE, "webhook:hook")]
