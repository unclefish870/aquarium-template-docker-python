"""The theme from ui.json: checked tokens, theme.css, contrasts (UI-11, UI-12, UI-14)."""

import json
import re
from pathlib import Path

import pytest

from app.entrypoints.web.theme import (
    Theme,
    contrast,
    contrasts,
    load_theme,
    theme_css,
)
from app.kernel.errors import ConfigError

ROOT = Path(__file__).resolve().parents[3]
UI_JSON = ROOT / "config" / "frontend" / "ui.json"
APP_CSS = ROOT / "src" / "app" / "entrypoints" / "web" / "static" / "app.css"


def _write(tmp_path: Path, content: object) -> Path:
    path = tmp_path / "ui.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    return path


def test_the_shipped_theme_loads_with_light_and_dark_colors() -> None:
    theme = load_theme(UI_JSON)
    assert theme.tokens["color-background"] == "#ffffff"
    assert set(theme.dark) <= set(theme.colors)
    assert theme.colors[0] == "color-text"


def test_every_checked_pair_of_the_shipped_theme_has_enough_contrast() -> None:
    """UI-14: sufficient contrast, in the light and the dark scheme."""
    pairs = contrasts(load_theme(UI_JSON))
    assert {pair.scheme for pair in pairs} == {"light", "dark"}
    assert [pair for pair in pairs if not pair.sufficient] == []


def test_app_css_has_no_values_of_its_own_and_uses_only_tokens_of_ui_json() -> None:
    """UI-11: ui.json is the only source of the look."""
    css = APP_CSS.read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\b(rgb|hsl)a?\(", code)
    assert not re.search(r"font-family:(?!\s*var\()", code)
    used = set(re.findall(r"var\(--([a-z0-9-]+)\)", code))
    assert used <= set(load_theme(UI_JSON).tokens)


def test_theme_css_sets_every_token_the_dark_colors_and_a_swatch_per_color() -> None:
    theme = Theme(
        {"color-text": "#000000", "color-background": "#ffffff", "space": "1rem"},
        {"color-text": "#eeeeee"},
    )
    css = theme_css(theme)
    assert "  color-scheme: light dark;\n  --color-text: #000000;\n" in css
    assert "  --space: 1rem;\n" in css
    assert "@media (prefers-color-scheme: dark) {\n  :root {\n    --color-text: #eeeeee;\n" in css
    assert ".swatch-color-background { background: var(--color-background); }" in css
    assert ".swatch-space" not in css


def test_without_dark_colors_the_scheme_is_light_only() -> None:
    css = theme_css(Theme({"color-text": "#000000"}, {}))
    assert "color-scheme: light;" in css
    assert "@media" not in css
    assert contrasts(Theme({"color-text": "#000000"}, {})) == []


@pytest.mark.parametrize(
    ("first", "second", "ratio"),
    [("#000000", "#ffffff", 21.0), ("#ffffff", "#000000", 21.0), ("#777777", "#777777", 1.0)],
)
def test_the_contrast_ratio_is_wcags(first: str, second: str, ratio: float) -> None:
    assert contrast(first, second) == ratio
    assert contrast("#0b5cad", "#ffffff") == pytest.approx(6.67, abs=0.01)


def test_a_pair_below_its_minimum_is_not_sufficient() -> None:
    theme = Theme({"color-text": "#999999", "color-background": "#ffffff"}, {})
    (pair,) = contrasts(theme)
    assert (pair.foreground, pair.background, pair.scheme, pair.minimum) == (
        "color-text",
        "color-background",
        "light",
        4.5,
    )
    assert not pair.sufficient


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        ({"tokens": {}}, "schema_version must be 1"),
        ({"schema_version": 2, "tokens": {}}, "schema_version must be 1"),
        ({"schema_version": 1, "tokens": []}, "tokens must be an object"),
        ({"schema_version": 1, "tokens": {"Space": "1rem"}}, "tokens.Space is no valid name"),
        ({"schema_version": 1, "tokens": {"space": 1}}, "tokens.space is no valid CSS value"),
        ({"schema_version": 1, "tokens": {"space": " "}}, "tokens.space is no valid CSS value"),
        (
            {"schema_version": 1, "tokens": {"font": "x; } body {"}},
            "tokens.font is no valid CSS value",
        ),
        (
            {"schema_version": 1, "tokens": {"font": "x</style>"}},
            "tokens.font is no valid CSS value",
        ),
        ({"schema_version": 1, "tokens": {"color-text": "red"}}, "must be a color as #rrggbb"),
        (
            {"schema_version": 1, "tokens": {"space": "1rem"}, "dark": {"space": "2rem"}},
            "names no color token",
        ),
        (
            {"schema_version": 1, "tokens": {"color-a": "#000000"}, "dark": {"color-b": "#ffffff"}},
            "dark.color-b names no color token",
        ),
        ({"schema_version": 1, "tokens": {}, "dark": "none"}, "dark must be an object"),
    ],
)
def test_an_invalid_ui_json_stops_the_start(tmp_path: Path, content: object, detail: str) -> None:
    with pytest.raises(ConfigError) as refused:
        load_theme(_write(tmp_path, content))
    assert detail in str(refused.value.params["detail"])


def test_values_are_kept_without_surrounding_spaces(tmp_path: Path) -> None:
    theme = load_theme(_write(tmp_path, {"schema_version": 1, "tokens": {"space": " 1rem "}}))
    assert theme.tokens == {"space": "1rem"}
    assert theme.dark == {}
