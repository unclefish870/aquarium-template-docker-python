"""The program's middleware around Django's own (SEC-08, SEC-09, BAK-04).

`GuardMiddleware` comes first: the host name, the maintenance mode of a restore, the language, the
log line and `Cache-Control`, and an error page with an error ID for any error of a view.
`AccessMiddleware` comes last: the first account, the login, the administrator role. Django's
middleware in between adds the security headers, the CSP, sessions and the CSRF check.
"""

import logging
import time
from collections.abc import Callable
from http import HTTPStatus

from django.core.exceptions import BadRequest, PermissionDenied, SuspiciousOperation
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseBase
from django.shortcuts import render, resolve_url
from django.urls import Resolver404, resolve
from django.utils import translation

from app.entrypoints.web.protection import host_allowed
from app.entrypoints.web.site import Site
from app.entrypoints.web_django.site import site
from app.kernel.events import Event

logger = logging.getLogger(__name__)

# Pages anyone may open: the login itself, and what proxies and agents read (UI-02, UI-17).
PUBLIC = frozenset({"health", "llms", "login", "setup", "theme"})
STATIC = "/static/"
THEME = "/theme.css"
# How long a page waits before it asks again during a restore.
MAINTENANCE_RETRY_SECONDS = 5

# Errors Django answers itself with 400, 403 and 404.
_DJANGO_ANSWERS = (BadRequest, Http404, PermissionDenied, SuspiciousOperation)

type View = Callable[..., HttpResponseBase]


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
        if not _asset(request):
            response.headers.setdefault("Cache-Control", "no-store")
            logger.info(
                Event.WEB_REQUEST,
                extra={
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                    "ms": round((time.monotonic() - started) * 1000),
                },
            )
        return response

    def _guarded(self, request: HttpRequest, web: Site) -> HttpResponseBase:
        host = request.META.get("HTTP_HOST") or request.META.get("SERVER_NAME", "")
        if not host_allowed(host, web.allowed_hosts):
            rejected(request, "host", host=host)
            return error_page(request, 400)
        if web.parts.maintenance() and not _asset(request):
            page = render(
                request,
                "pages/maintenance.html",
                {"seconds": MAINTENANCE_RETRY_SECONDS},
                status=503,
            )
            page.headers["Retry-After"] = str(MAINTENANCE_RETRY_SECONDS)
            return page
        response = self.get_response(request)
        if response.status_code == HTTPStatus.METHOD_NOT_ALLOWED:  # the program's page, as Flask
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
        return error_page(request, 500, site(request).report(exception))


class AccessMiddleware:
    """The login before every page that is not public (UI-02, D1, D2)."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        """Passes the request on; the check is made once the view is known.

        An address without a view needs the login too, as with Flask: only signed-in browsers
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
    """To the login, or to the first setup while no account exists."""
    from app.entrypoints.web_django.models import Account  # noqa: PLC0415 - after setup

    return redirect(request, "login" if Account.objects.exists() else "setup")


def _asset(request: HttpRequest) -> bool:
    """The look: served during a restore too, cached by the browser."""
    return request.path_info == THEME or request.path_info.startswith(STATIC)


def redirect(request: HttpRequest, name: str) -> HttpResponse:
    """A redirect; for htmx `HX-Redirect`, so that the whole page changes, not a part of it."""
    target = resolve_url(name)
    if request.headers.get("HX-Request"):
        return HttpResponse(status=204, headers={"HX-Redirect": target})
    return HttpResponse(status=302, headers={"Location": target})


def rejected(request: HttpRequest, reason: str, **fields: object) -> None:
    """Logs a refused request (SEC-08)."""
    logger.warning(Event.REQUEST_REJECTED, extra={"reason": reason, "path": request.path, **fields})


def error_page(request: HttpRequest, code: int, message: str | None = None) -> HttpResponse:
    """The error page with the text of the status code, or the given message."""
    t = site(request).translator
    if message is None:
        key = f"web.error.{code}" if t.has(f"web.error.{code}") else "web.error.other"
        message = t.text(key)
    return render(request, "pages/error.html", {"message": message}, status=code)
