"""The pages `/health`, `/metrics`, `/llms.txt` and settings; sign-in: sign_in.py.

Every page calls the use cases of the wired program, the same ones the CLI calls (CLI-01); what the
settings page shows is in web/pages.py. Administrators (`is_staff`) change settings; everyone
signed in changes their own password. Status, jobs, schedules and backups are pages of the Vue
app (UI-13).
"""

import logging

from django.http import Http404, HttpRequest, HttpResponse, HttpResponseBase
from django.shortcuts import redirect, render
from django.views.decorators.http import require_safe

from app.entrypoints.web import pages as shared
from app.entrypoints.web.llms import llms_txt
from app.entrypoints.web.metrics import CONTENT_TYPE as METRICS_TYPE
from app.entrypoints.web.metrics import metrics_text
from app.entrypoints.web.middleware import (
    error_page,
    rejected,
    staff_only,
)
from app.entrypoints.web.sign_in import APP
from app.entrypoints.web.wsgi import site
from app.modules.system import HealthReport

logger = logging.getLogger(__name__)


@require_safe
def health(request: HttpRequest) -> HttpResponse:
    """For proxies and load balancers, without login (UI-02); never logged (LOG-10).

    The maintenance page asks it with htmx; once the restore is done, the answer tells htmx to load
    the page again, which then is the one the browser wanted (UI-03).
    """
    web = site(request)
    healthy = web.call(HealthReport, "health").healthy
    text, code = ("healthy\n", 200) if healthy else ("unhealthy\n", 503)
    response = HttpResponse(text, status=code, content_type="text/plain")
    if request.headers.get("HX-Request") and not web.parts.maintenance():
        response.headers["HX-Refresh"] = "true"
    return response


@staff_only
@require_safe
def metrics(request: HttpRequest) -> HttpResponse:
    """The measurements for administrators, as plain text (LOG-13)."""
    return HttpResponse(metrics_text(site(request)), content_type=METRICS_TYPE)


@require_safe
def llms(request: HttpRequest) -> HttpResponse:
    """The guide for AI agents, without login (UI-17)."""
    web = site(request)
    text = llms_txt(web.app.program, web.app.commands, web.translator)
    return HttpResponse(text, content_type="text/plain")


@require_safe
def styleguide(request: HttpRequest) -> HttpResponse:
    """Every token and every component (UI-12); only in development mode, else 404."""
    web = site(request)
    if not web.app.paths.development:
        raise Http404
    return render(request, "pages/styleguide.html", shared.styleguide_page(web))


@require_safe
def index(_request: HttpRequest) -> HttpResponseBase:
    """The start page is the app (UI-05)."""
    return redirect(APP)


def csrf_failure(request: HttpRequest, reason: str = "") -> HttpResponse:  # noqa: ARG001
    """A state-changing request without the session's CSRF token (SEC-08)."""
    rejected(request, "csrf")
    return error_page(request, 400)


def bad_request(request: HttpRequest, exception: Exception) -> HttpResponse:  # noqa: ARG001
    """Django's 400, for example a request larger than `web.max_request_bytes`."""
    return error_page(request, 400)


def forbidden(request: HttpRequest, exception: Exception) -> HttpResponse:  # noqa: ARG001
    """Django's 403: an administrator page for someone else."""
    return error_page(request, 403)


def not_found(request: HttpRequest, exception: Exception) -> HttpResponse:  # noqa: ARG001
    """Django's 404."""
    return error_page(request, 404)


def server_error(request: HttpRequest) -> HttpResponse:
    """An error outside the views, which Django logs itself."""
    return error_page(request, 500, site(request).translator.text("web.error.unexpected"))
