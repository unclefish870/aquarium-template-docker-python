"""The addresses of the pages (UI-04) and of the HTTP API (UI-18)."""

from django.urls import URLPattern, URLResolver, path

from app.catalog.commands import COMMANDS
from app.entrypoints.web import (
    api,
    backup_views,
    openapi,
    views,
    vue_app_views,
)
from app.entrypoints.web.api_calls import api_commands
from app.entrypoints.web.api_calls import path as api_path

urlpatterns: list[URLPattern | URLResolver] = [
    path("health", views.health, name="health"),
    path("metrics", views.metrics, name="metrics"),
    path("llms.txt", views.llms, name="llms"),
    path("theme.css", views.theme, name="theme"),
    path("styleguide", views.styleguide, name="styleguide"),
    path("", views.index, name="index"),
    path("login", views.login, name="login"),
    path("setup", views.setup, name="setup"),
    path("logout", views.logout, name="logout"),
    path("settings", views.settings_page, name="settings"),
    path("settings/password", views.change_password, name="change_password"),
    path("status", views.status, name="status"),
    path("status/jobs", views.jobs_part, name="jobs_part"),
    path("jobs/<int:job>/resume", views.resume_job, name="resume_job"),
    path("jobs/<int:job>/stop", views.stop_job, name="stop_job"),
    path("backup", backup_views.backup, name="backup"),
    path("backup/state", backup_views.state, name="backup_state"),
    path("backup/verify", backup_views.verify, name="verify"),
    path("backup/restore", backup_views.restore, name="restore"),
    path("app/", vue_app_views.page, name="vue_app"),
    path("app/<path:view>", vue_app_views.page, name="vue_app_view"),
    path(openapi.DOCUMENT_PATH[1:], api.document, name="api_openapi"),
    path(openapi.CONFIRMATION_PATH[1:], api.confirmation, name="api_confirmation"),
    path(openapi.EVENTS_PATH[1:], api.events, name="api_events"),
    path(openapi.TEXTS_PATH[1:], api.texts, name="api_texts"),
    path(openapi.JOBS_PATH[1:].replace("{job}", "<int:job>"), api.job_status, name="api_job"),
    # One address per catalog command, so that an unknown one is a 404 like any other.
    *(
        path(api_path(command)[1:], api.command, {"key": command.key}, name=f"api_{command.key}")
        for command in api_commands(COMMANDS)
    ),
]

handler400 = views.bad_request
handler403 = views.forbidden
handler404 = views.not_found
handler500 = views.server_error
