# aquarium:begin block vue
"""What the pages hand to Vue: built scripts, props, texts with placeholders (UI-09, UI-15)."""

import json
from pathlib import Path

from app.entrypoints.web.islands import props, script
from app.platform.i18n import Translator


def test_a_script_is_linked_only_once_it_is_built(tmp_path: Path) -> None:
    assert script("islands", tmp_path) is None
    (tmp_path / "build" / "vue").mkdir(parents=True)
    (tmp_path / "build" / "vue" / "islands.js").write_text("", encoding="utf-8")
    assert script("islands", tmp_path) == "build/vue/islands.js"
    assert script("app", tmp_path) is None


def test_props_are_json_that_keeps_every_character() -> None:
    text = props(source="/api/events", texts={"a": 'Größe "<b>"'})
    assert json.loads(text) == {"source": "/api/events", "texts": {"a": 'Größe "<b>"'}}
    assert "Größe" in text


def test_texts_go_to_vue_with_their_placeholders_and_only_below_the_prefixes() -> None:
    translator = Translator(
        {
            "en": {
                "vue.events.shown": "{shown} of {total}",
                "vue.eventsless": "other",
                "web.status.time": "Time",
                "web.nav.status": "Status",
            }
        },
        "en",
    )
    assert translator.templates("vue.events", "web.status") == {
        "vue.events.shown": "{shown} of {total}",
        "web.status.time": "Time",
    }


# aquarium:end block vue
