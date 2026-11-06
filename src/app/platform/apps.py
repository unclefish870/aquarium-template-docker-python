"""The Django app of the platform (DAT-03): the tables every module shares."""

from django.apps import AppConfig


class PlatformConfig(AppConfig):
    """Sign-in protection now; events, audit, metrics and the mirrors of shipped files follow."""

    name = "app.platform"
    label = "platform"
    default_auto_field = "django.db.models.BigAutoField"
