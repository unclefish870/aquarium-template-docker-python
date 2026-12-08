"""The rights and the limits of an access from outside (UI-18, SEC-09, block `external-access`)."""

from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.catalog.commands import COMMANDS
from app.catalog.model import Grant
from app.catalog.rights import grantable, granted, outside_requester, reachable_from_outside
from app.entrypoints.web.outside import door
from app.entrypoints.web.protection import LoginThrottle
from app.kernel.requester import ADMIN, OPERATE, READ
from app.modules.accounts.accesses import Access, AccessKind
from fakes.throttle import MemoryThrottleStore

_KEYS = sorted(c.key for c in grantable())
_CLOSED = {c.key for c in COMMANDS if c.reauthenticate or c.inside_only}
_ROLES = st.sampled_from((READ, OPERATE, ADMIN, "auditor"))
_RIGHTS = st.lists(st.sampled_from(_KEYS), unique=True, max_size=12)


def _access(role: str = READ, access_id: int = 7) -> Access:
    moment = datetime(2026, 11, 13, tzinfo=UTC)
    return Access(access_id, "script", "ben", AccessKind.TOKEN, role, moment, None, None)


@given(_ROLES, _RIGHTS, st.sampled_from((READ, OPERATE, "auditor")), _RIGHTS)
def test_an_access_runs_at_most_what_its_role_and_its_user_both_grant(
    user_role: str, user_rights: list[str], access_role: str, access_rights: list[str]
) -> None:
    asking = outside_requester(
        "ben",
        user_role=user_role,
        user_rights=user_rights,
        access_role=access_role,
        access_rights=access_rights,
        access="script",
    )
    assert asking.commands is not None
    assert not asking.admin
    by_user = granted(user_role, user_rights)
    assert asking.commands <= (granted(access_role, access_rights) or frozenset())
    assert by_user is None or asking.commands <= by_user
    assert not asking.commands & _CLOSED
    assert (asking.account, asking.access, asking.session) == ("ben", "script", None)


def test_an_administrator_s_access_of_level_operate_is_no_administrator() -> None:
    asking = outside_requester(
        "anna",
        user_role=ADMIN,
        user_rights=(),
        access_role=OPERATE,
        access_rights=(),
        access="robot",
    )
    assert (asking.role, asking.admin) == (OPERATE, False)
    assert asking.may("stop_job") and asking.may("dir_job")
    assert not asking.may("dir_audit")
    assert not asking.may("edit_password")  # its own, but `reauthenticate`
    assert asking.may("set")  # what every user does for themselves
    own = {c.key for c in COMMANDS if c.grant is Grant.OWN and reachable_from_outside(c)}
    assert own <= (asking.commands or frozenset())


def test_an_access_with_the_role_admin_grants_nothing() -> None:
    asking = outside_requester(
        "anna", user_role=ADMIN, user_rights=(), access_role=ADMIN, access_rights=(), access="x"
    )
    assert (asking.role, asking.commands, asking.admin) == (READ, frozenset(), False)


def test_a_custom_role_of_an_access_grants_its_commands_within_the_user_s() -> None:
    asking = outside_requester(
        "ben",
        user_role=OPERATE,
        user_rights=(),
        access_role="auditor",
        access_rights=("dir_job", "dir_audit"),
        access="audit",
    )
    assert asking.may("dir_job")
    assert not asking.may("dir_audit")  # the user's role does not grant it


def test_the_throttle_tells_a_waiting_address_without_reserving_an_attempt() -> None:
    clock = [1000.0]
    throttle = LoginThrottle(MemoryThrottleStore(), lambda: clock[0])
    assert [throttle.blocked("a"), throttle.blocked("a")] == [0, 0]
    throttle.failed("a")
    assert throttle.blocked("a") == 1
    assert throttle.blocked("b") == 0
    clock[0] += 1
    assert throttle.blocked("a") == 0
    assert throttle.wait("a") == 0  # the sign-in may still try, and reserves its attempt


@pytest.mark.parametrize(
    ("address", "loopback"),
    [("127.0.0.1", True), ("127.8.9.1", True), ("::1", True), ("192.0.2.7", False), ("x", False)],
)
def test_only_loopback_addresses_need_no_https(address: str, *, loopback: bool) -> None:
    assert door._loopback(address) is loopback
