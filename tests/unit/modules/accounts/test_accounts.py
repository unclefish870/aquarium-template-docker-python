"""The user commands' use cases against the fake store (SEC-09)."""

import pytest

from app.kernel.errors import DomainError, InvocationError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.requester import TERMINAL, Requester
from app.modules.accounts import (
    ChangePassword,
    CreateAccount,
    DeleteAccount,
    EditPreferences,
    ListAccounts,
    Preferences,
    Theme,
)
from app.modules.accounts.domain.account import checked_name
from conftest import logged
from fakes.accounts import InMemoryAccountStore

ANNA = Requester("anna", admin=True, session="s-anna")
BEN = Requester("ben", admin=False, session="s-ben")


@pytest.fixture
def store() -> InMemoryAccountStore:
    store = InMemoryAccountStore()
    store.create("anna", "anna's long phrase", admin=True)
    store.create("ben", "ben's long phrase", admin=False)
    return store


def test_accounts_are_listed_by_name(store: InMemoryAccountStore) -> None:
    accounts = ListAccounts(store)().accounts
    assert [(a.name, a.admin) for a in accounts] == [("anna", True), ("ben", False)]


def test_an_administrator_creates_an_account(store: InMemoryAccountStore) -> None:
    create = CreateAccount(store)
    preview = create(" cara ", "cara's phrase", requester=ANNA, dry_run=True)
    assert (preview.name, preview.changed) == ("cara", False)
    assert store.get("cara") is None
    report = create("cara", "cara's phrase", admin=True, requester=TERMINAL)
    assert (report.name, report.admin, report.changed) == ("cara", True, True)


@pytest.mark.parametrize(
    ("name", "password", "key"),
    [("anna", "a long phrase", "account_exists"), ("x y", "a long phrase", "account_name_invalid"),
     ("", "a long phrase", "account_name_invalid"), ("cara", "short", "password_invalid")],
)  # fmt: skip
def test_a_new_account_is_checked(
    store: InMemoryAccountStore, name: str, password: str, key: str
) -> None:
    with pytest.raises(DomainError) as refused:
        CreateAccount(store)(name, password, requester=ANNA)
    assert refused.value.message_key == key


def test_only_administrators_create_and_delete(store: InMemoryAccountStore) -> None:
    with pytest.raises(NotAllowedError):
        CreateAccount(store)("cara", "cara's phrase", requester=BEN)
    with pytest.raises(NotAllowedError):
        DeleteAccount(store)("anna", requester=BEN)


def test_a_new_password_signs_out_every_other_session(
    store: InMemoryAccountStore, events: pytest.LogCaptureFixture
) -> None:
    store.sessions["ben"] = {"s-ben", "phone", "laptop"}
    report = ChangePassword(store)("a new long phrase", requester=BEN)
    assert (report.name, report.signed_out) == ("ben", 2)
    assert store.passwords["ben"] == "a new long phrase"
    assert store.sessions["ben"] == {"s-ben"}  # the own session stays
    assert logged(events, Event.PASSWORD_CHANGED) == {"user": "ben", "signed_out": 2}


def test_an_administrator_sets_another_password_and_signs_it_out_everywhere(
    store: InMemoryAccountStore,
) -> None:
    store.sessions["ben"] = {"s-ben", "phone"}
    report = ChangePassword(store)("a new long phrase", "ben", requester=ANNA)
    assert report.signed_out == 2
    assert store.sessions["ben"] == set()


def test_who_may_change_which_password(store: InMemoryAccountStore) -> None:
    change = ChangePassword(store)
    with pytest.raises(NotAllowedError):
        change("a new long phrase", "anna", requester=BEN)
    with pytest.raises(InvocationError) as terminal:
        change("a new long phrase", requester=TERMINAL)  # the terminal has no account
    assert terminal.value.params == {"command": "edit password <user>"}
    with pytest.raises(DomainError) as unknown:
        change("a new long phrase", "cara", requester=TERMINAL)
    assert unknown.value.message_key == "account_unknown"


def test_a_dry_run_changes_no_password(store: InMemoryAccountStore) -> None:
    before = store.passwords["ben"]
    assert not ChangePassword(store)(
        "a new long phrase", "ben", requester=TERMINAL, dry_run=True
    ).changed
    assert store.passwords["ben"] == before


def test_the_last_administrator_is_never_deleted(
    store: InMemoryAccountStore, events: pytest.LogCaptureFixture
) -> None:
    delete = DeleteAccount(store)
    with pytest.raises(DomainError) as refused:
        delete("anna", requester=TERMINAL)
    assert refused.value.message_key == "account_last_admin"
    store.sessions["ben"] = {"phone"}
    assert not delete("ben", requester=ANNA, dry_run=True).changed
    report = delete("ben", requester=ANNA)
    assert (report.changed, report.signed_out) == (True, 1)
    assert store.get("ben") is None
    assert logged(events, Event.ACCOUNT_DELETED) == {"user": "ben", "signed_out": 1}
    store.create("cara", "cara's phrase", admin=True)
    delete("anna", requester=TERMINAL)  # another administrator remains


@pytest.mark.parametrize("name", ["a" * 150, "anna.b+c@d-e_f", "ÄÖü"])
def test_names_follow_djangos_rules(name: str) -> None:
    assert checked_name(name) == name


def test_an_account_changes_its_own_theme(store: InMemoryAccountStore) -> None:
    edit = EditPreferences(store)
    preview = edit(theme="dark", requester=BEN, dry_run=True)
    assert (preview.name, preview.theme, preview.changed) == ("ben", Theme.DARK, False)
    assert store.preferences("ben") == Preferences(Theme.SYSTEM)
    report = edit(theme="dark", requester=BEN)
    assert (report.theme, report.changed) == (Theme.DARK, True)
    assert store.preferences("ben") == Preferences(Theme.DARK)
    assert not edit(theme="dark", requester=BEN).changed


def test_without_a_preference_the_command_shows_the_current_ones(
    store: InMemoryAccountStore,
) -> None:
    store.set_preferences("ben", Preferences(Theme.LIGHT))
    report = EditPreferences(store)(requester=BEN)
    assert (report.theme, report.changed) == (Theme.LIGHT, False)


def test_only_administrators_and_the_terminal_change_another_accounts_preferences(
    store: InMemoryAccountStore,
) -> None:
    edit = EditPreferences(store)
    with pytest.raises(NotAllowedError):
        edit("anna", theme="dark", requester=BEN)
    assert edit("ben", theme="light", requester=ANNA).changed
    assert edit("ben", theme="dark", requester=TERMINAL).changed
    with pytest.raises(InvocationError):
        edit(theme="dark", requester=TERMINAL)
    with pytest.raises(NotFoundError):
        edit("cara", theme="dark", requester=TERMINAL)
