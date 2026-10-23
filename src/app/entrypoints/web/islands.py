# aquarium:begin block vue
"""What the pages hand to Vue (UI-08, UI-09): the built scripts, props and the events as JSON.

scripts/vue.py builds frontend/ into static/build/vue/, one file per entry. A page mounts an
island on an element with `data-island` and its props as JSON in `data-props`; the content the
server rendered inside it stays for browsers without the build. Texts come from the same i18n
files as the pages, with their placeholders, which the components fill in.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from app.entrypoints.cli import units
from app.entrypoints.web.site import Site
from app.entrypoints.web.theme import STATIC

BUILD = "build/vue"
# The texts of the events island, also those of the server's events table.
EVENTS_TEXTS = ("web.status", "vue.events")


@dataclass(frozen=True, slots=True)
class Mount:
    """What a page needs to mount a component.

    Attributes:
        script: The built entry relative to the static folder; `None` before the first build,
            then the page shows what the server rendered.
        props: The component's props as JSON, for `data-props`.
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


def events_island(web: Site, source: str) -> Mount:
    """The events island of the status page: filter by text and level, counts live (V1).

    Args:
        web: The site.
        source: The address of the events as JSON.
    """
    texts = web.translator.templates(*EVENTS_TEXTS)
    return Mount(script("islands"), props(source=source, texts=texts))


def events_json(web: Site) -> dict[str, object]:
    """The recent events, newest first, as the status page shows them (LOG-09)."""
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


# aquarium:end block vue
