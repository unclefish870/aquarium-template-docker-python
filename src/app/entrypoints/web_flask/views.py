"""The pages: `/health`, `/llms.txt`, login and first password, settings, status (UI-03, UI-13).

Every page calls the use cases of the wired program, the same ones the CLI calls (CLI-01); what the
settings and status pages show is shared with Django (web/pages.py).
"""

import logging

from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    get_template_attribute,  # aquarium:block jobs
    redirect,
    render_template,
    request,
    url_for,
)
from werkzeug.wrappers import Response as BaseResponse

from app.entrypoints.web import pages as shared
from app.entrypoints.web.islands import events_island  # aquarium:block vue
from app.entrypoints.web.llms import llms_txt
from app.entrypoints.web.protection import code_matches
from app.entrypoints.web.site import Site
from app.entrypoints.web_flask import security
from app.entrypoints.web_flask.site import password, site
from app.kernel.errors import AppError
from app.kernel.events import Event
from app.modules.access import PasswordReport
from app.modules.system import HealthReport

logger = logging.getLogger(__name__)

pages = Blueprint("pages", __name__)

type Page = str | BaseResponse | tuple[str, int]


@pages.get("/health")
def health() -> Response:
    """For proxies and load balancers, without login (UI-02); never logged (LOG-10)."""
    healthy = site().call(HealthReport, "health").healthy
    text, code = ("healthy\n", 200) if healthy else ("unhealthy\n", 503)
    return Response(text, code, mimetype="text/plain")


@pages.get("/llms.txt")
def llms() -> Response:
    """The guide for AI agents, without login (UI-17)."""
    app = site().app
    return Response(llms_txt(app.program, app.commands, site().translator), mimetype="text/plain")


@pages.get("/theme.css")
def theme() -> Response:
    """The design tokens of ui.json as CSS (UI-11), without login: the login page needs them too."""
    response = Response(site().theme_css, mimetype="text/css")
    response.cache_control.max_age = shared.THEME_MAX_AGE
    return response


@pages.get("/styleguide")
def styleguide() -> str:
    """Every token and every component (UI-12); only in development mode, else 404."""
    web = site()
    if not web.app.paths.development:
        abort(404)
    return render_template("styleguide.html", **shared.styleguide_page(web))


@pages.get("/")
def index() -> BaseResponse:
    """The start page is the status page."""
    return redirect(url_for("pages.status"))


@pages.route("/login", methods=["GET", "POST"])
def login() -> Page:
    """Signs in with the one password; failed attempts wait longer each time (SEC-09)."""
    web = site()
    generation = password().generation()
    if generation is None:
        return redirect(url_for("pages.setup"))
    if request.method != "POST":  # HEAD too, which Flask adds to every GET route
        return render_template("login.html")
    address = _client()
    refused = _throttled(web, address, "login.html")
    if refused:
        return refused
    if not password()(request.form.get("password", "")):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "login"})
        flash(web.translator.text("web.flask.login.wrong"), "error")
        return render_template("login.html"), 401
    web.throttle.succeeded(address)
    security.sign_in(generation)
    logger.info(Event.LOGIN_SUCCEEDED, extra={"client": address})
    return redirect(url_for("pages.status"))


@pages.route("/setup", methods=["GET", "POST"])
def setup() -> Page:
    """Sets the first password, as `web.password_setup` allows (PLN-05)."""
    web = site()
    mode = web.app.settings.web.password_setup
    if password().is_set():
        return redirect(url_for("pages.login"))
    if request.method != "POST" or mode == "terminal":
        return render_template("setup.html", mode=mode)
    address = _client()
    refused = _throttled(web, address, "setup.html", mode=mode)
    if refused:
        return refused
    if mode == "code" and not code_matches(web.setup_code, request.form.get("code", "")):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "setup"})
        flash(web.translator.text("web.setup.wrong_code"), "error")
        return render_template("setup.html", mode=mode), 401
    web.throttle.succeeded(address)  # the code was right; the password rules are no guess
    failed = _store_password(web)
    if failed:
        return render_template("setup.html", mode=mode), 400
    web.setup_code = None
    _sign_in_again()
    return redirect(url_for("pages.status"))


@pages.post("/logout")
def logout() -> BaseResponse:
    """Ends the session."""
    security.sign_out()
    return redirect(url_for("pages.login"))


@pages.get("/settings")
def settings() -> str:
    """The changeable settings (`set`) and the password."""
    return render_template("settings.html", fields=shared.setting_fields(site()))


@pages.post("/settings")
def change_setting() -> BaseResponse:
    """Stores a value or goes back to the default, like `set <key> <value>` and `--reset`."""
    web = site()
    key = request.form.get("key", "")
    value = None if "reset" in request.form else request.form.get("value", "")
    try:
        flash(shared.change_setting(web, key, value), "ok")
    except AppError as error:
        flash(web.report(error), "error")
    return redirect(url_for("pages.settings"))


@pages.post("/settings/password")
def change_password() -> BaseResponse:
    """Replaces the password; the current one is asked first, with the waits of the login."""
    web = site()
    address = _client()
    wait = web.throttle.wait(address)
    if wait:
        flash(web.translator.text("web.login.wait", seconds=wait), "error")
    elif not password()(request.form.get("current", "")):
        web.throttle.failed(address)
        logger.warning(Event.LOGIN_FAILED, extra={"client": address, "form": "password"})
        flash(web.translator.text("web.password.wrong_current"), "error")
    else:
        web.throttle.succeeded(address)  # the current password was right
        if not _store_password(web):
            _sign_in_again()
        flash(web.translator.text("access.saved"), "ok")
    return redirect(url_for("pages.settings"))


@pages.get("/status")
def status() -> str:
    """The status page (UI-13): system, jobs, the last backup, recent events."""
    page = shared.status_page(site())
    page["island"] = events_island(site(), url_for("vue.events"))  # aquarium:block vue
    return render_template("status.html", **page)


# aquarium:begin block jobs
@pages.get("/status/jobs")
def jobs_part() -> str:
    """The jobs section alone, for htmx polling while jobs run (UI-02)."""
    section: str = get_template_attribute("parts.html", "jobs_section")(shared.jobs_view(site()))
    return section


@pages.post("/jobs/<int:job>/resume")
def resume_job(job: int) -> BaseResponse:
    """Continues an interrupted job in the background, like `resume job` (DAT-10)."""
    web = site()
    try:
        message, started = shared.resume_job(web, job)
        flash(message, "ok" if started else "error")
    except AppError as error:
        flash(web.report(error), "error")
    return redirect(url_for("pages.status"))


@pages.post("/jobs/<int:job>/stop")
def stop_job(job: int) -> BaseResponse:
    """Asks a running job to stop, like `stop job` (DAT-10)."""
    web = site()
    try:
        flash(shared.stop_job(web, job), "ok")
    except AppError as error:
        flash(web.report(error), "error")
    return redirect(url_for("pages.status"))


# aquarium:end block jobs


def _store_password(web: Site) -> bool:
    """Stores the new password of the form; returns whether it failed, with a message shown."""
    new = request.form.get("password", "")
    if new != request.form.get("repeat", ""):
        flash(web.translator.text("web.password.mismatch"), "error")
        return True
    try:
        web.call(PasswordReport, "edit_password", password=new)
    except AppError as error:
        flash(web.report(error), "error")
        return True
    return False


def _sign_in_again() -> None:
    """Signs this browser in with the new password; other sessions end with the old one."""
    generation = password().generation()
    if generation is not None:
        security.sign_in(generation)


def _throttled(web: Site, address: str, template: str, **values: object) -> tuple[str, int] | None:
    wait = web.throttle.wait(address)
    if not wait:
        return None
    flash(web.translator.text("web.login.wait", seconds=wait), "error")
    return render_template(template, **values), 429


def _client() -> str:
    """The client's address, for the login throttle and the log."""
    return request.remote_addr or "unknown"
