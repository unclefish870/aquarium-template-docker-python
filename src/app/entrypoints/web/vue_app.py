"""The Vue app (UI-05) under /app/: one page from the server, the router does the rest.

scripts/vue.py builds frontend/ into static/build/vue/. The server keeps the sign-in, the setup and
the error pages; every address below /app/ answers with the same page, so that a reload or a link
to a view of the app works. Texts come from the same i18n files as the pages, with their
placeholders, which the components fill in.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from app.entrypoints.cli import units
from app.entrypoints.web.site import Site
from app.entrypoints.web.theme import STATIC

BUILD = "build/vue"
APP_TEXTS = ("web.status", "vue.events", "vue.app")


@dataclass(frozen=True, slots=True)
class Mount:
    """What the app's page needs to mount the app.

    Attributes:
        script: The built entry relative to the static folder; `None` before the first build.
        props: The app's props as JSON, for `data-props`.
    """

    script: str | None
    props: str


def script(entry: str, static: Path = STATIC) -> str | None:
    """Returns the built entry `<entry>.js` relative to the static folder, if it exists."""
    path = f"{BUILD}/{entry}.js"
    return path if (static / path).is_file() else None


def props(**values: object) -> str:
    """Returns props as JSON; the templates escape it for the attribute."""
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


def app_mount(web: Site, base: str, source: str) -> Mount:
    """The app's page.

    Args:
        web: The site.
        base: The address of the app, the router's base.
        source: The address of the events as JSON.
    """
    texts = web.translator.templates(*APP_TEXTS)
    return Mount(script("app"), props(base=base, source=source, texts=texts))


def events_json(web: Site) -> dict[str, object]:
    """The recent events, newest first (LOG-09)."""
    return {
        "events": [
            {
                "time": units.time_text(entry.ts),
                "level": entry.level,
                "event": entry.event,
                "error_id": entry.error_id,
                "details": [f"{name}={value}" for name, value in entry.fields.items()],
            }
            for entry in reversed(web.recent.entries())
        ]
    }
