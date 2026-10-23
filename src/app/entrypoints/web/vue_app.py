# aquarium:begin block vue-app
"""The Vue app (UI-08, level 3) under /app/: one page from the server, the router does the rest.

The server keeps the login, the setup, the header and the admin; every address below /app/ answers
with the same page, so that a reload or a link to a view of the app works.
"""

from app.entrypoints.web.islands import EVENTS_TEXTS, Mount, props, script
from app.entrypoints.web.site import Site

APP_TEXTS = (*EVENTS_TEXTS, "vue.app")


def app_mount(web: Site, base: str, source: str) -> Mount:
    """The app's page.

    Args:
        web: The site.
        base: The address of the app, the router's base.
        source: The address of the events as JSON.
    """
    texts = web.translator.templates(*APP_TEXTS)
    return Mount(script("app"), props(base=base, source=source, texts=texts))


# aquarium:end block vue-app
