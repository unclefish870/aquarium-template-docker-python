"""The addresses of the pages, the same as Flask's, and the admin under /admin/ (UI-04)."""

from django.contrib import admin
from django.urls import URLPattern, URLResolver, path

from app.entrypoints.web_django import (
    backup_views,  # aquarium:block backup
    views,
    vue_app_views,  # aquarium:block vue-app
    vue_views,  # aquarium:block vue
)

urlpatterns: list[URLPattern | URLResolver] = [
    path("health", views.health, name="health"),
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
    path("status/jobs", views.jobs_part, name="jobs_part"),  # aquarium:block jobs
    path("jobs/<int:job>/resume", views.resume_job, name="resume_job"),  # aquarium:block jobs
    path("jobs/<int:job>/stop", views.stop_job, name="stop_job"),  # aquarium:block jobs
    path("backup", backup_views.backup, name="backup"),  # aquarium:block backup
    path("backup/state", backup_views.state, name="backup_state"),  # aquarium:block backup
    path("backup/verify", backup_views.verify, name="verify"),  # aquarium:block backup
    path("backup/restore", backup_views.restore, name="restore"),  # aquarium:block backup
    path("api/events", vue_views.events, name="vue_events"),  # aquarium:block vue
    path("app/", vue_app_views.page, name="vue_app"),  # aquarium:block vue-app
    path("app/<path:view>", vue_app_views.page, name="vue_app_view"),  # aquarium:block vue-app
    path("admin/", admin.site.urls),
]

handler400 = views.bad_request
handler403 = views.forbidden
handler404 = views.not_found
handler500 = views.server_error
