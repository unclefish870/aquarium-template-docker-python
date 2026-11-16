"""The built frontend the pages link (UI-06, UI-10).

Vite writes the stylesheet, `icons.svg`, the Vue app, the islands' bundle and the pages' script
with a content hash in every file name and lists them in `.vite/manifest.json`; the pages take
the names from there. The app's own page is the built `index.html`, which links the app's files
itself. Both are read again when the manifest changed, so that a new build in the dev container
is served at once. Hashed files never change under their name, so browsers keep them for good;
everything else under /static/ they ask for again.

A page that comes through Vite's dev server (`scripts/vue.py dev`) links the dev server's sources
instead, with hot reload. Only in development mode: the header that tells it can be sent by anyone.
The dev server serves the app's page itself (frontend/vite.config.ts).

Below the base path of a reverse proxy (SEC-07) every address gets the request's base path; the
manifest's addresses stay without it, so that one build serves every path.
"""

import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from pathlib import Path

from app.platform.files import read_json

# htmx and the build of frontend/.
STATIC = Path(__file__).parent / "static"
BUILD = "build/vue"
MANIFEST = Path(".vite") / "manifest.json"
APP_PAGE = "index.html"
# The service worker that vite-plugin-pwa builds with the block installable-app.
SERVICE_WORKER = "sw.js"
# The manifest's keys: the sources of the entries, and icons.svg (frontend/build/icons.ts).
STYLESHEET = "src/styles/site.scss"
PAGES = "src/pages/main.ts"
ISLANDS = "src/islands/main.ts"
ICONS = "icons.svg"
# Where the built `index.html` names an address at the root (frontend/vite.config.ts); the app's
# page puts the request's base path there, so that one build serves every path (SEC-07).
BASE_PLACEHOLDER = "/__aquarium_base__/"
# The dev server's proxy sets it on every request it passes to Django (frontend/vite.config.ts).
DEV_SERVER_HEADER = "X-Aquarium-Dev-Server"
DEV_CLIENT = "@vite/client"
# Vite's file names: `<name>-<hash>.<extension>`, the hash eight characters of base64url.
_HASHED = re.compile(r"-[A-Za-z0-9_-]{8}\.[A-Za-z0-9]+$")

type Stamp = tuple[int, int, int] | None
"""The manifest's inode, size and time of change; `None` while there is none."""


@dataclass(frozen=True, slots=True)
class Links:
    """The addresses of the frontend files a page links; `None` before the first build.

    Attributes:
        stylesheet: The one stylesheet of every page.
        icons: `icons.svg`, which `{% icon %}` points into.
        pages: The small script of the Django pages, for what htmx cannot do (UI-03).
        islands: The bundle of the Vue islands sign-in, setup, signed out, and with the block
            `external-access` the consent page (UI-03).
        client: Vite's client for hot reload; only through the dev server.
        app: The Vue app's page, the built `index.html` (UI-05); never through the dev server,
            which serves it itself.
    """

    stylesheet: str | None = None
    icons: str | None = None
    pages: str | None = None
    islands: str | None = None
    client: str | None = None
    app: str | None = None


class Assets:
    """The frontend files under the static folder.

    Args:
        static: The static folder; the build lies in `build/vue/` below it.
        url: The address of the static folder (Django's `STATIC_URL`).
    """

    def __init__(self, static: Path, url: str = "/static/") -> None:
        self._manifest = static / BUILD / MANIFEST
        self._app_page = static / BUILD / APP_PAGE
        self._service_worker = static / BUILD / SERVICE_WORKER
        self._prefix = f"{url}{BUILD}/"
        self._stamp: tuple[Stamp, Stamp] = (None, None)
        self._links = Links()
        self._lock = threading.Lock()

    def links(self, *, dev_server: bool = False, base: str = "") -> Links:
        """The files of the last build; for a page through the dev server, its sources.

        Args:
            dev_server: The page came through Vite's dev server.
            base: The request's base path (`SCRIPT_NAME`), which every address gets.
        """
        found = self._dev_server() if dev_server else self._built_links()
        return _below(found, base.rstrip("/")) if base.strip("/") else found

    def _built_links(self) -> Links:
        # The page as well: a build writes it and the manifest one after the other, in any order.
        stamp = (_stamp(self._manifest), _stamp(self._app_page))
        if stamp == self._stamp:
            return self._links
        with self._lock:
            if stamp != self._stamp:
                self._links = Links() if stamp[0] is None else self._built()
                self._stamp = stamp
        return self._links

    def service_worker(self) -> bytes | None:
        """The built service worker; `None` without one (no build, or no block installable-app)."""
        try:
            return self._service_worker.read_bytes()
        except FileNotFoundError:
            return None

    def _built(self) -> Links:
        manifest = read_json(self._manifest)

        def address(key: str) -> str | None:
            entry = manifest.get(key)
            return f"{self._prefix}{entry['file']}" if isinstance(entry, dict) else None

        try:
            app = self._app_page.read_text(encoding="utf-8")
        except FileNotFoundError:
            app = None
        return Links(
            stylesheet=address(STYLESHEET),
            icons=address(ICONS),
            pages=address(PAGES),
            islands=address(ISLANDS),
            app=app,
        )

    def _dev_server(self) -> Links:
        return Links(
            stylesheet=f"{self._prefix}{STYLESHEET}",
            icons=f"{self._prefix}{ICONS}",
            pages=f"{self._prefix}{PAGES}",
            islands=f"{self._prefix}{ISLANDS}",
            client=f"{self._prefix}{DEV_CLIENT}",
        )


def _below(links: Links, base: str) -> Links:
    """The addresses with the base path; the app's page is no address."""
    moved = {
        field.name: f"{base}{value}"
        for field in fields(links)
        if field.name != "app" and isinstance(value := getattr(links, field.name), str)
    }
    return replace(links, **moved)


def through_dev_server(development: bool, headers: Mapping[str, str]) -> bool:
    """Tells whether a request came through Vite's dev server; never outside development mode."""
    return development and headers.get(DEV_SERVER_HEADER) == "1"


def _stamp(path: Path) -> Stamp:
    try:
        found = path.stat()
    except FileNotFoundError:
        return None
    return (found.st_ino, found.st_size, found.st_mtime_ns)


def immutable(_path: str, url: str, static_url: str = "/static/") -> bool:
    """WhiteNoise's test for the files browsers may keep for good: the hashed files of the build."""
    return url.startswith(f"{static_url}{BUILD}/") and _HASHED.search(url) is not None
