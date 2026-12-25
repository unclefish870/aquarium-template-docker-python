"""The start check of ui.json, the contrasts, and the custom styles on its tokens (UI-11, UI-14)."""

import json
import re
from pathlib import Path

import pytest

from app.entrypoints.web.theme import (
    Theme,
    contrast,
    contrasts,
    load_theme,
)
from app.kernel.errors import ConfigError
from app.platform.files import read_csv

ROOT = Path(__file__).resolve().parents[4]
UI_JSON = ROOT / "config" / "frontend" / "ui.json"
# The checked pairs as the reference database holds them, and the colors of avatars and charts.
COLOR_PAIRS = ROOT / "reference" / "seed" / "color_pair.csv"
PAIRS = tuple(
    (str(front), str(back), float(str(minimum)))
    for _, front, back, minimum in list(read_csv(COLOR_PAIRS))[1:]
)
PALETTE = tuple(f"color-palette-{number}" for number in range(1, 9))
STYLES = ROOT / "frontend" / "src" / "styles"
# Maps the tokens to Tabler's Sass settings.
MAPPING = "_config.scss"
# Names the font families that the tokens `font` and `font-mono` choose.
FONTS = "_fonts.scss"
# The tokens the stylesheet reads with a fallback, so that ui.json may leave them out.
TOKENS_TS = ROOT / "frontend" / "build" / "tokens.ts"


def _optional() -> set[str]:
    source = TOKENS_TS.read_text(encoding="utf-8")
    match = re.search(r"export const OPTIONAL[^=]*= \[(.*?)\];", source, re.DOTALL)
    assert match is not None
    return set(re.findall(r'"([a-z0-9-]+)"', match.group(1)))


def _write(tmp_path: Path, content: object) -> Path:
    path = tmp_path / "ui.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    return path


def _colors(theme: Theme) -> list[str]:
    """The names of the color tokens, in the order of ui.json."""
    return [name for name in theme.tokens if name.startswith("color-")]


def test_the_shipped_theme_loads_with_light_and_dark_colors() -> None:
    theme = load_theme(UI_JSON)
    assert theme.tokens["color-background"] == "#fafafa"
    assert set(theme.dark) <= set(_colors(theme))
    assert _colors(theme)[0] == "color-text"


def test_the_shipped_theme_names_the_palette_in_both_schemes() -> None:
    theme = load_theme(UI_JSON)
    assert [name for name in _colors(theme) if name.startswith("color-palette-")] == list(PALETTE)
    assert set(PALETTE) <= set(theme.dark)
    checked = {(pair.foreground, pair.background) for pair in contrasts(theme, PAIRS)}
    assert {("color-accent-text", name) for name in PALETTE} <= checked


def test_every_checked_pair_of_the_shipped_theme_has_enough_contrast() -> None:
    """UI-14: sufficient contrast, in the light and the dark scheme."""
    pairs = contrasts(load_theme(UI_JSON), PAIRS)
    assert {pair.scheme for pair in pairs} == {"light", "dark"}
    assert [pair for pair in pairs if not pair.sufficient] == []


def _code(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.DOTALL)


def test_the_custom_styles_have_no_values_of_their_own_and_use_only_tokens_of_ui_json() -> None:
    """UI-11: ui.json is the only source of the look; the partials name its tokens."""
    theme = load_theme(UI_JSON)
    partials = sorted(STYLES.glob("_*.scss"))
    assert len(partials) > 1
    for path in partials:
        code = _code(path)
        if path.name != MAPPING:
            assert not re.search(r"#[0-9a-fA-F]{3,8}\b|(?<![\w-])(rgb|hsl)a?\(", code), path.name
        if path.name != FONTS:
            assert not re.search(r"font-family:(?!\s*var\()", code), path.name
        properties = set(re.findall(r"var\(--([a-z0-9-]+)\s*[,)]", code))
        own = {p for p in properties if not p.startswith("bs-")}
        assert own <= {*theme.tokens, *_optional()}, path.name
        variables = set(re.findall(r"\bt\.\$([a-z0-9-]+)", code))
        known = {*theme.tokens, *(f"dark-{name}" for name in _colors(theme)), "light", "dark"}
        known |= {"sidebar-scheme", "dark-sidebar-scheme"}
        assert variables <= known, path.name


def test_the_shipped_theme_checks_the_sidebar_the_bar_and_the_headings_in_both_schemes() -> None:
    """UI-11: the frame's own colors are checked like the page's, not the icons' without a token."""
    pairs = {
        (pair.foreground, pair.background, pair.scheme)
        for pair in contrasts(load_theme(UI_JSON), PAIRS)
    }
    for scheme in ("light", "dark"):
        for front, back in [
            ("color-sidebar-text", "color-sidebar-background"),
            ("color-sidebar-muted", "color-sidebar-background"),
            ("color-sidebar-active", "color-sidebar-background"),
            ("color-sidebar-active", "color-sidebar-active-background"),
            ("color-sidebar-focus", "color-sidebar-background"),
            ("color-sidebar-focus", "color-sidebar-active-background"),
            ("color-text", "color-header-background"),
            ("color-focus", "color-header-background"),
            ("color-heading", "color-background"),
            ("color-heading", "color-surface"),
        ]:
            assert (front, back, scheme) in pairs
    assert not any(front == "color-icon" for front, _, _ in pairs)


def test_the_shipped_theme_ships_every_optional_token_but_the_icons_color() -> None:
    theme = load_theme(UI_JSON)
    optional = _optional()
    assert "color-icon" in optional
    assert optional - {"color-icon"} <= set(theme.tokens)
    assert {name for name in optional if name.startswith("color-")} - {"color-icon"} <= set(
        theme.dark
    )


@pytest.mark.parametrize(
    ("tokens", "front", "back"),
    [
        (
            {"color-sidebar-text": "#555555", "color-sidebar-background": "#262626"},
            "color-sidebar-text",
            "color-sidebar-background",
        ),
        (
            {"color-sidebar-focus": "#0067c8", "color-sidebar-background": "#262626"},
            "color-sidebar-focus",
            "color-sidebar-background",
        ),
        (
            {"color-heading": "#bbbbbb", "color-background": "#ffffff"},
            "color-heading",
            "color-background",
        ),
        (
            {"color-text": "#404040", "color-header-background": "#333333"},
            "color-text",
            "color-header-background",
        ),
        ({"color-icon": "#dddddd", "color-surface": "#ffffff"}, "color-icon", "color-surface"),
    ],
)
def test_a_pale_color_of_the_frame_or_the_icons_is_reported(
    tokens: dict[str, str], front: str, back: str
) -> None:
    (pair,) = contrasts(Theme(tokens, {}), PAIRS)
    assert (pair.foreground, pair.background) == (front, back)
    assert not pair.sufficient


def test_without_dark_colors_no_pair_is_checked_for_a_missing_token() -> None:
    assert contrasts(Theme({"color-text": "#000000"}, {}), PAIRS) == []


@pytest.mark.parametrize(
    ("first", "second", "ratio"),
    [("#000000", "#ffffff", 21.0), ("#ffffff", "#000000", 21.0), ("#777777", "#777777", 1.0)],
)
def test_the_contrast_ratio_is_wcags(first: str, second: str, ratio: float) -> None:
    assert contrast(first, second) == ratio
    assert contrast("#0b5cad", "#ffffff") == pytest.approx(6.67, abs=0.01)


def test_a_pair_below_its_minimum_is_not_sufficient() -> None:
    theme = Theme({"color-text": "#999999", "color-background": "#ffffff"}, {})
    (pair,) = contrasts(theme, PAIRS)
    assert (pair.foreground, pair.background, pair.scheme, pair.minimum) == (
        "color-text",
        "color-background",
        "light",
        4.5,
    )
    assert (pair.front, pair.back) == ("#999999", "#ffffff")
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
        (
            {"schema_version": 1, "tokens": {"color-sidebar-background": "#f5f5f5"}},
            "the sidebar's colors come all or none; missing: color-sidebar-text",
        ),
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


def test_a_light_shade_counts_the_weaker_of_background_and_surface() -> None:
    """UI-14: a badge writes its color on the color's light shade, over the page or a card."""
    theme = Theme(
        {"color-ok": "#00791b", "color-background": "#fafafa", "color-surface": "#ffffff"}, {}
    )
    shaded = {
        pair.background: pair.ratio
        for pair in contrasts(theme, PAIRS)
        if pair.foreground == "color-ok"
    }
    assert shaded["color-ok-lt"] < shaded["color-background"] < shaded["color-surface"]
    assert shaded["color-ok-lt"] == contrast("#00791b", "#e1ede4")  # 10% on #fafafa
    (badge,) = (pair for pair in contrasts(theme, PAIRS) if pair.background == "color-ok-lt")
    assert (badge.front, badge.back) == ("#00791b", "#e1ede4")  # the colors of the weaker blend
