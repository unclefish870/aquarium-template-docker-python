"""The Django apps of the platform (DAT-03): its own, and the base of every program app."""

from pathlib import Path

from django.apps import AppConfig


class PlatformConfig(AppConfig):
    """Sign-in protection now; events, audit, metrics and the mirrors of shipped files follow."""

    name = "app.platform"
    # Django asks for it: the package has no `__init__.py`, as a variant's own files join it from a
    # second folder (docs/development.md).
    path = str(Path(__file__).parent)
    label = "platform"
    default_auto_field = "django.db.models.BigAutoField"


class ProgramApp(AppConfig):
    """The base of the app of every module with the program's own data (DAT-03).

    Its tables go to `/config/program.sqlite`, not to the core database (platform/routers.py).
    An app of the core never derives from it.

    Django takes the `AppConfig` of an app installed by its module name only when its `apps.py`
    holds exactly one default class; the imported base would make two, and Django would fall
    back to a plain `AppConfig` in the core database. So the base is no default, and every class
    derived from it is.
    """

    default = False
    default_auto_field = "django.db.models.BigAutoField"

    def __init_subclass__(cls, **kwargs: object) -> None:
        """Marks the derived class as its module's default app."""
        super().__init_subclass__(**kwargs)
        cls.default = True
