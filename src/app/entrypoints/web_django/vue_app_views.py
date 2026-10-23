# aquarium:begin block vue-app
"""The page of the Vue app (UI-08, level 3): /app/ and every address below it."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_safe

from app.entrypoints.web.vue_app import app_mount
from app.entrypoints.web_django.site import site


@require_safe
def page(request: HttpRequest, view: str = "") -> HttpResponse:
    """The same page for every view; the router shows the one in the address."""
    del view  # the router reads it from the address
    mount = app_mount(site(request), reverse("vue_app"), reverse("vue_events"))
    return render(request, "pages/vue_app.html", {"mount": mount})


# aquarium:end block vue-app
