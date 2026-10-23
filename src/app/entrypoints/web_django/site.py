"""How a Django request reaches its site: the WSGI application puts it into the request's environ.

Django's request keeps the environ as `META`.

Django keeps one configuration per process; the site, with the wired program, comes with each
request, so that the views stay free of process-wide state.
"""

from collections.abc import Iterable
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from django.core.handlers.wsgi import WSGIHandler
from django.http import HttpRequest

from app.entrypoints.web.site import Site

# The key of the site in the WSGI environ; tests give it to Django's test client.
SITE = "aquarium.site"


def site(request: HttpRequest) -> Site:
    """Returns the site of the request."""
    found: Site = request.META[SITE]
    return found


def wsgi_application(web: Site) -> WSGIApplication:
    """Returns Django's WSGI application for this site; Django must be set up already."""
    handler = WSGIHandler()

    def application(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        environ[SITE] = web
        return handler(environ, start_response)

    return application
