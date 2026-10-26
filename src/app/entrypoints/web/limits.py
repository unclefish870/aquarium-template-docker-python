"""The limit of the request body, in front of Django (SEC-08).

Granian has no option for it, and a WSGI application reads the body itself; so this middleware
refuses a body above `web.max_request_bytes` with 413 before Django reads a byte of it. A body
without a length (chunked) is refused with 411: it could be of any size.
"""

import logging
from collections.abc import Iterable
from http import HTTPStatus
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from app.kernel.events import Event

logger = logging.getLogger(__name__)


class BodyLimit:
    """Wraps a WSGI application and refuses bodies that are too large or of unknown size.

    Args:
        application: The application behind the limit.
        maximum: The largest body in bytes.
    """

    def __init__(self, application: WSGIApplication, maximum: int) -> None:
        self.application = application
        self.maximum = maximum

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        """Passes the request on, or answers 413 or 411 itself."""
        length = environ.get("CONTENT_LENGTH", "")
        if environ.get("HTTP_TRANSFER_ENCODING", "").lower() == "chunked":
            return self._refuse(environ, start_response, HTTPStatus.LENGTH_REQUIRED)
        try:
            size = int(length) if length else 0
        except ValueError:
            return self._refuse(environ, start_response, HTTPStatus.BAD_REQUEST)
        if size > self.maximum:
            return self._refuse(environ, start_response, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        return self.application(environ, start_response)

    @staticmethod
    def _refuse(
        environ: WSGIEnvironment, start_response: StartResponse, status: HTTPStatus
    ) -> Iterable[bytes]:
        logger.info(
            Event.REQUEST_REJECTED,
            extra={"reason": f"body_{status.value}", "path": environ.get("PATH_INFO", "")},
        )
        body = f"{status.value} {status.phrase}\n".encode()
        start_response(
            f"{status.value} {status.phrase}",
            [
                ("Content-Type", "text/plain; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Connection", "close"),
                ("X-Content-Type-Options", "nosniff"),
                ("Cache-Control", "no-store"),
            ],
        )
        return [body]
