"""The start check of `config/frontend/ui.json` (UI-11, UI-12, UI-14).

The design tokens are the only source of the look. The build turns them into the stylesheet
(frontend/build/tokens.ts checks them the same way); the program checks the file again at start and
refuses an invalid one, before a user sees a broken page. The colors the interface puts on top of
each other are checked for sufficient contrast; the workbench shows the result (workbench.py).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import ConfigError
from app.platform.files import read_json

SCHEMA_VERSION = 1
_NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
# A value cannot end its declaration or the rule (CSS injection).
_UNSAFE = re.compile(r"[;{}<>\\\n\r]")
_COLOR = re.compile(r"#[0-9a-f]{6}", re.IGNORECASE)
# The named colors of avatars, tags and charts: color-palette-1 to color-palette-8.
PALETTE = tuple(f"color-palette-{number}" for number in range(1, 9))

# The theme colors of Tabler's components: each is text on the background and the surface, text on
# its own light shade (badges, alerts) and the fill of a button with the accent's text color on it.
TONES = ("color-accent", "color-muted", "color-ok", "color-info", "color-warning", "color-error")
# The suffix of a light shade: the color at this share on the background, and on the surface; a
# pair counts the weaker of the two.
LIGHT = "-lt"
_LIGHT_SHARE = 0.1

# The sidebar's own colors (optional, like the bar's, the headings' and the icons' below).
SIDEBAR = "color-sidebar-background"
SIDEBAR_ACTIVE = "color-sidebar-active-background"
# The sidebar's colors come all or none: the fallbacks draw a dark sidebar, which one light
# background of its own would turn into light text on light, a pair no check would see (UI-14).
SIDEBAR_COLORS = (
    SIDEBAR,
    "color-sidebar-text",
    "color-sidebar-muted",
    "color-sidebar-active",
    SIDEBAR_ACTIVE,
    "color-sidebar-border",
    "color-sidebar-focus",
)
HEADER = "color-header-background"

# The colors the interface puts on top of each other, with their least contrast: 4.5:1 for text,
# 3:1 for the borders of controls, the focus ring, icons and the palette in charts (WCAG 2.2, 1.4.3
# and 1.4.11). An avatar writes its initials in the accent's text color on a palette color. The
# sidebar has its own text, muted text, active view and focus ring on its own background; the bar
# carries text, controls and the focus ring of the page.
CHECKED: tuple[tuple[str, str, float], ...] = (
    ("color-text", "color-background", 4.5),
    ("color-text", "color-surface", 4.5),
    *((tone, "color-background", 4.5) for tone in TONES),
    *((tone, "color-surface", 4.5) for tone in TONES),
    *((tone, f"{tone}{LIGHT}", 4.5) for tone in TONES),
    *(("color-accent-text", tone, 4.5) for tone in TONES),
    ("color-control", "color-background", 3.0),
    ("color-control", "color-surface", 3.0),
    ("color-focus", "color-background", 3.0),
    ("color-focus", "color-surface", 3.0),
    *(("color-accent-text", color, 4.5) for color in PALETTE),
    *((color, "color-surface", 3.0) for color in PALETTE),
    ("color-heading", "color-background", 4.5),
    ("color-heading", "color-surface", 4.5),
    ("color-sidebar-text", SIDEBAR, 4.5),
    ("color-sidebar-muted", SIDEBAR, 4.5),
    ("color-sidebar-active", SIDEBAR, 4.5),
    ("color-sidebar-active", SIDEBAR_ACTIVE, 4.5),
    ("color-sidebar-focus", SIDEBAR, 3.0),
    ("color-sidebar-focus", SIDEBAR_ACTIVE, 3.0),
    ("color-text", HEADER, 4.5),
    ("color-muted", HEADER, 4.5),
    ("color-control", HEADER, 3.0),
    ("color-focus", HEADER, 3.0),
    ("color-icon", "color-background", 3.0),
    ("color-icon", "color-surface", 3.0),
)


@dataclass(frozen=True, slots=True)
class Theme:
    """The design tokens of ui.json.

    Attributes:
        tokens: Every token with its value; colors as `#rrggbb`.
        dark: Colors that replace their token when the browser prefers a dark scheme.
    """

    tokens: Mapping[str, str]
    dark: Mapping[str, str]

    @property
    def colors(self) -> tuple[str, ...]:
        """The names of the color tokens, in the order of ui.json."""
        return tuple(name for name in self.tokens if name.startswith("color-"))


@dataclass(frozen=True, slots=True)
class Contrast:
    """The contrast of one pair of colors in one scheme.

    Attributes:
        foreground: The token in front, for example text.
        background: The token behind it.
        scheme: `light` or `dark`.
        ratio: The contrast ratio, from 1 to 21.
        minimum: The least ratio the pair needs.
        front: The color in front, `#rrggbb`.
        back: The color behind it; for a light shade the blend that gives the weaker contrast.
    """

    foreground: str
    background: str
    scheme: str
    ratio: float
    minimum: float
    front: str
    back: str

    @property
    def sufficient(self) -> bool:
        """Whether the pair has at least its minimum."""
        return self.ratio >= self.minimum


def load_theme(path: Path) -> Theme:
    """Reads and checks ui.json.

    Args:
        path: The file, `config/frontend/ui.json`.

    Returns:
        The theme.

    Raises:
        ConfigError: The file is missing or invalid: an unknown schema version, a token name or
            value that cannot stand in CSS, a color that is not `#rrggbb`, a dark value for a
            token that is no color, or only some of the sidebar's colors.
    """
    content = read_json(path)
    if content.get("schema_version") != SCHEMA_VERSION:
        raise _invalid(path, f"schema_version must be {SCHEMA_VERSION}")
    tokens = _tokens(path, content.get("tokens"), "tokens")
    dark = _tokens(path, content.get("dark", {}), "dark")
    for name in dark:
        if not name.startswith("color-") or name not in tokens:
            raise _invalid(path, f"dark.{name} names no color token")
    given = [name for name in SIDEBAR_COLORS if name in tokens]
    if given and len(given) < len(SIDEBAR_COLORS):
        missing = ", ".join(name for name in SIDEBAR_COLORS if name not in tokens)
        raise _invalid(path, f"the sidebar's colors come all or none; missing: {missing}")
    return Theme(tokens, dark)


def _tokens(path: Path, value: object, section: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise _invalid(path, f"{section} must be an object")
    tokens: dict[str, str] = {}
    for name, token in value.items():
        if not _NAME.fullmatch(name):
            raise _invalid(path, f"{section}.{name} is no valid name")
        if not isinstance(token, str) or not token.strip() or _UNSAFE.search(token):
            raise _invalid(path, f"{section}.{name} is no valid CSS value")
        if name.startswith("color-") and not _COLOR.fullmatch(token):
            raise _invalid(path, f"{section}.{name} must be a color as #rrggbb")
        tokens[name] = token.strip()
    return tokens


def _invalid(path: Path, detail: str) -> ConfigError:
    return ConfigError("config_invalid", file=str(path), detail=detail)


def contrasts(theme: Theme) -> list[Contrast]:
    """The contrast of every checked pair in each scheme, without pairs of missing tokens."""
    schemes = [("light", dict(theme.tokens))]
    if theme.dark:
        schemes.append(("dark", {**theme.tokens, **theme.dark}))
    return [
        Contrast(front, back, scheme, contrast(values[front], color), minimum, values[front], color)
        for scheme, values in schemes
        for front, back, minimum in CHECKED
        if (color := _behind(values, front, back)) is not None
    ]


def _behind(values: Mapping[str, str], front: str, back: str) -> str | None:
    """The color behind `front`; None when a token is missing.

    That is the token `back`, or for a light shade its blend over the background or the surface,
    whichever gives the weaker contrast.
    """
    if front not in values:
        return None
    if back in values:
        return values[back]
    color = values.get(back.removesuffix(LIGHT))
    behind = [values[name] for name in ("color-background", "color-surface") if name in values]
    if not back.endswith(LIGHT) or color is None or not behind:
        return None
    shades = (_shade(color, under) for under in behind)
    return min(shades, key=lambda shade: contrast(values[front], shade))


def _shade(color: str, behind: str) -> str:
    """A color at the share of a light shade over another, as the browser blends it."""
    mixed = (
        _LIGHT_SHARE * int(color[index : index + 2], 16)
        + (1 - _LIGHT_SHARE) * int(behind[index : index + 2], 16)
        for index in (1, 3, 5)
    )
    return "#" + "".join(f"{round(channel):02x}" for channel in mixed)


def contrast(first: str, second: str) -> float:
    """The contrast ratio of two colors `#rrggbb` (WCAG 2.2), rounded to two places."""
    lighter, darker = sorted((_luminance(first), _luminance(second)), reverse=True)
    return round((lighter + 0.05) / (darker + 0.05), 2)


# Below this a channel of sRGB is linear (WCAG 2.2, relative luminance).
_LINEAR_UP_TO = 0.04045


def _luminance(color: str) -> float:
    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [c / 12.92 if c <= _LINEAR_UP_TO else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
