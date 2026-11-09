"""The emergency mode of `serve` after a failed update: every request gets 503 and why (DAT-04).

Without it, `serve` would end, Docker would start it again, and the update would fail again in a
loop. Instead it keeps the port with a small server of the standard library, without Django and
without the core database, both of which are back at the previous version: every page says
which version failed, that the data is unchanged, and which backup was made before. `health`
reports the container as unhealthy until the previous version is back or the cause is fixed.
"""

import html
import json
import logging
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server
from wsgiref.types import StartResponse, WSGIEnvironment

from app.kernel.errors import UpdateFailedError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.platform.i18n import Translator, load_texts
from app.platform.serve_state import ServeState

logger = logging.getLogger(__name__)

# Nothing to load: no script, no style, no image (SEC-08).
_HEADERS = [
    ("Cache-Control", "no-store"),
    ("Content-Security-Policy", "default-src 'none'"),
    ("Retry-After", "300"),
    ("X-Content-Type-Options", "nosniff"),
]


def serve_update_failed(
    i18n: Path, error: UpdateFailedError, port: int, state_file: Path
) -> ExitCode:
    """Answers every request with the failed update until SIGTERM or Ctrl+C.

    Args:
        i18n: The folder of the texts, config/frontend/i18n.
        error: The failed update.
        port: The port of the web.
        state_file: Where `health` reads that `serve` runs in this mode.

    Returns:
        The exit code of a failed update, once `serve` is stopped.
    """
    messages = update_messages(i18n, error)
    logger.critical(Event.UPDATE_FAILED_MODE, extra={"port": port, **error.params})
    ServeState(port=port, update_failed=True).write(state_file)
    server = make_server(
        "0.0.0.0",  # noqa: S104 - as the web of `serve`; it shows no data
        port,
        application(messages),
        handler_class=_Quiet,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # SIGTERM or Ctrl+C
        pass
    finally:
        server.server_close()
        state_file.unlink(missing_ok=True)  # not /config: the state file in /tmp
    return ExitCode.VERSION


def update_messages(i18n: Path, error: UpdateFailedError) -> dict[str, str]:
    """The message of the failed update in every language the program offers."""
    texts = load_texts(i18n)
    translator = Translator(texts, next(iter(texts)))
    key = f"error.{error.message_key}"
    return {language: translator.text_in(language, key, **error.params) for language in texts}


def application(
    messages: Mapping[str, str],
) -> Callable[[WSGIEnvironment, StartResponse], Iterable[bytes]]:
    """The WSGI application of the emergency mode: `/health` as JSON, every other path as a page."""
    page = _page(messages)
    health = json.dumps({"status": "update_failed", "messages": messages}).encode()

    def answer(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        if environ.get("PATH_INFO", "") in {"/health", "/api/v1/health"}:
            body, kind = health, "application/json"
        else:
            body, kind = page, "text/html; charset=utf-8"
        start_response(
            "503 Service Unavailable",
            [("Content-Type", kind), ("Content-Length", str(len(body))), *_HEADERS],
        )
        return [body]

    return answer


def _page(messages: Mapping[str, str]) -> bytes:
    parts = "\n".join(
        f'<p lang="{html.escape(language)}">{html.escape(text)}</p>'
        for language, text in messages.items()
    )
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>Update failed</title>\n</head>\n<body>\n<main>\n<h1>Update failed</h1>\n"
        f"{parts}\n</main>\n</body>\n</html>\n"
    ).encode()


class _Quiet(WSGIRequestHandler):
    """No access log on stderr; the event at the start says everything."""

    def log_message(self, format: str, *args: object) -> None:
        pass
