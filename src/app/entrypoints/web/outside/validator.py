"""django-oauth-toolkit's checks at `/o/authorize/` and `/o/token/`, with the program's accesses.

Building block `external-access` (UI-18, MCP-05, SEC-09). A module of its own, which the toolkit
imports by its name once Django is set up: the toolkit's validator needs its models.
"""

from datetime import UTC, datetime

# Any (QUA-02): oauthlib's request and the toolkit's objects bring no types.
from typing import Any

from oauth2_provider.oauth2_validators import OAuth2Validator

from app.entrypoints.web.outside.clients import client_id_allowed, redirect_allowed
from app.entrypoints.web.outside.door import active_user, refused
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import SITE
from app.modules.accounts.accesses import Access, Refusal

_CLIENT_CREDENTIALS = "client_credentials"


class Validator(OAuth2Validator):  # type: ignore[misc]  # the toolkit has no types
    """django-oauth-toolkit's checks, with the program's accesses (UI-18, MCP-05).

    Client credentials: a client signs in only while its access exists, works and its user is
    active; a wrong secret counts in the sign-in throttle of the address (SEC-09). Its token is the
    access's user's, and its scope is the access's role, whatever the client asks for.

    Authorization code: an MCP client sends the user back only to `https` or to the user's own
    computer; a client that came by its metadata document only while `mcp.client_ids` lists it.
    A code and a refresh token give a token only while the user's connection with the client
    exists, works and the user is active: revoking it, or its expiry, ends the refresh tokens too.
    """

    def authenticate_client(self, request: Any, *args: Any, **kwargs: Any) -> bool:
        """Checks the client's ID and secret, and with client credentials that its access works."""
        web: Site = request.headers[SITE]
        address = _address(request)
        if web.throttle.wait(address):
            refused(None, Refusal.THROTTLED, client=address)
            return False
        if not super().authenticate_client(request, *args, **kwargs):
            web.throttle.failed(address)
            refused(None, Refusal.UNKNOWN, client=address)
            return False
        if request.grant_type == _CLIENT_CREDENTIALS:
            access = _client_access(web, _client_id(request))
            if access is None:
                web.throttle.failed(address)
            if not _works(access, address):
                return False
        # an MCP client: its user's connection decides with the code or the refresh token. A
        # client's secret ends the attempt but never forgets the address's failures: it is no
        # user's password, and a working one must not reset the waits of a guessed one (SEC-09).
        web.throttle.passed(address)
        return True

    def validate_scopes(
        self,
        client_id: str,
        scopes: list[str],
        _client: Any,
        request: Any,
        *_args: Any,
        **_kwargs: Any,
    ) -> bool:
        """With client credentials only the access's role is a scope it may ask for.

        An MCP client may ask for any: the user chooses the role on the consent page, and the
        connection's role is what counts at the door.
        """
        if request.grant_type != _CLIENT_CREDENTIALS:
            return True
        access = _client_access(request.headers[SITE], _client_id(request) or client_id)
        return access is not None and set(scopes) <= {access.role}

    def get_default_scopes(
        self, client_id: str, request: Any, *_args: Any, **_kwargs: Any
    ) -> list[str]:
        """The access's role, when the client names no scope."""
        access = _client_access(request.headers[SITE], _client_id(request) or client_id)
        return [] if access is None else [access.role]

    def validate_redirect_uri(
        self, client_id: str, redirect_uri: str, request: Any, *args: Any, **kwargs: Any
    ) -> bool:
        """A registered address, `https` or to the user's own computer (RFC 8252)."""
        return redirect_allowed(redirect_uri) and bool(
            super().validate_redirect_uri(client_id, redirect_uri, request, *args, **kwargs)
        )

    def get_default_redirect_uri(
        self, client_id: str, request: Any, *args: Any, **kwargs: Any
    ) -> str | None:
        """The client's only address, when the request names none; checked as above."""
        found = super().get_default_redirect_uri(client_id, request, *args, **kwargs)
        return found if found and redirect_allowed(found) else None

    def validate_code(
        self, client_id: str, code: str, client: Any, request: Any, *args: Any, **kwargs: Any
    ) -> bool:
        """A code works only while its user's connection with the client does."""
        valid = super().validate_code(client_id, code, client, request, *args, **kwargs)
        return bool(valid) and _connected(request, client.client_id)

    def validate_refresh_token(
        self, refresh_token: str, client: Any, request: Any, *args: Any, **kwargs: Any
    ) -> bool:
        """A refresh token works only while its user's connection with the client does."""
        valid = super().validate_refresh_token(refresh_token, client, request, *args, **kwargs)
        return bool(valid) and _connected(request, client.client_id)

    def _load_application(self, client_id: str, request: Any) -> Any:
        """The client; one that came by its metadata document only while it stays allowed."""
        client = super()._load_application(client_id, request)
        if client is None or client.registration_source != client.RegistrationSource.CIMD:
            return client
        if client_id_allowed(request.headers[SITE], client_id):
            return client
        request.client = None
        return None

    def _create_access_token(
        self, expires: Any, request: Any, token: Any, source_refresh_token: Any = None
    ) -> Any:
        """The token of client credentials is the client's user's: the toolkit leaves it empty."""
        if request.grant_type == _CLIENT_CREDENTIALS and request.client is not None:
            request.user = request.client.user
        return super()._create_access_token(expires, request, token, source_refresh_token)


def _connected(request: Any, client_id: str) -> bool:  # Any (QUA-02): oauthlib's request
    """Whether a code's or refresh token's user still has a working connection with the client."""
    web: Site = request.headers[SITE]
    store = web.parts.accesses
    user = str(getattr(request.user, "username", ""))
    found = store.connection(user, client_id) if store is not None and user else None
    return _works(found, _address(request))


def _works(access: Access | None, address: str) -> bool:
    """Whether the access exists, has not expired and its user is active; logs why not."""
    if access is None:
        refused(None, Refusal.UNKNOWN, client=address)
        return False
    if access.expired(datetime.now(UTC)):
        refused(access, Refusal.EXPIRED, client=address)
        return False
    if active_user(access.user) is None:
        refused(access, Refusal.INACTIVE, client=address)
        return False
    return True


def _address(request: Any) -> str:  # Any (QUA-02): oauthlib's request
    return str(request.headers.get("REMOTE_ADDR") or "unknown")


def _client_id(request: Any) -> str | None:  # Any (QUA-02): oauthlib's request
    """The ID of the client that signed in: with HTTP Basic, oauthlib leaves `client_id` empty."""
    client = getattr(request, "client", None)
    found = getattr(client, "client_id", None) or getattr(request, "client_id", None)
    return None if found is None else str(found)


def _client_access(web: Site, client_id: str | None) -> Access | None:
    store = web.parts.accesses
    if store is None or not client_id:
        return None
    return store.by_client(client_id)
