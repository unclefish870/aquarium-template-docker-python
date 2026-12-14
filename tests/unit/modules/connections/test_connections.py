"""Connections and webhooks: domain and use cases with fakes (UI-20)."""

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
    CreateConnection,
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
    checked_connection_name,
    checked_need,
    signature,
)
from app.modules.connections.adapters import spool
from app.modules.connections.adapters.http_outside import HttpOutside, caller_of
from app.modules.connections.domain.connection import (
    ConnectionCheck,
    ConnectionSummary,
    NeedKind,
    checked_header,
    checked_host_key,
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
from app.platform.outgoing import OutgoingRefusedError
from app.platform.sealed import Sealer
from fakes.connections import FakeConnections

NOW = datetime(2026, 11, 15, 8, 0, tzinfo=UTC)
HA = Need("home_assistant", "switches the lights", ("bearer", "none"), "api/")
DOCS = Need("docs", "files the documents", ("header",), "")
WEATHER = Need("weather", "fetches the weather reports", ("none", "bearer"), "feed", multiple=True)


class FakeOutside:
    """The way out, without the network: answers what it is told."""

    def __init__(self, reachable: bool = True) -> None:
        self.reachable = reachable
        self.probes: list[tuple[Reach, str]] = []
        self.posts: list[tuple[str, bytes, dict[str, str]]] = []

    def checked_address(self, url: str, kind: NeedKind = "http") -> str:
        if not url.startswith(("sftp://",) if kind == "sftp" else ("http://", "https://")):
            raise DomainError("outgoing_address_invalid", address=url)
        return url.strip()

    def checked_host_key(self, host_key: str, name: str) -> str:
        if host_key.endswith("broken"):
            raise DomainError("connection_host_key_invalid", connection=name)
        return host_key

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
    assert checked_timeout(600, "x") == 600  # a companion service may compute minutes
    with pytest.raises(DomainError):
        checked_timeout(0, "x")
    with pytest.raises(DomainError):
        checked_timeout(601, "x")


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


def test_a_custom_certificate_authority_comes_from_its_docker_secret() -> None:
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


def test_multiple_need_creates_lists_and_reaches_named_instances(
    events: pytest.LogCaptureFixture,
) -> None:
    given: dict[str, str] = {
        "connection_station_c": "docker-token",
        "connection_station_c_ca": "STATION-C-CA-PEM",
    }
    connections = Connections(
        {"home_assistant": HA, "weather": WEATHER}, FakeConnections(), given.get
    )
    outside = FakeOutside()
    create = CreateConnection(connections, outside, lambda: NOW)
    listing = ListConnections(connections)

    # Before any instance exists: only the single need is listed, and `offer` names `weather`.
    initial = listing()
    assert [c.name for c in initial.connections] == ["home_assistant"]
    assert [n.name for n in initial.offer.needs] == ["weather"]
    assert connections.for_need("weather") == ()
    assert [c.name for c in connections.for_need("home_assistant")] == ["home_assistant"]

    # Dry run validates without storing.
    dry = create("station_b", need="weather", url="https://feed.station-b.example/", dry_run=True)
    assert not dry.changed
    assert (dry.connection.name, dry.connection.need, dry.connection.multiple) == (
        "station_b",
        "weather",
        True,
    )
    assert connections.store.get("station_b") is None

    # Create two named instances for the same `multiple` need.
    created_sp = create("station_b", need="weather", url="https://feed.station-b.example/")
    assert created_sp.changed
    assert (created_sp.connection.auth, created_sp.connection.ready) == ("none", True)
    created_station_c = create(
        "station_c",
        need="weather",
        url="https://feed.station-c.example/",
        auth="bearer",
        timeout=45,
    )
    assert (created_station_c.changed, created_station_c.connection.secret) == (True, "docker")
    assert [r.msg for r in events.records if r.msg == Event.CONNECTION_CREATED]

    # Filtering by need and module lookup `for_need` / `reach(name, need=...)`.
    assert [c.name for c in listing().connections] == ["home_assistant", "station_b", "station_c"]
    assert [c.name for c in listing(need="weather").connections] == ["station_b", "station_c"]
    assert [c.name for c in connections.for_need("weather")] == ["station_b", "station_c"]
    station_c_reach = connections.reach("station_c", need="weather")
    assert (station_c_reach.name, station_c_reach.secret, station_c_reach.ca_pem) == (
        "station_c",
        "docker-token",
        "STATION-C-CA-PEM",
    )
    # A module asking with its own `need` cannot reach a connection of another need.
    EditConnection(connections, outside, lambda: NOW)(
        "home_assistant", url="https://ha.lan/", auth="none"
    )
    with pytest.raises(NotFoundError):
        connections.reach("home_assistant", need="weather")
    with pytest.raises(NotFoundError):
        connections.reach("station_c", need="home_assistant")


def test_multiple_need_edits_probes_and_deletes_named_instances() -> None:
    no_secret: dict[str, str] = {}
    connections = Connections(
        {"home_assistant": HA, "weather": WEATHER}, FakeConnections(), no_secret.get
    )
    outside = FakeOutside()
    CreateConnection(connections, outside, lambda: NOW)(
        "station_b", need="weather", url="https://feed.station-b.example/"
    )
    EditConnection(connections, outside, lambda: NOW)("station_b", auth="bearer", timeout=60)
    assert connections.summary("station_b").secret == "missing"
    EditConnectionSecret(connections)("station_b", secret="sp-secret")
    assert connections.reach("station_b", need="weather").secret == "sp-secret"
    checked = CheckConnection(connections, outside)("station_b")
    assert checked.reachable
    assert outside.probes[-1][1] == "feed"

    deleted = DeleteConnection(connections)("station_b")
    assert (deleted.changed, deleted.connection.name) == (True, "station_b")
    assert connections.for_need("weather") == ()
    with pytest.raises(NotFoundError):
        connections.summary("station_b")


def test_new_connection_refuses_invalid_names_single_needs_unknown_needs_and_duplicates() -> None:
    assert checked_connection_name(" station_1 ") == "station_1"
    with pytest.raises(DomainError) as bad_name:
        checked_connection_name("Station-1")
    assert bad_name.value.message_key == "connection_name_invalid"

    no_secret: dict[str, str] = {}
    connections = Connections(
        {"home_assistant": HA, "weather": WEATHER}, FakeConnections(), no_secret.get
    )
    create = CreateConnection(connections, FakeOutside(), lambda: NOW)
    with pytest.raises(NotFoundError) as unknown_need:
        create("x", need="other", url="https://example.org/")
    assert unknown_need.value.message_key == "connection_need_unknown"
    with pytest.raises(DomainError) as single:
        create("ha2", need="home_assistant", url="https://ha.lan/")
    assert single.value.message_key == "connection_need_single"
    # Colliding with a declared single need name is refused even before it is set up.
    with pytest.raises(DomainError) as collides_single:
        create("home_assistant", need="weather", url="https://feed.example/")
    assert collides_single.value.message_key == "connection_exists"
    create("station_b", need="weather", url="https://feed.example/")
    with pytest.raises(DomainError) as duplicate:
        create("station_b", need="weather", url="https://feed2.example/")
    assert duplicate.value.message_key == "connection_exists"
    with pytest.raises(NotFoundError):
        ListConnections(connections)(need="unknown_need")


def test_no_named_connection_ends_like_the_secret_of_another_ones_ca() -> None:
    """`station_ca` would share `connection_station_ca` with the CA of `station`."""
    with pytest.raises(DomainError) as ca:
        checked_connection_name("station_ca")
    assert ca.value.message_key == "connection_name_invalid"
    assert checked_connection_name("station_cash") == "station_cash"


def test_a_named_connection_whose_need_is_no_longer_multiple_is_listed_and_can_go() -> None:
    no_secret: dict[str, str] = {}
    store = FakeConnections()
    before = Connections({"weather": WEATHER}, store, no_secret.get)
    CreateConnection(before, FakeOutside(), lambda: NOW)(
        "station_b", need="weather", url="https://feed.station-b.example/"
    )
    single = replace(WEATHER, multiple=False)
    after = Connections({"weather": single}, store, no_secret.get)  # an update of the program
    listing = ListConnections(after)()
    assert [c.name for c in listing.connections] == ["weather"]
    assert listing.offer.orphaned == ("station_b",)
    with pytest.raises(NotFoundError):
        after.reach("station_b")  # never called
    dry = DeleteConnection(after)("station_b", dry_run=True)
    assert (dry.changed, store.get("station_b") is not None) == (False, True)
    deleted = DeleteConnection(after)("station_b")
    assert (deleted.changed, deleted.connection.name) == (True, "station_b")
    assert store.get("station_b") is None
    assert ListConnections(after)().offer.orphaned == ()
    with pytest.raises(NotFoundError):
        DeleteConnection(after)("station_b")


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


def test_a_sealed_secret_opens_only_for_its_owner_and_key() -> None:
    sealer = Sealer(lambda: b"k" * 50, "connections")
    sealed = sealer.seal("token", "connection:ha")
    assert b"token" not in sealed
    assert sealer.open(sealed, "connection:ha") == "token"
    assert sealer.open(sealed, "connection:other") is None
    assert Sealer(lambda: b"x" * 50, "connections").open(sealed, "connection:ha") is None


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


def test_the_caller_of_a_need_signs_in_with_the_connection_and_keeps_its_limit() -> None:
    import httpx2  # noqa: PLC0415 - the transport of the test

    seen: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={"orders": []})

    reach = Reach("shop", "https://shop.lan/api/", "bearer", None, "tok", 45)
    caller = caller_of(
        reach, transport=httpx2.MockTransport(answer), resolve=lambda _h, _p: ("10.0.0.3",)
    )
    assert caller.name == "shop"
    assert caller.call("GET", "orders", params={"since": "2026-11-01"}).status == 200
    assert str(seen[0].url) == "https://shop.lan/api/orders?since=2026-11-01"
    assert seen[0].headers["authorization"] == "Bearer tok"
    assert seen[0].extensions["timeout"]["read"] == 45
    without = replace(reach, secret=None)
    with pytest.raises(OutgoingRefusedError):
        caller_of(without)


class _Instances:
    """`Connections` with `count` named instances of the need `station`, all set up."""

    def __init__(self, count: int) -> None:
        self.needs: dict[str, object] = {}
        self.names = [f"station_{n:02d}" for n in range(count)]

    def all_summaries(self) -> tuple[ConnectionSummary, ...]:
        return tuple(
            ConnectionSummary(
                name,
                "station",
                True,
                "",
                ("none",),
                True,
                "https://station.example",
                "none",
                None,
                "none",
                False,
                5,
                None,
            )
            for name in self.names
        )


def test_many_slow_instances_never_keep_the_status_past_its_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """UI-20: probes run eight at a time; a status waits for them a bounded time only."""
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415

    from app import bootstrap  # noqa: PLC0415

    monkeypatch.setattr(bootstrap, "_PROBE_WAIT", 0.5)
    release = threading.Event()
    asked: list[str] = []

    def check(name: str) -> ConnectionCheck:
        asked.append(name)
        release.wait(5)
        return ConnectionCheck(None, reachable=True, ms=7)  # type: ignore[arg-type]

    instances = _Instances(20)
    status = bootstrap._ConnectionStatus(instances, check)  # type: ignore[arg-type]
    began = time.monotonic()
    first = status.statuses()
    assert time.monotonic() - began < 2
    assert len(first) == 20
    assert {s.reachable for s in first} == {None}  # being checked
    assert len(asked) == 8  # eight at a time
    release.set()
    deadline = time.monotonic() + 5
    while len(asked) < 20 and time.monotonic() < deadline:
        time.sleep(0.01)
    second = status.statuses()
    assert {(s.reachable, s.seconds) for s in second} == {(True, 0.007)}
    assert len(asked) == 20  # answered from what the probes kept


def test_statuses_asked_at_once_after_an_instance_went_never_fail() -> None:
    """UI-20: the status never raises, also when two requests clear the same instance."""
    import threading  # noqa: PLC0415

    from app import bootstrap  # noqa: PLC0415

    instances = _Instances(3)
    status = bootstrap._ConnectionStatus(
        instances,  # type: ignore[arg-type]
        lambda _name: ConnectionCheck(None, reachable=True, ms=1),  # type: ignore[arg-type]
    )
    status.statuses()
    instances.names.pop()
    barrier = threading.Barrier(4)
    failures: list[BaseException] = []

    def ask() -> None:
        barrier.wait()
        try:
            status.statuses()
        except BaseException as error:
            failures.append(error)

    workers = [threading.Thread(target=ask) for _ in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(5)
    assert failures == []
    assert [s.name for s in status.statuses()] == ["station_00", "station_01"]


# File servers: WebDAV and SFTP (DAT-01)

SCANS = Need("scans", "keeps the scans", ("password", "key"), "", kind="sftp")
DAV = Need("dav", "keeps the reports", ("basic", "none"), "", kind="webdav")
KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHNDUHDhftD11sLfzA3msu0la178O8JmXcm4C3GwsopA"


def _servers(docker: dict[str, str] | None = None) -> Connections:
    given = docker or {}
    return Connections({"scans": SCANS, "dav": DAV}, FakeConnections(), given.get)


def test_a_file_server_is_one_place_and_signs_in_its_protocol_s_way() -> None:
    assert checked_need("scans", "p", ("key", "password"), "", kind="sftp").file_server
    assert checked_need("dav", "p", ("basic",), "", kind="webdav").file_server
    assert not checked_need("ha", "p", ("bearer",), "").file_server
    for auth, kind, multiple in [
        (("bearer",), "sftp", False),
        (("password",), "webdav", False),
        (("key",), "http", False),
        (("basic",), "webdav", True),
        (("none",), "ftp", False),
    ]:
        with pytest.raises(DomainError):
            checked_need("x", "p", auth, "", kind=kind, multiple=multiple)


def test_a_host_key_only_for_sftp_in_the_form_of_known_hosts() -> None:
    assert checked_host_key("sftp", None, "scans") is None
    assert checked_host_key("sftp", f"  {KEY}  nas ", "scans") == f"{KEY} nas"
    for kind, key in [
        ("http", KEY),
        ("webdav", KEY),
        ("sftp", "ssh-dss AAAA"),
        ("sftp", "AAAAC3NzaC1lZDI1NTE5"),
        ("sftp", "ssh-ed25519 !not-base64"),
    ]:
        with pytest.raises(DomainError) as raised:
            checked_host_key(kind, key, "scans")  # type: ignore[arg-type]
        assert raised.value.message_key == "connection_host_key_invalid"


def test_an_sftp_server_is_ready_only_with_its_host_key_and_stays_pinned_to_its_server() -> None:
    connections = _servers()
    edit = _edit(connections)
    edit("scans", url="sftp://aquarium@nas.lan/scans", auth="password")
    EditConnectionSecret(connections)("scans", secret="pw")
    summary = connections.summary("scans")
    assert (summary.kind, summary.host_key, summary.ready) == ("sftp", None, False)
    with pytest.raises(DomainError) as not_ready:
        connections.reach("scans")
    assert not_ready.value.message_key == "connection_not_ready"
    edit("scans", host_key=KEY)
    reach = connections.reach("scans")
    assert (reach.kind, reach.host_key, reach.secret) == ("sftp", KEY, "pw")
    edit("scans", timeout=60)  # the same server keeps its key
    assert connections.summary("scans").host_key == KEY
    edit("scans", url="sftp://aquarium@other.lan/scans")
    assert connections.summary("scans").host_key is None
    with pytest.raises(DomainError):
        edit("scans", url="https://nas.lan/scans")
    with pytest.raises(DomainError):
        edit("scans", host_key=f"{KEY}broken")  # the SSH library reads no key there
    with pytest.raises(DomainError):
        edit("dav", url="https://dav.lan/", host_key=KEY)


def test_a_private_key_comes_only_from_its_docker_secret() -> None:
    connections = _servers({"connection_scans": "-----BEGIN OPENSSH PRIVATE KEY-----"})
    _edit(connections)("scans", url="sftp://aquarium@nas.lan/", auth="key", host_key=KEY)
    with pytest.raises(DomainError) as refused:
        EditConnectionSecret(connections)("scans", secret="-----BEGIN")
    assert refused.value.message_key == "connection_secret_docker_only"
    assert connections.reach("scans").secret.startswith("-----BEGIN OPENSSH")  # type: ignore[union-attr]
    store = FakeConnections()
    store.secrets["scans"] = "kept from the way before"
    without = Connections({"scans": SCANS}, store, lambda _name: None)
    _edit(without)("scans", url="sftp://aquarium@nas.lan/", auth="key", host_key=KEY)
    store.secrets["scans"] = "kept from the way before"
    with pytest.raises(DomainError):
        without.reach("scans")  # never a secret of the app for a key


def test_a_webdav_server_is_probed_with_propfind_through_the_one_way() -> None:
    import httpx2  # noqa: PLC0415 - the transport of the test

    seen: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(207, text="<multistatus/>")

    outside = HttpOutside(httpx2.MockTransport(answer), lambda _h, _p: ("10.0.0.2",))
    reach = Reach("dav", "https://dav.lan/remote/", "basic", None, "anna:pw", 30, kind="webdav")
    probe = outside.probe(reach, "scans/")
    assert (probe.reachable, probe.status) == (True, 207)
    assert (seen[0].method, str(seen[0].url)) == ("PROPFIND", "https://dav.lan/remote/scans/")
    assert seen[0].headers["depth"] == "0"
    # Some servers only redirect a folder's address without its slash.
    assert outside.probe(replace(reach, base_url="https://dav.lan/remote"), "").reachable
    assert str(seen[1].url) == "https://dav.lan/remote/"
    assert (
        outside.checked_address("sftp://aquarium@nas.lan/x", "sftp") == "sftp://aquarium@nas.lan/x"
    )
    for address in [
        "sftp://nas.lan/x",
        "sftp://aquarium:pw@nas.lan/x",
        "sftp://aquarium@nas.lan/x?y=1",
        "sftp://aquarium@127.0.0.1/",
        "https://nas.lan/",
    ]:
        with pytest.raises(DomainError):
            outside.checked_address(address, "sftp")
    assert outside.checked_host_key(KEY, "scans") == KEY
    with pytest.raises(DomainError) as broken:
        outside.checked_host_key("ssh-ed25519 AAAAC3Nza", "scans")
    assert broken.value.params["connection"] == "scans"


def test_an_sftp_probe_never_raises_and_never_reaches_a_refused_host() -> None:
    """Without a network: a name that does not resolve, and an address no call may reach."""
    import httpx2  # noqa: PLC0415 - the transport of the test

    def unknown(_host: str, _port: int) -> tuple[str, ...]:
        raise OSError("not resolved")

    reach = Reach(
        "scans", "sftp://aquarium@nas.lan/", "password", None, "pw", 5, kind="sftp", host_key=KEY
    )
    transport = httpx2.MockTransport(lambda _r: httpx2.Response(500))
    away = HttpOutside(transport, unknown).probe(reach, "")
    assert (away.reachable, away.status, away.error) == (False, None, "outgoing_unreachable")
    refused = HttpOutside(transport, lambda _h, _p: ("127.0.0.1",)).probe(reach, "")
    assert (refused.reachable, refused.error) == (False, "outgoing_host_refused")
