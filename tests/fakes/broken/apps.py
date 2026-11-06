"""The app of a migration that fails, for the update tests."""

from django.apps import AppConfig


class BrokenConfig(AppConfig):
    """One migration that creates a table, then fails."""

    name = "fakes.broken"
    label = "broken"
