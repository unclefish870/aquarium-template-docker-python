"""The backup page (BAK-01): create, verify and restore, for administrators.

Backup, verification and restore are jobs in the queue (DAT-10); the page asks for their state with
htmx. A restore shows its preview first and needs a confirmation (BAK-04, CLI-07).
"""

from urllib.parse import urlencode

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, HttpResponseBase
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from app.entrypoints.web.accounts import requester
from app.entrypoints.web.middleware import staff_only
from app.entrypoints.web.pages import backup_page, start_backup_operation
from app.entrypoints.web.wsgi import site
from app.kernel.errors import AppError
from app.modules.backup import RestoreReport


@staff_only
@require_http_methods(["GET", "HEAD", "POST"])
def backup(request: HttpRequest) -> HttpResponseBase:
    """The backups in /backups and the state of the last operation; POST makes a backup now."""
    if request.method == "POST":
        return _start(request, "backup")
    return render(request, "pages/backup.html", backup_page(site(request)))


@staff_only
@require_safe
def state(request: HttpRequest) -> HttpResponse:
    """The page's body alone, for htmx polling while an operation runs."""
    return render(request, "pages/parts/backup.html", backup_page(site(request)))


@staff_only
@require_POST
def verify(request: HttpRequest) -> HttpResponseBase:
    """Checks one backup, like `verify <name>`."""
    return _start(request, "verify", request.POST.get("name", ""))


@staff_only
@require_http_methods(["GET", "HEAD", "POST"])
def restore(request: HttpRequest) -> HttpResponseBase:
    """Shows a restore's preview, or restores after the confirmation.

    GET shows what a restore brings back and replaces, like `restore <name> --dry-run`; POST
    restores, while the interface shows the maintenance page.
    """
    web = site(request)
    if request.method == "POST":
        name = request.POST.get("name", "")
        if request.POST.get("confirm") != "yes":
            messages.error(request, web.translator.text("web.backup.confirm_missing"))
            return redirect(f"{reverse('restore')}?{urlencode({'name': name})}")
        return _start(request, "restore", name)
    try:
        name = request.GET.get("name", "")
        report = web.call(RestoreReport, "restore", name, dry_run=True, verify=False)
    except AppError as error:
        messages.error(request, web.report(error))
        return redirect("backup")
    return render(request, "pages/backup.html", {"preview": report, **backup_page(web)})


def _start(request: HttpRequest, action: str, *arguments: str) -> HttpResponseBase:
    web = site(request)
    try:
        busy = start_backup_operation(web, action, *arguments, requester=requester(request))
    except AppError as error:
        busy = web.report(error)
    if busy:
        messages.error(request, busy)
    return redirect("backup")
