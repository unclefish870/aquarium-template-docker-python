"""Who is signed in, and the confirmation with one's own password (SEC-09).

The web interface and the API run a command marked `reauthenticate` only within a few minutes
after the account typed its own password again. The confirmation lives in the session, and wrong
passwords count in the same sign-in throttle as failed sign-ins.
"""

import logging
import time
from dataclasses import dataclass
from typing import cast

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import AbstractUser
from django.http import HttpRequest

from app.catalog.rights import requester_for

# aquarium:begin block external-access
from app.entrypoints.web.outside.door import access_of, requester_through

# aquarium:end block external-access
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import site
from app.kernel.events import Event
from app.kernel.requester import READ, Requester

logger = logging.getLogger(__name__)

# How long a confirmation counts.
CONFIRMATION_SECONDS = 300
_CONFIRMED_AT = "aquarium_confirmed_at"
# How far the clock may step back after a time was noted in the session, as a time server or a
# computer woken from sleep sets it, without undoing what was just confirmed. Wall-clock time,
# because the session goes from one worker process to another; the window grows by this at most.
CLOCK_STEP_SECONDS = 60


def account_model() -> type[AbstractUser]:
    """The accounts module's model, through Django: the web imports no adapter (ARC-05)."""
    return cast("type[AbstractUser]", get_user_model())


@dataclass(frozen=True, slots=True)
class Confirmation:
    """The outcome of a password confirmation.

    Attributes:
        confirmed: The password was right.
        wait: Seconds the throttle makes the address wait before it may try again; 0 if none.
    """

    confirmed: bool
    wait: int = 0


def requester(request: HttpRequest) -> Requester:
    """The signed-in account as the use cases see it, with its role and its session."""
    return requester_of(request, request.user)


def requester_of(request: HttpRequest, user: object) -> Requester:
    """An account of Django as the use cases see it: its name, what its role grants (UI-04).

    Nobody signed in, and an account that is gone, grant nothing; the middleware lets a request
    without an account reach only the public pages. A call through an access from outside has no
    session: its access's role and the user's grant it (UI-18).
    """
    # aquarium:begin block external-access
    access = access_of(request)
    if access is not None:
        return requester_through(request, user, access)
    # aquarium:end block external-access
    session = request.session.session_key
    name = getattr(user, "username", "") if getattr(user, "is_authenticated", False) else ""
    found = site(request).parts.role(name) if name else None
    if found is None:
        return Requester(name or None, READ, frozenset(), session)
    role, rights = found
    return requester_for(name, role, rights, session)


def client(request: HttpRequest) -> str:
    """The client's address, for the sign-in throttle and the log."""
    return str(request.META.get("REMOTE_ADDR") or "unknown")


def confirm_password(request: HttpRequest, web: Site, password: str) -> Confirmation:
    """Checks the signed-in account's own password and remembers the confirmation in the session.

    Args:
        request: The request of a signed-in account.
        web: The site, for its throttle.
        password: What the account typed.

    Returns:
        Whether it was right, or how long to wait.
    """
    address = client(request)
    wait = web.throttle.wait(address)
    if wait:
        return Confirmation(confirmed=False, wait=wait)
    name = getattr(request.user, "username", "")
    if not name or authenticate(request, username=name, password=password) is None:
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "confirmation"})
        return Confirmation(confirmed=False)
    # The user is signed in already: the right password ends the attempt, but forgets no failures,
    # or a known password would reset the waits of guessing another one (SEC-09).
    web.throttle.passed(address)
    request.session[_CONFIRMED_AT] = time.time()
    return Confirmation(confirmed=True)


def recent(at: object, seconds: float) -> bool:
    """Whether `at`, a time noted in the session, lies at most `seconds` back.

    Also after the clock stepped back by up to `CLOCK_STEP_SECONDS` since.
    """
    return isinstance(at, float) and -CLOCK_STEP_SECONDS <= time.time() - at <= seconds


def confirmed(request: HttpRequest) -> bool:
    """Whether the account confirmed its password within `CONFIRMATION_SECONDS`.

    Never through an access from outside, which has no session (UI-18).
    """
    if access_of(request) is not None:  # aquarium:block external-access
        return False  # aquarium:block external-access
    return recent(request.session.get(_CONFIRMED_AT), CONFIRMATION_SECONDS)
