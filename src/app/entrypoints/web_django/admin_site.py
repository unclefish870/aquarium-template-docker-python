"""The admin's site: the program's name, and the program's login instead of the admin's own.

Signing in goes through the program's login, with its waits after failed attempts (SEC-09).
apps.AdminConfig makes this Django's default site; it has a module of its own, because Django
imports it while it loads admin.py.
"""

from django.contrib import admin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect

from app.entrypoints.web_django.site import site


class AdminSite(admin.AdminSite):
    """The admin of the program; apps.AdminConfig makes it Django's default site."""

    site_url = "/"

    def each_context(self, request: HttpRequest) -> dict[str, object]:
        """Names the program in the admin's header and title."""
        context = super().each_context(request)
        name = site(request).app.program.name
        return {**context, "site_header": name, "site_title": name}

    def login(self, request: HttpRequest, extra_context: object = None) -> HttpResponse:  # noqa: ARG002
        """The program's login instead of the admin's, so that its waits apply."""
        return redirect("login")

    def password_change(  # type: ignore[override]  # a redirect, not the admin's form
        self,
        request: HttpRequest,  # noqa: ARG002
        extra_context: object = None,  # noqa: ARG002
    ) -> HttpResponse:
        """The program's own form on the settings page, with the login's waits (SEC-09)."""
        return redirect("settings")
