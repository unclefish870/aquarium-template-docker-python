"""Django's settings come from the program's settings and paths alone (FMT-13, SEC-08, SEC-09).

The core every process sets up (platform/django_setup.py, built by bootstrap.py), and the web's
part (entrypoints/web/settings.py).
"""

import logging
from dataclasses import replace
from typing import cast

import pytest
from django.utils.csp import CSP

from app.bootstrap import Bootstrap, _django_core
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.web import settings as django
from app.entrypoints.web.protection import INLINE_STYLES
from app.kernel.paths import AppPaths
from app.platform import django_setup
from app.platform.meter import Meter

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts


def _program(paths: AppPaths) -> Application:
    return Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))


def _settings(app: Application, key: str) -> dict[str, object]:
    return {**_django_core(app.paths, app.settings, Meter()), **django.web_settings(app, key)}


def test_debug_is_off_and_the_protections_are_set(paths: AppPaths) -> None:
    app = _program(paths)
    values = _settings(app, "the key")
    assert values["DEBUG"] is False
    assert values["SECRET_KEY"] == "the key"
    assert values["SESSION_COOKIE_HTTPONLY"] is True
    assert values["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert values["SESSION_COOKIE_AGE"] == 24 * 60 * 60
    assert values["SESSION_COOKIE_NAME"] == f"{app.program.name}_session"
    assert values["X_FRAME_OPTIONS"] == "DENY"
    assert values["SECURE_CONTENT_TYPE_NOSNIFF"] is True
    assert values["SECURE_CSP"] == {
        "default-src": ["'self'"],
        "style-src": ["'self'", *INLINE_STYLES, CSP.NONCE],
        "base-uri": ["'none'"],
        "form-action": ["'self'"],
        "frame-ancestors": ["'none'"],
        "object-src": ["'none'"],
        "worker-src": ["'self'"],
        "manifest-src": ["'self'"],
    }
    assert values["PASSWORD_HASHERS"] == [
        "django.contrib.auth.hashers.ScryptPasswordHasher",
        "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    ]
    assert values["LOGGING_CONFIG"] is None
    middleware = cast("list[str]", values["MIDDLEWARE"])
    headers = middleware[: middleware.index(f"{django.__package__}.middleware.GuardMiddleware")]
    assert headers == [
        # First: the whole request in one transaction with its answer, the others inside (DAT-11).
        f"{django.__package__}.once.OnceMiddleware",
        "django.middleware.security.SecurityMiddleware",
        "django.middleware.csp.ContentSecurityPolicyMiddleware",
        "django.middleware.clickjacking.XFrameOptionsMiddleware",
    ]
    assert middleware[-1].endswith("AccessMiddleware")
    assert "django.middleware.csrf.CsrfViewMiddleware" in middleware


def test_the_values_come_from_the_programs_settings(paths: AppPaths) -> None:
    app = _program(paths)
    web = replace(app.settings.web, max_request_bytes=1234, allowed_hosts="nas.local:8080, [::1]")
    language = "en"
    language = "de"  # aquarium:language de
    ui = replace(app.settings.ui, language=language)  # type: ignore[arg-type]
    app = replace(app, settings=replace(app.settings, web=web, ui=ui))
    values = _settings(app, "key")
    assert values["DATA_UPLOAD_MAX_MEMORY_SIZE"] == 1234
    assert values["FILE_UPLOAD_MAX_MEMORY_SIZE"] == 1234
    assert values["CSRF_TRUSTED_ORIGINS"] == [
        "https://localhost",
        "http://localhost",
        "https://nas.local",
        "http://nas.local",
        "https://nas.local:8080",  # a proxy on a port of its own: the browser's Origin names it
        "http://nas.local:8080",
    ]
    assert values["LANGUAGE_CODE"] == language
    assert (language, language) in cast("list[tuple[str, str]]", values["LANGUAGES"])
    databases = cast("dict[str, dict[str, object]]", values["DATABASES"])
    assert databases["default"]["NAME"] == str(paths.config / "core.sqlite")
    assert databases["default"]["ENGINE"] == "app.platform.sqlite_backend"
    assert databases["default"]["CONN_MAX_AGE"] is None


@pytest.mark.parametrize(("zone", "used"), [("Europe/Berlin", "Europe/Berlin"), ("", "UTC")])
def test_the_time_zone_is_the_containers(
    monkeypatch: pytest.MonkeyPatch, zone: str, used: str
) -> None:
    monkeypatch.setenv("TZ", zone)
    assert django_setup.time_zone() == used


def test_an_unknown_time_zone_falls_back_to_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TZ", ":/etc/localtime")
    assert django_setup.time_zone() == "UTC"
