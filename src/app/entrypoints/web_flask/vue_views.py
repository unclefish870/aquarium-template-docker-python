# aquarium:begin block vue
"""The JSON endpoints of the Vue islands (UI-09), behind the same login as the pages."""

from flask import Blueprint

from app.entrypoints.web.islands import events_json
from app.entrypoints.web_flask.site import site

vue = Blueprint("vue", __name__)


@vue.get("/api/events")
def events() -> dict[str, object]:
    """The recent events of the status page (LOG-09), newest first."""
    return events_json(site())


# aquarium:end block vue
