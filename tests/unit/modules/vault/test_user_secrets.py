"""The users' own secrets: rules, use cases and the vault a module opens, with the fake (SEC-05)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.kernel.errors import AppError, DomainError, InvocationError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.requester import TERMINAL, Requester
from app.modules.vault import (
    DeleteUserSecret,
    EditUserSecret,
    ListUserSecrets,
    OpenedSecret,
    SecretNeed,
    SecretState,
    SecretVault,
    UserSecretSummary,
    checked_secret_need,
)
from app.modules.vault.domain.user_secret import (
    LOGIN_MOST,
    SECRET_MOST,
    checked_login,
    checked_value,
)
from fakes.user_secrets import InMemoryUserSecrets

NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)
WEBMAIL = SecretNeed("webmail", login=True)
PHOTOS = SecretNeed("photos")
NEEDS = {need.name: need for need in (WEBMAIL, PHOTOS)}
ADA = Requester("ada", "read", frozenset())
ADMIN = Requester("root", "admin")


@pytest.fixture
def store() -> InMemoryUserSecrets:
    return InMemoryUserSecrets("ada", "bob", "root")


def _stored(store: InMemoryUserSecrets, user: str = "ada") -> None:
    store.save(user, "webmail", login=f"{user}@example.org", secret=f"{user}-secret", now=NOW)


# -- the rules ---------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["webmail", "a", "photo_service_2", "a" * 40])
def test_a_need_has_a_plain_name(name: str) -> None:
    assert checked_secret_need(name, login=True) == SecretNeed(name, login=True)


@pytest.mark.parametrize("name", ["", "Webmail", "2fa", "web-mail", "web:mail", "a" * 41])
def test_another_name_is_refused(name: str) -> None:
    with pytest.raises(DomainError) as refused:
        checked_secret_need(name, login=False)
    assert refused.value.message_key == "user_secret_need_invalid"
    assert refused.value.params == {"name": name}


@pytest.mark.parametrize("secret", [" with spaces ", "ünï\u00a0cödé", "x" * SECRET_MOST])
def test_a_secret_stays_as_it_was_entered(secret: str) -> None:
    assert checked_value("webmail", secret) == secret


@pytest.mark.parametrize("secret", ["", "   ", "two\nlines", "a\x00b", "x" * (SECRET_MOST + 1)])
def test_a_secret_that_is_none_is_refused_without_naming_it(secret: str) -> None:
    with pytest.raises(DomainError) as refused:
        checked_value("webmail", secret)
    assert refused.value.message_key == "user_secret_invalid"
    assert refused.value.params == {"name": "webmail", "most": SECRET_MOST}


def test_the_login_name_is_new_or_stays() -> None:
    assert checked_login(WEBMAIL, " ada ", None) == "ada"
    assert checked_login(WEBMAIL, "ada", "before") == "ada"
    assert checked_login(WEBMAIL, None, "before") == "before"
    assert checked_login(WEBMAIL, "x" * LOGIN_MOST, None) == "x" * LOGIN_MOST
    assert checked_login(PHOTOS, None, "before") is None


@pytest.mark.parametrize(
    ("need", "login", "key"),
    [
        (WEBMAIL, None, "user_secret_login_invalid"),
        (WEBMAIL, "  ", "user_secret_login_invalid"),
        (WEBMAIL, "a\tb", "user_secret_login_invalid"),
        (WEBMAIL, "x" * (LOGIN_MOST + 1), "user_secret_login_invalid"),
        (PHOTOS, "ada", "user_secret_login_unused"),
    ],
)
def test_a_login_name_that_does_not_fit_is_refused(
    need: SecretNeed, login: str | None, key: str
) -> None:
    with pytest.raises(DomainError) as refused:
        checked_login(need, login, None)
    assert refused.value.message_key == key
    assert refused.value.params["name"] == need.name


def test_an_opened_secret_never_shows_in_its_text() -> None:
    assert "s3cret" not in repr(OpenedSecret("ada", "s3cret"))


# -- dir user-secret ---------------------------------------------------------------------------


def test_a_user_sees_every_need_and_how_far_their_entry_is(store: InMemoryUserSecrets) -> None:
    _stored(store)
    _stored(store, "bob")
    store.save("ada", "retired", login=None, secret="old", now=NOW)
    listed = ListUserSecrets(NEEDS, store)(requester=ADA)
    assert listed.user == "ada"
    assert listed.next is None
    assert listed.secrets == (
        UserSecretSummary("photos", SecretState.MISSING, with_login=False),
        UserSecretSummary("retired", SecretState.UNUSED, with_login=False, changed=NOW),
        UserSecretSummary(
            "webmail", SecretState.STORED, with_login=True, login="ada@example.org", changed=NOW
        ),
    )


def test_an_entry_that_lost_its_key_asks_to_be_stored_again(store: InMemoryUserSecrets) -> None:
    _stored(store)
    store.unreadable.add(("ada", "webmail"))
    listed = ListUserSecrets(NEEDS, store)(requester=ADA)
    assert listed.secrets[-1].state is SecretState.UNREADABLE


def test_the_list_comes_in_pages(store: InMemoryUserSecrets) -> None:
    listing = ListUserSecrets(NEEDS, store)
    first = listing(requester=ADA, limit=1)
    assert [s.name for s in first.secrets] == ["photos"]
    assert first.next is not None
    second = listing(requester=ADA, limit=1, after=first.next)
    assert [s.name for s in second.secrets] == ["webmail"]
    assert second.next is None


def _calls(store: InMemoryUserSecrets, user: str | None, requester: Requester) -> list[AppError]:
    """What each command refuses with."""
    refusals = []
    for call in (
        lambda: ListUserSecrets(NEEDS, store)(user, requester=requester),
        lambda: EditUserSecret(NEEDS, store, lambda: NOW)(
            "photos", secret="x", user=user, requester=requester
        ),
        lambda: DeleteUserSecret(NEEDS, store)("webmail", user, requester=requester),
    ):
        with pytest.raises(AppError) as refused:
            call()
        refusals.append(refused.value)
    return refusals


def test_nobody_reaches_the_entries_of_another_user(store: InMemoryUserSecrets) -> None:
    _stored(store, "bob")
    before = dict(store.entries)
    for requester in (ADA, ADMIN):
        for refused in _calls(store, "bob", requester):
            assert isinstance(refused, NotAllowedError)
            assert refused.message_key == "user_secret_for_other"
    assert store.entries == before


def test_the_terminal_names_a_user_the_program_has(store: InMemoryUserSecrets) -> None:
    for refused, command in zip(
        _calls(store, None, TERMINAL),
        ("dir user-secret", "edit user-secret", "del user-secret"),
        strict=True,
    ):
        assert isinstance(refused, InvocationError)
        assert refused.message_key == "account_needed"
        assert str(refused.params["command"]).startswith(command)
    for refused in _calls(store, "eve", TERMINAL):
        assert isinstance(refused, NotFoundError)
        assert refused.params == {"user": "eve"}
    _stored(store)
    assert ListUserSecrets(NEEDS, store)("ada", requester=TERMINAL).user == "ada"
    assert ListUserSecrets(NEEDS, store)("ada", requester=ADA).user == "ada"


# -- edit and del user-secret ------------------------------------------------------------------


def test_a_user_stores_and_replaces_their_entry(
    store: InMemoryUserSecrets, events: pytest.LogCaptureFixture
) -> None:
    times = iter([NOW, NOW + timedelta(days=1)])
    edit = EditUserSecret(NEEDS, store, lambda: next(times))
    report = edit("webmail", secret="first-secret", login="ada", requester=ADA)
    assert (report.user, report.changed) == ("ada", True)
    assert report.secret == UserSecretSummary(
        "webmail", SecretState.STORED, with_login=True, login="ada", changed=NOW
    )
    edit("webmail", secret="second-secret", requester=ADA)
    assert store.open("ada", "webmail") == OpenedSecret("ada", "second-secret")
    logged = [vars(r) for r in events.records if r.msg == Event.USER_SECRET_CHANGED]
    assert [(r["user"], r["user_secret"], r["by"], r["action"]) for r in logged] == [
        ("ada", "webmail", "ada", "stored"),
        ("ada", "webmail", "ada", "replaced"),
    ]
    assert "first-secret" not in str(logged)


def test_the_terminal_stores_for_the_user_it_names(
    store: InMemoryUserSecrets, events: pytest.LogCaptureFixture
) -> None:
    EditUserSecret(NEEDS, store, lambda: NOW)("photos", secret="x", user="bob", requester=TERMINAL)
    assert store.open("bob", "photos") == OpenedSecret(None, "x")
    logged = [vars(r)["by"] for r in events.records if r.msg == Event.USER_SECRET_CHANGED]
    assert logged == ["terminal"]


def test_a_dry_run_checks_everything_and_stores_nothing(store: InMemoryUserSecrets) -> None:
    edit = EditUserSecret(NEEDS, store, lambda: NOW)
    report = edit("photos", secret="x", requester=ADA, dry_run=True)
    assert not report.changed
    assert report.secret.state is SecretState.STORED
    assert store.entries == {}
    with pytest.raises(DomainError):
        edit("photos", secret="", requester=ADA, dry_run=True)


def test_only_what_the_program_asks_for_is_stored(store: InMemoryUserSecrets) -> None:
    with pytest.raises(NotFoundError) as refused:
        EditUserSecret(NEEDS, store, lambda: NOW)("other", secret="x", requester=ADA)
    assert refused.value.message_key == "user_secret_unknown"
    assert refused.value.params == {"name": "other"}


def test_a_user_removes_their_entry_also_one_no_longer_used(
    store: InMemoryUserSecrets, events: pytest.LogCaptureFixture
) -> None:
    _stored(store)
    _stored(store, "bob")
    store.save("ada", "retired", login=None, secret="old", now=NOW)
    remove = DeleteUserSecret(NEEDS, store)
    planned = remove("webmail", requester=ADA, dry_run=True)
    assert (planned.changed, planned.secret.state) == (False, SecretState.STORED)
    assert ("ada", "webmail") in store.entries
    report = remove("webmail", requester=ADA)
    assert report.changed
    assert report.secret == UserSecretSummary("webmail", SecretState.MISSING, with_login=True)
    remove("retired", requester=ADA)
    assert list(store.entries) == [("bob", "webmail")]
    logged = [vars(r)["action"] for r in events.records if r.msg == Event.USER_SECRET_CHANGED]
    assert logged == ["removed", "removed"]
    with pytest.raises(NotFoundError) as refused:
        remove("webmail", requester=ADA)
    assert refused.value.message_key == "user_secret_not_stored"
    assert refused.value.params == {"name": "webmail", "user": "ada"}


# -- what a module of the program opens --------------------------------------------------------


def test_the_vault_opens_the_requesters_own_entry(store: InMemoryUserSecrets) -> None:
    _stored(store)
    _stored(store, "bob")
    vault = SecretVault(NEEDS, store)
    assert vault.open(ADA, "webmail") == OpenedSecret("ada@example.org", "ada-secret")


def test_without_a_usable_entry_the_user_learns_what_to_store(store: InMemoryUserSecrets) -> None:
    _stored(store, "bob")
    vault = SecretVault(NEEDS, store)
    for requester in (ADA, ADMIN):  # an administrator gets no other user's either
        with pytest.raises(DomainError) as refused:
            vault.open(requester, "webmail")
        assert refused.value.message_key == "user_secret_missing"
        assert refused.value.params == {"name": "webmail"}
    _stored(store)
    store.unreadable.add(("ada", "webmail"))
    with pytest.raises(DomainError) as lost:
        vault.open(ADA, "webmail")
    assert lost.value.message_key == "user_secret_missing"


def test_the_vault_opens_nothing_for_the_terminal_or_another_name(
    store: InMemoryUserSecrets,
) -> None:
    vault = SecretVault(NEEDS, store)
    with pytest.raises(InvocationError) as nobody:
        vault.open(TERMINAL, "webmail")
    assert nobody.value.message_key == "user_secret_needs_user"
    with pytest.raises(NotFoundError) as unknown:
        vault.open(ADA, "other")
    assert unknown.value.message_key == "user_secret_unknown"
