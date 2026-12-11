"""A worker behind a steward: what the steward needs of each request (DAT-11, CTR-15).

The outermost layer of every web worker's application, and of MCP over the network
(`entrypoints/mcp/stewarded.py`):

- It marks every answer the program gives on purpose (`X-Aquarium-Answer: program`); the steward
  passes on only those and sends any other end again (entrypoints/web/steward.py).
- It marks every request it runs with a file `<pid>-<thread>-<request ID>` in the folder of the
  running requests, from its start until its answer is sent: the steward sends a request the
  program has not begun after two seconds again, and tells a worker that ended with a request in it
  from one that never got it. The mark is empty while the request runs and gets one byte once its
  answer begins: the watcher's request watch ends a worker whose request runs too long, but not
  one that streams a long answer (entrypoints/watcher.py).
- The steward's connection comes over a Unix socket, which has no address: the caller's address
  comes in a header of the steward, which the worker trusts only from there. Nobody else can reach
  the socket (its folder belongs to the program); a caller's own header of that name never gets
  through the steward.
"""

import contextlib
import os
import threading
from collections.abc import Iterable, Iterator
from pathlib import Path
from types import TracebackType
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from app.platform import request_ids

# The header of the steward that carries the caller's address, as WSGI names it.
CLIENT = "HTTP_X_AQUARIUM_CLIENT"
# The mark of the program's own answers.
MARK = ("X-Aquarium-Answer", "program")


class Stewarded:
    """Wraps a web worker's WSGI application for the steward.

    Args:
        application: The application behind it.
        in_flight: The folder of the marks of running requests.
    """

    def __init__(self, application: WSGIApplication, in_flight: Path) -> None:
        self.application = application
        self.in_flight = in_flight

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        """Runs the request with its mark and marks its answer."""
        client = environ.pop(CLIENT, None)
        if client is not None:
            environ["REMOTE_ADDR"] = client
        key = request_ids.key_of(environ.get("HTTP_X_REQUEST_ID"))
        mark = mark_request(self.in_flight, key, threading.get_native_id())

        def marked(
            status: str,
            headers: list[tuple[str, str]],
            exc_info: tuple[type[BaseException], BaseException, TracebackType]
            | tuple[None, None, None]
            | None = None,
        ) -> object:
            headers = [(name, value) for name, value in headers if name.lower() != MARK[0].lower()]
            answering(mark)
            return start_response(status, [*headers, MARK], exc_info)

        try:
            answer = self.application(environ, marked)  # type: ignore[arg-type]  # `marked` has the signature of WSGI's `start_response`
        except BaseException:
            unmark(mark)
            raise
        return _Unmarking(answer, mark)


class _Unmarking:
    """The answer's body; `close()`, after its last byte, removes the mark."""

    def __init__(self, answer: Iterable[bytes], mark: Path | None) -> None:
        self._answer = answer
        self._mark = mark

    def __iter__(self) -> Iterator[bytes]:
        return iter(self._answer)

    def close(self) -> None:
        """Closes the answer, then removes the mark."""
        try:
            close = getattr(self._answer, "close", None)
            if close is not None:
                close()
        finally:
            unmark(self._mark)


def mark_request(folder: Path, key: int | None, thread: int) -> Path | None:
    """Marks a running request: `<pid>-<thread>-<request ID>`; `None` without an ID."""
    if key is None:
        return None
    path = folder / f"{os.getpid()}-{thread}-{request_ids.text(key)}"
    with contextlib.suppress(OSError):  # without its folder the steward waits two seconds
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
        return path
    return None


def answering(mark: Path | None) -> None:
    """Marks the running request as answering: its answer began, its time limit is over."""
    if mark is not None:
        with contextlib.suppress(OSError):
            os.truncate(mark, 1)


def unmark(mark: Path | None) -> None:
    """Removes the mark of a request whose answer is sent."""
    if mark is not None:
        mark.unlink(missing_ok=True)
