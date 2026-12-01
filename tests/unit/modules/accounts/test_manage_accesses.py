"""Managing the accesses from outside: the use cases against a fake store (UI-18, SEC-09)."""

import dataclasses
import logging
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.catalog.commands import COMMANDS
from app.catalog.model import Level
from app.catalog.rights import access_roles, grantable, granted, reachable_from_outside
from app.kernel.errors import DomainError, InvocationError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.requester import ADMIN, OPERATE, READ, TERMINAL, Requester
from app.modules.accounts.accesses import (
    CREATED_BY_COMMAND,
    Access,
    AccessKind,
    AccessRole,
    ConnectClient,
    CreateAccess,
    CreatedAccess,
    Door,
    ListAccesses,
    Refusal,
    RevokeAccess,
)
from app.modules.accounts.domain.access import (
    DEFAULT_DAYS,
    MAX_DAYS,
    checked_access_name,
    connection_name,
)
from conftest import logged
from fakes.accounts import InMemoryAccountStore

NOW = datetime(2026, 11, 14, 9, 0, tzinfo=UTC)
ANNA = Requester("anna", ADMIN, session="s-anna")
BEN = Requester("ben", OPERATE, frozenset(), session="s-ben")
_KEYS = sorted(c.key for c in grantable())
_ROLES = st.sampled_from((READ, OPERATE, ADMIN, "auditor", "backups"))
_RIGHTS = st.lists(st.sampled_from(_KEYS), unique=True, max_size=12)


class Accesses:
    """The accesses in memory, as the store keeps them (`AccessStore`)."""

    def __init__(self) -> None:
        self.rows: list[Access] = []
        self.revoked: list[str] = []
        self.clients: dict[tuple[str, str], Access] = {}

    def check(self, token: str, now: datetime, door: Door, base: str = "") -> Access | Refusal:
        raise NotImplementedError(token, now, door, base)  # the door's, not managing's

    def by_client(self, client_id: str) -> Access | None:
        raise NotImplementedError(client_id)

    def used(self, access: Access, at: datetime) -> bool:
        raise NotImplementedError(access, at)

    def find(self, user: str, name: str) -> Access | None:
        return next((a for a in self.rows if (a.user, a.name) == (user, name)), None)

    def accesses(self, user: str | None) -> tuple[Access, ...]:
        found = [a for a in self.rows if user is None or a.user == user]
        return tuple(sorted(found, key=lambda a: (a.user, a.name)))

    def revoke(self, access: Access) -> None:
        self.rows.remove(access)
        self.revoked.append(access.name)

    def connection(self, user: str, client_id: str) -> Access | None:
        return self.clients.get((user, client_id))

    def connect(
        self, *, user: str, client_id: str, role: str, expires: datetime | None, now: datetime
    ) -> tuple[Access, bool]:
        before = self.clients.get((user, client_id))
        name = before.name if before is not None else connection_name(client_id, set())
        made = Access(
            len(self.rows) + 1, name, user, AccessKind.CONNECTION, role, now, expires, None
        )
        if before is not None:
            self.rows.remove(before)
        self.rows.append(made)
        self.clients[user, client_id] = made
        return made, before is not None

    def forget_clients(self, before: datetime) -> int:
        raise NotImplementedError(before)  # the clean-up's, not managing's

    def forget_tokens(self, now: datetime) -> int:
        raise NotImplementedError(now)  # the clean-up's, not managing's

    def create(  # noqa: PLR0913 - as the port
        self,
        *,
        user: str,
        name: str,
        kind: AccessKind,
        role: str,
        expires: datetime | None,
        now: datetime,
    ) -> CreatedAccess:
        access = Access(len(self.rows) + 1, name, user, kind, role, now, expires, None)
        self.rows.append(access)
        if kind is AccessKind.TOKEN:
            return CreatedAccess(access, token="the-token")
        return CreatedAccess(access, client_id="the-client", secret="the-secret")


def _offer(user: str | None) -> tuple[AccessRole, ...]:
    """Ben (`operate`) may give `read` and `operate`; Anna and the terminal also `backups`."""
    given = [AccessRole(READ, admin_level=False), AccessRole(OPERATE, admin_level=False)]
    if user in {None, "anna"}:
        given.append(AccessRole("backups", admin_level=True))
    return tuple(given)


@pytest.fixture
def accounts() -> InMemoryAccountStore:
    store = InMemoryAccountStore()
    store.create("anna", "anna's long phrase", role=ADMIN)
    store.create("ben", "ben's long phrase", role=OPERATE)
    return store


@pytest.fixture
def store() -> Accesses:
    return Accesses()


@pytest.fixture(autouse=True)
def _events(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)


@pytest.fixture
def create(store: Accesses, accounts: InMemoryAccountStore) -> CreateAccess:
    return CreateAccess(store, accounts, _offer, lambda: NOW)


# Creating


def test_a_user_creates_a_token_of_their_own_shown_once_and_expiring_after_ninety_days(
    create: CreateAccess, caplog: pytest.LogCaptureFixture
) -> None:
    report = create("script", role=READ, requester=BEN)
    assert report.changed
    assert report.token == "the-token"
    assert (report.client_id, report.secret) == (None, None)
    assert (report.access.user, report.access.kind) == ("ben", AccessKind.TOKEN)
    assert report.access.expires == NOW + timedelta(days=DEFAULT_DAYS)
    fields = logged(caplog, Event.ACCESS_CREATED)
    assert fields == {"user": "ben", "access": "script", "kind": "token", "role": READ, "by": "ben"}
    assert "the-token" not in caplog.text


def test_a_client_gets_its_id_and_secret_once(create: CreateAccess) -> None:
    report = create("n8n", role=OPERATE, kind="client", days=365, requester=BEN)
    assert (report.client_id, report.secret, report.token) == ("the-client", "the-secret", None)
    assert report.access.expires == NOW + timedelta(days=365)


def test_never_is_allowed_and_days_with_never_is_a_wrong_call(create: CreateAccess) -> None:
    assert create("home", role=READ, never=True, requester=BEN).access.expires is None
    with pytest.raises(InvocationError) as raised:
        create("other", role=READ, days=30, never=True, requester=BEN)
    assert raised.value.message_key == "access_expiry_twice"


@pytest.mark.parametrize("days", [0, MAX_DAYS + 1])
def test_the_days_lie_between_one_and_ten_years(create: CreateAccess, days: int) -> None:
    with pytest.raises(DomainError) as raised:
        create("script", role=READ, days=days, requester=BEN)
    assert raised.value.message_key == "access_days_invalid"


def test_a_dry_run_shows_the_access_without_creating_it_or_any_token(
    create: CreateAccess, store: Accesses
) -> None:
    report = create("script", role=READ, requester=BEN, dry_run=True)
    assert not report.changed
    assert report.token is None
    assert store.rows == []


@pytest.mark.parametrize("role", [ADMIN, "backups", "nobody"])
def test_a_role_beyond_the_user_s_own_or_admin_is_refused(create: CreateAccess, role: str) -> None:
    with pytest.raises(DomainError) as raised:
        create("script", role=role, requester=BEN)
    assert raised.value.message_key == "access_role_not_allowed"
    assert raised.value.params["roles"] == "read, operate"


def test_a_name_is_unique_per_user(create: CreateAccess) -> None:
    create("script", role=READ, requester=BEN)
    with pytest.raises(DomainError) as raised:
        create("script", role=READ, requester=BEN)
    assert raised.value.message_key == "access_exists"
    assert create("script", role=READ, requester=ANNA).changed  # another user's


@pytest.mark.parametrize("name", ["", "Script", "1st", "a b", "x" * 41, "skript-ä"])
def test_a_name_follows_the_pattern_of_role_names(name: str) -> None:
    with pytest.raises(DomainError):
        checked_access_name(name)


def test_nobody_creates_an_access_for_another_user_administrators_neither(
    create: CreateAccess,
) -> None:
    with pytest.raises(NotAllowedError) as raised:
        create("script", role=READ, user="ben", requester=ANNA)
    assert raised.value.message_key == "access_for_other"


def test_the_terminal_creates_one_only_for_a_user_it_names(
    create: CreateAccess, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(InvocationError):
        create("script", role=READ, requester=TERMINAL)
    with pytest.raises(NotFoundError):
        create("script", role=READ, user="cleo", requester=TERMINAL)
    report = create("script", role=READ, user="ben", requester=TERMINAL)
    assert report.access.user == "ben"
    assert logged(caplog, Event.ACCESS_CREATED)["by"] == "terminal"


def test_the_terminal_gives_only_a_role_within_the_named_user_s(create: CreateAccess) -> None:
    with pytest.raises(DomainError):
        create("script", role="backups", user="ben", requester=TERMINAL)


# Listing


def test_a_user_lists_their_own_and_an_administrator_every_user_s(
    create: CreateAccess, store: Accesses
) -> None:
    create("b-script", role=READ, requester=BEN)
    create("a-script", role=READ, requester=ANNA)
    listing = ListAccesses(store, _offer, lambda: NOW)
    assert [a.name for a in listing(requester=BEN).accesses] == ["b-script"]
    assert [(a.user, a.name) for a in listing(requester=ANNA).accesses] == [
        ("anna", "a-script"),
        ("ben", "b-script"),
    ]
    assert [a.name for a in listing("ben", requester=ANNA).accesses] == ["b-script"]
    with pytest.raises(NotAllowedError):
        listing("anna", requester=BEN)


def test_the_list_offers_the_roles_a_new_access_may_have(store: Accesses) -> None:
    listing = ListAccesses(store, _offer, lambda: NOW)
    assert [r.name for r in listing(requester=BEN).offer.roles] == [READ, OPERATE]
    assert listing(requester=ANNA).offer.roles[-1] == AccessRole("backups", admin_level=True)
    assert listing(requester=BEN).offer.days == DEFAULT_DAYS


def test_an_expired_access_stays_listed_and_is_marked(
    create: CreateAccess, store: Accesses
) -> None:
    create("script", role=READ, days=1, requester=BEN)
    later = ListAccesses(store, _offer, lambda: NOW + timedelta(days=2))
    (shown,) = later(requester=BEN).accesses
    assert shown.expired


def test_the_list_is_paged_by_user_and_name(create: CreateAccess, store: Accesses) -> None:
    for name in ("c", "a", "b"):
        create(name, role=READ, requester=BEN)
    listing = ListAccesses(store, _offer, lambda: NOW)
    first = listing(requester=BEN, limit=2)
    assert [a.name for a in first.accesses] == ["a", "b"]
    assert first.next is not None
    assert [a.name for a in listing(requester=BEN, after=first.next).accesses] == ["c"]


# Revoking


def test_a_user_revokes_their_own(
    create: CreateAccess, store: Accesses, caplog: pytest.LogCaptureFixture
) -> None:
    create("script", role=READ, requester=BEN)
    revoke = RevokeAccess(store, lambda: NOW)
    assert not revoke("script", requester=BEN, dry_run=True).changed
    assert store.revoked == []
    assert revoke("script", requester=BEN).changed
    assert store.revoked == ["script"]
    fields = logged(caplog, Event.ACCESS_REVOKED)
    assert (fields["user"], fields["reason"], fields["by"]) == ("ben", "revoked", "ben")


def test_an_administrator_and_the_terminal_revoke_another_user_s(
    create: CreateAccess, store: Accesses
) -> None:
    create("one", role=READ, requester=BEN)
    create("two", role=READ, requester=BEN)
    revoke = RevokeAccess(store, lambda: NOW)
    with pytest.raises(NotAllowedError):
        revoke("one", user="ben", requester=Requester("cleo", OPERATE, frozenset()))
    assert revoke("one", user="ben", requester=ANNA).changed
    with pytest.raises(InvocationError):
        revoke("two", requester=TERMINAL)
    assert revoke("two", user="ben", requester=TERMINAL).changed


def test_revoking_an_unknown_access_says_so(store: Accesses) -> None:
    with pytest.raises(NotFoundError) as raised:
        RevokeAccess(store, lambda: NOW)("gone", requester=BEN)
    assert raised.value.message_key == "access_unknown"


# The catalog and the roles


def test_managing_accesses_is_never_open_from_outside() -> None:
    managing = [c for c in COMMANDS if c.object == "access"]
    assert {c.key for c in managing} == {"dir_access", "export_access", "new_access", "del_access"}
    assert all(c.inside_only and not reachable_from_outside(c) for c in managing)
    assert all(c.reauthenticate for c in managing if c.verb in {"new", "del"})


@given(_ROLES, _RIGHTS, st.lists(st.tuples(_ROLES, _RIGHTS), max_size=6, unique_by=lambda r: r[0]))
def test_an_offered_role_never_grants_more_than_the_user_s_and_is_never_admin(
    user_role: str, user_rights: list[str], roles: list[tuple[str, list[str]]]
) -> None:
    by_user = granted(user_role, user_rights)
    levels = {c.key: c.level for c in COMMANDS}
    named = dict(roles)
    for name, admin_level in access_roles(user_role, user_rights, roles):
        assert name != ADMIN
        grants = granted(name, named[name]) or frozenset()
        assert by_user is None or grants <= by_user
        assert admin_level == any(levels[key] is Level.ADMIN for key in grants)


def test_an_administrator_may_give_every_role_but_admin() -> None:
    roles = [(READ, ()), (OPERATE, ()), (ADMIN, ()), ("backups", ("dir_backup",))]
    offered = access_roles(ADMIN, (), roles)
    assert offered == ((READ, False), (OPERATE, False), ("backups", True))
    assert access_roles(None, (), roles) == offered  # the terminal, before it names the user
    assert access_roles(READ, (), roles) == ((READ, False),)


def test_an_access_summary_never_holds_a_secret() -> None:
    from app.modules.accounts.accesses import AccessSummary  # noqa: PLC0415 - the one type

    fields = {f.name for f in dataclasses.fields(AccessSummary)}
    assert not fields & {"token", "secret", "client_id"}


# Connecting an MCP client on the consent page


@pytest.fixture
def connect(store: Accesses) -> ConnectClient:
    return ConnectClient(store, _offer, lambda: NOW)


def test_allowing_a_client_creates_a_connection_with_the_chosen_role(
    connect: ConnectClient, store: Accesses, caplog: pytest.LogCaptureFixture
) -> None:
    """MCP-05, UI-18: the consent creates an MCP connection, 90 days unless chosen otherwise."""
    made = connect.allow("Claude Code", role=READ, requester=BEN)
    assert (made.kind, made.user, made.role) == (AccessKind.CONNECTION, "ben", READ)
    assert made.expires == NOW + timedelta(days=DEFAULT_DAYS)
    assert store.connection("ben", "Claude Code") == made
    event = logged(caplog, Event.ACCESS_CREATED)
    assert (event["reason"], event["replaced"], event["kind"]) == ("consent", False, "connection")
    assert event["by"] == "ben"


def test_allowing_the_same_client_again_replaces_its_connection(
    connect: ConnectClient, store: Accesses, caplog: pytest.LogCaptureFixture
) -> None:
    first = connect.allow("Claude Code", role=OPERATE, requester=BEN)
    again = connect.allow("Claude Code", role=READ, never=True, requester=BEN)
    assert again.name == first.name
    assert (again.role, again.expires) == (READ, None)
    assert [a.name for a in store.rows] == [first.name]
    created = [r for r in caplog.records if r.msg is Event.ACCESS_CREATED]
    assert [getattr(r, "replaced", None) for r in created] == [False, True]


@pytest.mark.parametrize("role", [ADMIN, "backups", "nonsense"])
def test_a_connection_gets_no_role_beyond_the_user_s_and_never_admin(
    connect: ConnectClient, store: Accesses, role: str
) -> None:
    with pytest.raises(DomainError) as refused:
        connect.allow("Claude Code", role=role, requester=BEN)
    assert refused.value.message_key == "access_role_not_allowed"
    assert store.rows == []
    assert [r.name for r in connect.roles("ben")] == [READ, OPERATE]


def test_a_connection_expires_after_the_chosen_days_or_never(connect: ConnectClient) -> None:
    assert connect.allow("a", role=READ, days=30, requester=BEN).expires == NOW + timedelta(30)
    assert connect.allow("b", role=READ, never=True, requester=BEN).expires is None
    with pytest.raises(InvocationError):
        connect.allow("c", role=READ, days=30, never=True, requester=BEN)


def test_new_access_never_creates_a_connection() -> None:
    """A connection comes only from a user's consent (UI-03)."""
    assert AccessKind.CONNECTION not in CREATED_BY_COMMAND
    new = next(c for c in COMMANDS if c.key == "new_access")
    kind = next(a for a in new.arguments if a.name == "kind")
    assert tuple(kind.choices or ()) == ("token", "client")


@pytest.mark.parametrize(
    ("client", "taken", "name"),
    [
        ("Claude Code", set(), "claude-code"),
        ("Claude Code", {"claude-code"}, "claude-code-2"),
        ("Claude Code", {"claude-code", "claude-code-2"}, "claude-code-3"),
        ("n8n AI agent", set(), "n8n-ai-agent"),
        ("123 Ärger!", set(), "rger"),
        ("", set(), "mcp-client"),
        ("2026", set(), "mcp-client"),
    ],
)
def test_a_connection_is_named_after_its_client(client: str, taken: set[str], name: str) -> None:
    assert connection_name(client, taken) == name


@given(st.text(max_size=300), st.sets(st.text(max_size=45), max_size=5))
def test_a_connection_s_name_is_always_a_valid_access_name(client: str, taken: set[str]) -> None:
    name = connection_name(client, taken)
    assert checked_access_name(name) == name
    assert name not in taken
