"""What the style guide shows.

Django renders these values with its template; they come from the wired program (CLI-01).
"""

from app.entrypoints.web.site import Site
from app.entrypoints.web.theme import contrasts


def styleguide_page(web: Site) -> dict[str, object]:
    """The values of the style guide (UI-12): every token, and the contrast of the checked pairs."""
    theme = web.theme
    return {
        "tokens": [(name, value, theme.dark.get(name)) for name, value in theme.tokens.items()],
        "colors": theme.colors,
        "contrasts": contrasts(theme),
    }
