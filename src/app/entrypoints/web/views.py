"""The pages: `/health`, `/metrics`, `/llms.txt`, login, first account, settings, status (UI-13).

Every page calls the use cases of the wired program, the same ones the CLI calls (CLI-01); what the
settings and status pages show is in web/pages.py. Administrators (`is_staff`)
change settings and jobs; everyone signed in sees the status and changes their own password.
"""

import logging
from collections.abc import Mapping

from django.contrib import messages
from django.contrib.auth import authenticate, update_session_auth_hash
from django.contrib.auth import login as sign_in
from django.contrib.auth import logout as sign_out
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseBase
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from app.entrypoints.web import pages as shared
from app.entrypoints.web.accounts import client, confirm_password, requester
from app.entrypoints.web.llms import llms_txt
from app.entrypoints.web.metrics import CONTENT_TYPE as METRICS_TYPE
from app.entrypoints.web.metrics import metrics_text
from app.entrypoints.web.middleware import (
    error_page,
    rejected,
    staff_only,
)
from app.entrypoints.web.models import Account
from app.entrypoints.web.protection import code_matches
from app.entrypoints.web.serve import forget_setup_code
from app.entrypoints.web.settings import PASSWORD_MINIMUM
from app.entrypoints.web.site import Site
from app.entrypoints.web.texts import is_staff
from app.entrypoints.web.wsgi import site
from app.kernel.errors import AppError
from app.kernel.events import Event
from app.modules.accounts import AccountReport
from app.modules.system import HealthReport

logger = logging.getLogger(__name__)


@require_safe
def health(request: HttpRequest) -> HttpResponse:
    """For proxies and load balancers, without login (UI-02); never logged (LOG-10)."""
    healthy = site(request).call(HealthReport, "health").healthy
    text, code = ("healthy\n", 200) if healthy else ("unhealthy\n", 503)
    return HttpResponse(text, status=code, content_type="text/plain")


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
def theme(request: HttpRequest) -> HttpResponse:
    """The design tokens of ui.json as CSS (UI-11), without login: the login page needs them too."""
    response = HttpResponse(site(request).theme_css, content_type="text/css")
    response["Cache-Control"] = f"max-age={shared.THEME_MAX_AGE}"
    return response


@require_safe
def styleguide(request: HttpRequest) -> HttpResponse:
    """Every token and every component (UI-12); only in development mode, else 404."""
    web = site(request)
    if not web.app.paths.development:
        raise Http404
    return render(request, "pages/styleguide.html", shared.styleguide_page(web))


@require_safe
def index(_request: HttpRequest) -> HttpResponseBase:
    """The start page is the status page."""
    return redirect("status")


@require_http_methods(["GET", "HEAD", "POST"])
def login(request: HttpRequest) -> HttpResponseBase:
    """Signs in with name and password; failed attempts wait longer each time (SEC-09)."""
    web = site(request)
    if not Account.objects.exists():
        return redirect("setup")
    if request.method != "POST":  # HEAD too
        signed_in = request.user.is_authenticated
        return redirect("status") if signed_in else render(request, "pages/login.html")
    address = client(request)
    refused = _throttled(request, web, address, "pages/login.html")
    if refused:
        return refused
    name = request.POST.get("username", "")
    account = authenticate(request, username=name, password=request.POST.get("password", ""))
    if account is None:
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "login"})
        messages.error(request, web.translator.text("web.django.login.wrong"))
        return render(request, "pages/login.html", status=401)
    web.throttle.succeeded(address)
    sign_in(request, account)
    logger.info(Event.LOGIN_SUCCEEDED, extra={"client": address, "user": name})
    return redirect("status")


@require_http_methods(["GET", "HEAD", "POST"])
def setup(request: HttpRequest) -> HttpResponseBase:
    """Creates the first account, an administrator, as `web.password_setup` allows (PLN-05)."""
    web = site(request)
    mode = web.app.settings.web.password_setup
    if Account.objects.exists():
        return redirect("login")
    values = {"mode": mode, "minimum": PASSWORD_MINIMUM}
    if request.method != "POST" or mode == "terminal":
        return render(request, "pages/setup.html", values)
    address = client(request)
    refused = _throttled(request, web, address, "pages/setup.html", values)
    if refused:
        return refused
    if mode == "code" and not code_matches(web.setup_code, request.POST.get("code", "")):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "setup"})
        messages.error(request, web.translator.text("web.setup.wrong_code"))
        return render(request, "pages/setup.html", values, status=401)
    web.throttle.succeeded(address)  # the code was right; the password rules are no guess
    account = Account(username=request.POST.get("username", "").strip())
    account.is_staff = account.is_superuser = True
    if not _new_password(request, web, account):
        return render(request, "pages/setup.html", values, status=400)
    if _save_first(account):
        web.setup_code = None
        forget_setup_code(web.app)
        sign_in(request, account)
    return redirect("status")


def _save_first(account: Account) -> bool:
    """Saves the first account; `False` if another browser was quicker, then the login follows."""
    with transaction.atomic():
        if Account.objects.exists():
            return False
        account.save()
    return True


@require_POST
def logout(request: HttpRequest) -> HttpResponseBase:
    """Ends the session."""
    sign_out(request)
    return redirect("login")


@require_http_methods(["GET", "HEAD", "POST"])
def settings_page(request: HttpRequest) -> HttpResponseBase:
    """The changeable settings (`set`) for administrators, and the account's own password."""
    web = site(request)
    if request.method == "POST":
        return _change_setting(request, web)
    fields = shared.setting_fields(web) if is_staff(request.user) else []
    return render(request, "pages/settings.html", {"fields": fields, "minimum": PASSWORD_MINIMUM})


def _change_setting(request: HttpRequest, web: Site) -> HttpResponseBase:
    """Stores a value or goes back to the default, like `set <key> <value>` and `--reset`."""
    if not is_staff(request.user):
        return error_page(request, 403)
    key = request.POST.get("key", "")
    value = None if "reset" in request.POST else request.POST.get("value", "")
    try:
        messages.success(
            request, shared.change_setting(web, key, value, requester=requester(request))
        )
    except AppError as error:
        messages.error(request, web.report(error))
    return redirect("settings")


@require_POST
def change_password(request: HttpRequest) -> HttpResponseBase:
    """Replaces the account's own password with `edit password`, after its current one.

    Other browsers signed in to the account are signed out; this one stays signed in.
    """
    web = site(request)
    outcome = confirm_password(request, web, request.POST.get("current", ""))
    if outcome.wait:
        messages.error(request, web.translator.text("web.login.wait", seconds=outcome.wait))
        return redirect("settings")
    if not outcome.confirmed:
        messages.error(request, web.translator.text("web.password.wrong_current"))
        return redirect("settings")
    new = request.POST.get("password", "")
    if new != request.POST.get("repeat", ""):
        messages.error(request, web.translator.text("web.password.mismatch"))
        return redirect("settings")
    try:
        web.call(AccountReport, "edit_password", new, requester=requester(request), confirmed=True)
    except AppError as error:
        messages.error(request, web.report(error))
        return redirect("settings")
    account = request.user
    if isinstance(account, Account):
        account.refresh_from_db()  # the use case changed the password on another instance
        update_session_auth_hash(request, account)  # this browser stays signed in
    messages.success(request, web.translator.text("web.django.password.saved"))
    return redirect("settings")


@require_safe
def status(request: HttpRequest) -> HttpResponse:
    """The status page (UI-13): system, jobs, the last backup, recent events."""
    page = shared.status_page(site(request))
    return render(request, "pages/status.html", page)


@require_safe
def jobs_part(request: HttpRequest) -> HttpResponse:
    """The jobs section alone, for htmx polling while jobs run (UI-02)."""
    return render(request, "pages/parts/jobs.html", {"jobs": shared.jobs_view(site(request))})


@staff_only
@require_POST
def resume_job(request: HttpRequest, job: int) -> HttpResponseBase:
    """Puts an interrupted job back into the queue, like `resume job` (DAT-10)."""
    web = site(request)
    try:
        message, started = shared.resume_job(web, job, requester=requester(request))
        (messages.success if started else messages.error)(request, message)
    except AppError as error:
        messages.error(request, web.report(error))
    return redirect("status")


@staff_only
@require_POST
def stop_job(request: HttpRequest, job: int) -> HttpResponseBase:
    """Asks a running job to stop, like `stop job` (DAT-10)."""
    web = site(request)
    try:
        messages.success(request, shared.stop_job(web, job, requester=requester(request)))
    except AppError as error:
        messages.error(request, web.report(error))
    return redirect("status")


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


def _new_password(request: HttpRequest, web: Site, account: Account) -> bool:
    """Sets the form's new password on the account, unsaved; returns whether it was accepted.

    The two entries must match and pass Django's password rules, whose messages are shown.
    """
    new = request.POST.get("password", "")
    if new != request.POST.get("repeat", ""):
        messages.error(request, web.translator.text("web.password.mismatch"))
        return False
    try:
        if account.pk is None:  # a new account: its name too
            account.full_clean(exclude=["password"])
        validate_password(new, account)
    except ValidationError as error:
        for message in error.messages:
            messages.error(request, message)
        return False
    account.set_password(new)
    return True


def _throttled(
    request: HttpRequest,
    web: Site,
    address: str,
    template: str,
    values: Mapping[str, object] | None = None,
) -> HttpResponse | None:
    wait = web.throttle.wait(address)
    if not wait:
        return None
    messages.error(request, web.translator.text("web.login.wait", seconds=wait))
    return render(request, template, values, status=429)
