"""The JSON endpoints of the Vue app (UI-05), behind the same login as the pages."""

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_safe

from app.entrypoints.web.middleware import staff_only
from app.entrypoints.web.vue_app import events_json
from app.entrypoints.web.wsgi import site


@staff_only
@require_safe
def events(request: HttpRequest) -> JsonResponse:
    """The recent events (LOG-09), newest first; administrators only."""
    return JsonResponse(events_json(site(request)))
