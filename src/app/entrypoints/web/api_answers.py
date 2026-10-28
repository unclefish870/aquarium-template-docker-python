"""The error answers of the API (UI-18), for the API's views and the middleware alike.

An error is `ErrorOutput`, as the CLI writes it with `--json` (CLI-06); the API never answers
HTML, also not for a missing login, an unknown address or an unexpected error.
"""

from http import HTTPStatus

from django.http import HttpRequest, JsonResponse

from app.catalog.model import ERROR_SCHEMA_VERSION, ErrorOutput, ErrorReport
from app.catalog.schema import to_json
from app.entrypoints.web.api_calls import exit_code_of

# Compact JSON, with the texts as they are.
COMPACT = {"ensure_ascii": False, "separators": (",", ":")}


def is_api(request: HttpRequest) -> bool:
    """Whether the request is for the API, which always answers JSON."""
    return request.path_info.startswith("/api/")


def error_json(
    status: int,
    message: str,
    exit_code: int,
    error_id: str | None = None,
    argument: str | None = None,
) -> JsonResponse:
    """An error of the API with its HTTP status.

    Args:
        status: The HTTP status.
        message: The translated message.
        exit_code: The exit code the CLI would end with (ARC-11).
        error_id: The error ID (LOG-05); `None` for a rejected input.
        argument: The argument the error is about, for a form field (UI-08).
    """
    report = ErrorOutput(ErrorReport(message, int(exit_code), error_id, argument))
    return JsonResponse(
        to_json(report, ERROR_SCHEMA_VERSION), status=status, json_dumps_params=COMPACT
    )


def http_error(status: int, message: str, error_id: str | None = None) -> JsonResponse:
    """An error of the HTTP layer, where no command ran, for example 401 or 404."""
    return error_json(status, message, exit_code_of(HTTPStatus(status)), error_id)
