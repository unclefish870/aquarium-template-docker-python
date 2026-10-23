# aquarium:begin block vue-app
"""The page of the Vue app (UI-08, level 3): /app/ and every address below it."""

from flask import Blueprint, render_template, url_for

from app.entrypoints.web.vue_app import app_mount
from app.entrypoints.web_flask.site import site

vue_app = Blueprint("vue_app", __name__)


@vue_app.get("/app/", defaults={"view": ""})
@vue_app.get("/app/<path:view>")
def page(view: str) -> str:
    """The same page for every view; the router shows the one in the address."""
    del view  # the router reads it from the address
    mount = app_mount(site(), url_for("vue_app.page"), url_for("vue.events"))
    return render_template("vue_app.html", mount=mount)


# aquarium:end block vue-app
