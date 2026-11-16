"""How a Django request reaches its site: the WSGI application puts it into the request's environ.

Django's request keeps the environ as `META`.

Django keeps one configuration per process; the site, with the wired program, comes with each
request, so that the views stay free of process-wide state.

Granian starts each environ as a copy of the process environment, which may hold secrets given as
variables (SEC-05). They leave the environ before Django sees it: `request.META` holds only what
the request brought.
"""

import os
from collections.abc import Iterable, Mapping
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from django.core.handlers.wsgi import WSGIHandler
from django.http import HttpRequest

from app.entrypoints.web.site import Site

# The key of the site in the WSGI environ; tests give it to Django's test client.
SITE = "aquarium.site"
# The keys of a request that keep their value even when the process has a variable of that name
# (PEP 3333, the CGI keys).
_REQUEST_KEYS = frozenset({
    "REQUEST_METHOD", "SCRIPT_NAME", "PATH_INFO", "QUERY_STRING", "CONTENT_TYPE",
    "CONTENT_LENGTH", "SERVER_NAME", "SERVER_PORT", "SERVER_PROTOCOL", "REMOTE_ADDR",
    "REMOTE_PORT", "GATEWAY_INTERFACE", "SERVER_SOFTWARE",
})  # fmt: skip


def site(request: HttpRequest) -> Site:
    """Returns the site of the request."""
    found: Site = request.META[SITE]
    return found


def wsgi_application(web: Site) -> WSGIApplication:
    """Returns Django's WSGI application for this site; Django must be set up already."""
    handler = WSGIHandler()
    process = dict(os.environ)

    def application(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        without_process_environment(environ, process)
        environ[SITE] = web
        return handler(environ, start_response)

    return application


def without_process_environment(environ: WSGIEnvironment, process: Mapping[str, str]) -> None:
    """Removes the variables of the process that the server copied into a request's environ.

    A key whose value is the process's own goes, unless it is one of the request's (CGI) keys; a
    header the request sent with another value stays.
    """
    for name, value in process.items():
        if name not in _REQUEST_KEYS and environ.get(name) == value:
            del environ[name]
