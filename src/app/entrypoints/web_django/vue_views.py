# aquarium:begin block vue
"""The JSON endpoints of the Vue islands (UI-09), behind the same login as the pages."""

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_safe

from app.entrypoints.web.islands import events_json
from app.entrypoints.web_django.middleware import staff_only
from app.entrypoints.web_django.site import site


@staff_only
@require_safe
def events(request: HttpRequest) -> JsonResponse:
    """The recent events of the status page (LOG-09), newest first; administrators only."""
    return JsonResponse(events_json(site(request)))


# aquarium:end block vue
