"""Django's settings come from the program's settings and paths alone (FMT-13, SEC-08, SEC-09)."""

import logging
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.web_django import settings as django
from app.entrypoints.web_django.routers import Router
from app.kernel.paths import AppPaths


def _program(paths: AppPaths) -> Application:
    return Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))


def test_debug_is_off_and_the_protections_are_set(paths: AppPaths) -> None:
    values = django.django_settings(_program(paths), "the key")
    assert values["DEBUG"] is False
    assert values["SECRET_KEY"] == "the key"
    assert values["SESSION_COOKIE_HTTPONLY"] is True
    assert values["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert values["SESSION_COOKIE_AGE"] == 24 * 60 * 60
    assert values["SESSION_COOKIE_NAME"] == "aquarium_session"
    assert values["X_FRAME_OPTIONS"] == "DENY"
    assert values["SECURE_CONTENT_TYPE_NOSNIFF"] is True
    assert values["SECURE_CSP"] == {
        "default-src": ["'self'"],
        "base-uri": ["'none'"],
        "form-action": ["'self'"],
        "frame-ancestors": ["'none'"],
        "object-src": ["'none'"],
    }
    assert values["PASSWORD_HASHERS"] == [
        "django.contrib.auth.hashers.ScryptPasswordHasher",
        "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    ]
    assert values["LOGGING_CONFIG"] is None
    middleware = cast("list[str]", values["MIDDLEWARE"])
    headers = middleware[: middleware.index(f"{django.__package__}.middleware.GuardMiddleware")]
    assert headers == [
        "django.middleware.security.SecurityMiddleware",
        "django.middleware.csp.ContentSecurityPolicyMiddleware",
        "django.middleware.clickjacking.XFrameOptionsMiddleware",
    ]
    assert middleware[-1].endswith("AccessMiddleware")
    assert "django.middleware.csrf.CsrfViewMiddleware" in middleware


def test_the_values_come_from_the_programs_settings(paths: AppPaths) -> None:
    app = _program(paths)
    web = replace(app.settings.web, max_request_bytes=1234, allowed_hosts="nas.local:8080, [::1]")
    ui = replace(app.settings.ui, language="de")
    app = replace(app, settings=replace(app.settings, web=web, ui=ui))
    values = django.django_settings(app, "key")
    assert values["DATA_UPLOAD_MAX_MEMORY_SIZE"] == 1234
    assert values["FILE_UPLOAD_MAX_MEMORY_SIZE"] == 1234
    assert values["CSRF_TRUSTED_ORIGINS"] == [
        "https://localhost",
        "http://localhost",
        "https://nas.local",
        "http://nas.local",
    ]
    assert values["LANGUAGE_CODE"] == "de"
    assert ("de", "de") in cast("list[tuple[str, str]]", values["LANGUAGES"])
    databases = cast("dict[str, dict[str, object]]", values["DATABASES"])
    assert databases["default"]["NAME"] == str(paths.data / "web.sqlite")


def test_the_reference_database_is_read_only_outside_the_dev_container(
    paths: AppPaths, tmp_path: Path
) -> None:
    app = _program(paths)
    checkout = AppPaths(tmp_path / "checkout", paths.data, paths.backups, paths.secrets)
    (checkout.program / ".git").mkdir(parents=True)
    name = django.databases(replace(app, paths=checkout))["reference"]["NAME"]
    assert name == str(tmp_path / "checkout" / "data" / "reference.sqlite")
    image = AppPaths(tmp_path / "app", paths.data, paths.backups, paths.secrets)
    name = django.databases(replace(app, paths=image))["reference"]["NAME"]
    assert name == f"file://{tmp_path}/app/data/reference.sqlite?mode=ro"


@pytest.mark.parametrize(("zone", "used"), [("Europe/Berlin", "Europe/Berlin"), ("", "UTC")])
def test_the_time_zone_is_the_containers(
    monkeypatch: pytest.MonkeyPatch, zone: str, used: str
) -> None:
    monkeypatch.setenv("TZ", zone)
    assert django._time_zone() == used


def test_an_unknown_time_zone_falls_back_to_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TZ", ":/etc/localtime")
    assert django._time_zone() == "UTC"


class Plain:
    pass


class Referenced:
    database = "reference"


class Odd:
    database = 3


def test_the_router_sends_models_to_their_database_and_migrates_only_djangos() -> None:
    router = Router()
    assert router.db_for_read(cast("type", Referenced)) == "reference"
    assert router.db_for_write(cast("type", Referenced)) == "reference"
    assert router.db_for_read(cast("type", Plain)) is None
    assert router.db_for_write(cast("type", Odd)) is None
    assert router.allow_migrate("default", "web")
    assert not router.allow_migrate("reference", "web")
