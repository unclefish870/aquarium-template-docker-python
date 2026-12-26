"""The fake and the Django role store behave the same (QUA-09, accounts module, UI-04)."""

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions
from app.entrypoints.web.interface import DjangoInterface
from app.kernel.errors import DomainError
from app.kernel.paths import AppPaths
from app.kernel.requester import FIXED_ROLES
from app.modules.accounts import AccountStore, RoleStore
from app.modules.accounts.adapters.django_accounts import DjangoAccountStore
from app.modules.accounts.adapters.django_roles import DjangoRoleStore
from fakes.accounts import InMemoryAccountStore, InMemoryRoleStore

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

GRANTABLE = ("dir_job", "dir_audit", "backup")


@pytest.fixture(params=["fake", "real"])
def stores(request: pytest.FixtureRequest, paths: AppPaths) -> tuple[AccountStore, RoleStore]:
    """An account store and the role store over its accounts, with `anna` (admin) and `ben`."""
    if request.param == "fake":
        fake = InMemoryAccountStore()
        accounts: AccountStore = fake
        roles: RoleStore = InMemoryRoleStore(fake)
    else:
        app = Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))

        def ready() -> None:
            DjangoInterface().ready(app)

        accounts = DjangoAccountStore(ready)
        roles = DjangoRoleStore(ready, GRANTABLE)
    accounts.create("anna", "a long phrase for anna", role="admin")
    accounts.create("ben", "a long phrase for ben", role="operate")
    return accounts, roles


def test_the_fixed_roles_exist_with_their_accounts(stores: tuple[AccountStore, RoleStore]) -> None:
    _, roles = stores
    found = {r.name: (r.fixed, r.commands, r.accounts) for r in roles.roles()}
    assert found == {
        "read": (True, (), 0),
        "operate": (True, (), 1),
        "admin": (True, (), 1),
    }
    assert roles.get("nobody") is None


def test_a_custom_role_is_created_changed_renamed_and_deleted(
    stores: tuple[AccountStore, RoleStore],
) -> None:
    accounts, roles = stores
    made = roles.create("auditor", ("dir_audit", "dir_job"))
    assert (made.name, made.fixed, made.commands, made.accounts) == (
        "auditor",
        False,
        ("dir_audit", "dir_job"),
        0,
    )
    with pytest.raises(DomainError) as taken:
        roles.create("auditor", ())
    assert taken.value.message_key == "role_exists"
    roles.assign("ben", "auditor")
    assert accounts.get("ben").role == "auditor"  # type: ignore[union-attr]  # the test made it, so it is there
    changed = roles.change("auditor", commands=("backup",), new_name="reviewer")
    assert (changed.name, changed.commands, changed.accounts) == ("reviewer", ("backup",), 1)
    assert roles.get("auditor") is None
    assert accounts.get("ben").role == "reviewer"  # type: ignore[union-attr]  # the test made it, so it is there
    roles.create("other", ())
    with pytest.raises(DomainError) as clash:
        roles.change("reviewer", commands=(), new_name="other")
    assert clash.value.message_key == "role_exists"
    roles.assign("ben", "read")
    roles.delete("reviewer")
    assert [r.name for r in roles.roles() if not r.fixed] == ["other"]


def test_the_role_admin_makes_an_administrator(stores: tuple[AccountStore, RoleStore]) -> None:
    accounts, roles = stores
    roles.assign("ben", "admin")
    assert accounts.get("ben").admin  # type: ignore[union-attr]  # the test made it, so it is there
    roles.assign("ben", "read")
    assert not accounts.get("ben").admin  # type: ignore[union-attr]  # the test made it, so it is there
    assert {r.name for r in roles.roles() if r.fixed} == set(FIXED_ROLES)


def test_the_rights_follow_the_catalog_and_go_with_a_command(paths: AppPaths) -> None:
    """The permissions of commands a role can no longer grant, after a prune, go with them."""
    app = Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))

    def ready() -> None:
        DjangoInterface().ready(app)

    before = DjangoRoleStore(ready, GRANTABLE)
    before.create("auditor", ("dir_audit", "backup"))
    after = DjangoRoleStore(ready, ("dir_job", "dir_audit"))  # `backup` pruned
    assert after.commands("auditor") == ("dir_audit",)
    assert after.commands("read") == ()
