"""The program under a path of its host name behind a reverse proxy (SEC-07): `web.base_path`.

A reverse proxy that gives several programs one host name sends `https://host/aquarium/…` here
with the path as it came, without cutting it off. The WSGI wrapper moves the base path from
`PATH_INFO` into `SCRIPT_NAME`, as a server does for an application mounted below a path: Django
then builds every address with it (`reverse()`, redirects, the static files' tag), and every
check below it sees the path without it. A request without the base path, directly at the
container, stays as it is: Docker's health check asks `/health`, and the home network may open
the program without the proxy. So the base path comes with each request, never with the process;
the pages hand it to the frontend with each answer.

RFC 8414 and RFC 9728 put the metadata of an issuer or a resource with a path at the root of the
host, with the path behind: `/.well-known/oauth-authorization-server/aquarium`. The wrapper hands
such a request to Django in the form below the path, `/aquarium/.well-known/oauth-authorization-
server`, from which django-oauth-toolkit takes the issuer and the resource with the path, and its
endpoints come with the path too. The proxy has to send these root addresses here as well.

Granian's `--url-path-prefix` is not used: it cuts the prefix's length off every path, also off
`/health`, which does not begin with it.
"""

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from app.kernel.errors import SettingsError

if TYPE_CHECKING:
    from django.http import HttpRequest

_SETTING = "web.base_path"
# The characters of a segment of a base path: unreserved in RFC 3986, nothing to encode.
_SEGMENT = re.compile(r"[A-Za-z0-9._~-]+")
_ALLOWED = "segments of letters, digits and . _ ~ -, for example /aquarium"
# The metadata at the root of the host (RFC 8414, RFC 9728), with the base path behind.
WELL_KNOWN = (
    "/.well-known/oauth-authorization-server",
    "/.well-known/oauth-protected-resource",
)


def base_path(value: str) -> str:
    """Returns the base path of `web.base_path`: `/aquarium`, or empty for none.

    A leading slash is added, one at the end dropped: `aquarium/` is `/aquarium`.

    Raises:
        SettingsError: A segment is empty, `.` or `..`, or has another character
            (`setting_invalid`).
    """
    text = value.strip()
    inner = text.strip("/")
    if not inner:
        return ""
    segments = inner.split("/")
    if any(not _SEGMENT.fullmatch(part) or part in {".", ".."} for part in segments):
        raise SettingsError("setting_invalid", key=_SETTING, value=value, allowed=_ALLOWED)
    return "".join(f"/{part}" for part in segments)


def refuse_taken(base: str, own: Iterable[str]) -> None:
    """Refuses a base path whose first segment is the first of one of the program's addresses.

    Directly at the container such an address would else be taken for one below the base path.

    Args:
        base: The base path, as `base_path` returns it.
        own: The first segments of the program's addresses, for example `app`, `api`, `static`.

    Raises:
        SettingsError: The first segment is taken (`setting_invalid`).
    """
    first = base.split("/")[1] if base else ""
    if first and first in set(own):
        allowed = f"a first segment other than {', '.join(sorted(set(own)))}"
        raise SettingsError("setting_invalid", key=_SETTING, value=base, allowed=allowed)


def split(base: str, path: str) -> tuple[str, str] | None:
    """The script name and the path of a request below the base path; `None` for any other.

    Args:
        base: The base path, `/aquarium`.
        path: The request's path, as the server gives it (`PATH_INFO`).
    """
    if path == base or path.startswith(f"{base}/"):
        return base, path[len(base) :]
    for root in WELL_KNOWN:
        start = f"{root}{base}"
        if path == start or path.startswith(f"{start}/"):
            return base, f"{root}{path[len(start) :]}"
    return None


def wsgi_under_base_path(application: WSGIApplication, base: str) -> WSGIApplication:
    """The application with the base path moved into `SCRIPT_NAME`; without one, as it is."""
    if not base:
        return application

    def under(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        found = split(base, environ.get("PATH_INFO", ""))
        if found is not None:
            environ["SCRIPT_NAME"] = f"{environ.get('SCRIPT_NAME', '').rstrip('/')}{found[0]}"
            environ["PATH_INFO"] = found[1]
        return application(environ, start_response)

    return under


def base_of(request: HttpRequest) -> str:
    """The request's base path, `/aquarium`; empty for a request directly at the container."""
    return str(request.META.get("SCRIPT_NAME", "")).rstrip("/")


def below(script_name: str, address: str) -> str:
    """An address of the program, `/app/`, as the browser reaches it: with the request's path.

    Args:
        script_name: The request's base path (`request.META["SCRIPT_NAME"]`), or empty.
        address: The address in the program, beginning with `/`.
    """
    return f"{script_name.rstrip('/')}{address}"
