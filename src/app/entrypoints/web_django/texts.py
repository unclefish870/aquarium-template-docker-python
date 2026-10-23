"""The template tag `t` and the filters `size` and `time`, built into every template (UI-15).

Texts come from the program's i18n JSON in the interface's language; Django's own texts (admin,
password rules) stay gettext (FMT-13).
"""

from django import template
from django.http import HttpRequest

from app.entrypoints.cli import units
from app.entrypoints.web_django.site import site

register = template.Library()
register.filter("size", units.size_text)
register.filter("time", units.time_text)


@register.simple_tag(takes_context=True)
def t(context: template.Context, key: str, **params: object) -> str:
    """`{% t "web.status.version" version=status.version %}`: a text with its placeholders."""
    request: HttpRequest = context["request"]
    return site(request).translator.text(key, **params)


def page_values(request: HttpRequest) -> dict[str, object]:
    """What the base template shows on every page; a context processor (settings.py)."""
    web = site(request)
    user = getattr(request, "user", None)  # missing on a page the guard answered itself
    signed_in = bool(getattr(user, "is_authenticated", False))
    return {
        "program": web.app.program,
        "language": web.translator.language,
        "signed_in": signed_in,
        "staff": signed_in and is_staff(user),
    }


def is_staff(user: object) -> bool:
    """Tells whether the account has the administrator role (D2)."""
    return bool(getattr(user, "is_staff", False))
