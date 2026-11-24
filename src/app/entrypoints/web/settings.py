"""Django's settings of the web, translated from the program's `Settings` (FMT-13, UI-04).

Every process with the core database sets Django up with its base (platform/django_setup.py,
built by bootstrap.py); the web adds its part here: middleware, templates, static files, cookies
and the secret key. The values hold nothing of their own: every value comes from the wired program
(app_config.yaml, the user settings, the environment, the paths), so the precedence of FMT-11
holds.
"""

from django.utils.csp import CSP

from app.entrypoints.application import Application
from app.entrypoints.web.assets import STATIC, immutable
from app.entrypoints.web.protection import CONTENT_SECURITY_POLICY, trusted_origins
from app.platform.django_setup import PASSWORD_MINIMUM

__all__ = ["PASSWORD_MINIMUM", "SECURITY_HEADERS", "web_settings"]

# Django's own security headers (SEC-08), set explicitly, so that a test can name each.
SECURITY_HEADERS: dict[str, object] = {
    "SECURE_CONTENT_TYPE_NOSNIFF": True,
    "SECURE_REFERRER_POLICY": "same-origin",
    "SECURE_CROSS_ORIGIN_OPENER_POLICY": "same-origin",
    "X_FRAME_OPTIONS": "DENY",
    # A page that uses the nonce of its answer allows style elements with it (the app's page, for
    # CodeMirror); Django leaves it out of every other page's header.
    "SECURE_CSP": {
        name: [*values, CSP.NONCE] if name == "style-src" else list(values)
        for name, values in CONTENT_SECURITY_POLICY.items()
    },
}
_PACKAGE = __package__ or "app.entrypoints.web"
# How long a session lasts; the clean-up removes it afterwards (DAT-17).
SESSION_AGE_SECONDS = 24 * 60 * 60


def web_settings(app: Application, secret_key: str) -> dict[str, object]:
    """Returns the web's part of Django's settings for the wired program.

    Args:
        app: The wired program.
        secret_key: Signs sessions, CSRF tokens and password reset links (SEC-08).

    Returns:
        The settings `platform.django_setup.extend()` adds to the core.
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
        # http; Django's CSRF check trusts the listed names with both, and with a listed port. The
        # proxy's own headers follow with SEC-07.
        "CSRF_TRUSTED_ORIGINS": trusted_origins(web.allowed_hosts),
        # The headers first, so that the answers GuardMiddleware gives itself carry them too.
        "MIDDLEWARE": [
            f"{_PACKAGE}.once.OnceMiddleware",  # first: the whole request in one transaction
            "django.middleware.security.SecurityMiddleware",
            "django.middleware.csp.ContentSecurityPolicyMiddleware",
            "django.middleware.clickjacking.XFrameOptionsMiddleware",
            f"{_PACKAGE}.middleware.GuardMiddleware",
            "whitenoise.middleware.WhiteNoiseMiddleware",
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.middleware.common.CommonMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
            f"{_PACKAGE}.outside.door.BearerMiddleware",  # aquarium:block external-access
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
                        f"{_PACKAGE}.texts.page_values",
                    ],
                    # texts.py has its own `static`, with the request's base path (SEC-07).
                    "builtins": [f"{_PACKAGE}.texts"],
                },
            }
        ],
        "LOGIN_URL": "login",
        # The signed-in account of each request from the process's cache (DAT-18).
        "AUTHENTICATION_BACKENDS": ["app.modules.accounts.adapters.backend.CachedAccountBackend"],
        "SESSION_COOKIE_NAME": f"{name}_session",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_AGE": SESSION_AGE_SECONDS,
        "CSRF_COOKIE_NAME": f"{name}_csrf",
        "CSRF_FAILURE_VIEW": f"{_PACKAGE}.views.csrf_failure",
        **SECURITY_HEADERS,
        "DATA_UPLOAD_MAX_MEMORY_SIZE": web.max_request_bytes,
        "FILE_UPLOAD_MAX_MEMORY_SIZE": web.max_request_bytes,
        # Absolute: the pages put the request's base path before it (texts.py, SEC-07); Django's
        # storage would keep the first request's.
        "STATIC_URL": "/static/",
        "STATICFILES_DIRS": [STATIC],
        # WhiteNoise serves the files where they are; the image needs no collectstatic step.
        "WHITENOISE_USE_FINDERS": True,
        # In the dev container a new build is served at once.
        "WHITENOISE_AUTOREFRESH": app.paths.development,
        # Hashed files of the build never change under their name: browsers keep them (UI-10).
        "WHITENOISE_IMMUTABLE_FILE_TEST": immutable,
    }
