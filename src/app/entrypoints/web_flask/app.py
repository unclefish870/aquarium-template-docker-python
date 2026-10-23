"""The app factory `create_app()` and Flask's side of `serve` (UI-03).

Every request passes the same checks in this order: the host name, the maintenance mode of a
restore, the CSRF token of a state-changing request, the login. `/health` passes none of them.
"""

import logging
import time
from typing import NoReturn
from wsgiref.types import WSGIApplication

from flask import Flask, Response, g, redirect, render_template, request, url_for
from werkzeug.exceptions import BadRequest, HTTPException
from werkzeug.wrappers import Response as BaseResponse

from app.entrypoints.cli import units
from app.entrypoints.web.protection import host_allowed
from app.entrypoints.web.site import Site
from app.entrypoints.web.theme import STATIC
from app.entrypoints.web_flask import security
from app.entrypoints.web_flask.backup_views import backup_pages  # aquarium:block backup
from app.entrypoints.web_flask.site import password, site
from app.entrypoints.web_flask.views import pages
from app.entrypoints.web_flask.vue_app_views import vue_app  # aquarium:block vue-app
from app.entrypoints.web_flask.vue_views import vue  # aquarium:block vue
from app.kernel.events import Event
from app.modules.access import MIN_LENGTH, CheckPassword

logger = logging.getLogger(__name__)

# Pages anyone may open: the login itself, and what proxies and agents read (UI-02, UI-17).
PUBLIC = frozenset(
    {"pages.health", "pages.llms", "pages.login", "pages.setup", "pages.theme", "static"}
)
# The look: served during a restore too, cached by the browser.
ASSETS = frozenset({"pages.theme", "static"})
# How long a page waits before it asks again during a restore.
MAINTENANCE_RETRY_SECONDS = 5


class FlaskInterface:
    """The Flask interface of `serve`; bootstrap.py builds it with the one password.

    Args:
        password: Checks the one password and tells its generation.
    """

    def __init__(self, password: CheckPassword) -> None:
        self.password = password

    def application(self, web: Site) -> WSGIApplication:
        """Builds the Flask application of the site."""
        return create_app(web, self.password)

    def needs_setup(self) -> bool:
        """Tells whether no password is set yet."""
        return not self.password.is_set()


def create_app(web: Site, password: CheckPassword) -> Flask:
    """Builds the Flask application of one web interface; `serve` hands it to Waitress.

    The debug mode is off for good, also with `FLASK_DEBUG` set: Werkzeug's debugger runs any code
    a visitor sends (SEC-08).

    Args:
        web: The wired program and what the web adds to it.
        password: Checks the one password and tells its generation.

    Returns:
        The WSGI application.
    """
    flask = Flask(__package__ or __name__, static_folder=STATIC)
    flask.config.update(
        DEBUG=False,
        TESTING=False,
        PROPAGATE_EXCEPTIONS=False,
        SECRET_KEY=web.secret_key,
        MAX_CONTENT_LENGTH=web.app.settings.web.max_request_bytes,
        SESSION_COOKIE_NAME=f"{web.app.program.name}_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=security.SESSION_LIFETIME,
        TEMPLATES_AUTO_RELOAD=False,
    )
    flask.extensions["aquarium"] = web
    flask.extensions["aquarium.password"] = password
    flask.jinja_env.globals.update(
        t=lambda key, /, **params: site().translator.text(key, **params),
        csrf_token=security.csrf_token,
        csrf_field=security.CSRF_FIELD,
        password_minimum=MIN_LENGTH,
    )
    flask.jinja_env.filters.update(size=units.size_text, time=units.time_text)
    flask.context_processor(_page_values)
    flask.before_request(_guard)
    flask.after_request(_finish)
    flask.register_blueprint(pages)
    flask.register_blueprint(backup_pages)  # aquarium:block backup
    flask.register_blueprint(vue)  # aquarium:block vue
    flask.register_blueprint(vue_app)  # aquarium:block vue-app
    flask.register_error_handler(HTTPException, _http_error)
    flask.register_error_handler(Exception, _unexpected_error)
    return flask


def _page_values() -> dict[str, object]:
    web = site()
    return {
        "program": web.app.program,
        "language": web.translator.language,
        "signed_in": g.get("signed_in", False),
    }


def _guard() -> BaseResponse | None:
    """The checks before every request (SEC-08, SEC-09, BAK-04)."""
    g.started = time.monotonic()
    web = site()
    if request.endpoint == "pages.health":
        return None
    if not host_allowed(request.host, web.allowed_hosts):
        _rejected("host", host=request.host)
    if web.parts.maintenance() and request.endpoint not in ASSETS:
        page = render_template("maintenance.html", seconds=MAINTENANCE_RETRY_SECONDS)
        return Response(page, 503, {"Retry-After": str(MAINTENANCE_RETRY_SECONDS)})
    if request.method not in security.SAFE_METHODS and not security.csrf_valid():
        _rejected("csrf")
    if request.endpoint in PUBLIC:
        return None
    generation = password().generation()
    if generation is None:
        return _redirect("pages.setup")
    if not security.signed_in(generation):
        return _redirect("pages.login")
    g.signed_in = True
    return None


def _rejected(reason: str, **fields: object) -> NoReturn:
    logger.warning(Event.REQUEST_REJECTED, extra={"reason": reason, "path": request.path, **fields})
    raise BadRequest


def _redirect(endpoint: str) -> BaseResponse:
    """A redirect; for htmx `HX-Redirect`, so that the whole page changes, not a part of it."""
    target = url_for(endpoint)
    if request.headers.get("HX-Request"):
        return Response(status=204, headers={"HX-Redirect": target})
    return redirect(target)


def _finish(response: BaseResponse) -> BaseResponse:
    """Adds the security headers and logs the request without its query string (LOG-10)."""
    for name, value in security.HEADERS.items():
        response.headers.setdefault(name, value)
    if request.endpoint not in ASSETS:
        response.headers.setdefault("Cache-Control", "no-store")
    if request.endpoint != "pages.health":
        started = g.get("started", time.monotonic())
        logger.info(
            Event.WEB_REQUEST,
            extra={
                "method": request.method,
                "path": request.path,
                "status": response.status_code,
                "ms": round((time.monotonic() - started) * 1000),
            },
        )
    return response


def _http_error(error: HTTPException) -> tuple[str, int, list[tuple[str, str]]]:
    """Werkzeug's error with the program's page; its headers stay, such as `Allow` with 405."""
    code = error.code or 500
    t = site().translator
    key = f"web.error.{code}" if t.has(f"web.error.{code}") else "web.error.other"
    headers = [(name, value) for name, value in error.get_headers() if name != "Content-Type"]
    return render_template("error.html", message=t.text(key)), code, headers


def _unexpected_error(error: Exception) -> tuple[str, int]:
    """Any other error: logged with an error ID, which the page names; never a traceback."""
    return render_template("error.html", message=site().report(error)), 500
