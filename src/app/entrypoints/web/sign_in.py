"""The sign-in (UI-03, SEC-09): the first account, the sign-in with its second factor, the sign-out.

The pages `/setup` and `/login` are Vue islands (islands.py); their forms call the endpoints here,
which belong to the HTTP API and answer JSON with a schema in the OpenAPI document (UI-18).
Django keeps everything that decides: the session, the CSRF check, the sign-in throttle, the
second factor and the password rules. Failed attempts of every step wait longer each time
(SEC-09). Signing out is a form of the Vue app; it leads to the island `/logged-out`.
"""

import logging
import time  # aquarium:block two-factor
from collections.abc import Callable, Iterable, Mapping
from functools import wraps
from http import HTTPStatus
from urllib.parse import unquote, urlsplit

from django.conf import settings  # aquarium:block two-factor
from django.contrib.auth import (
    authenticate,
    load_backend,  # aquarium:block two-factor
)
from django.contrib.auth import login as sign_in
from django.contrib.auth import logout as sign_out
from django.contrib.auth.models import AbstractUser
from django.http import HttpRequest, HttpResponse, HttpResponseBase, JsonResponse
from django.shortcuts import resolve_url
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST, require_safe

from app.entrypoints.web.accounts import (
    account_model,
    client,
    recent,  # aquarium:block two-factor
    requester_of,  # aquarium:block two-factor
)
from app.entrypoints.web.api import SCHEMA_VERSION, refusal, request_values
from app.entrypoints.web.api_answers import COMPACT, error_json
from app.entrypoints.web.api_calls import RequestError, exit_code_of
from app.entrypoints.web.base_path import base_of, below
from app.entrypoints.web.protection import code_matches
from app.entrypoints.web.serve import forget_setup_code
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import site
from app.kernel.errors import AppError, DomainError
from app.kernel.events import Event
from app.kernel.requester import ADMIN, Requester
from app.modules.accounts import (
    SIGN_OUT_KEY,
    AccountReport,
    two_factor,  # aquarium:block two-factor
)
from app.modules.backup import BackupInfo, BackupList, RestoreReport
from app.modules.jobs import JobState
from app.modules.transfer import SETUP as SETUP_UPLOADER
from app.modules.transfer import Caller, UploadNotFoundError
from app.platform import once

logger = logging.getLogger(__name__)

# Where a sign-in leads without `next`: an address in the program, without the base path.
APP = "/app/"
# Pages a sign-in never leads back to.
_NOT_NEXT = ("/login", "/setup", "/logout", "/logged-out")
# Parts of a path that lead elsewhere than they say: never in `next`.
_DOTS = frozenset({".", ".."})
# What the sign-out tells the browser to forget: the pages it kept (UI-03).
CLEAR_SITE_DATA = '"cache"'
# aquarium:begin block two-factor
# The sign-in between the password and the second factor, in the session.
_PENDING = "aquarium_sign_in"
# How long the second step waits for its code.
PENDING_SECONDS = 300
# aquarium:end block two-factor
# Who queued the restore of the setup: no account exists yet; the audit log names the setup.
SETUP = Requester("(setup)", ADMIN)
# The states of a restore the setup waits for; the job's other states are `running`.
_ENDED = {JobState.FINISHED, JobState.FAILED, JobState.STOPPED}

type Values = Mapping[str, object]
type View = Callable[..., HttpResponseBase]


def next_page(target: object) -> str:
    """Where a sign-in leads: `target` if it is a page of this program, else the app.

    No `.` or `..` as a part of the path, written plainly or as `%2e`: below a base path
    (SEC-07), `/aquarium/../other/` is the page of another program on the same host.
    """
    if (
        isinstance(target, str)
        and target.startswith("/")
        and url_has_allowed_host_and_scheme(target, allowed_hosts=None)
        and not target.startswith(_NOT_NEXT)
        and not _DOTS.intersection(unquote(urlsplit(target).path).split("/"))
    ):
        return target
    return APP


def _answer(body: Mapping[str, object], status: int = HTTPStatus.OK) -> JsonResponse:
    return JsonResponse(
        {"schema_version": SCHEMA_VERSION, **body}, status=status, json_dumps_params=COMPACT
    )


def _step(request: HttpRequest, step: str, target: str, **more: object) -> JsonResponse:
    """A step of the sign-in (`SignInStep`): the next one, or `done` with the page to open.

    The page as the browser opens it: with the request's base path (SEC-07).
    """
    body: dict[str, object] = {
        "step": step,
        "next": below(base_of(request), target),
        "secret": None,
        "qr": None,
        "recovery_codes": [],
    }
    return _answer(body | more)


def _wrong(status: HTTPStatus, text: str, argument: str | None = None) -> JsonResponse:
    """A refused attempt with the island's own message, at its field."""
    return error_json(status, text, exit_code_of(status), argument=argument)


def _waiting(web: Site, wait: int) -> JsonResponse:
    """The sign-in throttle: the address waits `wait` seconds (SEC-09)."""
    return refusal(web, RequestError(HTTPStatus.TOO_MANY_REQUESTS, "api_wait", seconds=wait))


def _text(values: Values, name: str) -> str:
    """A text argument of the body, as the forms send it; the API refuses a missing one."""
    value = values.get(name)
    if not isinstance(value, str) or not value:
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_argument_missing", name, name=name)
    return value


def _calls(view: View) -> View:
    """Answers a request the API refuses before anything is checked, as every API view does."""

    @wraps(view)
    def wrapped(request: HttpRequest, *args: object, **kwargs: object) -> HttpResponseBase:
        try:
            return view(request, *args, **kwargs)
        except RequestError as refused:
            return refusal(site(request), refused)

    return wrapped


@require_POST
@_calls
def password(request: HttpRequest) -> HttpResponseBase:
    """The first step: name and password; then the second factor, if there is one (SEC-09)."""
    web = site(request)
    values = request_values(request, "POST")
    name, given = _text(values, "username"), _text(values, "password")
    target = next_page(values.get("next"))
    address = client(request)
    wait = web.throttle.wait(address)
    if wait:
        return _waiting(web, wait)
    account = authenticate(request, username=name, password=given)
    if not isinstance(account, AbstractUser):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "login"})
        wrong = web.translator.text("web.django.login.wrong")
        return _wrong(HTTPStatus.UNAUTHORIZED, wrong, "password")
    # aquarium:begin block two-factor
    second = _second_step(request, web, account, target)
    if second is not None:
        web.throttle.passed(address)  # the failures count on in the second step
        return second
    # aquarium:end block two-factor
    _signed_in(request, web, account)
    return _step(request, "done", target)


def _signed_in(request: HttpRequest, web: Site, account: AbstractUser) -> None:
    address = client(request)
    web.throttle.succeeded(address)
    request.session.pop(SIGN_OUT_KEY, None)  # why an earlier session ended
    sign_in(request, account)
    logger.info(Event.LOGIN_SUCCEEDED, extra={"client": address, "user": account.username})


# aquarium:begin block two-factor
def _second_step(
    request: HttpRequest, web: Site, account: AbstractUser, target: str
) -> JsonResponse | None:
    """The step after the right password: the code, or the setup an administrator must do first.

    Returns `None` if the account signs in with its password alone. The password just typed
    counts as the confirmation the setup needs (SEC-09).
    """
    check = web.parts.second_factor
    if check is None:
        return None
    if check.required(account.username):
        _remember(request, account, target, enroll=False)
        return _step(request, "code", target)
    if account.is_staff and web.app.settings.web.two_factor_admins:
        _remember(request, account, target, enroll=True)
        setup = web.call(
            two_factor.TwoFactorSetup,
            "new_two-factor",
            requester=_own(request, account),
            confirmed=True,
        )
        qr = {"side": setup.qr_side, "path": setup.qr_path}
        return _step(request, "enroll", target, secret=setup.secret, qr=qr)
    return None


def _remember(request: HttpRequest, account: AbstractUser, target: str, *, enroll: bool) -> None:
    request.session[_PENDING] = {
        # The way back to the account, as Django keeps it for a session: by its key, through the
        # backend that knew the password, so the next step reads it from the process's cache.
        "user": account.pk,
        "backend": getattr(account, "backend", ""),
        "at": time.time(),
        "next": target,
        "enroll": enroll,
    }


def _pending(request: HttpRequest, *, enroll: bool) -> tuple[AbstractUser, str] | None:
    """The account between the two steps and where it goes, `None` once the wait is over."""
    pending = request.session.get(_PENDING)
    if not isinstance(pending, dict) or pending.get("enroll") is not enroll:
        return None
    if not recent(pending.get("at"), PENDING_SECONDS):
        return None
    account = _account_of(pending)
    return None if account is None else (account, next_page(pending.get("next")))


def _account_of(pending: Mapping[str, object]) -> AbstractUser | None:
    """The account between the two steps, as every signed-in request gets its own (DAT-18).

    Through the backend's `get_user`, as Django's `get_user` does for a session: from the
    process's cache per version of the accounts, `None` once the account is gone or off.
    """
    path, key = pending.get("backend"), pending.get("user")
    if path not in settings.AUTHENTICATION_BACKENDS or not isinstance(key, int):
        return None
    account = load_backend(str(path)).get_user(key)
    return account if isinstance(account, AbstractUser) else None


def _expired(request: HttpRequest, web: Site) -> JsonResponse:
    """The second step came too late, or without the first: the island starts again."""
    request.session.pop(_PENDING, None)
    return _wrong(HTTPStatus.UNAUTHORIZED, web.translator.text("web.two_factor.expired"))


def _own(request: HttpRequest, account: AbstractUser) -> Requester:
    return requester_of(request, account)


@require_POST
@_calls
def code(request: HttpRequest) -> HttpResponseBase:
    """The second step: a code of the authenticator app, or a recovery code."""
    web = site(request)
    given = _text(request_values(request, "POST"), "code")
    pending = _pending(request, enroll=False)
    check = web.parts.second_factor
    if pending is None or check is None:
        return _expired(request, web)
    account, target = pending
    address = client(request)
    wait = web.throttle.wait(address)
    if wait:
        return _waiting(web, wait)
    if not check(account.username, given):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "second_factor"})
        wrong = web.translator.text("web.two_factor.wrong")
        return _wrong(HTTPStatus.UNAUTHORIZED, wrong, "code")
    del request.session[_PENDING]
    _signed_in(request, web, account)
    return _step(request, "done", target)


@require_POST
@_calls
def enroll(request: HttpRequest) -> HttpResponseBase:
    """The setup an administrator must do: switches the second factor on with its first code.

    Signed in then; the answer holds the recovery codes, shown once.
    """
    web = site(request)
    given = _text(request_values(request, "POST"), "code")
    pending = _pending(request, enroll=True)
    if pending is None:
        return _expired(request, web)
    account, target = pending
    address = client(request)
    wait = web.throttle.wait(address)
    if wait:
        return _waiting(web, wait)
    own = _own(request, account)
    try:
        report = web.call(
            two_factor.TwoFactorReport, "edit_two-factor", given, requester=own, confirmed=True
        )
    except AppError as error:
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "two_factor_setup"})
        return _wrong(HTTPStatus.UNAUTHORIZED, web.report(error), "code")
    del request.session[_PENDING]
    _signed_in(request, web, account)
    return _step(request, "recovery", target, recovery_codes=list(report.recovery_codes))


# aquarium:end block two-factor
def _setup_open(web: Site) -> RequestError | None:
    """Why the setup refuses: an account exists, or only the terminal creates the first one."""
    if web.parts.accounts_exist():
        return RequestError(HTTPStatus.CONFLICT, "api_setup_done")
    mode = web.app.settings.web.password_setup
    if mode == "terminal":
        return RequestError(HTTPStatus.FORBIDDEN, "api_setup_terminal")
    return None


def _setup_code(request: HttpRequest, web: Site, values: Values) -> JsonResponse | None:
    """Checks the one-time code of the setup (PLN-05); `None` if it is right or not needed."""
    closed = _setup_open(web)
    if closed is not None:
        return refusal(web, closed)
    address = client(request)
    wait = web.throttle.wait(address)
    if wait:
        return _waiting(web, wait)
    mode = web.app.settings.web.password_setup
    if mode != "code":
        return None
    given = values.get("code")
    if not isinstance(given, str) or not code_matches(web.setup_code, given):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "setup"})
        wrong = web.translator.text("web.setup.wrong_code")
        return _wrong(HTTPStatus.UNAUTHORIZED, wrong, "code")
    web.throttle.succeeded(address)  # the code was right; the password rules are no guess
    return None


def setup_refused(request: HttpRequest, code: str | None) -> JsonResponse | None:
    """Why a call of the first setup is refused, such as an upload of a backup; `None` if not.

    An account exists already, only the terminal sets up, or the one-time code is wrong
    (PLN-05); wrong codes count in the sign-in throttle.
    """
    return _setup_code(request, site(request), {"code": code})


@require_POST
@_calls
def setup_code(request: HttpRequest) -> HttpResponseBase:
    """The first step of the setup with the one-time code: is it right?"""
    web = site(request)
    refused = _setup_code(request, web, request_values(request, "POST"))
    return refused or HttpResponse(status=HTTPStatus.NO_CONTENT)


@require_POST
@_calls
def setup(request: HttpRequest) -> HttpResponseBase:
    """Creates the first account, an administrator, as `web.password_setup` allows (PLN-05).

    With the one-time code, the code comes along again; signed in then.
    """
    web = site(request)
    values = request_values(request, "POST")
    refused = _setup_code(request, web, values)
    if refused is not None:
        return refused
    try:
        report = _first_account(web, values, dry_run=False)
    except DomainError as error:
        return _account_refused(web, error)
    # Used up with the commit that made the account: one that lost rolls the account back, and
    # the steward sends the request again with the same code (DAT-11).
    once.after_commit(lambda: _setup_done(web))
    # From the database, not the process's cache: a request reads the versions once, at its first
    # look, which may come before it created the account, so the cache could still miss it (DAT-18).
    sign_in(request, account_model().objects.get(username=report.name))
    return _step(request, "done", APP)


def _setup_done(web: Site) -> None:
    """The first account exists: its one-time code is used up in this process and for the others."""
    web.setup_code = None
    forget_setup_code(web.app)


def _first_account(web: Site, values: Values, *, dry_run: bool) -> AccountReport:
    """`new user` from the catalog for the first administrator, only while none exists."""
    return web.call(
        AccountReport,
        "new_user",
        _text(values, "username"),
        _text(values, "password"),
        role=ADMIN,
        first=True,
        dry_run=dry_run,
        requester=SETUP,
        confirmed=True,  # the setup's code, or the open first visit, stands for the confirmation
    )


def _account_refused(web: Site, error: DomainError) -> JsonResponse:
    """The setup's answer when `new user` refuses: the field to correct, or another was quicker."""
    if error.message_key in {"accounts_exist", "account_exists"}:
        return refusal(web, RequestError(HTTPStatus.CONFLICT, "api_setup_done"))
    text, _ = web.failure(error)
    field = "password" if error.message_key == "password_invalid" else "username"
    return _wrong(HTTPStatus.BAD_REQUEST, text, field)


@require_POST
@_calls
def setup_check(request: HttpRequest) -> HttpResponseBase:
    """What the first account's password still lacks while it is typed (UI-03)."""
    web = site(request)
    closed = _setup_open(web)
    if closed is not None:
        return refusal(web, closed)
    try:
        _first_account(web, request_values(request, "POST"), dry_run=True)
    except DomainError as error:
        if error.message_key != "password_invalid":
            return _account_refused(web, error)  # the page keeps the rules' sentence
        problems = error.params.get("problems", ())
        return _answer({"problems": list(problems) if isinstance(problems, tuple) else []})
    return _answer({"problems": []})


def backups(web: Site) -> tuple[BackupInfo, ...]:
    """The backups the setup can restore, newest first; none when they cannot be read."""
    try:
        return web.call(BackupList, "dir_backup").backups
    except AppError:
        return ()


def previews(web: Site, names: Iterable[str]) -> dict[str, RestoreReport]:
    """What the setup says about each backup before it restores it, by name.

    Only the first members of each archive are read; a backup that cannot be read so far is left
    out, and its restore names the problem.
    """
    found = {}
    for name in names:
        try:
            found[name] = web.call(RestoreReport, "restore", name=name, dry_run=True, verify=False)
        except AppError:
            continue
    return found


def other_keys(shown: Mapping[str, RestoreReport]) -> dict[str, str]:
    """The fingerprints to confirm of the backups another key signed (BAK-03), with `strict`.

    A new installation has a new key, so with `backup.signature: strict` its setup shows each
    backup's fingerprint and asks for it to be confirmed; with `soft` none.
    """
    return {name: preview.signer for name, preview in shown.items() if preview.confirm_key}


def without_database(shown: Mapping[str, RestoreReport]) -> list[str]:
    """The backups that hold an external database while none is set up here (BAK-04).

    The setup says so and restores only /config of them, so that a new computer gets its accounts
    back before its database is connected.
    """
    return [name for name, preview in shown.items() if preview.external_missing]


@require_POST
@_calls
def setup_restore(request: HttpRequest) -> HttpResponseBase:
    """Queues the restore of a backup instead of a new account (BAK-04).

    A new computer or a lost /config gets its accounts and data back without a terminal: from a
    backup in /data/backups, or from one uploaded on the page (`upload`, module `transfer`).
    """
    web = site(request)
    values = request_values(request, "POST")
    refused = _setup_code(request, web, values)
    if refused is not None:
        return refused
    name = _uploaded(web, values) if values.get("upload") else _text(values, "backup")
    if not values.get("upload") and name not in {backup.name for backup in backups(web)}:
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_argument_invalid", "backup", name="backup")
    signed_by = values.get("signed_by")  # the fingerprint the page showed and the user confirmed
    try:
        job = web.submit(
            "restore",
            requester=SETUP,
            confirmed=True,
            name=name,
            signed_by=signed_by if isinstance(signed_by, str) and signed_by else None,
            # the page said that only /config comes back, and the user went on
            internal_only=values.get("internal_only") is True,
        )
    except AppError as error:
        text, _ = web.failure(error)
        return _wrong(HTTPStatus.CONFLICT, text, "backup")
    logger.info(Event.SETUP_RESTORE, extra={"backup": name, "job": job})
    return _answer({"job": job}, HTTPStatus.ACCEPTED)


@require_POST
@_calls
def setup_preview(request: HttpRequest) -> HttpResponseBase:
    """What a backup uploaded on the setup page needs before it is restored (BAK-03).

    The same preview as for a backup in /data/backups: with `backup.signature: strict` and another
    key, that key's fingerprint, which the page shows for the user to confirm before it restores;
    and whether it holds an external database while none is set up here, so that only /config
    comes back.
    """
    web = site(request)
    values = request_values(request, "POST")
    refused = _setup_code(request, web, values)
    if refused is not None:
        return refused
    name = _uploaded(web, values)
    shown = previews(web, (name,))
    return _answer(
        {
            "backup": name,
            "signed_by": other_keys(shown).get(name),
            "internal_only": name in without_database(shown),
        }
    )


def _uploaded(web: Site, values: Values) -> str:
    """The name of the backup an upload of the setup brought, in the inbox."""
    upload = _text(values, "upload")
    parts = web.parts.transfer
    try:
        if parts is None:
            raise UploadNotFoundError("upload_not_found")
        result = parts.show(Caller(SETUP_UPLOADER), upload).result or {}
    except AppError:
        result = {}
    name = result.get("backup")
    if name is None:
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_argument_invalid", "upload", name="upload")
    return name


@require_safe
@_calls
def setup_restored(request: HttpRequest, job: int) -> HttpResponseBase:
    """How the restore of the setup goes: `running`, `done` once accounts exist, or `failed`.

    During the restore itself every call answers 503 (maintenance); the island asks again.
    """
    web = site(request)
    if account_model().objects.exists():
        return _answer({"state": "done", "error": None})
    queue = web.app.queue
    queued = queue.store.get(job) if queue is not None else None
    if queue is None or queued is None or queued.command != "restore":
        raise RequestError(HTTPStatus.NOT_FOUND, "job_not_found", "job", job=job)
    # An interrupted restore goes on; an ended one runs until its process let go of it (DAT-10).
    if queued.state not in _ENDED or job in queue.store.running():
        return _answer({"state": "running", "error": None})
    error = queued.error or queued.state.value
    text = web.translator.text("web.django.setup.restore_failed", error=error)
    return _answer({"state": "failed", "error": text})


@require_POST
def logout(request: HttpRequest) -> HttpResponseBase:
    """Ends the session and goes to the page that says so; the Vue app sends it (UI-03).

    The browser forgets the pages it kept of this program (`Clear-Site-Data`).
    """
    sign_out(request)
    response = HttpResponse(status=HTTPStatus.FOUND)
    response["Location"] = resolve_url("logged_out")
    response["Clear-Site-Data"] = CLEAR_SITE_DATA
    return response
