"""The Django app of the interface: templates and template tags (UI-04); it has no models."""

from pathlib import Path

from django.apps import AppConfig


class WebConfig(AppConfig):
    """The web's app: the templates, the template tags (UI-04)."""

    name = "app.entrypoints.web"
    path = str(Path(__file__).parent)  # as in platform/apps.py
    label = "web"
