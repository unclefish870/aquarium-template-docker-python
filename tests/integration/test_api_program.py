"""The HTTP API through the wired program (UI-18).

Each test calls the API as the Vue app or a script would: Django's test client with the session
of a signed-in account and the CSRF token as a header, against temporary volumes.
"""

import json
import logging
import re
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

import pytest
from django.urls import get_resolver

from app.entrypoints.web.openapi import EXTRA_PATHS
from app.kernel.events import Event
from app.kernel.paths import AppPaths
from app.platform.audit import AuditLog
from app.platform.database import Database
from conftest import ROOT
from web_client import PASSWORD, Web, WebFactory, account_model

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response


def _get(browser: Web, address: str, **query: str | int) -> Response:
    return browser.client.get(address, query or None)


def _post(browser: Web, path: str, body: object = None, *, if_match: str | None = None) -> Response:
    extra: dict[str, Any] = {"HTTP_X_CSRFTOKEN": browser.token()}
    if if_match is not None:
        extra["HTTP_IF_MATCH"] = if_match
    return browser.client.post(
        path,
        data=json.dumps({} if body is None else body),
        content_type="application/json",
        **extra,
    )


def _delete(browser: Web, path: str, **query: object) -> Response:
    address = f"{path}?{urlencode(query)}" if query else path
    return browser.client.delete(address, HTTP_X_CSRFTOKEN=browser.token())


def _error(response: Response) -> dict[str, Any]:
    body: dict[str, Any] = response.json()
    assert set(body) == {"schema_version", "error"}, body
    error: dict[str, Any] = body["error"]
    return error


def _confirm(browser: Web, password: str = PASSWORD) -> Response:
    return _post(browser, "/api/v1/confirmation", {"password": password})


def _audit(paths: AppPaths) -> list[tuple[str | None, str, str, dict[str, object], int]]:
    database = Database(paths.program_db, ROOT / "data" / "migrations" / "program", paths.locks)
    newest_first = AuditLog(database, lambda: datetime.now(UTC)).latest(100)
    return [
        (entry.actor, entry.way, entry.command, dict(entry.arguments), entry.exit_code)
        for entry in reversed(newest_first)
    ]


def test_every_address_below_api_answers_json_and_needs_the_login(web: WebFactory) -> None:
    browser = web()
    for path in ("/api/v1/status", "/api/v1/no/such", "/api/openapi.json", "/api/v1/events"):
        response = browser.client.get(path)
        assert response.status_code == 401, path
        assert _error(response)["exit_code"] == 2
    browser.sign_in()
    missing = browser.client.get("/api/v1/no/such")
    assert (missing.status_code, _error(missing)["error_id"]) == (404, None)


def test_a_reading_command_answers_its_json_output_with_an_etag(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    # Not `status`: its free space and memory change from one call to the next.
    response = _get(browser, "/api/v1/dir/job")
    assert response.status_code == 200
    assert response.json()["schema_version"] == 1
    assert response.headers["ETag"].startswith('W/"')
    unchanged = browser.client.get("/api/v1/dir/job", HTTP_IF_NONE_MATCH=response.headers["ETag"])
    assert (unchanged.status_code, unchanged.content) == (304, b"")


def test_administrator_commands_are_refused_to_other_accounts(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    refused = _get(browser, "/api/v1/dir/user")
    assert (refused.status_code, _error(refused)["exit_code"]) == (403, 2)
    assert _get(browser, "/api/v1/dir/job").status_code == 200  # level read
    browser.sign_in()
    assert _get(browser, "/api/v1/dir/user").status_code == 200


def test_lists_come_in_pages_until_next_is_null(web: WebFactory) -> None:
    names = ("anna", "ben", "carla", "dora", "emil")
    browser = web(accounts=names)
    browser.sign_in()
    seen: list[str] = []
    after: str | None = None
    while True:
        query: dict[str, str | int] = {"limit": 2} | ({"after": after} if after else {})
        page = _get(browser, "/api/v1/dir/user", **query).json()
        assert len(page["accounts"]) <= 2
        seen += [account["name"] for account in page["accounts"]]
        after = page["next"]
        if after is None:
            break
    assert seen == list(names)
    whole = _get(browser, "/api/v1/dir/user").json()  # the default page holds all five
    assert (len(whole["accounts"]), whole["next"]) == (5, None)


@pytest.mark.parametrize(
    ("query", "argument"),
    [
        ({"colour": "red"}, "colour"),
        ({"limit": "many"}, "limit"),
        ({"limit": "1001"}, "limit"),
        ({"status": "sleeping"}, "status"),
        ({"after": "not-a-cursor"}, None),
    ],
)
def test_a_wrong_argument_is_refused_with_its_name(
    web: WebFactory, query: dict[str, str], argument: str | None
) -> None:
    browser = web()
    browser.sign_in()
    response = _get(browser, "/api/v1/dir/job", **query)
    assert response.status_code == 400
    assert (_error(response)["argument"], _error(response)["exit_code"]) == (argument, 2)


def test_a_command_answers_only_its_methods(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    response = _post(browser, "/api/v1/status")
    assert response.status_code == 405
    assert response.headers["Allow"] == "GET, HEAD"
    assert _error(response)["exit_code"] == 2
    assert _post(browser, "/api/v1/del/user", {"name": "anna"}).status_code == 405


def test_a_changing_call_without_the_csrf_token_is_refused(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    response = browser.client.post(
        "/api/v1/set", data="{}", content_type="application/json"
    )  # no X-CSRFToken
    assert response.status_code == 400
    assert "error" in response.json()


def test_a_body_must_be_one_json_object(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    token = browser.token()
    form = browser.client.post("/api/v1/backup", {"a": "b"}, HTTP_X_CSRFTOKEN=token)
    listed = browser.client.post(
        "/api/v1/backup", "[1]", content_type="application/json", HTTP_X_CSRFTOKEN=token
    )
    assert (form.status_code, listed.status_code) == (415, 400)


def test_a_setting_changes_only_with_the_version_it_was_read_at(
    web: WebFactory, paths: AppPaths
) -> None:
    browser = web()
    browser.sign_in()
    read = _get(browser, "/api/v1/set", key="log.level")
    version = read.headers["ETag"]
    assert read.json()["version"] == int(version.strip('"'))
    change = {"key": "log.level", "value": "debug"}
    missing = _post(browser, "/api/v1/set", change)
    assert missing.status_code == 428
    stale = _post(browser, "/api/v1/set", change, if_match=f'"{int(version.strip(chr(34))) + 5}"')
    assert (stale.status_code, _error(stale)["exit_code"]) == (412, 5)
    dry = _post(browser, "/api/v1/set", change | {"dry_run": True})
    assert (dry.status_code, dry.json()["changed"]) == (200, False)  # a dry run needs no version
    done = _post(browser, "/api/v1/set", change, if_match=version)
    assert (done.status_code, done.json()["changed"]) == (200, True)
    assert done.headers["ETag"] != version
    again = _post(browser, "/api/v1/set", change, if_match=version)
    assert again.status_code == 412  # another change came first
    assert _audit(paths)[-1][:3] == ("anna", "api", "set")


def test_the_reading_form_of_set_takes_no_value(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    response = _get(browser, "/api/v1/set", key="log.level", value="debug")
    assert (response.status_code, _error(response)["argument"]) == (400, "value")


def test_a_new_language_applies_at_once(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    version = _get(browser, "/api/v1/set").headers["ETag"]
    change = {"key": "ui.language", "value": "de"}
    assert _post(browser, "/api/v1/set", change, if_match=version).status_code == 200
    assert _get(browser, "/api/v1/texts").json()["language"] == "de"


def test_deleting_needs_a_dry_run_or_confirm_and_a_fresh_password(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    unconfirmed = _delete(browser, "/api/v1/del/user", name="ben")
    assert (unconfirmed.status_code, _error(unconfirmed)["argument"]) == (400, "confirm")
    preview = _delete(browser, "/api/v1/del/user", name="ben", dry_run="true")
    assert (preview.status_code, preview.json()["changed"]) == (200, False)
    stale = _delete(browser, "/api/v1/del/user", name="ben", confirm="true")
    assert stale.status_code == 403  # no confirmation of the own password yet
    wrong = browser.client.post(
        "/api/v1/confirmation",
        data=json.dumps({"password": "wrong password"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=browser.token(),
        REMOTE_ADDR="192.0.2.7",  # another address, whose throttle does not slow down the next
    )
    assert (wrong.status_code, _error(wrong)["argument"]) == (403, "password")
    assert _confirm(browser).status_code == 204
    done = _delete(browser, "/api/v1/del/user", name="ben", confirm="true")
    assert (done.status_code, done.json()["changed"]) == (200, True)
    assert not account_model().objects.filter(username="ben").exists()
    gone = _delete(browser, "/api/v1/del/user", name="ben", confirm="true")
    assert gone.status_code == 404


def test_a_secret_goes_only_in_the_body_and_never_back(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    browser.sign_in()
    assert _confirm(browser).status_code == 204
    new = {"name": "carla", "password": "another horse battery"}
    created = _post(browser, "/api/v1/new/user", new)
    assert created.status_code == 200
    assert "another horse battery" not in created.content.decode()
    assert _audit(paths)[-1][3]["password"] == "***"
    browser.sign_in("carla", "another horse battery")
    queried = _get(browser, "/api/v1/edit/password", password="x")
    assert queried.status_code == 405


def test_a_new_own_password_keeps_this_session_signed_in(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    other = browser.browser()
    other.sign_in()
    assert _confirm(browser).status_code == 204
    changed = _post(browser, "/api/v1/edit/password", {"password": "a brand new horse"})
    assert (changed.status_code, changed.json()["changed"]) == (200, True)
    assert _get(browser, "/api/v1/status").status_code == 200
    assert _get(other, "/api/v1/status").status_code == 401  # signed out


def test_an_unknown_object_is_404_and_an_error_of_the_program_names_its_id(
    web: WebFactory, monkeypatch: pytest.MonkeyPatch, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    browser.sign_in()
    missing = _get(browser, "/api/v1/type/job", job=99)
    assert (missing.status_code, _error(missing)["exit_code"]) == (404, 5)

    def broken(**_arguments: object) -> object:
        raise RuntimeError("broken")

    monkeypatch.setitem(browser.site.app.actions, "status", broken)
    with events.at_level(logging.CRITICAL):
        failed = _get(browser, "/api/v1/status")
    assert failed.status_code == 500
    assert _error(failed)["error_id"].startswith("E-")
    assert "Traceback" not in failed.content.decode()


def test_an_expensive_command_is_throttled_per_account(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    browser.sign_in()
    folder = str(paths.storage)
    paths.storage.mkdir(parents=True, exist_ok=True)
    answers = [_get(browser, "/api/v1/dir/file", path=folder).status_code for _ in range(61)]
    assert answers[:60] == [200] * 60
    assert answers[60] == 429
    throttled = _get(browser, "/api/v1/dir/file", path=folder)
    assert 0 < int(throttled.headers["Retry-After"]) <= 60


def test_during_a_restore_the_api_answers_503_as_json(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    browser.site.parts = replace(browser.site.parts, maintenance=lambda: True)
    response = _get(browser, "/api/v1/status")
    assert (response.status_code, response.headers["Retry-After"]) == (503, "5")
    assert _error(response)["exit_code"] == 7


def test_events_are_polled_with_after_and_unchanged_is_304(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    first = _get(browser, "/api/v1/events").json()
    logging.getLogger("app.test").warning(Event.LOGIN_FAILED, extra={"client": "polling"})
    for handler in logging.getLogger().handlers:
        handler.flush()  # the event table writes in a thread of its own
    newer = _get(browser, "/api/v1/events", after=first["last"])
    assert [event["fields"] for event in newer.json()["events"]] == [{"client": "polling"}]
    unchanged = browser.client.get(
        f"/api/v1/events?after={newer.json()['last']}",
        HTTP_IF_NONE_MATCH=_get(browser, "/api/v1/events", after=newer.json()["last"])["ETag"],
    )
    assert unchanged.status_code == 304


def test_a_long_command_answers_202_with_its_job(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    browser.sign_in()
    queued = _post(browser, "/api/v1/backup")
    assert queued.status_code == 202
    assert queued.json() == {"schema_version": 1, "job": 1}
    assert queued["Location"] == "/api/v1/jobs/1"
    waiting = _get(browser, queued["Location"]).json()
    assert (waiting["job"]["state"], waiting["result"], waiting["error"]) == ("queued", None, None)
    browser.wait()
    done = _get(browser, queued["Location"])
    body = done.json()
    assert (body["job"]["state"], body["job"]["command"], body["error"]) == (
        "finished",
        "backup",
        None,
    )
    assert body["result"]["name"].endswith(".tar.gz")
    unchanged = browser.client.get(queued["Location"], HTTP_IF_NONE_MATCH=done["ETag"])
    assert unchanged.status_code == 304
    assert [(way, command) for _, way, command, _, _ in _audit(paths)] == [("api", "backup")]


def test_an_account_continues_only_its_own_jobs_of_commands_it_may_run(
    web: WebFactory, paths: AppPaths
) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    dump = _post(browser, "/api/v1/dump").json()["job"]
    browser.wait()
    browser.sign_in("ben")
    assert _post(browser, "/api/v1/dump").status_code == 403
    for command in ("retry/job", "resume/job"):
        refused = _post(browser, f"/api/v1/{command}", {"job": dump})
        assert (refused.status_code, _error(refused)["exit_code"]) == (403, 5)
    assert _get(browser, f"/api/v1/jobs/{dump}").json()["job"]["state"] == "finished"
    browser.sign_in()
    assert _post(browser, "/api/v1/resume/job", {"job": dump}).status_code == 202
    # The job keeps its account; the audit log names who continued it.
    assert ("anna", "api", "resume_job") in {(a, w, c) for a, w, c, _, _ in _audit(paths)}


def test_the_dry_run_of_a_long_command_answers_at_once(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    response = _post(browser, "/api/v1/backup", {"dry_run": True})
    assert response.status_code == 200
    assert response.json()["schema_version"] == 1
    assert _get(browser, "/api/v1/dir/job").json()["jobs"] == []


def test_a_failed_job_answers_its_error_in_the_interface_language(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    assert _post(browser, "/api/v1/verify", {"name": "none.tar.gz"}).status_code == 202
    browser.wait()
    body = _get(browser, "/api/v1/jobs/1").json()
    assert body["job"]["state"] == "failed"
    assert body["result"] is None
    assert "none.tar.gz" in body["error"]["message"]
    assert body["error"]["exit_code"] == body["job"]["exit_code"]
    missing = _get(browser, "/api/v1/jobs/99")
    assert missing.status_code == 404
    assert _error(missing)["message"] == "There is no job 99."


def test_every_json_endpoint_is_in_the_openapi_document(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    document = _get(browser, "/api/openapi.json").json()
    addresses = {
        "/" + re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", str(pattern.pattern))
        for pattern in get_resolver().url_patterns
        if str(pattern.pattern).startswith("api/")
    }
    assert addresses == set(document["paths"])
    assert set(EXTRA_PATHS) <= addresses
    texts = _get(browser, "/api/v1/texts").json()
    assert texts["texts"]["web.error.401"] == "Sign in first."


# aquarium:begin block example
def test_a_schedule_changes_only_with_the_version_and_asks_before_it_deletes(
    web: WebFactory, paths: AppPaths
) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    backup = {"name": "b", "when": "@daily", "command": "backup", "confirm": True}
    refused = _post(browser, "/api/v1/new/schedule", backup)  # it deletes old backups: confirm
    assert refused.status_code == 403, refused.content
    assert "administrators" in _error(refused)["message"]
    folder = paths.data / "photos"
    folder.mkdir(parents=True)
    sums = {"name": "sums", "when": "@daily", "command": f"run checksum {folder}"}
    unconfirmed = _post(browser, "/api/v1/new/schedule", sums)
    assert (unconfirmed.status_code, _error(unconfirmed)["argument"]) == (400, "confirm")
    preview = _post(browser, "/api/v1/new/schedule", sums | {"dry_run": True})
    assert (preview.status_code, preview.json()["changed"]) == (200, False)
    made = _post(browser, "/api/v1/new/schedule", sums | {"confirm": True})
    assert made.status_code == 200, made.content
    assert made.json()["schedule"]["owner"] == "ben"
    version = f'"{made.json()["schedule"]["version"]}"'  # as dir schedule names it, too
    change = {"name": "sums", "enabled": "no"}
    assert _post(browser, "/api/v1/edit/schedule", change).status_code == 428
    done = _post(browser, "/api/v1/edit/schedule", change, if_match=version)
    assert (done.status_code, done.json()["schedule"]["enabled"]) == (200, False)
    assert _post(browser, "/api/v1/edit/schedule", change, if_match=version).status_code == 412
    browser.sign_in("anna")  # an administrator changes every schedule
    on = {"name": "sums", "enabled": "yes"}
    again = _post(browser, "/api/v1/edit/schedule", on, if_match=done.headers["ETag"])
    assert again.status_code == 200
    assert _audit(paths)[-1][:3] == ("anna", "api", "edit_schedule")


# aquarium:end block example


def test_a_number_too_large_for_the_database_is_a_wrong_argument(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    huge = str(2**63)
    for path, query in (
        ("/api/v1/type/job", {"job": huge}),
        ("/api/v1/events", {"after": huge}),
        ("/api/v1/dir/job", {"limit": huge}),
    ):
        refused = _get(browser, path, **query)
        assert refused.status_code == 400, path
