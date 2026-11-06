"""The app of the next version's migration, for the update and restore tests."""

from django.apps import AppConfig


class LaterConfig(AppConfig):
    """One migration that adds a table."""

    name = "fakes.later"
    label = "later"
