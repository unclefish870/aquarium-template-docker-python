"""The second door of the API: accesses from outside with a bearer token (UI-18, SEC-09).

Building block `external-access`. django-oauth-toolkit hands out the tokens of OAuth clients
(client credentials, `/o/token/`, with the checks of validator.py); a personal access
token the program made itself. Below `/api/v1/` and for the OpenAPI document a request with
`Authorization: Bearer` is judged by its token alone: no session, no CSRF token, and the
requester is the access's user with what the access's role and the user's role both grant, never
`admin` (catalog/rights.py). Every other request keeps the session as before.
"""

import ipaddress
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus

# Any (QUA-02): Django's account and a session's stored data.
from typing import Any

from django.contrib.auth import get_user_model
from django.http import HttpRequest, HttpResponse, HttpResponseBase
from django.urls import Resolver404, resolve

from app.catalog.rights import outside_requester
from app.entrypoints.web.api_answers import http_error
from app.entrypoints.web.base_path import base_of
from app.entrypoints.web.openapi import DOCUMENT_PATH
from app.entrypoints.web.proxies import VIA_PROXY
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import site
from app.kernel.events import Event
from app.kernel.requester import Requester
from app.modules.accounts.accesses import Access, Door, Refusal
from app.platform import once
from app.platform.cache_blade import model_from_row, model_row
from app.platform.versions import ACCOUNTS, cached

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1/"
BEARER = "bearer"
# Where RFC 9728 tells a client how to get a token.
RESOURCE_METADATA = "/.well-known/oauth-protected-resource"
# The addresses an access reaches besides the catalog commands: their jobs, the downloads its role
# opens (UI-19), and what a client needs to read the answers, the OpenAPI document among them.
# Never the sign-in, the setup, the confirmation of the password, the uploads, the browser's
# reports, the event table or the workbench (UI-18). `x-aquarium` of the document says the same
# (openapi.OUTSIDE_PATHS); a test compares them.
OPEN_FROM_OUTSIDE = frozenset(
    {
        "api_job",
        "api_job_output",
        "api_session",
        "api_texts",
        "api_about",
        "api_settings_definition",
        "api_download",
        "api_openapi",
    }
)
# The client addresses that never pass a network: a call from them needs no HTTPS (SEC-07).
_LOOPBACK = ("127.0.0.0/8", "::1/128")


def access_of(request: HttpRequest) -> Access | None:
    """The access a request came through; `None` for a session."""
    found: Access | None = getattr(request, "access", None)
    return found


def requester_through(request: HttpRequest, user: object, access: Access) -> Requester:
    """The requester of a call through an access: its role ∩ the user's role of now (UI-18)."""
    return requester_of_access(site(request), getattr(user, "username", ""), access)


def requester_of_access(web: Site, name: str, access: Access) -> Requester:
    """The requester of an access's user: what the access's role and the user's grant now (UI-18).

    The API's door and MCP's over the network (MCP-02) ask the same; never `admin`.
    """
    found = web.parts.role(name)
    if found is None:
        return Requester(name, access.role, frozenset(), access=access.name)
    role, rights = found
    access_rights = web.parts.role_rights(access.role)
    return outside_requester(
        name,
        user_role=role,
        user_rights=rights,
        access_role=access.role,
        access_rights=access_rights,
        access=access.name,
    )


def client_address(request: HttpRequest) -> str:
    """The client's address, for the sign-in throttle and the log."""
    return str(request.META.get("REMOTE_ADDR") or "unknown")


def refused(access: Access | None, reason: Refusal, **fields: object) -> None:
    """Logs a refused call through an access (LOG-06); never its token."""
    named = {"user": access.user, "access": access.name} if access is not None else {}
    logger.warning(Event.ACCESS_REFUSED, extra={"reason": reason.value, **named, **fields})


@dataclass(frozen=True, slots=True)
class Turned:
    """Why a bearer token was turned away.

    Attributes:
        refusal: The reason, as the event `access_refused` names it.
        wait: The seconds the address waits, when it made too many wrong attempts.
    """

    refusal: Refusal
    wait: int = 0


class BearerCheck:
    """Signs a call in by its bearer token: the API's door and MCP's over the network share it.

    Args:
        now: The clock.
    """

    def __init__(self, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._now = now
        self._warned: set[int] = set()
        self._lock = threading.Lock()

    def sign_in(
        self, web: Site, token: str, address: str, door: Door
    ) -> tuple[Access, Any] | Turned:
        """The access and its active user, or why not; an unknown token counts against the address.

        Args:
            web: The site, with the sign-in throttle and the accesses.
            token: The bearer token, as the request sent it.
            address: The client's address, for the throttle and the log.
            door: Where the token is used: a token issued for the other door is refused.
        """
        wait = web.throttle.blocked(address)  # reads only: a working token writes nothing
        if wait:
            refused(None, Refusal.THROTTLED, client=address)
            return Turned(Refusal.THROTTLED, wait)
        store = web.parts.accesses
        token = token.strip()
        found = (
            store.check(token, self._now(), door, web.base_path)
            if store is not None and token
            else None
        )
        if found is None or isinstance(found, Refusal):
            refusal = found or Refusal.UNKNOWN
            # Only a token nobody issued is a guess; an expired one, or one for the other door,
            # proves a real token, and a forgotten script must not lock its address out (SEC-09).
            if refusal is Refusal.UNKNOWN:
                web.throttle.failed(address)
            refused(None, refusal, client=address)
            return Turned(refusal)
        user = active_user(found.user)
        if user is None:
            refused(found, Refusal.INACTIVE, client=address)
            return Turned(Refusal.INACTIVE)
        return found, user

    def admitted(
        self, web: Site, access: Access, address: str, *, secure: bool, via_proxy: bool
    ) -> None:
        """Notes a call the access may make: its first use, and a warning without HTTPS.

        `via_proxy` tells whether the call came through a trusted proxy (SEC-07): then the
        proxy spoke HTTP to its client, or did not say it spoke HTTPS.
        """
        store = web.parts.accesses
        if store is not None:
            at = self._now()

            def use() -> None:
                if store.used(access, at):
                    fields = {"user": access.user, "access": access.name}
                    logger.info(Event.ACCESS_FIRST_USED, extra=fields)

            # No part of any change: after the commit of a request that changes data (DAT-11).
            once.after_commit(use)
        if not secure and not _loopback(address):
            self._warn_once(access, address, "proxy" if via_proxy else "direct")

    def _warn_once(self, access: Access, address: str, via: str) -> None:
        """Warns once per process and access that a token travels without HTTPS (SEC-07)."""
        with self._lock:
            if access.id in self._warned:
                return
            self._warned.add(access.id)
        logger.warning(
            Event.ACCESS_WITHOUT_HTTPS,
            extra={"user": access.user, "access": access.name, "client": address, "via": via},
        )


class BearerMiddleware:
    """Signs a call below `/api/v1/` in by its bearer token; comes after Django's authentication."""

    def __init__(
        self,
        get_response: Callable[[HttpRequest], HttpResponseBase],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.get_response = get_response
        self._check = BearerCheck(now)

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        """Passes a request without a bearer token on; judges one with a token by it alone."""
        scheme, _, token = request.META.get("HTTP_AUTHORIZATION", "").partition(" ")
        if scheme.lower() != BEARER or not _behind_the_door(request.path_info):
            return self.get_response(request)
        web = site(request)
        address = client_address(request)
        signed_in = self._check.sign_in(web, token, address, Door.API)
        if isinstance(signed_in, Turned):
            if signed_in.refusal == Refusal.THROTTLED:
                answer = _unauthorized(
                    request,
                    web,
                    HTTPStatus.TOO_MANY_REQUESTS,
                    "access_wait",
                    seconds=signed_in.wait,
                )
                answer["Retry-After"] = str(signed_in.wait)
                return answer
            return _unauthorized(request, web, HTTPStatus.UNAUTHORIZED, "access_token_invalid")
        found, user = signed_in
        if not open_from_outside(request.path_info):
            refused(found, Refusal.ADDRESS, path=request.path)
            text = web.translator.text("error.access_closed")
            return http_error(HTTPStatus.FORBIDDEN, text)
        request.user = request._cached_user = user  # type: ignore[attr-defined]  # Django's authentication reads them
        request.access = found  # type: ignore[attr-defined]  # the door's mark for the API
        request._dont_enforce_csrf_checks = True  # type: ignore[attr-defined]  # Django's CSRF check reads it
        via_proxy = bool(request.META.get(VIA_PROXY))
        self._check.admitted(web, found, address, secure=request.is_secure(), via_proxy=via_proxy)
        return self.get_response(request)


def _unauthorized(
    request: HttpRequest, web: Site, status: HTTPStatus, key: str, **values: object
) -> HttpResponse:
    """401 (or 429) with `WWW-Authenticate`, which names where to get a token (RFC 6750, 9728)."""
    answer = http_error(status, web.translator.text(f"error.{key}", **values))
    # RFC 9728: at the root of the host, with the base path behind (SEC-07, base_path.py).
    metadata = request.build_absolute_uri(f"{RESOURCE_METADATA}{base_of(request)}")
    error = ' error="invalid_token",' if status == HTTPStatus.UNAUTHORIZED else ""
    answer["WWW-Authenticate"] = f'Bearer{error} resource_metadata="{metadata}"'
    return answer


def active_user(name: str) -> Any:  # Any (QUA-02): Django's account
    """The access's user, from the process's cache per version of the accounts; `None` if off.

    The cache keeps the account's row, never the object (platform/cache_blade.py).
    """
    model = get_user_model()

    def read() -> dict[str, Any] | None:
        return model_row(model._default_manager.filter(username=name, is_active=True).first())

    return cached(ACCOUNTS, f"active:{name}", read, lambda row: model_from_row(model, row))


def _behind_the_door(path: str) -> bool:
    """Whether a bearer token counts for this address: the API, and its OpenAPI document."""
    return path.startswith(API_PREFIX) or path == DOCUMENT_PATH


def open_from_outside(path: str) -> bool:
    """Whether an access reaches this address: a catalog command, or one of `OPEN_FROM_OUTSIDE`.

    An address without a view passes, and gets its 404.
    """
    try:
        match = resolve(path)
    except Resolver404:
        return True
    key = match.kwargs.get("key")
    return match.url_name in OPEN_FROM_OUTSIDE or (
        key is not None and match.url_name == f"api_{key}"
    )


def _loopback(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in ipaddress.ip_network(net) for net in _LOOPBACK)
