"""The program's middleware around Django's own (SEC-08, SEC-09, BAK-04).

`GuardMiddleware` comes first: the host name, the maintenance mode of a restore, the language, the
log line and `Cache-Control`, and an error page with an error ID for any error of a view.
`AccessMiddleware` comes last: the first account, the login, the administrator role. Django's
middleware in between adds the security headers, the CSP, sessions and the CSRF check. Below
`/api/` every answer of these is JSON instead of a page (UI-18).
"""

import logging
import time
from collections.abc import Callable
from http import HTTPStatus

from django.core.exceptions import BadRequest, PermissionDenied, SuspiciousOperation
from django.http import (
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseBase,
    HttpResponseRedirect,
)
from django.shortcuts import render, resolve_url
from django.urls import Resolver404, resolve
from django.utils import translation
from django.utils.http import urlencode

from app.entrypoints.web.api_answers import error_json, http_error, is_api
from app.entrypoints.web.assets import through_dev_server
from app.entrypoints.web.protection import DEV_SERVER_POLICY, host_allowed
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import site
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.platform.meter import labels

logger = logging.getLogger(__name__)

# Pages anyone may open: the login itself, what proxies and agents read (UI-02, UI-17), and what
# browsers fetch without the session: the icon, the service worker, the manifest (UI-05).
PUBLIC = frozenset(
    {
        "health",
        "llms",
        "login",
        "setup",
        "setup_check",
        "icon",
        "service_worker",
        "app_manifest",  # aquarium:block installable-app
        "app_icon",  # aquarium:block installable-app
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
    view.staff_only = True  # type: ignore[attr-defined]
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
        if through_dev_server(web.app.paths.development, request.headers):
            # The attribute Django's csp_override sets; its middleware comes after this one.
            response._csp_config = DEV_SERVER_POLICY  # type: ignore[attr-defined]
        if not _asset(request):
            response.headers.setdefault("Cache-Control", "no-store")
            ms = (time.monotonic() - started) * 1000
            logger.info(
                Event.WEB_REQUEST,
                extra={
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                    "ms": round(ms),
                },
            )
            series = labels(
                route=_route(request),
                method=_method(request),
                status=str(response.status_code),
            )
            web.parts.metrics.meter.add("request", series, ms)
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
                    render(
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
        if is_api(request):
            return error_json(500, text, ExitCode.UNEXPECTED, error_id)
        return error_page(request, 500, text, error_id)


class AccessMiddleware:
    """The login before every page that is not public (UI-02, D1, D2)."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        """Passes the request on; the check is made once the view is known.

        An address without a view needs the login too: only signed-in browsers
        learn which pages exist.
        """
        if not request.user.is_authenticated and not _asset(request):
            try:
                resolve(request.path_info)
            except Resolver404:
                return _to_login(request)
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
        return http_error(401, site(request).translator.text("web.error.401"))
    from app.entrypoints.web.models import Account  # noqa: PLC0415 - after setup

    if not Account.objects.exists():
        return redirect(request, "setup")
    target = resolve_url("login")
    if request.method in {"GET", "HEAD"} and not request.headers.get("HX-Request"):
        target += "?" + urlencode({"next": request.get_full_path()})
    return redirect(request, target)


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
    return whole_page(request, render(request, "pages/error.html", values, status=code))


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
