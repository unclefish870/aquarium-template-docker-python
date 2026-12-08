"""Adapter: the accesses from outside in the core database (UI-18, SEC-09, block `external-access`).

django-oauth-toolkit keeps the tokens and the OAuth clients: a token only as its SHA-256
(`COMPLIANT_BCP_RFC9700_TOKEN_STORAGE`), a client secret with Django's password hasher. The table
`access` beside them names each access, its user, its role and its expiry. An MCP connection
names the client a user allowed (MCP-05): its tokens are the user's tokens of that client. Only
this adapter reaches those tables (UI-04).
"""

import hashlib
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from app.modules.accounts.domain.access import (
    Access,
    AccessKind,
    CreatedAccess,
    Door,
    Refusal,
    connection_name,
)
from app.platform.orm import retried, retrying, translated

# Django is imported inside the functions, once `ready` set it up (see django_accounts.py).
# ruff: noqa: PLC0415

# How often "last used" is written at most: a call is no write of its own (DAT-14).
USED_EVERY = timedelta(minutes=5)
# The expiry the toolkit keeps for a personal token that never expires.
NEVER = datetime(9999, 12, 31, tzinfo=UTC)
# Bytes of randomness of a personal access token.
TOKEN_BYTES = 32
# How long a rotated refresh token stays: a client that sends it again within this time loses
# every token of its sign-in (the toolkit's reuse protection), later it is only unknown.
ROTATED_KEPT = timedelta(days=7)


def checksum(token: str) -> str:
    """A token's SHA-256, as the toolkit stores it."""
    return hashlib.sha256(token.encode()).hexdigest()


def meant_for(resources: list[str] | None, door: Door, base: str = "") -> bool:
    """Whether a token with these resource indicators (RFC 8707) works at the door.

    A token that names none works at both doors: a personal token and one of client credentials.
    Only the path counts, so that one program behind several host names stays one resource; with
    a base path (`/aquarium`, SEC-07) the door's path below it counts too, as the program is the
    same through the reverse proxy and directly at the container.
    """
    if not resources:
        return True
    door_path = door.value.rstrip("/") + "/"
    prefixes = {door_path, f"{base.rstrip('/')}{door_path}"}
    return any(
        (urlsplit(uri).path.rstrip("/") + "/").startswith(tuple(prefixes)) for uri in resources
    )


class DjangoAccessStore:
    """The table `access` and the toolkit's tokens and clients.

    Args:
        ready: Sets Django up, once per process.
    """

    def __init__(self, ready: Callable[[], None]) -> None:
        self._ready = ready

    def check(self, token: str, now: datetime, door: Door, base: str = "") -> Access | Refusal:
        """The access of a bearer token that works at this door; why not, else."""
        from oauth2_provider.models import get_access_token_model

        self._ready()
        with translated():
            row = (
                get_access_token_model()
                .objects.select_related("application", "user")
                .filter(token_checksum=checksum(token))
                .first()
            )
            if row is None:
                return Refusal.UNKNOWN
            stored = _of_token(row)
        if stored is None:
            return Refusal.UNKNOWN
        access = _access(stored)
        if row.expires <= now or access.expired(now):
            return Refusal.EXPIRED
        if not meant_for(row.resource, door, base):
            return Refusal.RESOURCE
        return access

    def by_client(self, client_id: str) -> Access | None:
        """The access of an OAuth client."""
        self._ready()
        with translated():
            stored = (
                _rows()
                .filter(kind=AccessKind.CLIENT.value, application__client_id=client_id)
                .select_related("user", "application")
                .first()
            )
        return None if stored is None else _access(stored)

    def connection(self, user: str, client_id: str) -> Access | None:
        """A user's MCP connection with a client."""
        self._ready()
        with translated():
            stored = (
                _rows()
                .filter(
                    kind=AccessKind.CONNECTION.value,
                    user__username=user,
                    application__client_id=client_id,
                )
                .select_related("user", "application")
                .first()
            )
        return None if stored is None else _access(stored)

    def find(self, user: str, name: str) -> Access | None:
        """A user's access by its name."""
        self._ready()
        with translated():
            stored = (
                _rows()
                .filter(user__username=user, name=name)
                .select_related("user", "application")
                .first()
            )
        return None if stored is None else _access(stored)

    def accesses(self, user: str | None) -> tuple[Access, ...]:
        """The accesses of one user or of all, by user and name."""
        self._ready()
        with translated():
            rows = _rows().select_related("user", "application").order_by("user__username", "name")
            if user is not None:
                rows = rows.filter(user__username=user)
            return tuple(_access(row) for row in rows)

    def revoke(self, access: Access) -> None:
        """Deletes the toolkit's token or client; the row of `access` goes with it (CASCADE).

        A connection takes its user's tokens, refresh tokens and codes of its client along; the
        client stays for the other users that connected it.
        """
        self._ready()

        def revoked() -> None:
            row = _rows().filter(id=access.id).select_related("token", "application").first()
            if row is None:  # revoked meanwhile
                return
            if row.kind == AccessKind.CONNECTION.value:
                _forget_tokens(row.user_id, row.application_id)
                row.delete()
            elif row.application is not None:  # its tokens go with it
                row.application.delete()
            else:
                row.token.delete()

        with translated():
            retried(revoked)

    def connect(
        self,
        *,
        user: str,
        client_id: str,
        role: str,
        expires: datetime | None,
        now: datetime,
    ) -> tuple[Access, bool]:
        """Creates the user's connection with the client, or replaces the one there is.

        Replacing keeps the name, takes the new role and expiry, and revokes every token, refresh
        token and code the client got for the user before.

        Returns:
            The connection, and whether it replaced one.
        """
        from django.contrib.auth import get_user_model
        from oauth2_provider.models import get_application_model

        self._ready()

        def connected() -> tuple[Access, bool]:  # one transaction, run again after a conflict
            owner = get_user_model().objects.get(username=user)
            client = get_application_model().objects.get(client_id=client_id)
            mine = _rows().filter(user=owner)
            row = mine.filter(kind=AccessKind.CONNECTION.value, application=client).first()
            replaced = row is not None
            if row is not None:
                _forget_tokens(owner.pk, client.pk)
                row.role, row.expires, row.created, row.last_used = role, expires, now, None
                row.save()
            else:
                taken = set(mine.values_list("name", flat=True))
                row = _rows().create(
                    name=connection_name(client.name, taken),
                    user=owner,
                    kind=AccessKind.CONNECTION.value,
                    role=role,
                    created=now,
                    expires=expires,
                    application=client,
                )
            row.user, row.application = owner, client
            return _access(row), replaced

        with translated():
            return retried(connected)

    def forget_clients(self, before: datetime) -> int:
        """Removes the MCP clients registered before `before` that no user connected (DAT-17).

        Only clients that came by themselves: registered (RFC 7591) or by their metadata
        document. A client of client credentials always has its access.

        Returns:
            How many it removed.
        """
        from oauth2_provider.models import get_application_model

        model = get_application_model()
        sources = (model.RegistrationSource.DCR, model.RegistrationSource.CIMD)
        self._ready()
        with translated():
            unused = model.objects.filter(
                registration_source__in=sources,
                created__lt=before,
                aquarium_accesses__isnull=True,
            )
            _all, by_model = unused.delete()
        return int(by_model.get(model._meta.label, 0))

    def forget_tokens(self, now: datetime) -> int:
        """Removes the toolkit's rows that ended, so that its tables stay small (DAT-17).

        Each token fetch adds a row, a service with client credentials one per call: expired
        access tokens, ID tokens, codes and device codes go, and refresh tokens rotated more than
        `ROTATED_KEPT` ago, with those whose access token is gone. Two kinds of expired access
        token stay: a personal token, whose access shows it as expired until its user deletes it,
        and the one a refresh token still points at, one per sign-in of an MCP client, which the
        next refresh replaces. The toolkit's own `cleartokens` keeps rotated refresh tokens for
        ever while reuse protection is on and no refresh token expires.

        Returns:
            How many rows it removed.
        """
        from django.db.models import Q
        from oauth2_provider.models import (
            get_access_token_model,
            get_device_grant_model,
            get_grant_model,
            get_id_token_model,
            get_refresh_token_model,
        )

        self._ready()
        refresh, access = get_refresh_token_model(), get_access_token_model()
        ended = (
            (refresh, Q(revoked__lt=now - ROTATED_KEPT)),
            (refresh, Q(revoked__isnull=True, access_token__isnull=True)),
            (
                access,
                Q(expires__lt=now, refresh_token__isnull=True, aquarium_access__isnull=True),
            ),
            (get_id_token_model(), Q(expires__lt=now, access_token__isnull=True)),
            (get_grant_model(), Q(expires__lt=now)),
            (get_device_grant_model(), Q(expires__lt=now)),
        )
        with translated():
            return sum(_delete(model, rows) for model, rows in ended)

    def holding(self, role: str) -> int:
        """How many accesses have a custom role (`del role` refuses while any do)."""
        self._ready()
        with translated():
            return int(_rows().filter(role=role).count())

    def rename_role(self, role: str, name: str) -> None:
        """Moves the accesses with a role, their tokens and their codes, to its new name."""
        from oauth2_provider.models import get_access_token_model, get_grant_model

        self._ready()
        for attempt in retrying():
            with translated(), attempt:
                _rows().filter(role=role).update(role=name)
                get_access_token_model().objects.filter(scope=role).update(scope=name)
                get_grant_model().objects.filter(scope=role).update(scope=name)

    def used(self, access: Access, at: datetime) -> bool:
        """Writes "last used" when it is unset or older than `USED_EVERY`; tells the first use."""
        if access.last_used is not None and at - access.last_used < USED_EVERY:
            return False
        self._ready()

        def mark() -> bool:
            first = _rows().filter(id=access.id, last_used__isnull=True).update(last_used=at)
            if first:
                return True
            _rows().filter(id=access.id, last_used__lt=at - USED_EVERY).update(last_used=at)
            return False

        with translated():
            return retried(mark)

    def create(  # noqa: PLR0913 - what an access is made of
        self,
        *,
        user: str,
        name: str,
        kind: AccessKind,
        role: str,
        expires: datetime | None,
        now: datetime,
    ) -> CreatedAccess:
        """Creates the access with its token or its client, in one transaction."""
        from django.contrib.auth import get_user_model
        from oauth2_provider.generators import generate_client_secret
        from oauth2_provider.models import (
            get_access_token_model,
            get_application_model,
            set_token_value,
        )

        self._ready()

        def created() -> CreatedAccess:  # one transaction, run again after a conflict
            owner = get_user_model().objects.get(username=user)
            if kind is AccessKind.TOKEN:
                raw = secrets.token_urlsafe(TOKEN_BYTES)
                token = get_access_token_model()(
                    user=owner, scope=role, expires=expires or NEVER, application=None
                )
                set_token_value(token, raw)
                token.save()
                stored = _rows().create(
                    name=name,
                    user=owner,
                    kind=kind.value,
                    role=role,
                    created=now,
                    expires=expires,
                    token=token,
                )
                return CreatedAccess(_access(stored), token=raw)
            application = get_application_model()
            secret = generate_client_secret()
            client = application.objects.create(
                name=name,
                user=owner,
                client_type=application.CLIENT_CONFIDENTIAL,
                authorization_grant_type=application.GRANT_CLIENT_CREDENTIALS,
                client_secret=secret,
                hash_client_secret=True,
            )
            stored = _rows().create(
                name=name,
                user=owner,
                kind=kind.value,
                role=role,
                created=now,
                expires=expires,
                application=client,
            )
            return CreatedAccess(_access(stored), client_id=client.client_id, secret=secret)

        with translated():
            return retried(created)


def _of_token(token: Any) -> Any:  # Any (QUA-02): the toolkit's token, a row of `access`
    """The row of `access` a token belongs to; `None` if it belongs to none.

    A personal token has its own row. A client's token belongs to the client's access, and a
    token of a connected client to the connection of the token's user. A token without a user,
    such as the registration token of RFC 7591, belongs to none.
    """
    rows = _rows().select_related("user", "application")
    if token.application_id is None:
        return rows.filter(token=token).first()
    client = rows.filter(application_id=token.application_id, kind=AccessKind.CLIENT.value)
    found = client.first()
    if found is not None or token.user_id is None:
        return found
    return rows.filter(
        application_id=token.application_id,
        kind=AccessKind.CONNECTION.value,
        user_id=token.user_id,
    ).first()


def _delete(model: Any, rows: Any) -> int:  # Any (QUA-02): a toolkit model and its filter
    """Deletes the rows of a model that match, in one transaction; how many of the model's."""
    _all, by_model = retried(lambda: model.objects.filter(rows).delete())
    return int(by_model.get(model._meta.label, 0))


def _forget_tokens(user: object, client: object) -> None:
    """Deletes a user's tokens, refresh tokens and codes of a client."""
    from oauth2_provider.models import (
        get_access_token_model,
        get_grant_model,
        get_refresh_token_model,
    )

    for model in (get_refresh_token_model(), get_access_token_model(), get_grant_model()):
        model.objects.filter(user_id=user, application_id=client).delete()


def _rows() -> Any:  # Any (QUA-02): the model's manager
    from app.modules.accounts.adapters.accesses.models import Access as Row

    return Row.objects


def _access(row: Any) -> Access:  # Any (QUA-02): a row of `access`
    origin = None
    if row.kind == AccessKind.CONNECTION.value:
        client = row.application
        if client.registration_source == client.RegistrationSource.CIMD:
            origin = client.client_id
    return Access(
        row.id,
        row.name,
        row.user.username,
        AccessKind(row.kind),
        row.role,
        row.created,
        row.expires,
        row.last_used,
        origin,
    )
