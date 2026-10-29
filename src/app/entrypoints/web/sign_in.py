"""The sign-in pages (UI-03): the first account, the sign-in with its second factor, the sign-out.

Django renders them with htmx: a form sends itself with htmx and gets back the part of the page
that changes, with its message or the next step, or `HX-Redirect` into the app. Without htmx the
same forms work as ordinary ones. Failed attempts of every step wait longer each time (SEC-09).
"""

import logging
import time  # aquarium:block two-factor
from collections.abc import Mapping

from django.contrib import messages
from django.contrib.auth import authenticate
from django.contrib.auth import login as sign_in
from django.contrib.auth import logout as sign_out
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseBase
from django.shortcuts import render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from app.entrypoints.web.accounts import client
from app.entrypoints.web.middleware import redirect
from app.entrypoints.web.models import Account
from app.entrypoints.web.protection import code_matches
from app.entrypoints.web.serve import forget_setup_code
from app.entrypoints.web.settings import PASSWORD_MINIMUM
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import site
from app.kernel.errors import AppError  # aquarium:block two-factor
from app.kernel.events import Event
from app.kernel.requester import Requester  # aquarium:block two-factor

# aquarium:begin block two-factor
from app.modules.accounts.two_factor import TwoFactorReport, TwoFactorSetup
from app.platform.qr import path as qr_path

# aquarium:end block two-factor
logger = logging.getLogger(__name__)

# Where a sign-in leads without `next`.
APP = "/app/"
# Pages a sign-in never leads back to.
_NOT_NEXT = ("/login", "/setup", "/logout")
# aquarium:begin block two-factor
# The sign-in between the password and the second factor, in the session.
_PENDING = "aquarium_sign_in"
# How long the second step waits for its code.
PENDING_SECONDS = 300
# Screen pixels per module of the QR code.
QR_PIXELS = 4
# aquarium:end block two-factor

type Values = Mapping[str, object]


@require_http_methods(["GET", "HEAD", "POST"])
def login(request: HttpRequest) -> HttpResponseBase:
    """Signs in with name and password, then with the second factor if there is one (SEC-09)."""
    if not Account.objects.exists():
        return redirect(request, "setup")
    if request.method != "POST":  # HEAD too
        if request.user.is_authenticated:
            return redirect(request, _next(request))
        return _sign_in_step(request, {"step": "password", "next": _next(request)})
    web = site(request)
    # aquarium:begin block two-factor
    step = _SECOND_STEPS.get(request.POST.get("step", ""))
    if step is not None:
        return step(request, web)
    # aquarium:end block two-factor
    return _password(request, web)


def _password(request: HttpRequest, web: Site) -> HttpResponse:
    address = client(request)
    name = request.POST.get("username", "")
    values = {"step": "password", "next": _next(request), "username": name}
    wait = web.throttle.wait(address)
    if wait:
        return _sign_in_step(request, {**values, "wait": wait}, status=429)
    account = authenticate(request, username=name, password=request.POST.get("password", ""))
    if not isinstance(account, Account):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "login"})
        wrong = web.translator.text("web.django.login.wrong")
        return _sign_in_step(request, {**values, "errors": [wrong]}, status=401)
    # aquarium:begin block two-factor
    second = _second_step(request, web, account)
    if second is not None:
        web.throttle.passed(address)  # the failures count on in the second step
        return second
    # aquarium:end block two-factor
    _signed_in(request, web, account)
    return redirect(request, str(values["next"]))


def _signed_in(request: HttpRequest, web: Site, account: Account) -> None:
    address = client(request)
    web.throttle.succeeded(address)
    sign_in(request, account)
    logger.info(Event.LOGIN_SUCCEEDED, extra={"client": address, "user": account.username})


def _sign_in_step(request: HttpRequest, values: Values, status: int = 200) -> HttpResponse:
    """The sign-in page, or for htmx only its changing part."""
    return _page(request, "pages/login.html", "pages/parts/sign_in.html", values, status)


def _page(
    request: HttpRequest, page: str, part: str, values: Values, status: int = 200
) -> HttpResponse:
    template = part if request.headers.get("HX-Request") else page
    return render(request, template, values, status=status)


def _next(request: HttpRequest) -> str:
    """Where the sign-in leads: `next` if it is a page of this program, else the app."""
    target = request.POST.get("next") or request.GET.get("next") or ""
    if (
        target.startswith("/")
        and url_has_allowed_host_and_scheme(target, allowed_hosts=None)
        and not target.startswith(_NOT_NEXT)
    ):
        return target
    return APP


# aquarium:begin block two-factor
def _second_step(request: HttpRequest, web: Site, account: Account) -> HttpResponse | None:
    """The step after the right password: the code, or the setup an administrator must do first.

    Returns `None` if the account signs in with its password alone. The password just typed
    counts as the confirmation the setup needs (SEC-09).
    """
    check = web.parts.second_factor
    if check is None:
        return None
    if check.required(account.username):
        _remember(request, account, enroll=False)
        return _sign_in_step(request, {"step": "code"})
    if account.is_staff and web.app.settings.web.two_factor_admins:
        _remember(request, account, enroll=True)
        setup = web.call(
            TwoFactorSetup, "new_two-factor", requester=_own(request, account), confirmed=True
        )
        side, dark = qr_path(setup.uri)
        qr = {"side": side, "path": dark, "pixels": side * QR_PIXELS}
        return _sign_in_step(request, {"step": "enroll", "secret": setup.secret, "qr": qr})
    return None


def _remember(request: HttpRequest, account: Account, *, enroll: bool) -> None:
    request.session[_PENDING] = {
        "user": account.username,
        "at": time.time(),
        "next": _next(request),
        "enroll": enroll,
    }


def _pending(request: HttpRequest, *, enroll: bool) -> tuple[Account, str] | None:
    """The account between the two steps and where it goes, `None` once the wait is over."""
    pending = request.session.get(_PENDING)
    if not isinstance(pending, dict) or pending.get("enroll") is not enroll:
        return None
    at = pending.get("at")
    if not isinstance(at, float) or not 0 <= time.time() - at <= PENDING_SECONDS:
        return None
    account = Account.objects.filter(username=pending.get("user"), is_active=True).first()
    return None if account is None else (account, str(pending.get("next", APP)))


def _expired(request: HttpRequest, web: Site) -> HttpResponse:
    stale = request.session.pop(_PENDING, None)
    # Where the sign-in was going, checked by `_next` when the first step stored it.
    target = stale.get("next") if isinstance(stale, dict) else None
    errors = [web.translator.text("web.two_factor.expired")]
    context = {
        "step": "password",
        "errors": errors,
        "next": target if isinstance(target, str) else APP,
    }
    return _sign_in_step(request, context, status=401)


def _own(request: HttpRequest, account: Account) -> Requester:
    return Requester(account.username, admin=account.is_staff, session=request.session.session_key)


def _code(request: HttpRequest, web: Site) -> HttpResponse:
    """The second step: a code of the authenticator app, or a recovery code."""
    pending = _pending(request, enroll=False)
    check = web.parts.second_factor
    if pending is None or check is None:
        return _expired(request, web)
    account, target = pending
    address = client(request)
    wait = web.throttle.wait(address)
    if wait:
        return _sign_in_step(request, {"step": "code", "wait": wait}, status=429)
    if not check(account.username, request.POST.get("code", "")):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "second_factor"})
        wrong = web.translator.text("web.two_factor.wrong")
        return _sign_in_step(request, {"step": "code", "errors": [wrong]}, status=401)
    del request.session[_PENDING]
    _signed_in(request, web, account)
    return redirect(request, target)


def _enroll(request: HttpRequest, web: Site) -> HttpResponse:
    """The setup an administrator must do: switches the second factor on with its first code.

    htmx swaps only the code's form, so that the QR code stays; after the first code it shows the
    recovery codes, once, in place of the whole step.
    """
    pending = _pending(request, enroll=True)
    if pending is None:
        return _expired(request, web)
    account, target = pending
    address = client(request)
    wait = web.throttle.wait(address)
    if wait:
        return _sign_in_step(request, {"step": "enroll", "wait": wait}, status=429)
    code, own = request.POST.get("code", ""), _own(request, account)
    try:
        report = web.call(TwoFactorReport, "edit_two-factor", code, requester=own, confirmed=True)
    except AppError as error:
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "two_factor_setup"})
        values = {"step": "enroll", "errors": [web.report(error)]}
        return _sign_in_step(request, values, status=401)
    del request.session[_PENDING]
    _signed_in(request, web, account)
    values = {"step": "recovery", "codes": report.recovery_codes, "next": target}
    response = _sign_in_step(request, values)
    if request.headers.get("HX-Request"):
        response.headers["HX-Retarget"] = response.headers["HX-Reselect"] = "#sign-in"
    return response


_SECOND_STEPS = {"code": _code, "enroll": _enroll}


# aquarium:end block two-factor
@require_http_methods(["GET", "HEAD", "POST"])
def setup(request: HttpRequest) -> HttpResponseBase:
    """Creates the first account, an administrator, as `web.password_setup` allows (PLN-05).

    With the one-time code it goes step by step: the code, then name and password.
    """
    if Account.objects.exists():
        return redirect(request, "login")
    web = site(request)
    mode = web.app.settings.web.password_setup
    values: dict[str, object] = {"mode": mode, "step": mode if mode != "first_visit" else "account"}
    if request.method != "POST" or mode == "terminal":
        return _setup_step(request, values)
    address = client(request)
    wait = web.throttle.wait(address)
    if wait:
        return _setup_step(request, {**values, "wait": wait}, status=429)
    code = request.POST.get("code", "")
    if mode == "code" and not code_matches(web.setup_code, code):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "setup"})
        wrong = web.translator.text("web.setup.wrong_code")
        return _setup_step(request, {**values, "step": "code", "errors": [wrong]}, status=401)
    web.throttle.succeeded(address)  # the code was right; the password rules are no guess
    values |= {"step": "account", "code": code}
    if request.POST.get("step") == "code":
        return _setup_step(request, values)
    return _first_account(request, web, values)


def _first_account(request: HttpRequest, web: Site, values: Values) -> HttpResponse:
    account = Account(username=request.POST.get("username", "").strip())
    account.is_staff = account.is_superuser = True
    errors = _new_password(request, account)
    if errors:
        values = {**values, "errors": errors, "username": account.username}
        return _setup_step(request, values, status=400)
    if not _save_first(account):
        return redirect(request, "login")
    web.setup_code = None
    forget_setup_code(web.app)
    sign_in(request, account)
    return redirect(request, APP)


def _setup_step(request: HttpRequest, values: Values, status: int = 200) -> HttpResponse:
    values = {**values, "minimum": PASSWORD_MINIMUM}
    return _page(request, "pages/setup.html", "pages/parts/setup.html", values, status)


def _new_password(request: HttpRequest, account: Account) -> list[str]:
    """Sets the form's new password on the account, unsaved; returns what speaks against it.

    The two entries must match and pass Django's password rules, whose messages are shown.
    """
    new = request.POST.get("password", "")
    try:
        account.full_clean(exclude=["password"])
        validate_password(new, account)
    except ValidationError as error:
        return list(error.messages)
    if new != request.POST.get("repeat", ""):
        return [site(request).translator.text("web.password.mismatch")]
    account.set_password(new)
    return []


def _save_first(account: Account) -> bool:
    """Saves the first account; `False` if another browser was quicker, then the login follows."""
    with transaction.atomic():
        if Account.objects.exists():
            return False
        account.save()
    return True


@require_POST
def setup_check(request: HttpRequest) -> HttpResponse:
    """The password rules of the first account while it is typed: what is still missing (UI-03)."""
    mode = site(request).app.settings.web.password_setup
    if Account.objects.exists() or mode == "terminal":
        raise Http404
    password = request.POST.get("password", "")
    repeat = request.POST.get("repeat", "")
    problems: list[str] = []
    try:
        validate_password(password, Account(username=request.POST.get("username", "").strip()))
    except ValidationError as error:
        problems = list(error.messages)
    values = {
        "checked": bool(password),
        "problems": problems,
        "mismatch": bool(repeat) and repeat != password,
        "minimum": PASSWORD_MINIMUM,
    }
    return render(request, "pages/parts/password_rules.html", values)


@require_POST
def logout(request: HttpRequest) -> HttpResponseBase:
    """Ends the session; the Vue app starts it (UI-03)."""
    sign_out(request)
    messages.success(request, site(request).translator.text("web.signed_out"))
    return redirect(request, "login")
