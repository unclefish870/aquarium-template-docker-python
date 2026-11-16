"""The Vue islands outside the app (UI-03).

Sign-in, setup, signed out; with the block `external-access` the consent page of an MCP client
(outside/consent.py).

Django renders each as a frame: the program's name, a mount point that names the island, and the
island's start values as JSON in the page (`json_script`, no inline script): the texts it shows,
the name of the CSRF cookie, where the sign-in leads. The islands' own bundle (frontend
`src/islands/`) holds no code of the app; it shows the forms and sends them to the sign-in
endpoints of the API (sign_in.py), where Django decides. Without JavaScript a page says only that
it needs it.
"""

from collections.abc import Mapping

from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseBase
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_safe

from app.catalog.model import MAX_INTEGER
from app.entrypoints.web.base_path import base_of, below
from app.entrypoints.web.openapi import SIGN_OUT_REASONS
from app.entrypoints.web.settings import PASSWORD_MINIMUM
from app.entrypoints.web.sign_in import (
    APP,
    backups,
    next_page,
    other_keys,
    previews,
    without_database,
)
from app.entrypoints.web.wsgi import site

# The texts an island may show: every key below these prefixes (a structural test checks the
# islands' sources against them).
TEXTS = (
    "web.login.",
    "web.setup.",
    "web.signed_out.",
    "web.island.",
    "web.password.",
    "web.two_factor.",  # aquarium:block two-factor
    "web.django.login.",
    "web.django.setup.",
    "web.django.password.",
    "web.error.",
    "vue.account.strength",
    "vue.steps.",
    "vue.transfer.",
    "web.or",
    "web.consent.",  # aquarium:block external-access
)
# How many seconds the page "signed out" waits before it opens the sign-in (UI-03).
SIGNED_OUT_SECONDS = 5


def island_page(
    request: HttpRequest, island: str, title: str, start: Mapping[str, object]
) -> HttpResponse:
    """The frame of an island: its name, its title, and its start values with the texts."""
    web = site(request)
    get_token(request)  # sets the CSRF cookie, which the island sends back as a header
    t = web.translator
    values = {
        "language": t.language,
        "texts": {key: text for key, text in t.all_texts().items() if key.startswith(TEXTS)},
        "csrf_cookie": settings.CSRF_COOKIE_NAME,
        "program": web.app.program.name,
        **start,
    }
    page = {"island": island, "title": t.text(title), "start": values}
    return render(request, "pages/island.html", page)


@require_safe
def login(request: HttpRequest) -> HttpResponseBase:
    """The sign-in (SEC-09): name and password, then the second factor if there is one."""
    target = next_page(request.GET.get("next"))
    if not site(request).parts.accounts_exist():
        return redirect("setup")
    if request.user.is_authenticated:
        return redirect(below(base_of(request), target))
    return island_page(request, "sign-in", "web.login.title", {"next": target})


@require_safe
def setup(request: HttpRequest) -> HttpResponseBase:
    """The first account, an administrator, as `web.password_setup` allows (PLN-05).

    With the one-time code first the code, then name and password. When backups lie in
    /data/backups, it offers to restore one instead (BAK-04), with the fingerprint of each one
    that another key signed, to confirm (BAK-03), and names each one of which only /config can
    come back, because it holds an external database and none is set up here; `?job=` follows a
    restore that runs, after a reload too.
    """
    web = site(request)
    if web.parts.accounts_exist():
        return redirect("login")
    job = request.GET.get("job", "")
    names = [backup.name for backup in backups(web)]
    shown = previews(web, names)
    start = {
        "mode": web.app.settings.web.password_setup,
        "backups": names,
        "other_keys": other_keys(shown),
        "without_database": without_database(shown),
        "minimum": PASSWORD_MINIMUM,
        "job": int(job) if job.isdecimal() and int(job) <= MAX_INTEGER else None,
    }
    return island_page(request, "setup", "web.django.setup.title", start)


@require_safe
def logged_out(request: HttpRequest) -> HttpResponseBase:
    """Says why the browser is signed out and opens the sign-in after a few seconds (UI-03)."""
    reason = request.GET.get("reason", "")
    target = next_page(request.GET.get("next"))
    address = reverse("login")
    login_page = address if target == APP else f"{address}?{urlencode({'next': target})}"
    start = {
        # as the API's 401 tells it (middleware.signed_out_reason); any other as signed out
        "reason": reason if reason in SIGN_OUT_REASONS else SIGN_OUT_REASONS[0],
        "login": login_page,
        "seconds": SIGNED_OUT_SECONDS,
    }
    return island_page(request, "signed-out", "web.signed_out.title", start)
