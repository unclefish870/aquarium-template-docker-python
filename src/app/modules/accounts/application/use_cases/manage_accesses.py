"""Use cases `dir access`, `new access` and `del access` (UI-18, SEC-09, block `external-access`).

Every user creates, lists and revokes their own accesses, each with a role within their own and
never `admin`; administrators and the terminal list and revoke the accesses of every user. Only
the terminal creates an access for a user it names: it has no user of its own, and whoever has the
terminal has the whole program; in the web interface and the API an administrator would hold
another user's token. The catalog keeps these commands away from every access and from MCP.

An MCP connection comes from the consent page alone (UI-03, MCP-05): the signed-in user allows an
MCP client with a role within their own and an expiry; `new access` creates none.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Protocol

from app.kernel.errors import DomainError, InvocationError, NotAllowedError, NotFoundError
from app.kernel.events import Event
from app.kernel.paging import behind, cut, position
from app.kernel.requester import Requester
from app.modules.accounts.application.ports.access_store import AccessStore
from app.modules.accounts.application.ports.account_store import AccountStore
from app.modules.accounts.application.use_cases.manage_accounts import existing, target
from app.modules.accounts.domain.access import (
    Access,
    AccessKind,
    AccessList,
    AccessOffer,
    AccessReport,
    AccessRole,
    AccessSummary,
    checked_access_name,
    expiry,
)

logger = logging.getLogger(__name__)

# The roles a user may give a new access; `None` asks for the terminal, whose user is not known.
type Offer = Callable[[str | None], tuple[AccessRole, ...]]


def _order(access: AccessSummary) -> tuple[str, str]:
    return access.user, access.name


class ListAccesses:
    """`dir access [--user <name>]`: one's own accesses; of every user for administrators.

    Args:
        store: The accesses.
        offer: The roles a user may give a new access.
        now: The current time, which tells the expired ones.
    """

    def __init__(self, store: AccessStore, offer: Offer, now: Callable[[], datetime]) -> None:
        self._store = store
        self._offer = offer
        self._now = now

    def __call__(
        self,
        user: str | None = None,
        *,
        requester: Requester,
        limit: int | None = None,
        after: str | None = None,
    ) -> AccessList:
        """Returns one page of the accesses, by user and name, with what a new one can be.

        Raises:
            NotAllowedError: Someone who is no administrator names another user.
            InvocationError: The cursor is not valid.
        """
        if user is not None and user != requester.account and not requester.admin:
            raise NotAllowedError("not_allowed")
        whose = user if user is not None or requester.admin else requester.account
        now = self._now()
        ordered = [AccessSummary.of(a, now) for a in self._store.accesses(whose)]
        start = position(after, str, str)
        page, following = cut(behind(ordered, _order, start, descending=False), limit, _order)
        return AccessList(page, following, AccessOffer(self._offer(requester.account)))


class CreateAccess:
    """`new access <name> --role <role>`: a personal token or an OAuth client, shown once.

    Args:
        store: The accesses.
        accounts: The users.
        offer: The roles a user may give a new access.
        now: The current time, which the expiry counts from.
    """

    def __init__(
        self,
        store: AccessStore,
        accounts: AccountStore,
        offer: Offer,
        now: Callable[[], datetime],
    ) -> None:
        self._store = store
        self._accounts = accounts
        self._offer = offer
        self._now = now

    def __call__(  # noqa: PLR0913 - the command's arguments
        self,
        name: str,
        *,
        role: str,
        kind: str = AccessKind.TOKEN,
        days: int | None = None,
        never: bool = False,
        user: str | None = None,
        requester: Requester,
        dry_run: bool = False,
    ) -> AccessReport:
        """Creates the access and returns its token, or its client ID and secret, this once.

        Raises:
            InvocationError: The terminal names no user, or both `days` and `never` are given.
            NotAllowedError: A user names another user; only the terminal creates for others.
            NotFoundError: The named user does not exist.
            DomainError: The name is invalid or taken, the role lies outside the user's, or the
                days lie outside 1 to 3650.
        """
        owner = existing(self._accounts, _creator(user, requester)).name
        name = checked_access_name(name)
        if self._store.find(owner, name) is not None:
            raise DomainError("access_exists", access=name, user=owner)
        roles = self._offer(owner)
        if role not in {r.name for r in roles}:
            raise DomainError(
                "access_role_not_allowed",
                role=role,
                user=owner,
                roles=", ".join(r.name for r in roles),
            )
        now = self._now()
        expires = expiry(now, days, never=never)
        chosen = AccessKind(kind)
        if dry_run:
            planned = AccessSummary(name, owner, chosen, role, now, expires, None, expired=False)
            return AccessReport(planned)
        created = self._store.create(
            user=owner, name=name, kind=chosen, role=role, expires=expires, now=now
        )
        logger.info(Event.ACCESS_CREATED, extra=_fields(created.access, requester))
        return AccessReport(
            AccessSummary.of(created.access, now),
            changed=True,
            token=created.token,
            client_id=created.client_id,
            secret=created.secret,
        )


class RevokeAccess:
    """`del access <name> [--user <name>]`: the access stops working at once.

    Args:
        store: The accesses.
        now: The current time.
    """

    def __init__(self, store: AccessStore, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def __call__(
        self,
        name: str,
        user: str | None = None,
        *,
        requester: Requester,
        dry_run: bool = False,
    ) -> AccessReport:
        """Revokes the access: its token, or its client and every token the client got.

        Raises:
            InvocationError: The terminal names no user.
            NotAllowedError: Someone who is no administrator names another user.
            NotFoundError: The user has no access of this name.
        """
        owner = target(user, requester, "del access")
        access = self._store.find(owner, name)
        if access is None:
            raise NotFoundError("access_unknown", access=name, user=owner)
        summary = AccessSummary.of(access, self._now())
        if dry_run:
            return AccessReport(summary)
        self._store.revoke(access)
        logger.info(Event.ACCESS_REVOKED, extra=_fields(access, requester) | {"reason": "revoked"})
        return AccessReport(summary, changed=True)


class ClientConsent(Protocol):
    """What the consent page of an MCP client asks (UI-03, MCP-05): part of the sign-in."""

    def roles(self, user: str) -> tuple[AccessRole, ...]:
        """The roles the user may give the connection: within their own, never `admin`."""
        ...

    def allow(
        self,
        client_id: str,
        *,
        role: str,
        days: int | None = None,
        never: bool = False,
        requester: Requester,
    ) -> Access:
        """Connects the client for the requester, with the chosen role and expiry."""
        ...


class ConnectClient:
    """The consent page's "Allow" (UI-03, MCP-05): a user connects an MCP client.

    The page asked for the user's password shortly before, as for every access the user creates
    (SEC-09). Allowing the same client again replaces the connection: new role and expiry, the old
    tokens revoked.

    Args:
        store: The accesses.
        offer: The roles a user may give a new access.
        now: The current time, which the expiry counts from.
    """

    def __init__(self, store: AccessStore, offer: Offer, now: Callable[[], datetime]) -> None:
        self._store = store
        self._offer = offer
        self._now = now

    def roles(self, user: str) -> tuple[AccessRole, ...]:
        """The roles the user may give the connection: within their own, never `admin`."""
        return self._offer(user)

    def allow(
        self,
        client_id: str,
        *,
        role: str,
        days: int | None = None,
        never: bool = False,
        requester: Requester,
    ) -> Access:
        """Connects the client for the requester, with the chosen role and expiry.

        Raises:
            InvocationError: Both `days` and `never` are given.
            DomainError: The role lies outside the user's, or the days outside 1 to 3650.
        """
        owner = str(requester.account)
        roles = self._offer(owner)
        if role not in {r.name for r in roles}:
            raise DomainError(
                "access_role_not_allowed",
                role=role,
                user=owner,
                roles=", ".join(r.name for r in roles),
            )
        now = self._now()
        connection, replaced = self._store.connect(
            user=owner,
            client_id=client_id,
            role=role,
            expires=expiry(now, days, never=never),
            now=now,
        )
        logger.info(
            Event.ACCESS_CREATED,
            extra=_fields(connection, requester) | {"reason": "consent", "replaced": replaced},
        )
        return connection


def _creator(user: str | None, requester: Requester) -> str:
    """The user a new access is for: one's own; a named one only from the terminal.

    Raises:
        InvocationError: The terminal names no user; it has none of its own.
        NotAllowedError: A user names another user, also an administrator.
    """
    if requester.terminal:
        if user is None:
            raise InvocationError("account_needed", command="new access <name> --user <user>")
        return user
    if user is not None and user != requester.account:
        raise NotAllowedError("access_for_other")
    return str(requester.account)


def _fields(access: Access, requester: Requester) -> dict[str, object]:
    """The event's fields: whose access, which, and who acted; never a token (LOG-06)."""
    return {
        "user": access.user,
        "access": access.name,
        "kind": access.kind.value,
        "role": access.role,
        "by": requester.account or "terminal",
    }
