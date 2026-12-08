"""The role commands' use cases and what a role grants, against the fakes (UI-04)."""

from collections.abc import Callable

import pytest

from app.catalog.commands import COMMANDS
from app.catalog.model import Grant, Level
from app.catalog.rights import grantable, granted, requester_for
from app.kernel.errors import DomainError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.requester import ADMIN, FIXED_ROLES, TERMINAL, Requester
from app.modules.accounts import (
    ChangeAccountRole,
    CreateRole,
    DeleteRole,
    EditRole,
    ListRoles,
    RenameRole,
    ShowRole,
)
from app.modules.accounts.domain.role import checked_commands, checked_role_name
from conftest import logged
from fakes.accounts import InMemoryAccountStore, InMemoryRoleStore

ANNA = Requester("anna", ADMIN, session="s-anna")
BEN = Requester("ben", "operate", frozenset(), session="s-ben")
GRANTABLE = frozenset({"dir_job", "dir_audit", "dir_metric", "backup"})
FIXED = {"read": ("dir_job",), "operate": ("dir_job", "stop_job"), "admin": ("everything",)}


class Values:
    """The settings values of scope `role`, by role."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {"auditor": "dark"}

    def forget_role(self, role: str) -> None:
        self.values.pop(role, None)

    def rename_role(self, role: str, name: str) -> None:
        if role in self.values:
            self.values[name] = self.values.pop(role)


@pytest.fixture
def accounts() -> InMemoryAccountStore:
    store = InMemoryAccountStore()
    store.create("anna", "anna's long phrase", role="admin")
    store.create("ben", "ben's long phrase", role="operate")
    return store


@pytest.fixture
def roles(accounts: InMemoryAccountStore) -> InMemoryRoleStore:
    return InMemoryRoleStore(accounts, {"auditor": ("dir_audit",)})


# What a role grants


def test_the_fixed_roles_grant_by_level_and_every_role_what_an_account_does_for_itself() -> None:
    own = {c.key for c in COMMANDS if c.grant is Grant.OWN}
    read, operate = granted("read"), granted("operate")
    assert read is not None and operate is not None
    assert granted(ADMIN) is None  # every command
    assert {"edit_password", "set", "export_preference"} <= own <= read <= operate
    assert {c.key for c in COMMANDS if c.level is Level.READ} <= read
    assert "stop_job" in operate - read
    assert not {c.key for c in COMMANDS if c.level is Level.ADMIN} & operate


def test_a_custom_role_grants_its_commands_of_any_level_but_never_the_management() -> None:
    rights = granted("auditor", ("dir_audit", "backup", "new_user", "del_role", "nothing"))
    assert rights is not None
    assert {"dir_audit", "backup", "edit_password"} <= rights
    assert not {"new_user", "del_role", "nothing", "dir_job"} & rights
    managing = {c.key for c in COMMANDS if c.grant is Grant.MANAGE}
    assert {"dir_user", "new_user", "edit_user", "del_user", "new_role", "edit_role"} <= managing
    assert not managing & {c.key for c in grantable()}


def test_a_requester_may_what_its_role_grants() -> None:
    auditor = requester_for("cleo", "auditor", ("dir_audit",), "s")
    assert (auditor.role, auditor.session, auditor.admin) == ("auditor", "s", False)
    assert auditor.may("dir_audit") and auditor.may("edit_password")
    assert not auditor.may("dir_job")
    assert requester_for("anna", ADMIN).may("del_role") and TERMINAL.may("del_role")
    with pytest.raises(ValueError, match="needs the commands"):
        Requester("cleo", "auditor")


# The use cases


def test_the_roles_are_listed_fixed_first_then_by_name(roles: InMemoryRoleStore) -> None:
    roles.create("backups", ("backup",))
    listed = ListRoles(roles)()
    assert [r.name for r in listed.roles] == [*FIXED_ROLES, "auditor", "backups"]
    assert [r.accounts for r in listed.roles][:3] == [0, 1, 1]
    first = ListRoles(roles)(limit=2)
    assert [r.name for r in first.roles] == ["read", "operate"]
    rest = ListRoles(roles)(after=first.next)
    assert [r.name for r in rest.roles] == ["admin", "auditor", "backups"]
    assert rest.next is None


def test_a_role_shows_what_it_grants(roles: InMemoryRoleStore) -> None:
    show = ShowRole(roles, FIXED)
    assert show("operate").commands == ("dir_job", "stop_job")
    assert show(" auditor ").commands == ("dir_audit",)
    with pytest.raises(NotFoundError) as unknown:
        show("nobody")
    assert unknown.value.message_key == "role_unknown"


def test_a_new_role_starts_empty_like_another_or_with_commands(
    roles: InMemoryRoleStore, events: pytest.LogCaptureFixture
) -> None:
    create = CreateRole(roles, GRANTABLE, FIXED)
    preview = create("viewer", like="read", requester=ANNA, dry_run=True)
    assert (preview.commands, preview.changed, roles.get("viewer")) == (("dir_job",), False, None)
    made = create("viewer", like="read", allow="dir metric, backup", requester=ANNA)
    assert (made.commands, made.changed) == (("backup", "dir_job", "dir_metric"), True)
    assert logged(events, Event.ROLE_CREATED) == {"role": "viewer", "commands": 3}
    assert create("copy", like="auditor", requester=TERMINAL).commands == ("dir_audit",)
    assert create("every", like="admin", requester=ANNA).commands == tuple(sorted(GRANTABLE))
    assert create("empty", requester=ANNA).commands == ()


@pytest.mark.parametrize(
    ("name", "allow", "key"),
    [("operate", None, "role_fixed"), ("Auditor", None, "role_name_invalid"),
     ("x" * 41, None, "role_name_invalid"), ("9lives", None, "role_name_invalid"),
     ("auditor", None, "role_exists"), ("new", "new user", "role_command_unknown"),
     ("new", "dir job,nothing", "role_command_unknown")],
)  # fmt: skip
def test_a_new_role_is_checked(
    roles: InMemoryRoleStore, name: str, allow: str | None, key: str
) -> None:
    with pytest.raises(DomainError) as refused:
        CreateRole(roles, GRANTABLE, FIXED)(name, allow=allow, requester=ANNA)
    assert refused.value.message_key == key
    assert roles.get("new") is None


def test_a_custom_role_gets_and_loses_commands(
    roles: InMemoryRoleStore, events: pytest.LogCaptureFixture
) -> None:
    edit = EditRole(roles, GRANTABLE)
    preview = edit("auditor", allow="dir_metric", requester=ANNA, dry_run=True)
    assert (preview.commands, preview.changed) == (("dir_audit", "dir_metric"), False)
    assert roles.own["auditor"] == ("dir_audit",)
    done = edit("auditor", allow="dir metric,backup", deny="dir audit", requester=ANNA)
    assert (done.commands, done.changed) == (("backup", "dir_metric"), True)
    assert logged(events, Event.ROLE_CHANGED) == {
        "role": "auditor",
        "allowed": "dir_metric,backup",
        "denied": "dir_audit",
    }
    assert not edit("auditor", allow="backup", requester=ANNA).changed  # nothing new
    with pytest.raises(DomainError) as fixed:
        edit("read", allow="backup", requester=ANNA)
    assert fixed.value.message_key == "role_fixed"


def test_a_custom_role_is_renamed_with_its_accounts_and_values(
    accounts: InMemoryAccountStore, roles: InMemoryRoleStore, events: pytest.LogCaptureFixture
) -> None:
    roles.assign("ben", "auditor")
    values = Values()
    rename = RenameRole(roles, values)
    assert rename("auditor", "reviewer", requester=ANNA, dry_run=True).name == "reviewer"
    assert roles.get("reviewer") is None
    done = rename("auditor", "reviewer", requester=ANNA)
    assert (done.name, done.accounts, done.changed) == ("reviewer", 1, True)
    assert accounts.roles["ben"] == "reviewer"
    assert values.values == {"reviewer": "dark"}
    assert logged(events, Event.ROLE_RENAMED) == {"role": "auditor", "renamed_to": "reviewer"}
    assert not rename("reviewer", "reviewer", requester=ANNA).changed
    for name, new, key in (("read", "viewer", "role_fixed"), ("reviewer", "admin", "role_fixed")):
        with pytest.raises(DomainError) as refused:
            rename(name, new, requester=ANNA)
        assert refused.value.message_key == key
    roles.create("other", ())
    with pytest.raises(DomainError) as taken:
        rename("reviewer", "other", requester=ANNA)
    assert taken.value.message_key == "role_exists"


def test_only_an_unused_custom_role_is_deleted_with_its_values(
    roles: InMemoryRoleStore, events: pytest.LogCaptureFixture
) -> None:
    values = Values()
    delete = DeleteRole(roles, values)
    roles.assign("ben", "auditor")
    with pytest.raises(DomainError) as used:
        delete("auditor", requester=ANNA)
    assert (used.value.message_key, used.value.params["accounts"]) == ("role_in_use", 1)
    roles.assign("ben", "operate")
    assert not delete("auditor", requester=ANNA, dry_run=True).changed
    assert roles.get("auditor") is not None
    assert delete("auditor", requester=ANNA).changed
    assert (roles.get("auditor"), values.values) == (None, {})
    assert logged(events, Event.ROLE_DELETED) == {"role": "auditor"}
    with pytest.raises(DomainError) as fixed:
        delete("read", requester=ANNA)
    assert fixed.value.message_key == "role_fixed"


class Holders:
    """Accesses from outside that hold roles by their names (RoleHolders)."""

    def __init__(self, **held: int) -> None:
        self.held = held

    def holding(self, role: str) -> int:
        return self.held.get(role, 0)

    def rename_role(self, role: str, name: str) -> None:
        self.held[name] = self.held.pop(role, 0)


def test_the_accesses_with_a_custom_role_follow_its_new_name(roles: InMemoryRoleStore) -> None:
    holders = Holders(auditor=2)
    RenameRole(roles, Values(), holders)("auditor", "reviewer", requester=ANNA, dry_run=True)
    assert holders.held == {"auditor": 2}
    RenameRole(roles, Values(), holders)("auditor", "reviewer", requester=ANNA)
    assert holders.held == {"reviewer": 2}


def test_a_custom_role_that_accesses_hold_is_not_deleted(roles: InMemoryRoleStore) -> None:
    """Its accesses would lose their rights, or gain those of a later role of the same name."""
    delete = DeleteRole(roles, Values(), Holders(auditor=2))
    with pytest.raises(DomainError) as held:
        delete("auditor", requester=ANNA)
    assert (held.value.message_key, held.value.params) == (
        "role_held",
        {"role": "auditor", "accesses": 2},
    )
    assert roles.get("auditor") is not None


def test_an_account_gets_another_role(
    accounts: InMemoryAccountStore, roles: InMemoryRoleStore, events: pytest.LogCaptureFixture
) -> None:
    change = ChangeAccountRole(accounts, roles)
    preview = change("ben", role="auditor", requester=ANNA, dry_run=True)
    assert (preview.role, preview.changed, accounts.roles["ben"]) == ("auditor", False, "operate")
    done = change("ben", role="auditor", requester=ANNA)
    assert (done.role, done.changed, accounts.roles["ben"]) == ("auditor", True, "auditor")
    assert logged(events, Event.ACCOUNT_ROLE_CHANGED) == {
        "user": "ben",
        "before": "operate",
        "role": "auditor",
    }
    assert not change("ben", role="auditor", requester=ANNA).changed
    assert change("ben", role="admin", requester=TERMINAL).role == "admin"
    with pytest.raises(NotFoundError):
        change("ben", role="nobody", requester=ANNA)
    with pytest.raises(NotFoundError):
        change("nobody", role="read", requester=ANNA)


def test_an_account_never_changes_its_own_role_and_the_last_administrator_stays(
    accounts: InMemoryAccountStore, roles: InMemoryRoleStore
) -> None:
    change = ChangeAccountRole(accounts, roles)
    with pytest.raises(NotAllowedError) as own:
        change("anna", role="read", requester=ANNA)
    assert own.value.message_key == "role_own_account"
    with pytest.raises(DomainError) as last:
        change("anna", role="read", requester=TERMINAL)
    assert last.value.message_key == "account_last_admin"
    change("ben", role="admin", requester=TERMINAL)
    assert change("anna", role="read", requester=TERMINAL).role == "read"  # ben administers


def test_only_administrators_manage_roles(
    accounts: InMemoryAccountStore, roles: InMemoryRoleStore
) -> None:
    values = Values()
    calls: list[Callable[[], object]] = [
        lambda: CreateRole(roles, GRANTABLE, FIXED)("x", requester=BEN),
        lambda: EditRole(roles, GRANTABLE)("auditor", allow="backup", requester=BEN),
        lambda: RenameRole(roles, values)("auditor", "x", requester=BEN),
        lambda: DeleteRole(roles, values)("auditor", requester=BEN),
        lambda: ChangeAccountRole(accounts, roles)("anna", role="read", requester=BEN),
    ]
    for call in calls:
        with pytest.raises(NotAllowedError):
            call()
    assert roles.own == {"auditor": ("dir_audit",)}


def test_commands_are_named_as_typed_or_by_key_once_each() -> None:
    assert checked_commands(("dir  job", "dir_job", "backup"), GRANTABLE) == ("dir_job", "backup")
    assert checked_role_name(" auditor-2 ") == "auditor-2"
