"""The program's middleware around Django's own (SEC-08, SEC-09, BAK-04).

`GuardMiddleware` comes first: the host name, the maintenance mode of a restore, the language, the
log line and `Cache-Control`, and an error page with an error ID for any error of a view.
`AccessMiddleware` comes last: the first account, the login, the administrator role. Django's
middleware in between adds the security headers, the CSP, sessions and the CSRF check. Below
`/api/` every answer of these is JSON instead of a page (UI-18).
"""

import logging
import time
from collections.abc import Callable, Mapping
from http import HTTPStatus

from django.conf import settings
from django.core.exceptions import BadRequest, PermissionDenied, SuspiciousOperation
from django.http import (
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseBase,
    HttpResponseRedirect,
)
from django.shortcuts import resolve_url
from django.template.loader import get_template
from django.urls import Resolver404, resolve
from django.utils import translation
from django.utils.http import urlencode

from app.entrypoints.web.api_answers import error_json, http_error, is_api
from app.entrypoints.web.assets import through_dev_server
from app.entrypoints.web.base_path import base_of
from app.entrypoints.web.openapi import SIGNED_OUT_HEADER
from app.entrypoints.web.protection import DEV_SERVER_POLICY, host_allowed
from app.entrypoints.web.site import Site
from app.entrypoints.web.texts import page_assets
from app.entrypoints.web.wsgi import site
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.modules.accounts import SIGN_OUT_KEY, SignOut, Theme
from app.platform import once
from app.platform.database import is_busy
from app.platform.meter import labels

logger = logging.getLogger(__name__)

# Pages anyone may open: the islands of the sign-in and the API calls of their forms (UI-03), what
# proxies and agents read (UI-02, UI-17), and what browsers fetch without the session: the icon,
# the service worker, the manifest (UI-05); with the block `external-access` the token of an OAuth
# client, the registration of an MCP client and the metadata of RFC 8414 and RFC 9728 (UI-18,
# MCP-05). The consent page `/o/authorize/` is not public: signed out, it leads to the sign-in.
PUBLIC = frozenset(
    {
        "health",
        "llms",
        "login",
        "setup",
        "logged_out",
        "api_sign_in",
        "api_sign_in_code",  # aquarium:block two-factor
        "api_sign_in_enroll",  # aquarium:block two-factor
        "api_setup",
        "api_setup_code",
        "api_setup_check",
        "api_setup_restore",
        "api_setup_preview",
        "api_setup_restored",
        "api_setup_uploads",  # guarded by the one-time code (transfer.py)
        "api_setup_upload",
        "icon",
        "icon_alert",
        "service_worker",
        "app_manifest",  # aquarium:block installable-app
        "app_icon",  # aquarium:block installable-app
        # aquarium:begin block external-access
        "oauth2_provider:token",
        "oauth2_provider:revoke-token",
        "oauth2_provider:dcr-register",
        "oauth2_provider:dcr-register-management",
        "oauth2_provider:oauth-server-metadata",
        "oauth2_provider:oauth-resource-metadata",
        "oauth2_provider:oauth-resource-metadata-mcp",
        # aquarium:end block external-access
    }
)
STATIC = "/static/"
# How long a page waits before it asks again during a restore.
MAINTENANCE_RETRY_SECONDS = 5

# Errors Django answers itself with 400, 403 and 404.
_DJANGO_ANSWERS = (BadRequest, Http404, PermissionDenied, SuspiciousOperation)

type View = Callable[..., HttpResponseBase]


def _route(request: HttpRequest) -> str:
    """The URL pattern that answered, so that `/metrics` has one series per page, not per path."""
    match = getattr(request, "resolver_match", None)
    return match.route if match is not None else "unmatched"


def staff_only[V: View](view: V) -> V:
    """Marks a view for administrators only (D2); others get 403."""
    view.staff_only = True  # type: ignore[attr-defined]  # a mark on the view that the middleware reads
    return view


class GuardMiddleware:
    """The checks before every request and the log line after it; `/health` passes none."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        """Checks the request, answers it in the interface's language and logs it (LOG-10)."""
        if request.path_info == "/health":
            return self.get_response(request)
        started = time.monotonic()
        web = site(request)
        with translation.override(web.translator.language):
            response = self._guarded(request, web)
        if request.is_secure():
            _secure_cookies(response)
        _cookies_below(response, base_of(request))
        if through_dev_server(web.app.paths.development, request.headers):
            # The attribute Django's csp_override sets; its middleware comes after this one.
            response._csp_config = DEV_SERVER_POLICY  # type: ignore[attr-defined]  # Django's own attribute, set by `csp_override`
        if not _asset(request):
            response.headers.setdefault("Cache-Control", "no-store")
            ms = (time.monotonic() - started) * 1000
            fields = {
                "method": request.method,
                "path": request.path,
                "status": response.status_code,
                "ms": round(ms),
            }
            series = labels(
                route=_route(request),
                method=_method(request),
                status=str(response.status_code),
            )

            def note() -> None:
                logger.info(Event.WEB_REQUEST, extra=fields)
                web.parts.metrics.meter.add("request", series, ms)

            # Once the answer goes out: a try whose commit lost comes again (web/once.py).
            once.when_answered(note)
        return response

    def _guarded(self, request: HttpRequest, web: Site) -> HttpResponseBase:
        host = request.META.get("HTTP_HOST") or request.META.get("SERVER_NAME", "")
        if not host_allowed(host, web.allowed_hosts):
            rejected(request, "host", host=host)
            return error_page(request, 400)
        if web.parts.maintenance() and not _asset(request):
            page: HttpResponse
            if is_api(request):
                page = http_error(503, web.translator.text("web.error.503"))
            else:
                page = whole_page(
                    request,
                    page_from_memory(
                        request,
                        "pages/maintenance.html",
                        {"seconds": MAINTENANCE_RETRY_SECONDS},
                        status=503,
                    ),
                )
            page.headers["Retry-After"] = str(MAINTENANCE_RETRY_SECONDS)
            return page
        response = self.get_response(request)
        if response.status_code == HTTPStatus.METHOD_NOT_ALLOWED:  # the program's own page
            page = error_page(request, HTTPStatus.METHOD_NOT_ALLOWED)
            page.headers["Allow"] = response.headers.get("Allow", "")
            return page
        return response

    def process_exception(self, request: HttpRequest, exception: Exception) -> HttpResponse | None:
        """Any error of a view: logged with an error ID, which the page names; never a traceback.

        Django's own answers (400, 403, 404) keep their pages (urls.py).
        """
        if isinstance(exception, _DJANGO_ANSWERS):
            return None
        text, error_id = site(request).failure(exception)
        # A write of code outside the program's adapters, such as the OAuth toolkit's, that lost
        # against other writers (DAT-11): the same request may be sent again.
        status = HTTPStatus.SERVICE_UNAVAILABLE if is_busy(exception) else 500
        if is_api(request):
            return error_json(status, text, ExitCode.UNEXPECTED, error_id)
        return error_page(request, status, text, error_id)


def _secure_cookies(response: HttpResponseBase) -> None:
    """Marks every cookie of an answer over HTTPS `Secure` (SEC-07): the session and CSRF ones.

    Per request rather than by a setting: a browser in the home network may still reach the
    program over plain HTTP, while one through the proxy with HTTPS never sends them in clear.
    HTTPS counts only directly or from a trusted proxy (entrypoints/web/proxies.py).
    """
    for morsel in response.cookies.values():
        morsel["secure"] = True


def _cookies_below(response: HttpResponseBase, base: str) -> None:
    """Limits every cookie of an answer below a reverse proxy's path to that path (SEC-07).

    Another program on the same host name never gets the session or the CSRF cookie. Per request,
    as `Secure`: directly at the container, without the path, the cookies stay at `/`. A cookie
    the answer deletes gets the same path, so that the browser finds the one it keeps.
    """
    if base:
        for morsel in response.cookies.values():
            morsel["path"] = f"{base}/"


class AccessMiddleware:
    """The login before every page that is not public (UI-02, D1, D2); the account's language."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        """Passes the request on; the check is made once the view is known.

        An address without a view needs the login too: only signed-in browsers
        learn which pages exist.
        """
        if not request.user.is_authenticated:
            if not _asset(request):
                try:
                    resolve(request.path_info)
                except Resolver404:
                    return _to_login(request)
            return self.get_response(request)
        # The account's pages and messages in its own language (UI-08).
        speaking = site(request).speaking(request.user.get_username())
        with speaking as language, translation.override(language):
            return self.get_response(request)

    def process_view(
        self,
        request: HttpRequest,
        view: View,
        _args: object,
        _kwargs: object,
    ) -> HttpResponseBase | None:
        """Sends to the first setup or the login, refuses administrator pages to others."""
        match = request.resolver_match
        if match is not None and match.view_name in PUBLIC:
            return None
        if request.user.is_authenticated:
            if getattr(view, "staff_only", False) and not getattr(request.user, "is_staff", False):
                raise PermissionDenied
            return None
        return _to_login(request)


def _to_login(request: HttpRequest) -> HttpResponse:
    """To the login, or to the first setup while no account exists; the API answers 401.

    A page the browser opened comes back after the login: its address goes along as `next`.
    """
    if is_api(request):
        response = http_error(401, site(request).translator.text("web.error.401"))
        response[SIGNED_OUT_HEADER] = signed_out_reason(request)
        return response
    if not site(request).parts.accounts_exist():
        return redirect(request, "setup")
    target = resolve_url("login")
    if request.method in {"GET", "HEAD"} and not request.headers.get("HX-Request"):
        # Without the base path: `next` is an address in the program (sign_in.next_page).
        target += "?" + urlencode({"next": request.get_full_path_info()})
    return redirect(request, target)


def signed_out_reason(request: HttpRequest) -> str:
    """Why a browser is not signed in (UI-03), for the page that says so.

    `signed-out` without a session cookie (signing out deletes it), the reason an ended session
    kept (the password changed elsewhere, the account was deleted), else `expired`.
    """
    if not request.COOKIES.get(settings.SESSION_COOKIE_NAME):
        return "signed-out"
    kept = request.session.get(SIGN_OUT_KEY)
    return kept if kept in {reason.value for reason in SignOut} else "expired"


def _asset(request: HttpRequest) -> bool:
    """The look: served during a restore too, cached by the browser."""
    return request.path_info.startswith(STATIC)


def redirect(request: HttpRequest, name: str) -> HttpResponse:
    """A redirect to a page's name or an address; for htmx `HX-Redirect`, the whole page changes."""
    target = resolve_url(name)
    if request.headers.get("HX-Request"):
        return HttpResponse(status=204, headers={"HX-Redirect": target})
    return HttpResponseRedirect(target)


def rejected(request: HttpRequest, reason: str, **fields: object) -> None:
    """Logs a refused request (SEC-08)."""
    logger.warning(Event.REQUEST_REJECTED, extra={"reason": reason, "path": request.path, **fields})


def error_page(
    request: HttpRequest, code: int, message: str | None = None, error_id: str | None = None
) -> HttpResponse:
    """The error page with the text of the status code, or the given message; JSON for the API.

    An unexpected error shows its error ID apart, to be copied (UI-03).
    """
    t = site(request).translator
    if message is None:
        key = f"web.error.{code}" if t.has(f"web.error.{code}") else "web.error.other"
        message = t.text(key)
    if is_api(request):
        return http_error(code, message)
    values = {"message": message, "code": code, "error_id": error_id}
    return whole_page(request, page_from_memory(request, "pages/error.html", values, code))


def page_from_memory(
    request: HttpRequest, template: str, values: Mapping[str, object], status: int
) -> HttpResponse:
    """An error or the maintenance page (UI-03), from what the program holds in memory alone.

    No database and no session: the pages show when /config/core.sqlite fails too, and during a
    restore. Django's context processors read the session, so none runs; the page knows the
    program, the language and the build's files, names no account, and follows the device's
    theme (its script takes the one the app showed last).
    """
    web = site(request)
    context = {
        "request": request,
        "program": web.app.program,
        "language": web.translator.language,
        "theme": Theme.SYSTEM.value,
        "assets": page_assets(request),
        "base": base_of(request),
        **values,
    }
    return HttpResponse(get_template(template).render(context), status=status)


def whole_page(request: HttpRequest, response: HttpResponse) -> HttpResponse:
    """A page that replaces the whole page, also when htmx asked for a part of it.

    The pages swap every answer, errors too (base.html); these headers point htmx at the frame
    of the page instead of the form that sent the request.
    """
    if request.headers.get("HX-Request"):
        response.headers["HX-Retarget"] = response.headers["HX-Reselect"] = "#page"
        response.headers["HX-Reswap"] = "outerHTML"
    return response


# The methods /metrics counts by name; any other a client sends counts as `other`, so that made-up
# methods never add rows to the table `metric` (DAT-17).
_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})


def _method(request: HttpRequest) -> str:
    method = str(request.method)
    return method if method in _METHODS else "other"
