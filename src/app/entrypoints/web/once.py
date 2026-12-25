"""Every request that may change data runs once, in one transaction with its answer (DAT-11).

The steward in front of the web workers gives each request a request ID and sends it again, with the
same ID, when a worker ended before it answered (entrypoints/web/steward.py). So the first
middleware runs each request with a method that may change data (`POST`, `PUT`, `PATCH`,
`DELETE`) as one transaction over the whole request, every other middleware and the view
included:

- An answer stored under its ID: the request ran and committed before; it gets that answer, as it
  was, and runs no more.
- Otherwise the request runs. Its answer, with every header and cookie, is stored in the same
  commit as its change (platform/request_ids.py), in its main database: the program database
  when it wrote there, else the core database. What it writes into the core database besides a
  change of the program database follows the commit (platform/once.py).
- An answer of 500 or more rolls everything back and stores nothing: the request may come again.
- A commit that lost against another writer rolls everything back too and answers 503 with
  `Retry-After: 0`; the steward sends the request again with the same ID and its own copy of the
  body. The worker never runs a request twice itself and keeps no copy of a body, which the view
  reads as it comes (an upload's pieces are 8 MiB).
- The request's log line and counts (`once.when_answered`) follow only an answer that goes out:
  not a 503, which the steward sends again.

The transaction itself is platform/once_run.py, which the tool calls of MCP over the network use
too. It runs on the thread's own connections for changes (platform/change_connections.py): a commit
that lost makes the database engine serialize the next transactions of its connection, and those of
the requests that only read must never wait for that.

A request without an ID, such as one of the tests or of `scripts/vue.py dev` straight to a worker,
runs the same way and only stores no answer. Every other method only reads and runs as before.

Writing both databases in one request is an error of the program: the second commit could fail
after the first. From a Git checkout (the dev container and the tests) it fails the request, in the
image it is logged and both commits go ahead, the program database first.
"""

from collections.abc import Callable
from http import HTTPStatus

from django.http import HttpRequest, HttpResponse, HttpResponseBase

from app.entrypoints.web.wsgi import site
from app.platform import request_ids
from app.platform.once_run import LostCommit, Shape, run_once
from app.platform.request_ids import Answer
from app.platform.secrets import secrets_of_call

# The methods that may change data; any other only reads (RFC 9110, safe methods).
CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# The headers an answer keeps besides Django's own; `Set-Cookie` comes from the cookies.
_LEFT_OUT = frozenset({"connection", "keep-alive", "transfer-encoding", "date"})

type GetResponse = Callable[[HttpRequest], HttpResponseBase]


class OnceMiddleware:
    """Runs each request that may change data once, its answer stored with its change."""

    def __init__(self, get_response: GetResponse) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        """Runs the request in one transaction, or gives the answer it had."""
        with secrets_of_call():  # the first middleware: every line of the request is masked
            return self._answered(request)

    def _answered(self, request: HttpRequest) -> HttpResponseBase:
        if request.method not in CHANGING:
            return self.get_response(request)
        key = request_ids.key_of(request.headers.get(request_ids.HEADER))
        shape = Shape[HttpResponseBase](
            answer_of=_answer_of,
            replayed=_replayed,
            failed=lambda response: response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR,
            goes_out=lambda response: response.status_code != HTTPStatus.SERVICE_UNAVAILABLE,
            what=f"{request.method} {request.path}",
        )
        development = site(request).app.paths.development
        try:
            return run_once(key, lambda: self.get_response(request), shape, development=development)
        except LostCommit:
            return _again()  # the steward sends it again (DAT-11)


def _answer_of(response: HttpResponseBase) -> Answer | None:
    """The answer to store; none of a streaming one."""
    if not isinstance(response, HttpResponse):
        return None
    return Answer(response.status_code, _headers(response), response.content)


def _headers(response: HttpResponseBase) -> tuple[tuple[str, str], ...]:
    """The headers of an answer as sent, the cookies as `Set-Cookie` lines."""
    headers = [(name, value) for name, value in response.items() if name.lower() not in _LEFT_OUT]
    headers += [("Set-Cookie", morsel.OutputString()) for morsel in response.cookies.values()]
    return tuple(headers)


def _again() -> HttpResponse:
    """The 503 of a commit that lost: the steward sends the request again at once, not a caller."""
    status = HTTPStatus.SERVICE_UNAVAILABLE
    return HttpResponse(
        f"{status.value} {status.phrase}\n",
        status=status,
        headers={"Content-Type": "text/plain; charset=utf-8", "Retry-After": "0"},
    )


def _replayed(answer: Answer) -> HttpResponseBase:
    """The stored answer, as it was sent the first time."""
    response = HttpResponse(answer.body, status=answer.status)
    del response["Content-Type"]
    for name, value in answer.headers:
        if name.lower() == "set-cookie":
            response.cookies.load(value)
        else:
            response[name] = value
    return response
