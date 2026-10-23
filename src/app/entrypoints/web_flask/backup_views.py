# aquarium:begin block backup
"""The backup page (BAK-01): create, verify and restore, behind the login, as `admin`.

Backup, verification and restore run in the background (UI-02); the page asks for their state with
htmx. A restore shows its preview first and needs a confirmation (BAK-04, CLI-07).
"""

from flask import (
    Blueprint,
    flash,
    get_template_attribute,
    redirect,
    render_template,
    request,
    url_for,
)
from werkzeug.wrappers import Response as BaseResponse

from app.entrypoints.web.pages import backup_page, start_backup_operation
from app.entrypoints.web_flask.site import site
from app.kernel.errors import AppError
from app.modules.backup import RestoreReport

backup_pages = Blueprint("backup", __name__)


@backup_pages.get("/backup")
def backup() -> str:
    """The backups in /backups and the state of the last operation."""
    return render_template("backup.html", **backup_page(site()))


@backup_pages.get("/backup/state")
def state() -> str:
    """The page's body alone, for htmx polling while an operation runs."""
    body: str = get_template_attribute("parts.html", "backup_body")(**backup_page(site()))
    return body


@backup_pages.post("/backup")
def create() -> BaseResponse:
    """Makes a backup now, like `backup`."""
    return _start("backup")


@backup_pages.post("/backup/verify")
def verify() -> BaseResponse:
    """Checks one backup, like `verify <name>`."""
    return _start("verify", request.form.get("name", ""))


@backup_pages.get("/backup/restore")
def preview() -> str | BaseResponse:
    """Shows what a restore brings back and replaces, like `restore <name> --dry-run`."""
    web = site()
    try:
        name = request.args.get("name", "")
        report = web.call(RestoreReport, "restore", name, dry_run=True, verify=False)
    except AppError as error:
        flash(web.report(error), "error")
        return redirect(url_for("backup.backup"))
    return render_template("backup.html", preview=report, **backup_page(web))


@backup_pages.post("/backup/restore")
def restore() -> BaseResponse:
    """Restores after the confirmation; the interface is in maintenance mode meanwhile."""
    name = request.form.get("name", "")
    if request.form.get("confirm") != "yes":
        flash(site().translator.text("web.backup.confirm_missing"), "error")
        return redirect(url_for("backup.preview", name=name))
    return _start("restore", name)


def _start(action: str, *arguments: str) -> BaseResponse:
    busy = start_backup_operation(site(), action, *arguments)
    if busy:
        flash(busy, "error")
    return redirect(url_for("backup.backup"))


# aquarium:end block backup
