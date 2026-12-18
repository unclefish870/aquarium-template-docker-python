"""The page of the Vue app (UI-05): /app/ and every address below it, and its service worker.

scripts/vue.py builds frontend/ into static/build/vue/; its `index.html` is the page, the same for
every address, so that a reload or a link to a view of the app works and the router shows it. The
app reads everything else from the API: the account, the texts, the program (UI-18). Before the
first build, a page says how to build it. Each answer names a nonce of its own in its content
security policy and in a <meta> of the page, which CodeMirror puts on its style element (SEC-08).
The workbench (UI-12) exists only in development mode; elsewhere its address answers 404, and the
app of an image is built without it (workbench.py). Below a reverse proxy's path (SEC-07) the
page names the request's base path, in the addresses the build left open and in a <meta> the app
reads for its own addresses.

With the block `installable-app` the build holds the service worker `sw.js`, served as /app/sw.js,
so that its scope is the app. Without the block this address answers with a service worker that
removes itself, its caches and its hold on the pages, so that a browser that installed the app
before the block was pruned gets every page from the server again.
"""

from django.http import Http404, HttpRequest, HttpResponse, HttpResponseBase
from django.middleware.csp import get_nonce
from django.shortcuts import render
from django.utils.html import escape
from django.views.decorators.http import require_safe

from app.entrypoints.web.assets import BASE_PLACEHOLDER
from app.entrypoints.web.base_path import base_of
from app.entrypoints.web.public_files import cached_file
from app.entrypoints.web.workbench import VIEW
from app.entrypoints.web.wsgi import site

JAVASCRIPT = "text/javascript; charset=utf-8"
# vite-plugin-pwa's `selfDestroying`, which needs no build: it goes when it comes.
REMOVAL = b"""// No service worker for this program: this one removes itself (UI-05).
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      await caches.delete(name);
    }
    await self.registration.unregister();
    for (const client of await self.clients.matchAll({ type: "window" })) {
      client.navigate(client.url);
    }
  })());
});
"""


@require_safe
def page(request: HttpRequest, view: str = "") -> HttpResponse:
    """The same page for every view; the router shows the one in the address."""
    web = site(request)
    if view == VIEW and not web.app.paths.development:
        raise Http404
    app = web.assets.links().app
    if app is None:
        return render(request, "pages/vue_app.html")
    page = filled(app, f"{base_of(request)}/", str(get_nonce(request)))
    return HttpResponse(page, content_type="text/html; charset=utf-8")


def filled(app: str, base: str, nonce: str) -> str:
    """The built page with the base path where the build left it open, and the nonce.

    Both are escaped wherever they go into the page: the setting only allows a plain path, and
    the page stays safe even so.
    """
    head = (
        f'<meta name="csp-nonce" content="{escape(nonce)}">\n'
        f'<meta name="aquarium-base" content="{escape(base)}">\n</head>'
    )
    return app.replace(BASE_PLACEHOLDER, str(escape(base))).replace("</head>", head, 1)


@require_safe
def service_worker(request: HttpRequest) -> HttpResponseBase:
    """The built service worker; without one the service worker that removes itself."""
    script = site(request).assets.service_worker()
    return cached_file(request, REMOVAL if script is None else script, JAVASCRIPT)
