"""Django's settings, translated from the program's `Settings` (FMT-13, UI-04).

Django needs its settings as Python, but they hold no values of their own: every value comes from
the wired program (app_config.yaml, the user settings, the environment, the paths), so the
precedence of FMT-11 holds. `configure()` hands them to Django once per process.
"""

import os
import typing
import zoneinfo
from collections.abc import Mapping

import django
from django.conf import settings
from django.contrib.messages import constants as messages
from django.db import connections

from app.entrypoints.application import Application
from app.entrypoints.web.protection import CONTENT_SECURITY_POLICY, allowed_hosts
from app.entrypoints.web.theme import STATIC
from app.kernel.settings import Language

# Django's password rules (SEC-09); the shortest password as long as Flask's.
PASSWORD_MINIMUM = 8
# Django's own security headers (SEC-08), set explicitly, so that a test can name each.
SECURITY_HEADERS: dict[str, object] = {
    "SECURE_CONTENT_TYPE_NOSNIFF": True,
    "SECURE_REFERRER_POLICY": "same-origin",
    "SECURE_CROSS_ORIGIN_OPENER_POLICY": "same-origin",
    "X_FRAME_OPTIONS": "DENY",
    "SECURE_CSP": {name: list(values) for name, values in CONTENT_SECURITY_POLICY.items()},
}
_PACKAGE = __package__ or "app.entrypoints.web_django"
_VALIDATION = "django.contrib.auth.password_validation"


def django_settings(app: Application, secret_key: str) -> dict[str, object]:
    """Returns Django's settings for the wired program.

    Args:
        app: The wired program.
        secret_key: Signs sessions, CSRF tokens and password reset links (SEC-08).

    Returns:
        The settings, as `django.conf.settings.configure()` takes them.
    """
    name = app.program.name
    web = app.settings.web
    return {
        # Off for good: Django's debug pages show settings and code (SEC-08).
        "DEBUG": False,
        "SECRET_KEY": secret_key,
        # The host check of web.allowed_hosts also allows every IP address, which Django's list
        # cannot express; GuardMiddleware makes it (SEC-08).
        "ALLOWED_HOSTS": ["*"],
        # Behind a reverse proxy with HTTPS the browser's Origin says https, while the program sees
        # http; Django's CSRF check trusts the listed names with both (E140). The proxy's own
        # headers follow with SEC-07.
        "CSRF_TRUSTED_ORIGINS": [
            f"{scheme}://{host}"
            for host in sorted({"localhost", *allowed_hosts(web.allowed_hosts)})
            for scheme in ("https", "http")
            if ":" not in host
        ],
        "INSTALLED_APPS": [
            f"{_PACKAGE}.apps.WebConfig",
            f"{_PACKAGE}.apps.AdminConfig",
            "django.contrib.auth",
            "django.contrib.contenttypes",
            "django.contrib.sessions",
            "django.contrib.messages",
            "django.contrib.staticfiles",
        ],
        # The headers first, so that the answers GuardMiddleware gives itself carry them too.
        "MIDDLEWARE": [
            "django.middleware.security.SecurityMiddleware",
            "django.middleware.csp.ContentSecurityPolicyMiddleware",
            "django.middleware.clickjacking.XFrameOptionsMiddleware",
            f"{_PACKAGE}.middleware.GuardMiddleware",
            "whitenoise.middleware.WhiteNoiseMiddleware",
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.middleware.common.CommonMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
            "django.contrib.messages.middleware.MessageMiddleware",
            f"{_PACKAGE}.middleware.AccessMiddleware",
        ],
        "ROOT_URLCONF": f"{_PACKAGE}.urls",
        "TEMPLATES": [
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "APP_DIRS": True,
                "OPTIONS": {
                    "context_processors": [
                        "django.template.context_processors.request",
                        "django.contrib.auth.context_processors.auth",
                        "django.contrib.messages.context_processors.messages",
                        f"{_PACKAGE}.texts.page_values",
                    ],
                    "builtins": [f"{_PACKAGE}.texts", "django.templatetags.static"],
                },
            }
        ],
        "DATABASES": databases(app),
        "DATABASE_ROUTERS": [f"{_PACKAGE}.routers.Router"],
        "AUTH_USER_MODEL": "web.Account",
        "AUTH_PASSWORD_VALIDATORS": [
            {"NAME": f"{_VALIDATION}.UserAttributeSimilarityValidator"},
            {
                "NAME": f"{_VALIDATION}.MinimumLengthValidator",
                "OPTIONS": {"min_length": PASSWORD_MINIMUM},
            },
            {"NAME": f"{_VALIDATION}.CommonPasswordValidator"},
            {"NAME": f"{_VALIDATION}.NumericPasswordValidator"},
        ],
        # scrypt like Flask; PBKDF2 still checks passwords hashed with Django's default.
        "PASSWORD_HASHERS": [
            "django.contrib.auth.hashers.ScryptPasswordHasher",
            "django.contrib.auth.hashers.PBKDF2PasswordHasher",
        ],
        "LOGIN_URL": "login",
        "SESSION_COOKIE_NAME": f"{name}_session",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_AGE": 24 * 60 * 60,
        "CSRF_COOKIE_NAME": f"{name}_csrf",
        "CSRF_FAILURE_VIEW": f"{_PACKAGE}.views.csrf_failure",
        "MESSAGE_STORAGE": "django.contrib.messages.storage.session.SessionStorage",
        # The classes of Flask's messages: `ok` and `error`.
        "MESSAGE_TAGS": {messages.SUCCESS: "ok"},
        **SECURITY_HEADERS,
        "DATA_UPLOAD_MAX_MEMORY_SIZE": web.max_request_bytes,
        "FILE_UPLOAD_MAX_MEMORY_SIZE": web.max_request_bytes,
        "USE_I18N": True,
        "LANGUAGE_CODE": app.settings.ui.language,
        "LANGUAGES": [(code, code) for code in typing.get_args(Language.__value__)],
        "USE_TZ": True,
        "TIME_ZONE": _time_zone(),
        "STATIC_URL": "/static/",
        "STATICFILES_DIRS": [STATIC],
        # WhiteNoise serves the files where they are; the image needs no collectstatic step.
        "WHITENOISE_USE_FINDERS": True,
        # In the dev container a changed style sheet or a new Vue build is served at once.
        "WHITENOISE_AUTOREFRESH": app.paths.development,
        # The program's logging stays as logging.yaml sets it (LOG-02).
        "LOGGING_CONFIG": None,
    }


def databases(app: Application) -> dict[str, dict[str, object]]:
    """Django's databases (E130): its own file, and the reference database through the router."""
    found: dict[str, dict[str, object]] = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(app.paths.web_db),
            # One writer at a time waits instead of failing (DAT-11).
            "OPTIONS": {
                "timeout": 30,
                "transaction_mode": "IMMEDIATE",
                "init_command": "PRAGMA journal_mode = WAL; PRAGMA synchronous = NORMAL",
            },
        },
    }
    # aquarium:begin block reference-db
    reference = app.paths.reference_db
    found["reference"] = {
        "ENGINE": "django.db.backends.sqlite3",
        # Read-only at runtime; the dev container maintains the reference data (DAT-09).
        "NAME": str(reference) if app.paths.development else f"{reference.as_uri()}?mode=ro",
        "OPTIONS": {"timeout": 30},
    }
    # aquarium:end block reference-db
    return found


def configure(values: Mapping[str, object]) -> None:
    """Hands the settings to Django and sets it up, once per process.

    A second program in the same process, as the tests build one per test, keeps Django's apps
    and takes the new values; its databases replace the old ones.

    Args:
        values: The settings of `django_settings()`.
    """
    if not settings.configured:
        settings.configure(**values)
        django.setup()
        return
    connections.close_all()
    for name, value in values.items():
        if name == "DATABASES":
            # The connections share these dictionaries; they open the new files from now on.
            for alias, database in typing.cast("dict[str, dict[str, object]]", value).items():
                settings.DATABASES[alias].update(database)
        else:
            setattr(settings, name, value)


def _time_zone() -> str:
    """The container's time zone (`TZ`), in which Django shows times; `TZ` sets the process's."""
    zone = os.environ.get("TZ", "")
    return zone if zone in zoneinfo.available_timezones() else "UTC"
