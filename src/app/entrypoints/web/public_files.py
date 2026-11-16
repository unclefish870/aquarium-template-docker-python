"""Files the browser asks for without a session (UI-05, UI-11).

The program's icon, the same with a red dot, and with the block `installable-app` the web app
manifest and its icons. They
hold nothing but the program's name and look, like /health holds nothing but its state: browsers
fetch the icon and the manifest without the session cookie. Every answer carries an `ETag` and
`no-cache`: the browser asks again each time and gets a `304` while the file is the same, so a new
icon or name shows at once.
"""

import hashlib
import json  # aquarium:block installable-app
from pathlib import Path

from django.http import HttpRequest, HttpResponse, HttpResponseBase
from django.http.response import Http404  # aquarium:block installable-app
from django.utils.cache import get_conditional_response
from django.views.decorators.http import require_safe

from app.entrypoints.web.base_path import base_of  # aquarium:block installable-app
from app.entrypoints.web.wsgi import site

ICON = Path("frontend") / "icon.svg"


def cached_file(request: HttpRequest, content: bytes, content_type: str) -> HttpResponseBase:
    """The content with its `ETag`; `304` when the browser has it already."""
    etag = f'"{hashlib.sha256(content).hexdigest()[:20]}"'
    unchanged = get_conditional_response(request, etag=etag)
    response = unchanged or HttpResponse(content, content_type=content_type)
    response["ETag"] = etag
    response["Cache-Control"] = "no-cache"
    return response


@require_safe
def icon(request: HttpRequest) -> HttpResponseBase:
    """`config/frontend/icon.svg`, the icon of the browser's tab on every page."""
    path = site(request).app.paths.shipped_config / ICON
    return cached_file(request, path.read_bytes(), "image/svg+xml")


# The tab's icon once a job of the account failed (frontend/src/app/signals.ts): the program's
# icon with a dot in the colour of errors in its upper right corner, ringed in white, so that it
# shows on any picture. Drawn from icon.svg on every call, so that a new icon gets its dot at once.
ALERT_DOT = '<circle cx="400" cy="112" r="96" fill="{colour}" stroke="#ffffff" stroke-width="24"/>'


@require_safe
def icon_alert(request: HttpRequest) -> HttpResponseBase:
    """`/icon-alert.svg`: the program's icon with the red dot."""
    web = site(request)
    picture = (web.app.paths.shipped_config / ICON).read_text(encoding="utf-8")
    head, end, tail = picture.rpartition("</svg>")
    dot = ALERT_DOT.format(colour=web.theme.tokens["color-error"])
    return cached_file(request, f"{head}{dot}{end}{tail}".encode(), "image/svg+xml")


# aquarium:begin block installable-app
# A browser installs the Vue app as an app of its own from the manifest: the program's name and
# description in the interface's language, start and scope /app/, a window of its own, the colours
# of ui.json, the icons and shortcuts to the views every account may open. scripts/app_icons.py
# draws the PNG icons from icon.svg.
APP = "/app/"
MANIFEST_TYPE = "application/manifest+json"
APP_ICONS = Path("frontend") / "app-icons"
# The icons of the manifest: file, size, purpose. A maskable icon keeps its picture in the inner
# 80 %, the platform cuts the rest to its shape; icon.svg is drawn so that one picture serves both.
MANIFEST_ICONS = (
    ("icon-192.png", "192x192", "any"),
    ("icon-512.png", "512x512", "any"),
    ("maskable-512.png", "512x512", "maskable"),
)
# Apple's home screen takes this one from the app's page, not from the manifest.
TOUCH_ICON = "apple-touch-icon.png"
# Shortcuts in the installed app's menu: views every account may open, by the key of their title;
# the manifest is the same for every account, so no view of the administration. Platforms show
# about four.
SHORTCUTS = (
    ("vue.status.title", ""),
    ("vue.jobs.title", "jobs"),
    ("vue.schedules.title", "schedules"),
    ("vue.account.title", "account"),
)


@require_safe
def app_manifest(request: HttpRequest) -> HttpResponseBase:
    """The web app manifest, `/manifest.webmanifest`."""
    web = site(request)
    t = web.translator
    colors = web.theme.tokens
    base = base_of(request)  # below a reverse proxy's path, the app's addresses have it (SEC-07)
    app = f"{base}{APP}"
    body = {
        "id": app,
        "name": web.app.program.name,
        "short_name": web.app.program.name,
        "description": t.text("program.description"),
        "lang": t.language,
        "start_url": app,
        "scope": app,
        "display": "standalone",
        "background_color": colors["color-background"],
        "theme_color": colors["color-background"],
        "icons": [
            {
                "src": f"{base}/app-icons/{name}",
                "sizes": sizes,
                "type": "image/png",
                "purpose": purpose,
            }
            for name, sizes, purpose in MANIFEST_ICONS
        ],
        "shortcuts": [{"name": t.text(key), "url": f"{app}{view}"} for key, view in SHORTCUTS],
    }
    # A format of its own, no answer of the API (UI-18): browsers read it, never the app.
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return cached_file(request, text.encode(), MANIFEST_TYPE)


@require_safe
def app_icon(request: HttpRequest, name: str) -> HttpResponseBase:
    """One of the PNG icons, `/app-icons/<name>`."""
    if name not in {TOUCH_ICON, *(file for file, _, _ in MANIFEST_ICONS)}:
        raise Http404
    path = site(request).app.paths.shipped_config / APP_ICONS / name
    return cached_file(request, path.read_bytes(), "image/png")


# aquarium:end block installable-app
