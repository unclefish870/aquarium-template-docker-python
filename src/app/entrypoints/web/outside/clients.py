"""Which MCP clients may come over the network, and how they learn the way (MCP-05, SEC-09).

Building block `external-access`. An MCP client signs a user in with the authorization code
(RFC 6749, PKCE); before that it needs a client ID. It gets one in two ways, each only as far as
an administrator allows it with a setting, read at each request:

- `mcp.client_ids` lists the addresses of client metadata documents (CIMD) that may serve as a
  client ID; django-oauth-toolkit fetches such a document on first sight (SSRF-safe, 5 s, 16 KB).
- `mcp.open_registration` lets any client register itself (RFC 7591), at most
  `REGISTRATIONS_PER_HOUR` per address; one nobody allowed within a week goes (DAT-17).

Either way a user still allows each client on the consent page (consent.py). A redirect address
is `https`, or `http` to the user's own computer (RFC 8252), which a native client such as
Claude Code listens on; the validator checks it at every sign-in as well.
"""

import ipaddress
import logging
from http import HTTPStatus
from typing import Any
from urllib.parse import urlsplit

from django.core.cache import cache
from django.http import HttpRequest, HttpResponse, JsonResponse
from oauth2_provider.views import OAuthServerMetadataView
from oauth2_provider.views.dynamic_client_registration import (
    DynamicClientRegistrationManagementView,
    DynamicClientRegistrationView,
)

from app.entrypoints.web.outside.door import client_address, refused
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import SITE, site
from app.kernel.events import Event
from app.kernel.settings import McpSettings
from app.modules.accounts.accesses import Refusal
from app.platform.files import parse_json, parse_received_json

logger = logging.getLogger(__name__)

# How many clients one address may register per hour.
REGISTRATIONS_PER_HOUR = 10
_HOUR = 3600
# The grant a registering client may ask for: the authorization code, with its refresh tokens.
_GRANTS = frozenset({"authorization_code", "refresh_token"})


def redirect_allowed(uri: str) -> bool:
    """Whether a client may send a user back to this address (MCP-05).

    `https` anywhere; `http` only to the user's own computer: `localhost` or a loopback address,
    on any port (RFC 8252).
    """
    parts = urlsplit(uri)
    host = parts.hostname
    if not host or parts.username is not None:
        return False
    if parts.scheme == "https":
        return True
    if parts.scheme != "http":
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def mcp_settings(web: Site) -> McpSettings:
    """The MCP settings as the core database says now: an administrator's change counts at once."""
    return web.parts.live.current().mcp


class OpenRegistration:
    """django-oauth-toolkit's check before a client registers (RFC 7591).

    `mcp.open_registration`, as it is now.
    """

    def has_permission(self, request: HttpRequest) -> bool:
        """Whether registering is on now."""
        return mcp_settings(site(request)).open_registration


class AllowedClientIds:
    """django-oauth-toolkit's check before it fetches a client metadata document.

    `mcp.client_ids`, as it is now.
    """

    def has_permission(self, request: Any, client_id: str) -> bool:  # Any: oauthlib's request
        """Whether an administrator listed this address."""
        return client_id in mcp_settings(request.headers[SITE]).client_ids


def client_id_allowed(web: Site, client_id: str) -> bool:
    """Whether a client that came by its metadata document is still listed in `mcp.client_ids`."""
    return client_id in mcp_settings(web).client_ids


class ServerMetadata(OAuthServerMetadataView):  # type: ignore[misc]  # the toolkit has no types
    """The metadata of the authorization server (RFC 8414) as the settings say now.

    `registration_endpoint` only while clients may register themselves, and
    `client_id_metadata_document_supported` only while an administrator listed a client: a client
    then takes another way at once.
    """

    def get(self, request: HttpRequest, *args: object, **kwargs: object) -> HttpResponse:
        """The toolkit's document, with what the settings allow."""
        answer = super().get(request, *args, **kwargs)
        document = parse_json(answer.content.decode())
        mcp = mcp_settings(site(request))
        if not mcp.open_registration:
            document.pop("registration_endpoint", None)
        document["client_id_metadata_document_supported"] = bool(mcp.client_ids)
        fresh = JsonResponse(document)
        for header in ("Access-Control-Allow-Origin",):
            if header in answer:
                fresh[header] = answer[header]
        return fresh


class Registration(DynamicClientRegistrationView):  # type: ignore[misc]  # the toolkit has no types
    """A client registers itself (RFC 7591), only while `mcp.open_registration` is on.

    At most `REGISTRATIONS_PER_HOUR` per address; only the authorization code, and only redirect
    addresses `redirect_allowed` accepts. The toolkit then stores the client.
    """

    def post(self, request: HttpRequest, *args: object, **kwargs: object) -> HttpResponse:
        """Registers the client, or says why not."""
        web = site(request)
        address = client_address(request)
        if not mcp_settings(web).open_registration:
            refused(None, Refusal.REGISTRATION, client=address)
            return _error(HTTPStatus.FORBIDDEN, "access_denied", web, "registration_off")
        wait = _counted(address)
        if wait:
            refused(None, Refusal.THROTTLED, client=address)
            answer = _error(HTTPStatus.TOO_MANY_REQUESTS, "slow_down", web, "registration_wait")
            answer["Retry-After"] = str(wait)
            return answer
        try:
            data = parse_received_json(request.body)
        except ValueError:
            data = None
        if isinstance(data, dict):
            grants = data.get("grant_types", ["authorization_code"])
            if not isinstance(grants, list) or not set(grants) <= _GRANTS:
                return _error(
                    HTTPStatus.BAD_REQUEST, "invalid_client_metadata", web, "registration_grant"
                )
            uris = data.get("redirect_uris")
            if isinstance(uris, list) and not all(
                isinstance(uri, str) and redirect_allowed(uri) for uri in uris
            ):
                return _error(
                    HTTPStatus.BAD_REQUEST, "invalid_redirect_uri", web, "registration_redirect"
                )
        stored: HttpResponse = super().post(request, *args, **kwargs)
        if stored.status_code == HTTPStatus.CREATED:
            registered = parse_json(stored.content.decode())
            logger.info(
                Event.MCP_CLIENT_REGISTERED,
                extra={"client": address, "client_name": str(registered.get("client_name", ""))},
            )
        return stored


def _counted(address: str) -> int:
    """Counts a registration of the address; the seconds it waits when it was one too many.

    In the cache every process shares; a cache that cannot count lets nobody register.
    """
    key = f"mcp_registrations:{address}"
    try:
        cache.add(key, 0, _HOUR)
        registrations = int(cache.incr(key))
    except ValueError:
        return _HOUR
    return _HOUR if registrations > REGISTRATIONS_PER_HOUR else 0


class Management(DynamicClientRegistrationManagementView):  # type: ignore[misc]  # no types
    """A registered client reads or deletes its registration (RFC 7592), but never changes it.

    A change would pass by every check of `Registration`, the grants, the redirect addresses and
    `mcp.open_registration` alike; a client that needs other metadata registers anew.
    """

    http_method_names = ("get", "delete", "options")  # PUT answers 405


def _error(status: HTTPStatus, error: str, web: Site, key: str) -> JsonResponse:
    """An error of RFC 7591, with the program's own description."""
    text = web.translator.text(f"error.{key}", most=REGISTRATIONS_PER_HOUR)
    return JsonResponse({"error": error, "error_description": text}, status=status)
