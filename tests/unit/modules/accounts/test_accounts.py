"""The user commands' use cases against the fake store (SEC-09)."""

from collections.abc import Callable

import pytest

from app.kernel.errors import DomainError, InvocationError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.requester import TERMINAL, Requester
from app.modules.accounts import (
    ChangePassword,
    CreateAccount,
    DeleteAccount,
    FinishAccountCleanups,
    ListAccounts,
    PendingCleanup,
    Preferences,
    Theme,
)
from app.modules.accounts.adapters.setting_preferences import Described, SettingPreferences
from app.modules.accounts.domain.account import checked_name
from conftest import logged
from fakes.accounts import InMemoryAccountStore, InMemoryPreferences
from fakes.system import FakeSettingsRepository

ANNA = Requester("anna", "admin", session="s-anna")
BEN = Requester("ben", "operate", frozenset(), session="s-ben")


def _ROLES() -> frozenset[str]:  # noqa: N802 - stands for the roles that exist
    return frozenset({"read", "operate", "admin"})


@pytest.fixture
def store() -> InMemoryAccountStore:
    store = InMemoryAccountStore()
    store.create("anna", "anna's long phrase", role="admin")
    store.create("ben", "ben's long phrase", role="operate")
    return store


def test_accounts_are_listed_by_name(store: InMemoryAccountStore) -> None:
    accounts = ListAccounts(store)().accounts
    assert [(a.name, a.admin) for a in accounts] == [("anna", True), ("ben", False)]


def test_an_administrator_creates_an_account(store: InMemoryAccountStore) -> None:
    create = CreateAccount(store, _ROLES)
    preview = create(" cara ", "cara's phrase", requester=ANNA, dry_run=True)
    assert (preview.name, preview.changed) == ("cara", False)
    assert store.get("cara") is None
    report = create("cara", "cara's phrase", role="admin", requester=TERMINAL)
    assert (report.name, report.role, report.changed) == ("cara", "admin", True)
    assert create("dora", "dora's phrase", requester=ANNA).role == "operate"
    with pytest.raises(NotFoundError) as unknown:
        create("emil", "emil's phrase", role="nobody", requester=ANNA)
    assert unknown.value.message_key == "role_unknown"


@pytest.mark.parametrize(
    ("name", "password", "key"),
    [("anna", "a long phrase", "account_exists"), ("x y", "a long phrase", "account_name_invalid"),
     ("", "a long phrase", "account_name_invalid"), ("cara", "short", "password_invalid")],
)  # fmt: skip
def test_a_new_account_is_checked(
    store: InMemoryAccountStore, name: str, password: str, key: str
) -> None:
    with pytest.raises(DomainError) as refused:
        CreateAccount(store, _ROLES)(name, password, requester=ANNA)
    assert refused.value.message_key == key


def test_the_first_account_is_created_only_while_none_exists(store: InMemoryAccountStore) -> None:
    """PLN-05: the setup page's account; the check and the creation refuse once one exists."""
    empty = InMemoryAccountStore()
    create = CreateAccount(empty, _ROLES)
    first = create("anna", "a long phrase", role="read", first=True, requester=ANNA)
    assert (first.changed, first.role) == (True, "admin")  # the first account administers
    for dry_run in (True, False):
        with pytest.raises(DomainError) as refused:
            create("ben", "a long phrase", first=True, requester=ANNA, dry_run=dry_run)
        assert refused.value.message_key == "accounts_exist"
    with pytest.raises(DomainError) as raced:  # another setup was quicker than the check
        empty.create("ben", "a long phrase", role="admin", first=True)
    assert raced.value.message_key == "accounts_exist"
    assert create("ben", "a long phrase", requester=ANNA).changed  # without `first` as before
    assert store.accounts()  # the shared store holds accounts already


def test_only_administrators_create_and_delete(store: InMemoryAccountStore) -> None:
    with pytest.raises(NotAllowedError):
        CreateAccount(store, _ROLES)("cara", "cara's phrase", requester=BEN)
    with pytest.raises(NotAllowedError):
        DeleteAccount(store, InMemoryPreferences())("anna", requester=BEN)


def test_a_new_password_signs_out_every_other_session(
    store: InMemoryAccountStore, events: pytest.LogCaptureFixture
) -> None:
    store.sessions["ben"] = {"s-ben", "phone", "laptop"}
    report = ChangePassword(store)("a new long phrase", requester=BEN)
    assert (report.name, report.signed_out) == ("ben", 2)
    assert store.passwords["ben"] == "a new long phrase"
    assert store.sessions["ben"] == {"s-ben"}  # the signed-in user's session stays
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
    delete = DeleteAccount(store, InMemoryPreferences())
    with pytest.raises(DomainError) as refused:
        delete("anna", requester=TERMINAL)
    assert refused.value.message_key == "account_last_admin"
    store.sessions["ben"] = {"phone"}
    assert not delete("ben", requester=ANNA, dry_run=True).changed
    report = delete("ben", requester=ANNA)
    assert (report.changed, report.signed_out) == (True, 1)
    assert store.get("ben") is None
    assert logged(events, Event.ACCOUNT_DELETED) == {"user": "ben", "signed_out": 1}
    store.create("cara", "cara's phrase", role="admin")
    delete("anna", requester=TERMINAL)  # another administrator remains


@pytest.mark.parametrize("name", ["a" * 150, "anna.b+c@d-e_f", "ÄÖü"])
def test_names_follow_djangos_rules(name: str) -> None:
    assert checked_name(name) == name


def test_a_deleted_account_loses_its_preferences(store: InMemoryAccountStore) -> None:
    chosen = InMemoryPreferences({"ben": Preferences(Theme.LIGHT)})
    DeleteAccount(store, chosen)("ben", requester=ANNA)
    assert chosen.chosen == {}


def test_a_deleted_accounts_name_cannot_be_reused(store: InMemoryAccountStore) -> None:
    """SEC-09: a deleted account's name stays retired and is refused on dry-run and create."""
    DeleteAccount(store, InMemoryPreferences())("ben", requester=ANNA)
    create = CreateAccount(store, _ROLES)
    for dry_run in (True, False):
        with pytest.raises(DomainError) as refused:
            create("ben", "a new long phrase", requester=ANNA, dry_run=dry_run)
        assert refused.value.message_key == "account_name_retired"
    assert create("cara", "cara's long phrase", requester=ANNA).changed


def test_deleting_an_account_runs_every_cleanup_and_logs_failures(
    store: InMemoryAccountStore, events: pytest.LogCaptureFixture
) -> None:
    """DAT-03: module cleanups run via `after_commit`; a failure does not skip the rest."""
    called: list[tuple[str, str]] = []
    deferred: list[Callable[[], None]] = []

    class RecordingCleanup:
        def __init__(self, name: str, *, fail: bool = False) -> None:
            self.name = name
            self._fail = fail

        def forget_account(self, name: str) -> int:
            called.append((self.name, name))
            if self._fail:
                msg = "database unavailable"
                raise RuntimeError(msg)
            return 1

    cleanups = (
        RecordingCleanup("first"),
        RecordingCleanup("broken", fail=True),
        RecordingCleanup("last"),
    )
    finish = FinishAccountCleanups(store, cleanups)
    delete = DeleteAccount(store, InMemoryPreferences(), finish, after_commit=deferred.append)
    assert not delete("ben", requester=ANNA, dry_run=True).changed
    assert deferred == []
    assert called == []
    report = delete("ben", requester=ANNA)
    assert report.changed
    assert report.cleanups_due == ("first", "broken", "last")  # they run after the commit
    assert store.get("ben") is None
    assert store.is_retired("ben")
    assert called == []  # waits for the core commit
    assert len(deferred) == 1
    deferred[0]()
    assert called == [("first", "ben"), ("broken", "ben"), ("last", "ben")]
    assert logged(events, Event.ACCOUNT_CLEANUP_FAILED) == {
        "user": "ben",
        "cleanup": "broken",
        "detail": "database unavailable",
    }
    assert store.unclean() == (PendingCleanup("ben", ("broken",)),)  # the failed one stays due
    called.clear()
    assert finish() == 0  # the upkeep tries again; it is logged once
    assert called == [("broken", "ben")]
    assert len([r for r in events.records if r.msg is Event.ACCOUNT_CLEANUP_FAILED]) == 1


def test_cleanups_a_process_that_ended_never_ran_run_once_in_the_upkeep(
    store: InMemoryAccountStore,
) -> None:
    """DAT-03: the cleanups due are kept with the deletion; the upkeep runs them once."""
    called: list[tuple[str, str]] = []

    class Cleanup:
        name = "example"

        def forget_account(self, name: str) -> int:
            called.append((self.name, name))
            return 1

    finish = FinishAccountCleanups(store, (Cleanup(),))
    never: list[Callable[[], None]] = []  # the process ends before the follow-ups run
    DeleteAccount(store, InMemoryPreferences(), finish, after_commit=never.append)(
        "ben", requester=ANNA
    )
    assert store.unclean() == (PendingCleanup("ben", ("example",)),)
    assert finish() == 1
    assert called == [("example", "ben")]
    assert store.unclean() == ()
    assert finish() == 0
    assert called == [("example", "ben")]


def test_a_cleanup_this_version_no_longer_has_is_dropped(store: InMemoryAccountStore) -> None:
    store.delete("ben", ("gone_module",))
    assert FinishAccountCleanups(store)() == 0
    assert store.unclean() == ()


def test_preferences_are_the_accounts_settings_and_inherit_from_its_role() -> None:
    settings = FakeSettingsRepository({"ui.language": "en", "ui.theme": "system"})
    settings.store("ui.theme", "dark", scope="role", subject="operate")
    forgotten: list[str] = []
    reads: list[str] = []

    def read(name: str) -> dict[str, Described]:
        reads.append(name)
        return {entry.key: entry for entry in settings.entries("user", name)}

    preferences = SettingPreferences(read, forgotten.append)
    assert preferences.get("anna") == Preferences(Theme.DARK, "en")  # from the role
    assert reads == ["anna"]  # every request asks: one read for both
    settings.store("ui.theme", "light", scope="user", subject="anna")  # `set … --user anna`
    assert preferences.get("anna") == Preferences(Theme.LIGHT, "en")  # her own before the role's
    preferences.forget("anna")
    assert forgotten == ["anna"]
