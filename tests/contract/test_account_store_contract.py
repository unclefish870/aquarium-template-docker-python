"""The fake and the Django account store behave the same (QUA-09, accounts module)."""

from collections.abc import Callable

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions
from app.entrypoints.web.interface import DjangoInterface
from app.kernel.errors import DomainError
from app.kernel.paths import AppPaths
from app.modules.accounts import AccountStore, PendingCleanup, SignOut
from app.modules.accounts.adapters.django_accounts import DjangoAccountStore
from fakes.accounts import InMemoryAccountStore

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

type SignIn = Callable[[str], str]


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, paths: AppPaths) -> tuple[AccountStore, SignIn]:
    """A store and a way to give an account one more session; returns the session's key."""
    if request.param == "fake":
        fake = InMemoryAccountStore()

        def fake_session(name: str) -> str:
            key = f"s{sum(len(s) for s in fake.sessions.values())}"
            fake.sessions.setdefault(name, set()).add(key)
            return key

        return fake, fake_session
    app = Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))
    real = DjangoAccountStore(lambda: DjangoInterface().ready(app))

    def real_session(name: str) -> str:
        from django.contrib.auth import get_user_model  # noqa: PLC0415 - set up by now
        from django.contrib.sessions.backends.db import SessionStore  # noqa: PLC0415 - set up by now

        session = SessionStore()
        session["_auth_user_id"] = str(get_user_model().objects.get(username=name).pk)
        session.create()
        return str(session.session_key)

    return real, real_session


def test_accounts_are_created_and_listed_by_name(store: tuple[AccountStore, SignIn]) -> None:
    accounts, _ = store
    accounts.create("ben", "a long phrase for ben", role="operate")
    accounts.create("anna", "a long phrase for anna", role="admin")
    assert [(a.name, a.admin, a.two_factor) for a in accounts.accounts()] == [
        ("anna", True, False),
        ("ben", False, False),
    ]
    found = accounts.get("anna")
    assert found is not None
    assert found.last_login is None
    assert accounts.get("cara") is None


def test_accounts_are_listed_after_a_name(store: tuple[AccountStore, SignIn]) -> None:
    accounts, _ = store
    for name in ("dora", "anna", "ben", "carla"):
        accounts.create(
            name, f"a long phrase for {name}", role="admin" if name == "anna" else "operate"
        )
    assert [a.name for a in accounts.accounts(after="anna", limit=2)] == ["ben", "carla"]
    assert [a.name for a in accounts.accounts(after="carla")] == ["dora"]
    assert accounts.accounts(after="dora") == ()


def test_a_name_is_taken_once(store: tuple[AccountStore, SignIn]) -> None:
    accounts, _ = store
    accounts.create("anna", "a long phrase for anna", role="operate")
    with pytest.raises(DomainError) as taken:
        accounts.create("anna", "another long phrase", role="operate")
    assert taken.value.message_key == "account_exists"


def test_the_first_account_is_created_only_while_none_exists(
    store: tuple[AccountStore, SignIn],
) -> None:
    accounts, _ = store
    assert accounts.create("anna", "a long phrase for anna", role="admin", first=True).admin
    with pytest.raises(DomainError) as refused:
        accounts.create("ben", "a long phrase for ben", role="admin", first=True)
    assert refused.value.message_key == "accounts_exist"
    assert [a.name for a in accounts.accounts()] == ["anna"]


@pytest.mark.parametrize("password", ["short", "anna"])
def test_weak_passwords_are_refused(store: tuple[AccountStore, SignIn], password: str) -> None:
    accounts, _ = store
    with pytest.raises(DomainError) as refused:
        accounts.check_password("anna", password)
    assert refused.value.message_key == "password_invalid"
    assert refused.value.params["problems"]  # each reason, for the setup page's list
    accounts.check_password("anna", "a long phrase for anna")


def test_sessions_end_except_the_one_kept(store: tuple[AccountStore, SignIn]) -> None:
    accounts, sign_in = store
    accounts.create("anna", "a long phrase for anna", role="operate")
    accounts.create("ben", "a long phrase for ben", role="operate")
    kept = sign_in("anna")
    sign_in("anna")
    sign_in("ben")
    accounts.set_password("anna", "a new long phrase")
    assert accounts.end_sessions("anna", keep=kept, reason=SignOut.PASSWORD) == 1
    assert accounts.end_sessions("anna", keep=kept, reason=SignOut.PASSWORD) == 0
    assert accounts.end_sessions("anna", reason=SignOut.REMOVED) == 1  # now the kept one too
    assert accounts.end_sessions("cara", reason=SignOut.REMOVED) == 0


def test_a_deleted_account_is_gone(store: tuple[AccountStore, SignIn]) -> None:
    accounts, _ = store
    accounts.create("anna", "a long phrase for anna", role="admin")
    accounts.delete("anna")
    assert accounts.get("anna") is None
    assert accounts.accounts() == ()


def test_a_deleted_accounts_name_stays_retired(store: tuple[AccountStore, SignIn]) -> None:
    """SEC-09: deleting an account retires its name in the same transaction; never reused."""
    accounts, _ = store
    accounts.create("anna", "a long phrase for anna", role="admin")
    assert not accounts.is_retired("anna")
    accounts.delete("anna")
    assert accounts.is_retired("anna")
    assert not accounts.is_retired("ben")
    with pytest.raises(DomainError) as retired:
        accounts.create("anna", "another long phrase", role="operate")
    assert retired.value.message_key == "account_name_retired"
    assert accounts.create("ben", "a long phrase for ben", role="operate").name == "ben"


def test_the_cleanups_due_are_kept_with_the_deletion_until_each_ran(
    store: tuple[AccountStore, SignIn],
) -> None:
    """DAT-03: the cleanups still due for a deleted account wait in the core database."""
    accounts, _ = store
    for name in ("anna", "ben"):
        accounts.create(name, f"a long phrase for {name}", role="admin")
    accounts.delete("anna", ("example", "example_db"))
    accounts.delete("ben", ("example",))
    assert accounts.unclean() == (
        PendingCleanup("anna", ("example", "example_db")),
        PendingCleanup("ben", ("example",)),
    )
    assert accounts.unclean("ben") == (PendingCleanup("ben", ("example",)),)
    assert accounts.unclean(most=1) == (PendingCleanup("anna", ("example",)),)
    accounts.cleaned("anna", "example")
    accounts.cleaned("anna", "example")  # once is enough
    assert accounts.unclean() == (
        PendingCleanup("anna", ("example_db",)),
        PendingCleanup("ben", ("example",)),
    )
    accounts.delete("cara", ("example",))  # no such account: nothing is due
    assert [p.name for p in accounts.unclean()] == ["anna", "ben"]
