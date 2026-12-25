"""What the workbench shows besides its examples (UI-12): the design tokens and the contrast pairs.

Only in development mode `/api/v1/workbench` gives them (api.py, schema in the OpenAPI document),
behind the login, to the workbench of the Vue app (`/app/styleguide`), which loads them on use,
with or without Vite's dev server between. They come from the wired program's ui.json (CLI-01),
checked as at start (theme.py). Elsewhere and in an image both addresses answer 404, and the app of
an image is built without the workbench.
"""

from dataclasses import asdict

from app.entrypoints.web.site import Site
from app.entrypoints.web.theme import contrasts
from app.platform.reference import facts

# The workbench's address below /app/, as the app's router has it.
VIEW = "styleguide"


def workbench_data(web: Site) -> dict[str, object]:
    """Every token in the light and the dark scheme, and every checked pair with its colors."""
    theme = web.theme
    pairs = contrasts(theme, facts.color_pairs())
    return {
        "tokens": [
            {"name": name, "light": value, "dark": theme.dark.get(name)}
            for name, value in theme.tokens.items()
        ],
        "contrasts": [{**asdict(pair), "sufficient": pair.sufficient} for pair in pairs],
    }
