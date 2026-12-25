"""The HTTP API (UI-18): catalog commands, confirmation, events, texts, session, OpenAPI document.

Every endpoint is behind the same login as the Vue app, answers JSON only, and has a schema in
the OpenAPI document (openapi.py); a structural test keeps it so. Commands run through the same
use cases as the CLI (CLI-01), recorded in the audit log as `api` (LOG-14). What the request
must look like is in api_calls.py.
"""

import hashlib
import logging
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from http import HTTPStatus

from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import AbstractUser
from django.http import (
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseBase,
    HttpResponseNotAllowed,
    JsonResponse,
)
from django.views.decorators.http import require_POST, require_safe

from app.catalog.model import MAX_INTEGER, Command, ErrorReport
from app.catalog.schema import to_json
from app.entrypoints.web import openapi
from app.entrypoints.web.accounts import confirm_password, confirmed, requester
from app.entrypoints.web.api_answers import COMPACT, error_json
from app.entrypoints.web.api_calls import (
    PAGE_DEFAULT,
    PAGE_MAXIMUM,
    RATINGS,
    VITAL_MAXIMUM,
    VITALS,
    VITALS_PER_CALL,
    RequestError,
    etag,
    exit_code_of,
    methods,
    parse_call,
    reading,
    status_of,
    version_of,
)
from app.entrypoints.web.base_path import base_of, below
from app.entrypoints.web.browser_errors import LogBudget, parse_errors
from app.entrypoints.web.middleware import staff_only

# aquarium:begin block external-access
from app.entrypoints.web.outside.door import access_of
from app.entrypoints.web.outside.door import refused as outside_refused

# aquarium:end block external-access
from app.entrypoints.web.site import Site
from app.entrypoints.web.texts import preferences
from app.entrypoints.web.workbench import workbench_data
from app.entrypoints.web.wsgi import site
from app.kernel.errors import AppError, new_error_id
from app.kernel.events import Event
from app.kernel.json_value import JsonValue
from app.modules.accounts import AccountReport
from app.modules.accounts.accesses import Refusal  # aquarium:block external-access
from app.modules.jobs import JobDetails, JobNotFoundError, QueuedJob
from app.platform.audit import Way
from app.platform.documents import group_file
from app.platform.event_table import StoredEvent
from app.platform.files import parse_json, parse_received_json
from app.platform.meter import labels
from app.platform.system import read_banner, read_components, read_notice_texts
from app.platform.versions import blade

logger = logging.getLogger(__name__)

# The schema version of the endpoints that are no command (events, texts, session).
SCHEMA_VERSION = 1


def command(request: HttpRequest, key: str) -> HttpResponseBase:
    """Runs one catalog command, as the CLI would, and answers its result as JSON."""
    web = site(request)
    entry = web.app.command_by_key(key)
    used = request.method or "GET"
    allowed = methods(entry)
    if used not in allowed and not (used == "HEAD" and "GET" in allowed):
        return HttpResponseNotAllowed([*allowed, *(["HEAD"] if "GET" in allowed else [])])
    if not requester(request).may(entry.key):
        # aquarium:begin block external-access
        access = access_of(request)
        if access is not None:
            outside_refused(access, Refusal.ROLE, command=entry.key)
        # aquarium:end block external-access
        return refusal(web, RequestError(HTTPStatus.FORBIDDEN, "api_not_granted"))
    form = "GET" if used == "HEAD" else used
    try:
        call = parse_call(entry, form, request_values(request, form))
        version = version_of(request.headers.get("If-Match"), entry, call, form)
        _throttle(request, web, entry)
    except RequestError as refused:
        return refusal(web, refused)
    arguments = dict(call.arguments)
    if version is not None:
        arguments["version"] = version
    if entry.queued and not call.dry_run:
        return _submit(request, web, entry, arguments)
    try:
        outcome: object = web.call(
            entry.result or object,
            key,
            requester=requester(request),
            confirmed=confirmed(request),
            way=Way.API,
            **arguments,
        )
    except AppError as error:
        text, error_id = web.failure(error)
        return error_json(status_of(error), text, error.exit_code, error_id)
    _after(request, entry, outcome)
    response = JsonResponse(to_json(outcome, entry.schema_version), json_dumps_params=COMPACT)
    version_now = getattr(outcome, "version", None)
    if entry.versioned and isinstance(version_now, int):
        response["ETag"] = etag(version_now, response.content)
    return _conditional(request, response) if reading(form) else response


def _submit(
    request: HttpRequest, web: Site, entry: Command, arguments: Mapping[str, object]
) -> HttpResponseBase:
    """Queues a long-running command and answers `202` with its job (DAT-10)."""
    values = {name: value for name, value in arguments.items() if name != "dry_run"}
    try:
        job = web.submit(
            entry.key,
            requester=requester(request),
            confirmed=confirmed(request),
            way=Way.API,
            **values,
        )
    except AppError as error:
        text, error_id = web.failure(error)
        return error_json(status_of(error), text, error.exit_code, error_id)
    body = {"schema_version": SCHEMA_VERSION, "job": job}
    response = JsonResponse(body, status=HTTPStatus.ACCEPTED, json_dumps_params=COMPACT)
    # The job's address as the client reaches it: below a reverse proxy's path with it (SEC-07).
    response["Location"] = below(base_of(request), openapi.JOBS_PATH.replace("{job}", str(job)))
    return response


@require_safe
def job_status(request: HttpRequest, job: int) -> HttpResponseBase:
    """A job and, once it ended, its result or error (DAT-10); polled after a `202`."""
    web = site(request)
    queue = web.app.queue
    try:
        details = web.call(JobDetails, "type_job", job, requester=requester(request))
        found = queue.store.get(job) if queue is not None else None
        if found is None:  # removed between the two reads
            raise JobNotFoundError("job_not_found", job=job)
    except AppError as error:
        text, error_id = web.failure(error)
        return error_json(status_of(error), text, error.exit_code, error_id)
    # `type job` shows a job whose process still holds it as running (DAT-10), so does the answer.
    ended = details.job.ended is not None
    body = {
        "schema_version": SCHEMA_VERSION,
        "job": _fields(details.job),
        "result": parse_json(found.result) if ended and found.result is not None else None,
        "error": _job_error(web, found) if ended else None,
    }
    return _conditional(request, JsonResponse(body, json_dumps_params=COMPACT))


@require_safe
def job_output(request: HttpRequest, job: int) -> HttpResponseBase:
    """What a job's process wrote (DAT-10), polled while the job runs; its account or admins."""
    web = site(request)
    queue = web.app.queue
    try:
        after = _count(request, "after", None) or 0
        limit = _count(request, "limit", PAGE_MAXIMUM)
        if limit is not None and limit > PAGE_MAXIMUM:
            raise RequestError(
                HTTPStatus.BAD_REQUEST, "api_limit_too_large", "limit", maximum=PAGE_MAXIMUM
            )
    except RequestError as refused:
        return refusal(web, refused)
    try:
        if queue is None:
            raise JobNotFoundError("job_not_found", job=job)
        output = queue.read_output(job, requester=requester(request), after=after, limit=limit)
    except AppError as error:
        text, error_id = web.failure(error)
        return error_json(status_of(error), text, error.exit_code, error_id)
    body = to_json(output, SCHEMA_VERSION)
    return _conditional(request, JsonResponse(body, json_dumps_params=COMPACT))


def _moment(text: str) -> datetime | None:
    """A time with its zone, as `last` gives it; `None` for anything else."""
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _job_error(web: Site, found: QueuedJob) -> JsonValue:
    """Why the job failed, in the interface's language, as every API error says it."""
    if found.error is None:
        return None
    error = found.error
    text = web.translator.text(f"error.{error.key}", **error.params)
    return _fields(ErrorReport(text, error.exit_code, error.error_id))


def _fields(value: object) -> dict[str, JsonValue]:
    """A dataclass nested in an answer, without its own `schema_version`."""
    fields = to_json(value, SCHEMA_VERSION)
    del fields["schema_version"]
    return fields


@require_POST
def confirmation(request: HttpRequest) -> HttpResponseBase:
    """Confirms the account's own password for the commands marked `reauthenticate`."""
    web = site(request)
    try:
        password = request_values(request, "POST").get("password")
        if not isinstance(password, str) or not password:
            raise RequestError(
                HTTPStatus.BAD_REQUEST, "api_argument_missing", "password", name="password"
            )
    except RequestError as refused:
        return refusal(web, refused)
    outcome = confirm_password(request, web, password)
    if outcome.wait:
        throttled = RequestError(HTTPStatus.TOO_MANY_REQUESTS, "api_wait", seconds=outcome.wait)
        return refusal(web, throttled)
    if not outcome.confirmed:
        wrong = RequestError(HTTPStatus.FORBIDDEN, "api_password_wrong", "password")
        return refusal(web, wrong)
    return HttpResponse(status=HTTPStatus.NO_CONTENT)


@require_POST
def vitals(request: HttpRequest) -> HttpResponseBase:
    """What the browser measured of the Vue app, counted for `/metrics` and `dir metric` (LOG-13).

    The values go to the web worker's meter like the requests, so a report never waits for a
    write; any signed-in account may report, only administrators read them.
    """
    web = site(request)
    try:
        reported = _vitals(request_values(request, "POST"))
    except RequestError as refused:
        return refusal(web, refused)
    for name, rating, value in reported:
        web.parts.metrics.meter.add("web_vital", labels(name=name, rating=rating), value)
    return HttpResponse(status=HTTPStatus.NO_CONTENT)


def _vitals(body: Mapping[str, object]) -> list[tuple[str, str, float]]:
    """The reported values as name, rating and value.

    Raises:
        RequestError: The body is not the object of the OpenAPI document.
    """
    entries = body.get("vitals")
    if set(body) != {"vitals"} or not isinstance(entries, list) or len(entries) > VITALS_PER_CALL:
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid")
    reported = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"name", "rating", "value"}:
            raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid")
        name, rating, value = entry["name"], entry["rating"], entry["value"]
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid")
        if name not in VITALS or rating not in RATINGS or not 0 <= value <= VITAL_MAXIMUM:
            raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid")
        reported.append((str(name), str(rating), float(value)))
    return reported


# The errors of browsers this process still logs this minute (LOG-05).
_BROWSER_ERRORS = LogBudget()


@require_POST
def browser_errors(request: HttpRequest) -> HttpResponseBase:
    """Logs what the Vue app reports of errors no view caught, each with an error ID (LOG-05).

    Any signed-in account may report; the answer gives the IDs, which the app shows the user.
    """
    web = site(request)
    try:
        reported = parse_errors(request_values(request, "POST"))
    except RequestError as refused:
        return refusal(web, refused)
    error_ids: list[str | None] = []
    for error in reported:
        logged, first_dropped = _BROWSER_ERRORS.take()
        if not logged:
            if first_dropped:
                logger.warning(Event.BROWSER_ERRORS_DROPPED)
            error_ids.append(None)
            continue
        error_id = new_error_id()
        fields = {
            "kind": error.kind,
            "error": error.message,
            "stack": error.stack,
            "page": error.page,
            "user": request.user.get_username(),
            "error_id": error_id,
        }
        logger.error(Event.BROWSER_ERROR, extra=fields)
        error_ids.append(error_id)
    return JsonResponse(
        {"schema_version": SCHEMA_VERSION, "error_ids": error_ids}, json_dumps_params=COMPACT
    )


@staff_only
@require_safe
def events(request: HttpRequest) -> HttpResponseBase:
    """The event table for polling (LOG-09, UI-02): the newest, or those after `after`.

    The entries come oldest first; `last` is the `after` of the next call.
    """
    web = site(request)
    try:
        after = _count(request, "after", None)
        limit = _count(request, "limit", PAGE_DEFAULT)
        if limit is not None and limit > PAGE_MAXIMUM:
            raise RequestError(
                HTTPStatus.BAD_REQUEST, "api_limit_too_large", "limit", maximum=PAGE_MAXIMUM
            )
    except RequestError as refused:
        return refusal(web, refused)
    size = limit or PAGE_DEFAULT
    if after is None:
        found = sorted(web.events.latest(size), key=lambda entry: entry.id)[-size:]
    else:
        found = web.events.after(after, size)
    last = found[-1].id if found else (after or 0)
    body = {
        "schema_version": SCHEMA_VERSION,
        "events": [_event(entry) for entry in found],
        "last": last,
    }
    return _conditional(request, JsonResponse(body, json_dumps_params=COMPACT))


@require_safe
def activity(request: HttpRequest) -> HttpResponseBase:
    """The measured minutes of the last day for the status page's chart (UI-13), polled."""
    web = site(request)
    given = request.GET.get("after")
    after = None if given is None else _moment(given)
    if given is not None and after is None:
        refused = RequestError(HTTPStatus.BAD_REQUEST, "time_invalid", "after", time=given)
        return refusal(web, refused)
    body = to_json(web.parts.activity(after), SCHEMA_VERSION)
    return _conditional(request, JsonResponse(body, json_dumps_params=COMPACT))


@require_safe
def texts(request: HttpRequest) -> HttpResponseBase:
    """Every text of the interface's language, with its placeholders (UI-15)."""
    t = site(request).translator
    body = {"schema_version": SCHEMA_VERSION, "language": t.language, "texts": t.all_texts()}
    return _conditional(request, JsonResponse(body, json_dumps_params=COMPACT))


@require_safe
def settings_definition(request: HttpRequest) -> HttpResponseBase:
    """The settings definition for the settings and account pages (FMT-10), made from the XML.

    Its roles are the fixed ones of the XML and the custom roles of now (UI-04).
    """
    web = site(request)
    form = web.app.definition.form()
    form = replace(form, roles=(*form.roles, *web.parts.custom_roles()))
    body = to_json(form, SCHEMA_VERSION)
    return _conditional(request, JsonResponse(body, json_dumps_params=COMPACT))


@require_safe
def about(request: HttpRequest) -> HttpResponseBase:
    """The program, its Aquarium template, Python and shipped components for "About" (LIC-01).

    With the banner that heads the page (CLI-05) and the shipped third-party components from
    the shipped documents (DAT-07), with the license texts the compiled-in ones share, each once
    (LIC-05); every account reads it.
    """
    web = site(request)
    reference = group_file(web.app.paths.seed, "reference")
    components = [_fields(item) for item in read_components(reference)]
    body = {
        "schema_version": SCHEMA_VERSION,
        **_fields(web.app.program),
        "banner": read_banner(),
        "components": components,
        "notice_texts": read_notice_texts(reference),
    }
    return _conditional(request, JsonResponse(body, json_dumps_params=COMPACT))


@require_safe
def workbench(request: HttpRequest) -> HttpResponseBase:
    """The design tokens and the contrast pairs for the workbench (UI-12).

    Only in development mode, else 404.
    """
    web = site(request)
    if not web.app.paths.development:
        raise Http404
    body = {"schema_version": SCHEMA_VERSION, **workbench_data(web)}
    response = JsonResponse(body, json_dumps_params=COMPACT)
    response["Cache-Control"] = "no-store"
    return response


@require_safe
def session(request: HttpRequest) -> HttpResponseBase:
    """The signed-in account, the program and its mode, which the Vue app needs first (UI-05).

    `two_factor` tells whether the account's second factor is on; `null` without two-factor
    sign-in in this program. `commands` names the commands its role grants, `null` for every one
    (the role `admin`), so that the pages offer only what the account may do (UI-04).
    """
    web = site(request)
    account = request.user
    asking = requester(request)
    chosen = preferences(request)
    factor = web.parts.second_factor
    body = {
        "schema_version": SCHEMA_VERSION,
        "account": {
            "name": account.get_username(),
            "admin": asking.admin,
            "role": asking.role,
            "commands": None if asking.commands is None else sorted(asking.commands),
            "theme": chosen.theme.value,
            "language": chosen.language,
            "two_factor": None if factor is None else factor.required(account.get_username()),
        },
        "program": {"name": web.app.program.name, "version": web.app.program.version},
        "development": web.app.paths.development,
        # The status page compares it with the browser's own: HTTPS there but not here means
        # a reverse proxy the program does not trust (SEC-07).
        "https": request.is_secure(),
    }
    return _conditional(request, JsonResponse(body, json_dumps_params=COMPACT))


@require_safe
def document(request: HttpRequest) -> HttpResponseBase:
    """The OpenAPI document of this program (UI-18), built once per process and language.

    It follows from the catalog and the texts alone, which change only with the program; the
    process keeps it in its own cache (DAT-18). Below a reverse proxy's path it names that path
    as its server (SEC-07), so that a client finds the addresses there.
    """
    web = site(request)
    translator = web.translator
    base = base_of(request)

    def build() -> bytes:
        body = openapi.document(web.app.program, web.app.commands, translator)
        if base:
            body["servers"] = [{"url": base}]
        return JsonResponse(body, json_dumps_params=COMPACT).content

    key = f"openapi:{translator.language}:{base}"
    content = blade().get_or_compute(key, build, None)
    return _conditional(request, HttpResponse(content, content_type="application/json"))


def refusal(web: Site, refused: RequestError) -> JsonResponse:
    """A request the API refuses before a use case runs; logged as a rejected input (LOG-04)."""
    logger.info(
        Event.COMMAND_REJECTED,
        extra={"error": refused.message_key, "argument": refused.argument or ""},
    )
    text = web.translator.text(f"error.{refused.message_key}", **refused.params)
    response = error_json(
        refused.status, text, exit_code_of(refused.status), argument=refused.argument
    )
    if refused.status == HTTPStatus.TOO_MANY_REQUESTS:
        response["Retry-After"] = str(refused.params["seconds"])
    return response


def request_values(request: HttpRequest, form: str) -> Mapping[str, object]:
    """The arguments of a request: the query, or the JSON object of a `POST`.

    Raises:
        RequestError: An argument is given twice, the query of a `POST` is not empty, or its
            body is no JSON object.
    """
    if form != "POST":
        values: dict[str, object] = {}
        for name, given in request.GET.lists():
            if len(given) != 1:
                raise RequestError(HTTPStatus.BAD_REQUEST, "api_argument_invalid", name, name=name)
            values[name] = given[0]
        return values
    queried = next(iter(request.GET), None)
    if queried is not None:
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_argument_unknown", queried, name=queried)
    if request.content_type != "application/json":
        # Checked before the body is touched: Django has read a form's body for its CSRF check.
        if request.META.get("CONTENT_LENGTH") not in {None, "", "0"}:
            raise RequestError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "api_body_not_json")
        return {}
    if not request.body:
        return {}
    try:
        body = parse_received_json(request.body)
    except ValueError:
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid") from None
    if not isinstance(body, dict):
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_body_invalid")
    return body


def _count(request: HttpRequest, name: str, default: int | None) -> int | None:
    given = request.GET.get(name)
    if given is None or given == "":
        return default
    if not (given.isascii() and given.isdecimal()) or int(given) > MAX_INTEGER:
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_argument_invalid", name, name=name)
    return int(given)


def _throttle(request: HttpRequest, web: Site, entry: Command) -> None:
    """Counts a call of an expensive command (`calls_per_minute`); raises 429 when too many."""
    if entry.calls_per_minute is None:
        return
    account = getattr(request.user, "username", "")
    wait = web.parts.call_limit.take(account, entry.key, entry.calls_per_minute)
    # aquarium:begin block external-access
    # An access counts on its own as well: one script cannot use up its user's calls (UI-18); no
    # account name holds a colon.
    access = access_of(request)
    if access is not None:
        by_access = web.parts.call_limit.take(
            f"access:{access.id}", entry.key, entry.calls_per_minute
        )
        wait = max(wait, by_access)
    # aquarium:end block external-access
    if wait:
        raise RequestError(HTTPStatus.TOO_MANY_REQUESTS, "api_throttled", seconds=wait)


def _after(request: HttpRequest, entry: Command, outcome: object) -> None:
    """What the web interface does after a command, besides the command itself.

    A new password for one's own account keeps this session signed in; a new language every worker
    reads itself.
    """
    if entry.key == "edit_password" and isinstance(outcome, AccountReport) and outcome.changed:
        account = request.user
        if isinstance(account, AbstractUser) and account.username == outcome.name:
            account.refresh_from_db()  # the use case changed the password on another instance
            update_session_auth_hash(request, account)


def _conditional(request: HttpRequest, response: HttpResponse) -> HttpResponse:
    """Adds an `ETag` to a reading answer; `304` when the caller has it already (UI-02)."""
    if "ETag" not in response:
        response["ETag"] = f'W/"{hashlib.sha256(response.content).hexdigest()[:20]}"'
    if request.headers.get("If-None-Match") == response["ETag"]:
        unchanged = HttpResponse(status=HTTPStatus.NOT_MODIFIED)
        unchanged["ETag"] = response["ETag"]
        return unchanged
    return response


def _event(entry: StoredEvent) -> dict[str, JsonValue]:
    return {
        "id": entry.id,
        "at": entry.at.isoformat(),
        "level": entry.level,
        "event": entry.event,
        "error_id": entry.error_id,
        "fields": {
            name: value if isinstance(value, bool | int | float | str | None) else str(value)
            for name, value in entry.fields.items()
        },
    }
