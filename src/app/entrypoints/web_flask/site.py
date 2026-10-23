"""How a Flask request reaches its site and the one password (UI-03).

`create_app()` keeps both in the application's extensions; views and templates use `site()` and
`password()`.
"""

from flask import current_app

from app.entrypoints.web.site import Site
from app.modules.access import CheckPassword


def site() -> Site:
    """Returns the site of the current request."""
    found: Site = current_app.extensions["aquarium"]
    return found


def password() -> CheckPassword:
    """Returns the password check of the current request's interface."""
    found: CheckPassword = current_app.extensions["aquarium.password"]
    return found
