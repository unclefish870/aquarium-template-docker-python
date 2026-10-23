"""The theme from `config/frontend/ui.json` (UI-11, UI-12, UI-14).

The design tokens are the only source of the look: `serve` renders them once into `theme.css` as
CSS custom properties, which app.css uses; the light values hold by default, the dark ones when the
browser prefers a dark scheme. The colors the interface puts on top of each other are checked for
sufficient contrast.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import ConfigError
from app.platform.files import read_json

SCHEMA_VERSION = 1
_NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
# A value cannot end its declaration, the rule or the style element (CSS injection).
_UNSAFE = re.compile(r"[;{}<>\\\n\r]")
_COLOR = re.compile(r"#[0-9a-f]{6}", re.IGNORECASE)
# htmx and the styles, shared by Flask and Django.
STATIC = Path(__file__).parent / "static"

# The colors the interface puts on top of each other, with their least contrast: 4.5:1 for text,
# 3:1 for the borders of controls, message bars and the focus ring (WCAG 2.2, 1.4.3 and 1.4.11).
CHECKED: tuple[tuple[str, str, float], ...] = (
    ("color-text", "color-background", 4.5),
    ("color-text", "color-surface", 4.5),
    ("color-muted", "color-background", 4.5),
    ("color-muted", "color-surface", 4.5),
    ("color-accent", "color-background", 4.5),
    ("color-accent", "color-surface", 4.5),
    ("color-accent-text", "color-accent", 4.5),
    ("color-accent-text", "color-error", 4.5),
    ("color-error", "color-background", 4.5),
    ("color-error", "color-surface", 4.5),
    ("color-ok", "color-surface", 3.0),
    ("color-control", "color-background", 3.0),
    ("color-control", "color-surface", 3.0),
    ("color-focus", "color-background", 3.0),
    ("color-focus", "color-surface", 3.0),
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
    """

    foreground: str
    background: str
    scheme: str
    ratio: float
    minimum: float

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
            value that cannot stand in CSS, a color that is not `#rrggbb`, or a dark value for a
            token that is no color.
    """
    content = read_json(path)
    if content.get("schema_version") != SCHEMA_VERSION:
        raise _invalid(path, f"schema_version must be {SCHEMA_VERSION}")
    tokens = _tokens(path, content.get("tokens"), "tokens")
    dark = _tokens(path, content.get("dark", {}), "dark")
    for name in dark:
        if not name.startswith("color-") or name not in tokens:
            raise _invalid(path, f"dark.{name} names no color token")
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


def theme_css(theme: Theme) -> str:
    """Returns `theme.css`: the tokens as custom properties, and a swatch class per color.

    The swatches let the style guide show each color without inline styles (CSP, SEC-08).
    """
    lines = [
        "/* Generated from config/frontend/ui.json at the start of serve (UI-11). */",
        ":root {",
        f"  color-scheme: {'light dark' if theme.dark else 'light'};",
        *(f"  --{name}: {value};" for name, value in theme.tokens.items()),
        "}",
    ]
    if theme.dark:
        lines += [
            "@media (prefers-color-scheme: dark) {",
            "  :root {",
            *(f"    --{name}: {value};" for name, value in theme.dark.items()),
            "  }",
            "}",
        ]
    lines += [f".swatch-{name} {{ background: var(--{name}); }}" for name in theme.colors]
    return "\n".join(lines) + "\n"


def contrasts(theme: Theme) -> list[Contrast]:
    """The contrast of every checked pair in each scheme, without pairs of missing tokens."""
    schemes = [("light", dict(theme.tokens))]
    if theme.dark:
        schemes.append(("dark", {**theme.tokens, **theme.dark}))
    return [
        Contrast(front, back, scheme, contrast(values[front], values[back]), minimum)
        for scheme, values in schemes
        for front, back, minimum in CHECKED
        if front in values and back in values
    ]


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
