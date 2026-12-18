"""The HTTP API through the wired program (UI-18).

Each test calls the API as the Vue app or a script would: Django's test client with the session
of a signed-in account and the CSRF token as a header, against temporary volumes.
"""

import json
import logging
import os
import re
import tomllib
from dataclasses import replace
from datetime import UTC, datetime

# Any (QUA-02): JSON answers and the test client's extra headers.
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

import pytest
from django.urls import get_resolver

from app.entrypoints.web.openapi import EXTRA_PATHS
from app.kernel.events import Event
from app.kernel.paths import AppPaths
from app.platform import locks
from app.platform.audit import AuditLog
from conftest import BACKUP_ENDINGS, ROOT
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


def _audit() -> list[tuple[str | None, str, str, dict[str, object], int]]:
    newest_first = AuditLog(lambda: datetime.now(UTC)).latest(100)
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


def test_every_account_reads_the_settings_definition_made_from_the_xml(web: WebFactory) -> None:
    """FMT-10: the pages build their fields from it; nothing of it is stored."""
    browser = web(accounts=("anna", "ben"))
    assert browser.client.get("/api/v1/settings/definition").status_code == 401
    browser.sign_in("ben")
    response = _get(browser, "/api/v1/settings/definition")
    body = response.json()
    definition = browser.site.app.definition
    assert body["schema_version"] == 1
    assert (body["scopes"], body["roles"]) == (list(definition.scopes), list(definition.roles))
    assert [group["name"] for group in body["groups"]] == [name for name, _ in definition.groups]
    keys = [setting["key"] for group in body["groups"] for setting in group["settings"]]
    assert keys == list(definition.settings)
    language = body["groups"][0]["settings"][0]
    assert language == {
        "key": "ui.language",
        "group": "ui",
        "type": "enum",
        "default": "en",
        "scopes": ["system", "role", "user"],
        "change": "owner",
        "label": "settings.label.ui.language",
        "help": "settings.help.ui.language",
        "widget": "select",
        "restart": False,
        "environment": None,
        "minimum": None,
        "maximum": None,
        "step": None,
        "pattern": None,
        "choices": [
            "en",
            # aquarium:begin language de
            "de",
            # aquarium:end language de
        ],
        "language": None,
        "multiple": False,
        "unit": None,
        "enabled_when": None,
    }
    tag = response.headers["ETag"]
    unchanged = browser.client.get("/api/v1/settings/definition", HTTP_IF_NONE_MATCH=tag)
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
        ({"color": "red"}, "color"),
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
    assert response.status_code == 403
    assert "error" in response.json()


def test_a_body_must_be_one_json_object(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    token = browser.token()
    form = browser.client.post("/api/v1/backup", {"a": "b"}, HTTP_X_CSRFTOKEN=token)
    listed = browser.client.post(
        "/api/v1/backup", "[1]", content_type="application/json", HTTP_X_CSRFTOKEN=token
    )
    # Nested deeper than any stack allows: refused like any other invalid body, never a 500.
    deep = browser.client.post(
        "/api/v1/backup",
        '{"a":' + "[" * 100_000 + "]" * 100_000 + "}",
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert (form.status_code, listed.status_code, deep.status_code) == (415, 400, 400)


def test_a_setting_changes_only_with_the_version_it_was_read_at(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    read = _get(browser, "/api/v1/set", key="log.level")
    version = read.headers["ETag"]
    assert version.startswith(f'"{read.json()["version"]}.')  # the version, then the content's
    change = {"key": "log.level", "value": "debug"}
    missing = _post(browser, "/api/v1/set", change)
    assert missing.status_code == 428
    stale = _post(browser, "/api/v1/set", change, if_match=f'"{read.json()["version"] + 5}"')
    assert (stale.status_code, _error(stale)["exit_code"]) == (412, 5)
    dry = _post(browser, "/api/v1/set", change | {"dry_run": True})
    assert (dry.status_code, dry.json()["changed"]) == (200, False)  # a dry run needs no version
    done = _post(browser, "/api/v1/set", change, if_match=version)
    assert (done.status_code, done.json()["changed"]) == (200, True)
    assert done.headers["ETag"] != version
    again = _post(browser, "/api/v1/set", change, if_match=version)
    assert again.status_code == 412  # another change came first
    assert _audit()[-1][:3] == ("anna", "api", "set")


def test_two_accounts_change_their_own_preferences_at_once_and_both_succeed(
    web: WebFactory,
) -> None:
    """UI-18: the version is the subject's own; only a change of the same subject refuses."""
    anna = web(accounts=("anna", "ben"))
    ben = anna.browser()
    anna.sign_in("anna")
    ben.sign_in("ben")
    own_anna, own_ben = {"key": "ui.theme", "user": "anna"}, {"key": "ui.theme", "user": "ben"}
    read_anna = _get(anna, "/api/v1/set", **own_anna).headers["ETag"]
    read_ben = _get(ben, "/api/v1/set", **own_ben).headers["ETag"]
    first = _post(ben, "/api/v1/set", own_ben | {"value": "dark"}, if_match=read_ben)
    second = _post(anna, "/api/v1/set", own_anna | {"value": "light"}, if_match=read_anna)
    assert (first.status_code, second.status_code) == (200, 200)
    # The same subject: anna's second change with the version she read before her first.
    again = _post(anna, "/api/v1/set", own_anna | {"value": "dark"}, if_match=read_anna)
    assert again.status_code == 412


def test_a_change_below_the_subject_is_never_hidden_behind_a_304(web: WebFactory) -> None:
    """The role's value shows in the account's settings; its version stays, its ETag does not."""
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    own = {"key": "ui.theme", "user": "ben"}
    read = _get(browser, "/api/v1/set", **own)
    role = {"key": "ui.theme", "role": "operate"}
    tag = _get(browser, "/api/v1/set", **role).headers["ETag"]
    assert _post(browser, "/api/v1/set", role | {"value": "dark"}, if_match=tag).status_code == 200
    again = browser.client.get("/api/v1/set", own, HTTP_IF_NONE_MATCH=read.headers["ETag"])
    assert again.status_code == 200
    assert again.json()["version"] == read.json()["version"]
    assert again.json()["entries"][0]["value"] == "dark"


def test_the_reading_form_of_set_takes_no_value(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    response = _get(browser, "/api/v1/set", key="log.level", value="debug")
    assert (response.status_code, _error(response)["argument"]) == (400, "value")


# aquarium:begin language de
def test_a_new_language_applies_at_once(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    version = _get(browser, "/api/v1/set").headers["ETag"]
    change = {"key": "ui.language", "value": "de"}
    assert _post(browser, "/api/v1/set", change, if_match=version).status_code == 200
    assert _get(browser, "/api/v1/texts").json()["language"] == "de"


def test_every_account_gets_the_texts_and_messages_in_its_own_language(web: WebFactory) -> None:
    """UI-08: the user's language wins over the program's, for it alone."""
    browser = web(accounts=("anna", "ben"))
    other = browser.browser()
    browser.sign_in("ben")
    other.sign_in("anna")
    own = {"key": "ui.language", "user": "ben"}
    version = _get(browser, "/api/v1/set", **own).headers["ETag"]
    changed = _post(browser, "/api/v1/set", own | {"value": "de"}, if_match=version)
    assert changed.status_code == 200
    assert _get(browser, "/api/v1/texts").json()["language"] == "de"
    refused = _get(browser, "/api/v1/dir/job", limit=-1)
    assert (
        refused.json()["error"]["message"]
        != _get(other, "/api/v1/dir/job", limit=-1).json()["error"]["message"]
    )
    assert _get(other, "/api/v1/texts").json()["language"] == "en"
    back = _post(browser, "/api/v1/set", own | {"reset": True}, if_match=changed.headers["ETag"])
    assert back.status_code == 200
    assert _get(browser, "/api/v1/texts").json()["language"] == "en"


# aquarium:end language de


def test_an_account_that_is_no_administrator_changes_only_its_own_preferences(
    web: WebFactory,
) -> None:
    """UI-08: `set` is everyone's, for one's own theme and language (`change="owner"`)."""
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    shown = _get(browser, "/api/v1/set", user="ben")
    assert shown.status_code == 200
    keys = [entry["key"] for entry in shown.json()["entries"]]
    assert keys[:2] == ["ui.language", "ui.theme"]  # then those of the blocks, such as `dashboard`
    assert all(key.startswith("ui.") for key in keys)
    version = shown.headers["ETag"]
    for refused in (
        _get(browser, "/api/v1/set"),
        _get(browser, "/api/v1/set", key="log.level", user="ben"),
        _get(browser, "/api/v1/set", user="anna"),
        _post(browser, "/api/v1/set", {"key": "ui.theme", "value": "dark"}, if_match=version),
        _post(
            browser,
            "/api/v1/set",
            {"key": "ui.theme", "value": "dark", "role": "user"},
            if_match=version,
        ),
    ):
        assert refused.status_code == 403, refused.content
    own = {"key": "ui.theme", "value": "dark", "user": "ben"}
    assert _post(browser, "/api/v1/set", own, if_match=version).status_code == 200


def test_deleting_needs_a_dry_run_or_confirm_and_a_fresh_password(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    unconfirmed = _delete(browser, "/api/v1/del/user", name="ben")
    assert (unconfirmed.status_code, _error(unconfirmed)["argument"]) == (400, "confirm")
    preview = _delete(browser, "/api/v1/del/user", name="ben", dry_run="true")
    assert (preview.status_code, preview.json()["changed"]) == (200, False)
    stale = _delete(browser, "/api/v1/del/user", name="ben", confirm="true")
    assert stale.status_code == 403  # no confirmation of the signed-in user's password yet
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


def test_a_fresh_confirmation_outlasts_a_small_step_of_the_clock_back(web: WebFactory) -> None:
    """SEC-09: a time server that sets the clock back a little does not undo the confirmation."""
    browser = web(accounts=("anna", "ben", "carla"))
    from app.entrypoints.web.accounts import CLOCK_STEP_SECONDS  # noqa: PLC0415 - after setup

    browser.sign_in()
    assert _confirm(browser).status_code == 204
    session = browser.client.session
    noted = session["aquarium_confirmed_at"]
    session["aquarium_confirmed_at"] = noted + 30  # the clock went back 30 seconds since
    session.save()
    assert _delete(browser, "/api/v1/del/user", name="ben", confirm="true").status_code == 200
    session = browser.client.session
    session["aquarium_confirmed_at"] = noted + CLOCK_STEP_SECONDS + 5
    session.save()
    assert _delete(browser, "/api/v1/del/user", name="carla", confirm="true").status_code == 403


def test_a_secret_goes_only_in_the_body_and_never_back(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    assert _confirm(browser).status_code == 204
    new = {"name": "carla", "password": "another horse battery"}
    created = _post(browser, "/api/v1/new/user", new)
    assert created.status_code == 200
    assert "another horse battery" not in created.content.decode()
    assert _audit()[-1][3]["password"] == "***"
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


# aquarium:begin block example
def test_an_expensive_command_is_throttled_per_account(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    browser.sign_in()
    folder = str(paths.data)
    paths.data.mkdir(parents=True, exist_ok=True)
    answers = [_get(browser, "/api/v1/dir/file", path=folder).status_code for _ in range(61)]
    assert answers[:60] == [200] * 60
    assert answers[60] == 429
    throttled = _get(browser, "/api/v1/dir/file", path=folder)
    assert 0 < int(throttled.headers["Retry-After"]) <= 60


# aquarium:end block example


def test_during_a_restore_the_api_answers_503_as_json(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    browser.site.parts = replace(browser.site.parts, maintenance=lambda: True)
    response = _get(browser, "/api/v1/status")
    assert (response.status_code, response.headers["Retry-After"]) == (503, "5")
    assert _error(response)["exit_code"] == 7


def test_reading_calls_sync_no_file(web: WebFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """The calls the app makes most write no file: a key file written per call halved the
    throughput once."""
    browser = web()
    browser.sign_in()
    synced: list[int] = []
    monkeypatch.setattr(os, "fsync", synced.append)
    for path in ("/api/v1/status", "/api/v1/dir/job", "/api/v1/events", "/api/v1/set?key=ui.theme"):
        assert browser.client.get(path).status_code == 200, path
    assert synced == []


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


def test_a_long_command_answers_202_with_its_job(web: WebFactory) -> None:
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
    assert body["result"]["name"].endswith(BACKUP_ENDINGS)
    unchanged = browser.client.get(queued["Location"], HTTP_IF_NONE_MATCH=done["ETag"])
    assert unchanged.status_code == 304
    assert [(way, command) for _, way, command, _, _ in _audit()] == [("api", "backup")]


def test_a_job_still_shows_running_until_its_process_releases_its_lock(
    web: WebFactory, paths: AppPaths
) -> None:
    """BAK-04: callers polling a job never see `finished` while its process still holds the lock."""
    browser = web()
    browser.sign_in()
    location = _post(browser, "/api/v1/backup")["Location"]
    browser.wait()
    with locks.held(paths.locks / "job-1.lock") as held:
        assert held
        still = _get(browser, location).json()
        assert (still["job"]["state"], still["result"], still["error"]) == ("running", None, None)
        assert (still["job"]["ended"], still["job"]["exit_code"]) == (None, None)
    done = _get(browser, location).json()
    assert done["job"]["state"] == "finished"
    assert done["result"]["name"].endswith(BACKUP_ENDINGS)


def test_an_account_continues_only_its_own_jobs_of_commands_it_may_run(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    exported = _post(browser, "/api/v1/export/user").json()["job"]
    browser.wait()
    browser.sign_in("ben")
    assert _post(browser, "/api/v1/export/user").status_code == 403
    for command in ("retry/job", "cont/job"):
        refused = _post(browser, f"/api/v1/{command}", {"job": exported})
        assert (refused.status_code, _error(refused)["exit_code"]) == (403, 5)
    assert _get(browser, f"/api/v1/jobs/{exported}").json()["job"]["state"] == "finished"
    browser.sign_in()
    assert _post(browser, "/api/v1/cont/job", {"job": exported}).status_code == 202
    # The job keeps its account; the audit log names who continued it.
    assert ("anna", "api", "cont_job") in {(a, w, c) for a, w, c, _, _ in _audit()}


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
    assert "Your role does not allow" in _error(refused)["message"]
    folder = paths.data / "files" / "photos"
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
    change = {"name": "sums"}
    assert _post(browser, "/api/v1/hold/schedule", change).status_code == 428
    done = _post(browser, "/api/v1/hold/schedule", change, if_match=version)
    assert (done.status_code, done.json()["schedule"]["held"]) == (200, True)
    assert _post(browser, "/api/v1/hold/schedule", change, if_match=version).status_code == 412
    browser.sign_in("anna")  # an administrator changes every schedule
    again = _post(browser, "/api/v1/unhold/schedule", change, if_match=done.headers["ETag"])
    assert (again.status_code, again.json()["schedule"]["held"]) == (200, False)
    assert _audit()[-1][:3] == ("anna", "api", "unhold_schedule")
    moved = {"name": "sums", "when": "@hourly"}
    edited = _post(browser, "/api/v1/edit/schedule", moved, if_match=again.headers["ETag"])
    assert edited.status_code == 200
    assert _audit()[-1][:3] == ("anna", "api", "edit_schedule")


def test_an_exclusion_keeps_its_account_and_its_pattern_lands_in_the_audit_log(
    web: WebFactory,
) -> None:
    """DAT-03, LOG-14: the user is kept by its name; `del` asks first, as in the CLI."""
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    made = _post(browser, "/api/v1/new/exclusion", {"name": "raw", "pattern": "*.raw"})
    assert made.status_code == 200, made.content
    assert made.json()["exclusion"]["owner"] == "ben"
    listed = _get(browser, "/api/v1/dir/exclusion").json()
    assert [e["name"] for e in listed["exclusions"]] == ["raw"]
    unconfirmed = _delete(browser, "/api/v1/del/exclusion", name="raw")
    assert (unconfirmed.status_code, _error(unconfirmed)["argument"]) == (400, "confirm")
    deleted = _delete(browser, "/api/v1/del/exclusion", name="raw", confirm="true")
    assert deleted.status_code == 200, deleted.content
    browser.sign_in("anna")
    (entry,) = _get(browser, "/api/v1/dir/audit", command="del_exclusion").json()["entries"]
    assert (entry["actor"], entry["changes"]) == (
        "ben",
        [{"subject": "exclusion raw pattern", "before": "*.raw", "after": None}],
    )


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


def test_a_jobs_output_is_kept_and_read_only_by_its_account_and_administrators(
    web: WebFactory,
) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    job = _post(browser, "/api/v1/export/job").json()["job"]
    queue = browser.site.app.queue
    assert queue is not None
    # The job process logs at info, as under `serve`; its log lines are its output.
    assert queue.executor(logging.INFO).run_one(job, lambda: False, tick=0.02)
    output = _get(browser, f"/api/v1/jobs/{job}/output")
    body = output.json()
    assert set(body) == {"schema_version", "lines", "last", "dropped", "removed"}
    assert any("event=list_exported" in line["text"] for line in body["lines"])
    assert {line["stream"] for line in body["lines"]} == {"stderr"}
    assert body["last"] == body["lines"][-1]["id"]
    after = _get(browser, f"/api/v1/jobs/{job}/output", after=body["last"])
    assert after.json()["lines"] == []
    unchanged = browser.client.get(
        f"/api/v1/jobs/{job}/output?after={body['last']}", HTTP_IF_NONE_MATCH=after["ETag"]
    )
    assert unchanged.status_code == 304
    typed = _get(browser, "/api/v1/type/job", job=job, output="true").json()
    assert typed["output"]["lines"] == body["lines"]
    browser.sign_in("ben")
    # Ben sees the job, as in `dir job`, but not what its process wrote.
    assert _get(browser, f"/api/v1/jobs/{job}").status_code == 200
    for refused in (
        _get(browser, f"/api/v1/jobs/{job}/output"),
        _get(browser, "/api/v1/type/job", job=job, output="true"),
    ):
        assert (refused.status_code, _error(refused)["exit_code"]) == (403, 5)
    missing = _get(browser, "/api/v1/jobs/99/output")
    assert missing.status_code == 404


def test_the_last_day_is_polled_minute_by_minute(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")  # every account sees it, as `status`
    assert _get(browser, "/api/v1/activity").json() == {
        "schema_version": 1,
        "samples": [],
        "last": None,
    }
    browser.site.parts.record_activity()
    first = _get(browser, "/api/v1/activity").json()
    (sample,) = first["samples"]
    assert sample["at"] == first["last"]
    assert sample["jobs_running"] == 0
    newer = _get(browser, "/api/v1/activity", after=first["last"])
    assert newer.json() == {"schema_version": 1, "samples": [], "last": first["last"]}
    for wrong in ("yesterday", "2026-10-29T12:00:00"):  # a time without its zone is unclear
        refused = _get(browser, "/api/v1/activity", after=wrong)
        assert (refused.status_code, _error(refused)["argument"]) == (400, "after")
    status = _get(browser, "/api/v1/status").json()["last_day"]
    assert status["minutes"] == 1
    assert len(status["jobs"]) == 24


def test_a_backup_is_made_verified_and_restored_after_the_confirmation(
    web: WebFactory,
) -> None:
    """The backups page of the app does this through the API (BAK-01, BAK-04)."""
    browser = web()
    browser.sign_in()
    assert _post(browser, "/api/v1/backup").status_code == 202
    browser.wait()
    listed = _get(browser, "/api/v1/dir/backup").json()
    (backup,) = listed["backups"]
    assert listed["folder"]
    account_model().objects.create_user("later", password=PASSWORD)  # not in the backup
    checked = _post(browser, "/api/v1/verify", {"name": backup["name"]})
    browser.wait()
    assert _get(browser, checked["Location"]).json()["job"]["state"] == "finished"
    preview = _post(browser, "/api/v1/restore", {"name": backup["name"], "dry_run": True})
    assert preview.status_code == 200
    unconfirmed = _post(browser, "/api/v1/restore", {"name": backup["name"]})
    assert unconfirmed.status_code in {400, 403}
    assert _confirm(browser).status_code == 204
    restored = _post(browser, "/api/v1/restore", {"name": backup["name"], "confirm": True})
    assert restored.status_code == 202
    browser.wait()
    # The connection of this thread stays open; its next use opens the restored file (DAT-14).
    assert not account_model().objects.filter(username="later").exists()
    ended = _get(browser, restored["Location"]).json()
    assert ended["job"]["state"] == "finished"
    # BAK-08: the checks ran once switched and found /data as the restored data records it.
    checks = ended["result"]["checks"]
    differ = ("error_id", "missing", "changed", "unrecorded")
    assert [c for c in checks if any(c[key] for key in differ)] == []
    # aquarium:begin block example
    assert [c["check"] for c in checks] == ["example"]
    # aquarium:end block example


def test_the_audit_log_names_the_value_before_and_after_for_administrators(
    web: WebFactory,
) -> None:
    """LOG-14: `set` through the API lands with its change; `dir audit` reads it back."""
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    version = _get(browser, "/api/v1/set", key="log.level").headers["ETag"]
    change = {"key": "log.level", "value": "debug"}
    assert _post(browser, "/api/v1/set", change, if_match=version).status_code == 200
    body = _get(browser, "/api/v1/dir/audit", command="set", limit=1).json()
    (entry,) = body["entries"]
    assert (entry["actor"], entry["way"], entry["command"], entry["exit_code"]) == (
        "anna",
        "api",
        "set",
        0,
    )
    assert entry["changes"] == [{"subject": "log.level", "before": "info", "after": "debug"}]
    assert _get(browser, "/api/v1/dir/audit", user="ben").json()["entries"] == []
    browser.sign_in("ben")
    assert _get(browser, "/api/v1/dir/audit").status_code == 403


def test_the_browsers_web_vitals_are_counted_for_the_metrics(web: WebFactory) -> None:
    """LOG-13: any account reports; `/metrics` and `dir metric` show them to administrators."""
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    meter = browser.site.parts.metrics
    meter.meter.take()
    vitals = [
        {"name": "LCP", "value": 1800, "rating": "good"},
        {"name": "CLS", "value": 0.25, "rating": "poor"},
    ]
    reported = _post(browser, "/api/v1/vitals", {"vitals": vitals})
    assert (reported.status_code, reported.content) == (204, b"")
    for wrong in (
        {"vitals": [{"name": "XYZ", "value": 1, "rating": "good"}]},
        {"vitals": [{"name": "LCP", "value": -1, "rating": "good"}]},
        {"vitals": [{"name": "LCP", "value": True, "rating": "good"}]},
        {"vitals": [{"name": "LCP", "value": 1, "rating": "fine"}]},
        {"vitals": [vitals[0]] * 21},
        {"vitals": vitals, "more": 1},
    ):
        refused = _post(browser, "/api/v1/vitals", wrong)
        assert refused.status_code == 400, wrong
    meter.flush()
    browser.sign_in()
    series = _get(browser, "/api/v1/dir/metric", name="web_vital").json()["series"]
    assert [(s["labels"], s["count"], s["total"]) for s in series] == [
        ({"name": "CLS", "rating": "poor"}, 1, 0.25),
        ({"name": "LCP", "rating": "good"}, 1, 1800.0),
    ]
    text = browser.client.get("/metrics").content.decode()
    prefix = re.sub(r"[^a-zA-Z0-9_]", "_", browser.site.app.program.name)  # as /metrics names it
    assert f'{prefix}_web_vitals_total{{name="LCP",rating="good"}} 1' in text
    assert re.search(r'_web_vitals_value_total\{name="LCP",rating="good"\} 1\.800000', text)
    assert re.search(r'_web_vitals_value_max\{name="CLS",rating="poor"\} 0\.250000', text)


def test_errors_of_the_interface_go_to_the_log_with_an_error_id(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    """LOG-05, LOG-10: any account reports; each error is logged with an ID, without queries."""
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    error = {
        "kind": "rejection",
        "message": "TypeError: fetch(/api/v1/x?token=abc) failed",
        "stack": "TypeError: failed\n    at view (/static/build/vue/app.js:1:2)",
        "page": "/app/jobs?state=failed",
    }
    reported = _post(browser, "/api/v1/errors", {"errors": [error, {**error, "kind": "vue"}]})
    assert reported.status_code == 200
    body = reported.json()
    assert body["schema_version"] == 1
    records = [vars(record) for record in events.records if record.msg is Event.BROWSER_ERROR]
    assert [record["error_id"] for record in records] == body["error_ids"]
    assert all(re.fullmatch(r"E-[0-9A-F]{4}", error_id) for error_id in body["error_ids"])
    first = records[0]
    assert (first["kind"], first["user"], first["page"]) == ("rejection", "ben", "/app/jobs")
    assert first["error"] == "TypeError: fetch(/api/v1/x) failed"
    assert not any(word in str(record) for word in ("token", "state") for record in records)
    for wrong in ({"errors": [{**error, "kind": "warning"}]}, {"errors": [error] * 6}, {"more": 1}):
        refused = _post(browser, "/api/v1/errors", wrong)
        assert refused.status_code == 400, wrong


def test_every_account_reads_what_the_page_about_shows(web: WebFactory) -> None:
    """LIC-01, CLI-05, DAT-07: the program, Aquarium, Python, banner and shipped components."""
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")
    body = _get(browser, "/api/v1/about").json()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    targets = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    assert (body["schema_version"], body["name"], body["license"]) == (
        1,
        project["name"],
        project["license"],
    )
    assert body["aquarium"]["version"] == targets["standards"]["version"]
    assert body["aquarium"]["copyright"].startswith("Copyright (c) 2026 Andreas Manz")
    banner = (ROOT / "src/app/banner.txt").read_text(encoding="ascii")
    assert body["banner"] == banner.rstrip("\n")
    names = {item["name"] for item in body["components"]}
    assert {"Aquarium template", "django", "vue", "sqlite-multiwriter"} <= names
    # LIC-05: a compiled-in crate names its license texts, which the answer holds once.
    crate = next(item for item in body["components"] if item["ecosystem"] == "cargo")
    assert crate["texts"] and all(body["notice_texts"][key] for key in crate["texts"])
    assert len(set(body["notice_texts"].values())) == len(body["notice_texts"])
