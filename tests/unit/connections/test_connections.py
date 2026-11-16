"""Connections and webhooks: domain and use cases with fakes (UI-20, block external-connections)."""

import base64
import json
import logging
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.errors import DomainError, InvocationError, NotFoundError
from app.kernel.events import Event
from app.modules.connections import (
    CheckConnection,
    Connection,
    Connections,
    CreateWebhook,
    DeleteConnection,
    DeleteWebhook,
    DeliverWebhooks,
    EditConnection,
    EditConnectionSecret,
    ListConnections,
    ListWebhooks,
    LoggedEvent,
    Need,
    Probe,
    QueueEvents,
    Reach,
    RunWebhook,
    ShowWebhook,
    Webhooks,
    checked_need,
    signature,
)
from app.modules.connections.adapters import spool
from app.modules.connections.adapters.http_outside import HttpOutside
from app.modules.connections.adapters.sealed import Sealer
from app.modules.connections.domain.connection import (
    ConnectionSummary,
    checked_header,
    checked_secret,
    checked_timeout,
)
from app.modules.connections.domain.webhook import (
    DELIVERY_PLAN,
    Delivery,
    DeliveryState,
    Webhook,
    checked_events,
    new_secret,
    next_try,
)
from app.platform.config_files import ConfigFiles

NOW = datetime(2026, 11, 15, 8, 0, tzinfo=UTC)
HA = Need("home_assistant", "switches the lights", ("bearer", "none"), "api/")
DOCS = Need("docs", "files the documents", ("header",), "")


class FakeConnections:
    """The connection store in memory."""

    def __init__(self) -> None:
        self.rows: dict[str, Connection] = {}
        self.secrets: dict[str, str] = {}

    def connections(self) -> tuple[Connection, ...]:
        return tuple(self.rows[n] for n in sorted(self.rows))

    def get(self, name: str) -> Connection | None:
        return self.rows.get(name)

    def save(self, connection: Connection, *, keep_secret: bool) -> None:
        self.rows[connection.name] = connection
        if not keep_secret:
            self.secrets.pop(connection.name, None)
            self.rows[connection.name] = replace(connection, stored_secret=False)

    def save_secret(self, name: str, secret: str) -> None:
        self.secrets[name] = secret
        self.rows[name] = replace(self.rows[name], stored_secret=True)

    def secret(self, name: str) -> str | None:
        return self.secrets.get(name)

    def delete(self, name: str) -> bool:
        self.secrets.pop(name, None)
        return self.rows.pop(name, None) is not None


class FakeOutside:
    """The way out, without the network: answers what it is told."""

    def __init__(self, reachable: bool = True) -> None:
        self.reachable = reachable
        self.probes: list[tuple[Reach, str]] = []
        self.posts: list[tuple[str, bytes, dict[str, str]]] = []

    def checked_address(self, url: str) -> str:
        if not url.startswith(("http://", "https://")):
            raise DomainError("outgoing_address_invalid", address=url)
        return url.strip()

    def probe(self, reach: Reach, path: str) -> Probe:
        self.probes.append((reach, path))
        return Probe(self.reachable, 200 if self.reachable else None, 12)

    def post(self, url: str, body: bytes, headers: Mapping[str, str]) -> Probe:
        self.posts.append((url, body, dict(headers)))
        return Probe(self.reachable, 204 if self.reachable else 500, 3)


class FakeWebhooks:
    """The webhook store in memory."""

    def __init__(self) -> None:
        self.hooks: dict[str, Webhook] = {}
        self.secrets: dict[str, str] = {}
        self.sent: dict[str, Delivery] = {}

    def webhooks(self) -> tuple[Webhook, ...]:
        return tuple(self.hooks[n] for n in sorted(self.hooks))

    def get(self, name: str) -> Webhook | None:
        return self.hooks.get(name)

    def create(self, webhook: Webhook, secret: str) -> None:
        self.hooks[webhook.name] = webhook
        self.secrets[webhook.name] = secret

    def delete(self, name: str) -> bool:
        self.sent = {k: d for k, d in self.sent.items() if d.webhook != name}
        return self.hooks.pop(name, None) is not None

    def secret(self, name: str) -> str | None:
        return self.secrets.get(name)

    def add(self, delivery: Delivery) -> None:
        self.sent[delivery.id] = delivery

    def due(self, now: datetime, limit: int) -> tuple[Delivery, ...]:
        due = [
            d
            for d in self.sent.values()
            if d.state == "waiting" and d.next_try and d.next_try <= now
        ]
        return tuple(sorted(due, key=lambda d: (d.next_try, d.created))[:limit])

    def update(
        self,
        delivery_id: str,
        *,
        attempts: int,
        state: DeliveryState,
        next_try: datetime | None,
        status: int | None,
    ) -> None:
        old = self.sent[delivery_id]
        self.sent[delivery_id] = replace(
            old, attempts=attempts, state=state, next_try=next_try, status=status
        )

    def deliveries(self, webhook: str, limit: int) -> tuple[Delivery, ...]:
        rows = [d for d in self.sent.values() if d.webhook == webhook]
        return tuple(sorted(rows, key=lambda d: d.created, reverse=True)[:limit])

    def counts(self, webhook: str) -> tuple[int, int, datetime | None]:
        rows = [d for d in self.sent.values() if d.webhook == webhook]
        delivered = [d.created for d in rows if d.state == "delivered"]
        return (
            sum(d.state == "waiting" for d in rows),
            sum(d.state == "failed" for d in rows),
            max(delivered) if delivered else None,
        )

    def forget(self, before: datetime) -> int:
        old = [k for k, d in self.sent.items() if d.state != "waiting" and d.created < before]
        for key in old:
            del self.sent[key]
        return len(old)


def _connections(docker: dict[str, str] | None = None) -> Connections:
    given = docker or {}
    return Connections({"home_assistant": HA, "docs": DOCS}, FakeConnections(), given.get)


def _edit(connections: Connections, outside: FakeOutside | None = None) -> EditConnection:
    return EditConnection(connections, outside or FakeOutside(), lambda: NOW)


# Domain


def test_a_need_after_its_rules() -> None:
    need = checked_need("home_assistant", " lights ", ("none", "bearer"), "api/")
    assert need.auth == ("none", "bearer")
    assert checked_need("x", "p", ("bearer", "none"), "").auth == ("bearer", "none")
    assert need.purpose == "lights"
    for name, auth, probe in [
        ("Home", ("bearer",), ""),
        ("x", (), ""),
        ("x", ("oauth",), ""),
        ("x", ("bearer", "bearer"), ""),
        ("x", ("none",), "http://a/"),
        ("x", ("none",), "../x"),
    ]:
        with pytest.raises(DomainError):
            checked_need(name, "p", auth, probe)


def test_a_header_only_for_its_kind() -> None:
    assert checked_header("header", " X-Api-Key ", "docs") == "X-Api-Key"
    assert checked_header("bearer", None, "ha") is None
    for auth, header in [
        ("bearer", "X-Key"),
        ("header", None),
        ("header", "Authorization"),
        ("header", "a b"),
    ]:
        with pytest.raises(DomainError):
            checked_header(auth, header, "x")  # type: ignore[arg-type]


def test_a_secret_and_a_time_limit_after_their_rules() -> None:
    assert checked_secret("basic", " anna:pw ", "x") == "anna:pw"
    for auth, secret in [("none", "x"), ("bearer", " "), ("bearer", "a\nb"), ("basic", "nocolon")]:
        with pytest.raises(DomainError):
            checked_secret(auth, secret, "x")  # type: ignore[arg-type]
    assert checked_timeout(None, "x") == 30
    assert checked_timeout(120, "x") == 120
    with pytest.raises(DomainError):
        checked_timeout(0, "x")
    with pytest.raises(DomainError):
        checked_timeout(121, "x")


def test_the_summary_says_where_the_secret_comes_from() -> None:
    row = Connection("home_assistant", "http://ha.lan/", "bearer", None, False, 30, NOW)
    assert ConnectionSummary.of(HA, None, docker=False).secret == "missing"
    assert not ConnectionSummary.of(HA, None, docker=True).ready
    assert ConnectionSummary.of(HA, row, docker=True).secret == "docker"
    assert (
        ConnectionSummary.of(HA, replace(row, stored_secret=True), docker=False).secret == "stored"
    )
    missing = ConnectionSummary.of(HA, row, docker=False)
    assert missing.secret == "missing"
    assert not missing.ready
    assert missing.without_tls
    free = ConnectionSummary.of(HA, replace(row, auth="none"), docker=False)
    assert free.secret == "none"
    assert free.ready
    # a restore without the backup's key: the app has a secret it cannot decrypt
    broken = replace(row, stored_secret=True, secret_readable=False)
    unreadable = ConnectionSummary.of(HA, broken, docker=False)
    assert (unreadable.secret, unreadable.ready) == ("unreadable", False)
    assert ConnectionSummary.of(HA, broken, docker=True).ready  # the Docker secret wins


def test_the_signature_of_standard_webhooks() -> None:
    """The example of the specification of Standard Webhooks, word for word.

    Named `given`, not after what it is, so that gitleaks takes the public example for no leak.
    """
    given = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"
    body = b'{"test": 2432232314}'
    expected = "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="
    assert signature(given, "msg_p5jXN8AQM9LWM0D4loKWxJek", 1614265330, body) == expected


def test_a_new_secret_is_long_enough() -> None:
    secret = new_secret(bytes(32))
    assert secret.startswith("whsec_")
    assert len(base64.b64decode(secret.removeprefix("whsec_"))) == 32
    with pytest.raises(ValueError, match="16"):
        new_secret(bytes(16))


def test_the_events_of_a_webhook() -> None:
    offered = ("job_finished", "backup_failed")
    assert checked_events(" backup_failed, job_finished,backup_failed", offered) == (
        "backup_failed",
        "job_finished",
    )
    for events in ["", " , ", "job_finished,secret_read"]:
        with pytest.raises(DomainError):
            checked_events(events, offered)


def test_the_plan_of_tries() -> None:
    assert next_try(1, NOW) == NOW + timedelta(seconds=5)
    assert next_try(len(DELIVERY_PLAN), NOW) == NOW + DELIVERY_PLAN[-1]
    assert next_try(len(DELIVERY_PLAN) + 1, NOW) is None


# Connections


def test_dir_connection_lists_every_need_by_name_in_pages() -> None:
    listing = ListConnections(_connections())
    first = listing(limit=1)
    assert [c.name for c in first.connections] == ["docs"]
    assert first.next is not None
    second = listing(limit=1, after=first.next)
    assert [c.name for c in second.connections] == ["home_assistant"]
    assert second.next is None
    with pytest.raises(InvocationError):
        listing(after="nonsense!")


def test_a_new_connection_needs_its_address_and_takes_the_first_way(
    events: pytest.LogCaptureFixture,
) -> None:
    connections = _connections()
    edit = _edit(connections)
    with pytest.raises(DomainError) as missing:
        edit("home_assistant")
    assert missing.value.message_key == "connection_url_missing"
    report = edit("home_assistant", url="http://ha.lan:8123/api/")
    assert report.changed
    assert report.connection.auth == "bearer"
    assert report.connection.secret == "missing"
    assert report.connection.without_tls
    (record,) = [r for r in events.records if r.msg == Event.CONNECTION_CHANGED]
    assert record.levelno == logging.INFO


def test_a_dry_run_changes_nothing() -> None:
    connections = _connections()
    report = _edit(connections)("home_assistant", url="http://ha.lan/", dry_run=True)
    assert not report.changed
    assert connections.store.get("home_assistant") is None


def test_only_the_ways_of_the_need_and_a_known_need() -> None:
    edit = _edit(_connections())
    with pytest.raises(DomainError) as way:
        edit("home_assistant", url="http://ha.lan/", auth="basic")
    assert way.value.message_key == "connection_auth_invalid"
    with pytest.raises(NotFoundError):
        edit("router", url="http://ha.lan/")
    with pytest.raises(DomainError):
        edit("home_assistant", url="ftp://ha.lan/")


def test_another_way_forgets_the_secret_set_in_the_app() -> None:
    connections = _connections()
    edit = _edit(connections)
    edit("home_assistant", url="http://ha.lan/")
    EditConnectionSecret(connections)("home_assistant", secret="tok")
    assert connections.summary("home_assistant").secret == "stored"
    edit("home_assistant", timeout=60)
    assert connections.summary("home_assistant").secret == "stored"
    assert connections.summary("home_assistant").timeout_seconds == 60
    edit("home_assistant", auth="none")
    assert connections.summary("home_assistant").secret == "none"
    assert connections.store.secret("home_assistant") is None


def test_another_server_forgets_the_secret_set_in_the_app() -> None:
    """A stored token never follows its connection to another host."""
    connections = _connections()
    edit = _edit(connections)
    edit("home_assistant", url="http://ha.lan:8123/api/")
    EditConnectionSecret(connections)("home_assistant", secret="tok")
    edit("home_assistant", url="http://ha.lan:8123/api/v2/")  # another path on the same server
    assert connections.store.secret("home_assistant") == "tok"
    for elsewhere in (
        "http://ha.lan:9000/api/",
        "https://ha.lan:8123/api/",
        "http://evil.lan:8123/",
    ):
        EditConnectionSecret(connections)("home_assistant", secret="tok")
        edit("home_assistant", url=elsewhere)
        assert connections.summary("home_assistant").secret == "missing", elsewhere
        assert connections.store.secret("home_assistant") is None


def test_the_header_stays_while_the_way_stays() -> None:
    connections = _connections()
    edit = _edit(connections)
    edit("docs", url="https://docs.lan/api/", header="X-Api-Key")
    edit("docs", url="https://docs2.lan/api/")
    assert connections.summary("docs").header == "X-Api-Key"
    with pytest.raises(DomainError):
        _edit(_connections())("docs", url="https://docs.lan/api/")


def test_a_secret_needs_a_connection_that_signs_in() -> None:
    connections = _connections()
    secret = EditConnectionSecret(connections)
    with pytest.raises(DomainError) as missing:
        secret("home_assistant", secret="tok")
    assert missing.value.message_key == "connection_not_ready"
    _edit(connections)("home_assistant", url="http://ha.lan/", auth="none")
    with pytest.raises(DomainError):
        secret("home_assistant", secret="tok")


def test_the_docker_secret_wins() -> None:
    connections = _connections({"connection_home_assistant": "from-docker"})
    _edit(connections)("home_assistant", url="http://ha.lan/")
    EditConnectionSecret(connections)("home_assistant", secret="from-app")
    assert connections.reach("home_assistant").secret == "from-docker"
    assert connections.summary("home_assistant").secret == "docker"


def test_the_own_certificate_authority_comes_from_its_docker_secret() -> None:
    connections = _connections({"connection_docs_ca": "PEM"})
    _edit(connections)("docs", url="https://docs.lan/", header="X-Api-Key")
    EditConnectionSecret(connections)("docs", secret="k")
    assert connections.reach("docs").ca_pem == "PEM"


def test_type_connection_asks_only_a_ready_connection() -> None:
    connections = _connections()
    outside = FakeOutside()
    check = CheckConnection(connections, outside)
    assert check("home_assistant").reachable is None
    assert outside.probes == []
    _edit(connections)("home_assistant", url="http://ha.lan/")
    assert check("home_assistant").reachable is None
    EditConnectionSecret(connections)("home_assistant", secret="tok")
    result = check("home_assistant")
    assert result.reachable
    assert result.status == 200
    (reach, path) = outside.probes[0]
    assert (reach.secret, path) == ("tok", "api/")
    with pytest.raises(DomainError):
        _connections().reach("home_assistant")


def test_del_connection_forgets_the_values_but_the_need_stays(
    events: pytest.LogCaptureFixture,
) -> None:
    connections = _connections()
    delete = DeleteConnection(connections)
    with pytest.raises(NotFoundError):
        delete("home_assistant")
    _edit(connections)("home_assistant", url="http://ha.lan/")
    assert not delete("home_assistant", dry_run=True).changed
    report = delete("home_assistant")
    assert report.changed
    assert not report.connection.set_up
    assert [r.msg for r in events.records if r.msg == Event.CONNECTION_DELETED]


# Webhooks


class Clock:
    """The time the use cases see; a test moves it."""

    def __init__(self) -> None:
        self.at = NOW

    def __call__(self) -> datetime:
        return self.at


def _webhooks(outside: FakeOutside | None = None, clock: Clock | None = None) -> Webhooks:
    offered = ("job_finished", "backup_failed")
    return Webhooks(FakeWebhooks(), outside or FakeOutside(), offered, clock or Clock())


def test_a_new_webhook_shows_its_secret_once() -> None:
    hooks = _webhooks()
    create = CreateWebhook(hooks, lambda n: b"\x01" * n)
    dry = create("n8n", url="https://n8n.lan/webhook/x", events="job_finished", dry_run=True)
    assert dry.secret is None
    assert hooks.store.get("n8n") is None
    report = create("n8n", url="https://n8n.lan/webhook/x", events="job_finished")
    assert report.secret is not None
    assert report.secret.startswith("whsec_")
    listing = ListWebhooks(hooks)()
    assert [w.name for w in listing.webhooks] == ["n8n"]
    assert listing.offer.events == ("job_finished", "backup_failed")
    assert "secret" not in json.dumps([w.name for w in listing.webhooks])
    with pytest.raises(DomainError):
        create("n8n", url="https://n8n.lan/webhook/x", events="job_finished")
    with pytest.raises(DomainError):
        create("Bad Name", url="https://n8n.lan/", events="job_finished")


def test_events_become_deliveries_for_the_webhooks_that_get_them() -> None:
    hooks = _webhooks()
    create = CreateWebhook(hooks, lambda n: b"\x02" * n)
    create("jobs", url="https://a.lan/", events="job_finished")
    create("all", url="https://b.lan/", events="job_finished,backup_failed")
    logged = [
        LoggedEvent("job_finished", NOW, {"job": 7}),
        LoggedEvent("backup_failed", NOW, {"backup": "x"}),
        LoggedEvent("schedule_failed", NOW, {}),
        LoggedEvent("webhook_failed", NOW, {}),
    ]
    queued = QueueEvents(hooks, lambda: list(logged))()
    assert queued == 3
    store = hooks.store
    assert sorted((d.webhook, d.event) for d in store.sent.values()) == [  # type: ignore[attr-defined]
        ("all", "backup_failed"),
        ("all", "job_finished"),
        ("jobs", "job_finished"),
    ]
    body = json.loads(next(iter(store.sent.values())).body)  # type: ignore[attr-defined]
    assert set(body) == {"type", "timestamp", "data"}


def test_a_delivery_is_signed_and_tried_after_the_plan(
    events: pytest.LogCaptureFixture,
) -> None:
    outside = FakeOutside(reachable=False)
    clock = Clock()
    hooks = _webhooks(outside, clock)
    report = CreateWebhook(hooks, lambda n: b"\x03" * n)(
        "n8n", url="https://n8n.lan/x", events="job_finished"
    )
    pending = [LoggedEvent("job_finished", NOW, {})]

    def take() -> list[LoggedEvent]:
        taken = list(pending)
        pending.clear()
        return taken

    deliver = DeliverWebhooks(hooks, QueueEvents(hooks, take), 7)
    assert deliver() == 0
    url, body, headers = outside.posts[0]
    assert url == "https://n8n.lan/x"
    assert headers["webhook-signature"] == signature(
        str(report.secret), headers["webhook-id"], int(headers["webhook-timestamp"]), body
    )
    (delivery,) = hooks.store.sent.values()  # type: ignore[attr-defined]
    assert delivery.state == "waiting"
    assert delivery.next_try == NOW + DELIVERY_PLAN[0]
    for _ in DELIVERY_PLAN:
        clock.at += timedelta(hours=11)
        deliver()
    (delivery,) = hooks.store.sent.values()  # type: ignore[attr-defined]
    assert delivery.state == "failed"
    assert delivery.attempts == len(DELIVERY_PLAN) + 1
    assert len({h["webhook-id"] for _u, _b, h in outside.posts}) == 1
    (failed,) = [r for r in events.records if r.msg == Event.WEBHOOK_FAILED]
    assert failed.levelno == logging.WARNING
    clock.at += timedelta(days=8)
    deliver()
    assert hooks.store.sent == {}  # type: ignore[attr-defined]


def test_run_webhook_sends_a_test_at_once_and_type_webhook_shows_it() -> None:
    hooks = _webhooks()
    CreateWebhook(hooks, lambda n: b"\x04" * n)(
        "n8n", url="https://n8n.lan/x", events="job_finished"
    )
    report = RunWebhook(hooks)("n8n")
    assert report.delivery is not None
    details = ShowWebhook(hooks)("n8n")
    (delivery,) = details.deliveries
    assert (delivery.event, delivery.state, delivery.status) == ("webhook_test", "delivered", 204)
    assert details.webhook.last_delivered == NOW
    with pytest.raises(NotFoundError):
        RunWebhook(hooks)("nope")


def test_the_worker_leaves_the_test_delivery_to_run_webhook() -> None:
    """A round of the worker while `run webhook` posts never sends the test a second time."""
    rounds: list[DeliverWebhooks] = []

    class Racing(FakeOutside):
        def post(self, url: str, body: bytes, headers: Mapping[str, str]) -> Probe:
            if rounds:
                rounds.pop()()  # the worker's round, between the store and the answer
            return super().post(url, body, headers)

    outside = Racing()
    hooks = _webhooks(outside)
    CreateWebhook(hooks, lambda n: b"\x05" * n)(
        "n8n", url="https://n8n.lan/x", events="job_finished"
    )
    rounds.append(DeliverWebhooks(hooks, QueueEvents(hooks, list), 7))
    RunWebhook(hooks)("n8n")
    assert len(outside.posts) == 1


def test_an_event_stays_in_the_spool_until_its_deliveries_are_stored(tmp_path: Path) -> None:
    """Stopped in between, the program reads it again: at least once, never lost."""

    class Breaking(FakeWebhooks):
        broken = True

        def add(self, delivery: Delivery) -> None:
            if self.broken:
                raise OSError
            super().add(delivery)

    files = ConfigFiles(tmp_path).below(spool.SPOOL)
    (tmp_path / spool.SPOOL).mkdir(parents=True)
    (tmp_path / spool.SPOOL / "1.json").write_text(
        json.dumps({"event": "job_finished", "at": 0, "fields": {"job": 1}}), encoding="utf-8"
    )
    store = Breaking()
    hooks = Webhooks(store, FakeOutside(), ("job_finished",), Clock())
    CreateWebhook(hooks, lambda n: b"\x06" * n)(
        "n8n", url="https://n8n.lan/x", events="job_finished"
    )
    queue = QueueEvents(hooks, lambda: spool.take(files), lambda done: spool.forget(files, done))
    with pytest.raises(OSError):
        queue()
    assert [p.name for p in (tmp_path / spool.SPOOL).glob("*.json")] == ["1.json"]
    store.broken = False
    assert queue() == 1
    assert list((tmp_path / spool.SPOOL).glob("*.json")) == []


def test_del_webhook_takes_its_deliveries() -> None:
    hooks = _webhooks()
    CreateWebhook(hooks, lambda n: b"\x05" * n)(
        "n8n", url="https://n8n.lan/x", events="job_finished"
    )
    RunWebhook(hooks)("n8n")
    assert not DeleteWebhook(hooks)("n8n", dry_run=True).changed
    assert DeleteWebhook(hooks)("n8n").changed
    assert hooks.store.sent == {}  # type: ignore[attr-defined]
    with pytest.raises(NotFoundError):
        DeleteWebhook(hooks)("n8n")


# Adapters without Django


def test_the_spool_keeps_only_offered_events(tmp_path: Path) -> None:
    files = ConfigFiles(tmp_path).below(spool.SPOOL)
    handler = spool.SpoolHandler(files, ["job_finished"])
    logger = logging.getLogger("test.spool")
    logger.addHandler(handler)
    logger.propagate = False
    logger.setLevel(logging.INFO)
    try:
        logger.info(Event.JOB_FINISHED, extra={"job": 3, "path": tmp_path})
        logger.info(Event.BACKUP_FAILED, extra={"backup": "x"})
        logger.info("plain text")
    finally:
        logger.removeHandler(handler)
    (tmp_path / spool.SPOOL / "0-broken.json").write_text("{", encoding="utf-8")
    taken = spool.take(files)
    assert [(e.event, e.fields["job"]) for e in taken] == [("job_finished", 3)]
    assert taken[0].fields["path"] == str(tmp_path)
    assert len(list((tmp_path / spool.SPOOL).glob("*.json"))) == 1  # until it is forgotten
    spool.forget(files, taken)
    assert list((tmp_path / spool.SPOOL).glob("*.json")) == []
    assert spool.take(ConfigFiles(tmp_path / "none")) == []


def test_a_sealed_secret_opens_only_for_its_owner_and_key(
    events: pytest.LogCaptureFixture,
) -> None:
    sealer = Sealer(lambda: b"k" * 50)
    sealed = sealer.seal("token", "connection:ha")
    assert b"token" not in sealed
    assert sealer.open(sealed, "connection:ha") == "token"
    assert sealer.open(sealed, "connection:other") is None
    assert Sealer(lambda: b"x" * 50).open(sealed, "connection:ha") is None
    assert [r for r in events.records if r.msg == Event.CONNECTION_SECRET_UNREADABLE]


def test_the_http_adapter_checks_addresses_and_never_raises() -> None:
    import httpx2  # noqa: PLC0415 - the transport of the test

    outside = HttpOutside(
        httpx2.MockTransport(lambda _r: httpx2.Response(401)), lambda _h, _p: ("10.0.0.2",)
    )
    assert outside.checked_address("http://ha.lan/") == "http://ha.lan/"
    for address in ["ftp://x/", "http://127.0.0.1/", "http://[::1]/", "http://169.254.169.254/"]:
        with pytest.raises(DomainError):
            outside.checked_address(address)
    reach = Reach("ha", "http://ha.lan/api/", "bearer", None, "tok", 30)
    probe = outside.probe(reach, "/states")
    assert (probe.reachable, probe.status, probe.error) == (False, 401, "outgoing_answer")
    sent = outside.post("http://ha.lan/hook", b"{}", {"webhook-id": "msg_1"})
    assert not sent.reachable
    unreachable = HttpOutside(
        httpx2.MockTransport(lambda r: (_ for _ in ()).throw(httpx2.ConnectError("x", request=r))),
        lambda _h, _p: ("10.0.0.2",),
    )
    away = unreachable.probe(reach, "")
    assert (away.reachable, away.status, away.error) == (False, None, "outgoing_unreachable")
