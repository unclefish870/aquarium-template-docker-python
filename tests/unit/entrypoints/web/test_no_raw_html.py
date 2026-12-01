"""No template or component bypasses escaping (SEC-08): every value reaches the page as text."""

import re
from pathlib import Path

from conftest import ROOT

# Jinja2 and Django: `safe`, `mark_safe`, `Markup`, autoescaping off; Vue and TypeScript: raw HTML.
RAW = re.compile(
    r"\|\s*safe\b|mark_safe|Markup\(|autoescape\s+(off|false)|v-html|\.(inner|outer)HTML\b"
)


def _sources() -> list[Path]:
    templates = [*ROOT.glob("src/app/entrypoints/*/templates/**/*.html")]
    frontend = [*ROOT.glob("frontend/src/**/*.vue"), *ROOT.glob("frontend/src/**/*.ts")]
    python = [*ROOT.glob("src/app/entrypoints/web*/**/*.py")]
    return sorted(templates + frontend + python)


def test_nothing_marks_data_as_safe_html() -> None:
    sources = _sources()
    assert sources
    found = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in sources
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if RAW.search(line)
    ]
    assert not found
