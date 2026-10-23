"""The protections only Flask needs, in one short, tested module (UI-03, SEC-08, SEC-09).

Flask's defaults cover only part of SEC-08. This module adds a CSRF token for every
state-changing request, the security headers and sessions bound to the password they began with.
Host names, the secret key and the login throttle are shared with Django (web/protection.py);
autoescaping, the size limit and the switched-off debugger are set in app.py.
"""

import hmac
import secrets
import time
from datetime import timedelta

from flask import request, session

from app.entrypoints.web.protection import policy_header

CSRF_FIELD = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# A login lasts at most this long from the moment of signing in, however often the cookie is
# signed again; Flask's own check counts only from the last change of the session.
SESSION_LIFETIME = timedelta(hours=24)

HEADERS = {
    "Content-Security-Policy": policy_header(),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
}


def csrf_token() -> str:
    """Returns the session's CSRF token, made at the first form the session sees."""
    token = session.get("csrf")
    if not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        session["csrf"] = token
    return token


def csrf_valid() -> bool:
    """Tells whether a state-changing request carries the session's token (SEC-08).

    Forms send it as a field, htmx as a header.
    """
    expected = session.get("csrf")
    sent = request.form.get(CSRF_FIELD) or request.headers.get(CSRF_HEADER) or ""
    return isinstance(expected, str) and hmac.compare_digest(expected.encode(), sent.encode())


def sign_in(generation: str) -> None:
    """Starts a signed-in session for the current password; old session content is dropped."""
    session.clear()
    session["auth"] = generation
    session["since"] = time.time()
    csrf_token()


def sign_out() -> None:
    """Ends the session."""
    session.clear()


def signed_in(generation: str | None) -> bool:
    """Tells whether the session was signed in with the password that is set now.

    Args:
        generation: The value of the current password (`CheckPassword.generation`); a new password
            ends every older session.

    Returns:
        Whether the request comes from a signed-in browser.
    """
    auth, since = session.get("auth"), session.get("since")
    if generation is None or not isinstance(auth, str) or not isinstance(since, int | float):
        return False
    if not 0 <= time.time() - since < SESSION_LIFETIME.total_seconds():
        return False
    return hmac.compare_digest(auth.encode(), generation.encode())
