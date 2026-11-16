"""The template tags `t`, `icon` and `static` and the filters `size` and `time`, in every template.

Texts come from the program's i18n JSON in the interface's language (UI-15); Django's own texts
(password rules) stay gettext (FMT-13). Icons are Lucide's, from the build's icons.svg (UI-03).
Every address a page names has the request's base path (SEC-07): `static` replaces Django's tag
of that name, which keeps the base path of the first request of its process, while requests come
both below the reverse proxy's path and directly at the container.
"""

import re

from django import template
from django.conf import settings
from django.http import HttpRequest
from django.utils.html import format_html

from app.entrypoints.cli import units
from app.entrypoints.web.assets import Links, through_dev_server
from app.entrypoints.web.base_path import base_of, below
from app.entrypoints.web.wsgi import site
from app.modules.accounts import Preferences, Theme

register = template.Library()
register.filter("size", units.size_text)
register.filter("time", units.time_text)


@register.simple_tag(takes_context=True)
def t(context: template.Context, key: str, **params: object) -> str:
    """`{% t "web.status.version" version=status.version %}`: a text with its placeholders."""
    request: HttpRequest = context["request"]
    return site(request).translator.text(key, **params)


# The names frontend/build/icons.ts accepts.
_ICON = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


@register.simple_tag(takes_context=True)
def icon(context: template.Context, name: str) -> str:
    """`{% icon "check" %}`: a decorative Lucide icon, hidden from screen readers (UI-14).

    The build draws every icon a template names into icons.svg; a name Lucide lacks stops the build.
    A button that shows only an icon carries its own `aria-label`.
    """
    if not _ICON.fullmatch(name):
        msg = f"no icon name: {name!r}"
        raise template.TemplateSyntaxError(msg)
    sprite = context.get("assets")
    href = getattr(sprite, "icons", None)
    if href is None:  # before the first build
        return ""
    return format_html(
        '<svg class="icon" aria-hidden="true" focusable="false"><use href="{}#{}"></use></svg>',
        href,
        name,
    )


@register.simple_tag(takes_context=True)
def static(context: template.Context, path: str) -> str:
    """`{% static "vendor/htmx.min.js" %}`: a file of the static folder, below the base path."""
    return below(str(context.get("base", "")), f"{settings.STATIC_URL}{path}")


def page_assets(request: HttpRequest) -> Links:
    """The frontend files a page links, with the request's base path."""
    web = site(request)
    dev_server = through_dev_server(web.app.paths.development, request.headers)
    return web.assets.links(dev_server=dev_server, base=base_of(request))


def page_values(request: HttpRequest) -> dict[str, object]:
    """What the base template shows on the islands and on pages a program adds; a context processor.

    The error and maintenance pages take the same values from memory alone, without one
    (middleware.page_from_memory).
    """
    web = site(request)
    user = getattr(request, "user", None)  # missing on a page the guard answered itself
    signed_in = bool(getattr(user, "is_authenticated", False))
    return {
        "program": web.app.program,
        "language": web.translator.language,
        # the account's theme; without one the page follows the device (UI-11)
        "theme": preferences(request).theme.value if signed_in else Theme.SYSTEM.value,
        "assets": page_assets(request),
        "base": base_of(request),
    }


def is_staff(user: object) -> bool:
    """Tells whether the account has the administrator role (D2)."""
    return bool(getattr(user, "is_staff", False))


def preferences(request: HttpRequest) -> Preferences:
    """What the signed-in account chose (UI-08), or what its role or the program sets."""
    return site(request).parts.preferences(request.user.get_username())
