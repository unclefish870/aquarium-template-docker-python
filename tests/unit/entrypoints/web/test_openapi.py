"""The OpenAPI document from the catalog (UI-18)."""

from pathlib import Path
from typing import Any

import pytest

from app.catalog.commands import COMMANDS, DEL_USER, EDIT_PASSWORD, RESTORE, SET, STATUS
from app.catalog.model import Command
from app.entrypoints.web import openapi
from app.entrypoints.web.api_calls import api_commands, method, path
from app.entrypoints.web.openapi import EXTRA_PATHS, document
from app.kernel.program import ProgramInfo
from app.platform.i18n import Translator, load_texts

ROOT = Path(__file__).resolve().parents[4]
PROGRAM = ProgramInfo("myprog", "1.2.3", "3.14", "aarch64")


@pytest.fixture(scope="module")
def spec() -> dict[str, Any]:
    texts = load_texts(ROOT / "config" / "frontend" / "i18n")
    language = "en"
    language = "de"  # aquarium:language de
    return document(PROGRAM, COMMANDS, Translator(texts, language))


def _operation(spec: dict[str, Any], command: Command, used: str) -> dict[str, Any]:
    operation: dict[str, Any] = spec["paths"][path(command)][used.lower()]
    return operation


def test_every_endpoint_is_described_once(spec: dict[str, Any]) -> None:
    commands = {path(command) for command in api_commands(COMMANDS)}
    assert set(spec["paths"]) == commands | set(EXTRA_PATHS)
    assert not commands & set(EXTRA_PATHS)
    operations = [op["operationId"] for item in spec["paths"].values() for op in item.values()]
    assert len(operations) == len(set(operations))


@pytest.mark.parametrize("command", api_commands(COMMANDS), ids=lambda command: command.key)
def test_each_command_has_its_method_texts_and_result(
    spec: dict[str, Any], command: Command
) -> None:
    assert command.result is not None
    operation = _operation(spec, command, method(command))
    assert operation["operationId"] == command.key
    assert operation["summary"]
    responses = operation["responses"]
    if "200" in responses:
        schema = responses["200"]["content"]["application/json"]["schema"]
        assert schema == {"$ref": f"#/components/schemas/{command.result.__name__}"}
    assert ("200" in responses) == (not command.queued or command.dry_run)
    assert {"400", "401", "500"} <= set(responses)
    assert operation["x-aquarium"]["level"] == command.level.value
    assert operation["x-aquarium"]["queued"] is command.queued


def test_an_endpoint_that_is_no_command_never_takes_the_name_of_a_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Else its schema would silently replace the result's, as polling's once did `EventList`."""
    extra = openapi._extra_schemas()
    monkeypatch.setattr(openapi, "_extra_schemas", lambda: {**extra, "AuditList": {}})
    texts = load_texts(ROOT / "config" / "frontend" / "i18n")
    with pytest.raises(ValueError, match="reuses the name AuditList"):
        document(PROGRAM, COMMANDS, Translator(texts, "en"))


def test_a_long_running_command_answers_with_its_job(spec: dict[str, Any]) -> None:
    for command in (c for c in COMMANDS if c.queued):
        answer = _operation(spec, command, method(command))["responses"]["202"]
        schema = answer["content"]["application/json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/JobQueued"}
        assert "Location" in answer["headers"]
    job = spec["paths"]["/api/v1/jobs/{job}"]["get"]
    assert job["parameters"][0]["in"] == "path"
    status = spec["components"]["schemas"]["JobStatus"]
    assert status["required"] == ["schema_version", "job", "result", "error"]
    assert status["properties"]["job"]["properties"]["state"]["enum"][0] == "queued"


def test_the_texts_are_english_whatever_the_language_of_the_interface(
    spec: dict[str, Any],
) -> None:
    assert _operation(spec, STATUS, "GET")["summary"] == "show the state of the program"


def test_a_secret_is_write_only_and_only_in_a_body(spec: dict[str, Any]) -> None:
    body = _operation(spec, EDIT_PASSWORD, "POST")["requestBody"]
    password = body["content"]["application/json"]["schema"]["properties"]["password"]
    assert (password["format"], password["writeOnly"]) == ("password", True)
    for item in spec["paths"].values():
        for operation in item.values():
            assert all(p["name"] != "password" for p in operation.get("parameters", []))


def test_set_has_its_reading_form_and_needs_if_match(spec: dict[str, Any]) -> None:
    reading = _operation(spec, SET, "GET")
    assert reading["operationId"] == "set_read"
    assert [p["name"] for p in reading["parameters"]] == ["key", "user", "role"]
    change = _operation(spec, SET, "POST")
    assert {"412", "428"} <= set(change["responses"])
    assert any(p["name"] == "If-Match" for p in change["parameters"])
    assert "ETag" in change["responses"]["200"]["headers"]


def test_a_command_that_asks_first_takes_dry_run_and_confirm(spec: dict[str, Any]) -> None:
    body = _operation(spec, RESTORE, "POST")["requestBody"]["content"]["application/json"]
    assert {"dry_run", "confirm"} <= set(body["schema"]["properties"])
    names = [p["name"] for p in _operation(spec, DEL_USER, "DELETE")["parameters"]]
    assert names == ["name", "dry_run", "confirm"]


def test_lists_name_their_page_size(spec: dict[str, Any]) -> None:
    for command in api_commands(COMMANDS):
        if command.paged:
            parameters = {p["name"]: p for p in _operation(spec, command, "GET")["parameters"]}
            assert parameters["limit"]["schema"] == {
                "type": "integer",
                "minimum": 0,
                "maximum": 1000,
                "default": 100,
            }
            assert "after" in parameters


# aquarium:begin block external-access
def test_the_document_names_the_bearer_token_and_oauth_with_client_credentials(
    spec: dict[str, Any],
) -> None:
    schemes = spec["components"]["securitySchemes"]
    assert schemes["bearer"]["type"] == "http"
    assert schemes["bearer"]["scheme"] == "bearer"
    flows = schemes["oauth2"]["flows"]
    assert set(flows) == {"clientCredentials"}
    assert flows["clientCredentials"]["tokenUrl"] == "/o/token/"
    assert set(flows["clientCredentials"]["scopes"]) == {"read", "operate"}  # never admin
    assert "Authorization: Bearer" in spec["info"]["description"]


def test_the_authorization_code_of_mcp_is_a_scheme_no_operation_names(
    spec: dict[str, Any],
) -> None:
    """MCP-05, UI-18: its tokens count for `/mcp` only, so no operation of the API takes them."""
    code = spec["components"]["securitySchemes"]["mcp"]["flows"]["authorizationCode"]
    assert (code["authorizationUrl"], code["tokenUrl"], code["refreshUrl"]) == (
        "/o/authorize/",
        "/o/token/",
        "/o/token/",
    )
    assert set(code["scopes"]) == {"read", "operate"}
    named = {
        scheme
        for operations in spec["paths"].values()
        for operation in operations.values()
        for needed in operation.get("security", [])
        for scheme in needed
    }
    assert "oauth2" in named
    assert "mcp" not in named


def test_each_operation_says_whether_an_access_from_outside_may_call_it(
    spec: dict[str, Any],
) -> None:
    for address, item in spec["paths"].items():
        for operation in item.values():
            outside = operation["x-aquarium"]["outside"]
            alternatives = [set(found) for found in operation.get("security", [{"session"}])]
            assert ({"bearer"} in alternatives) is outside, address
            assert ({"oauth2"} in alternatives) is outside, address
            assert not outside or any("session" in found for found in alternatives), address


@pytest.mark.parametrize(
    ("address", "used", "outside"),
    [
        ("/api/v1/dir/job", "get", True),
        ("/api/v1/backup", "post", True),  # level admin: a custom role may grant it
        ("/api/v1/jobs/{job}", "get", True),
        ("/api/v1/downloads/{purpose}/{key}", "get", True),
        ("/api/openapi.json", "get", True),
        ("/api/v1/edit/password", "post", False),  # reauthenticate
        ("/api/v1/new/user", "post", False),  # managing users
        ("/api/v1/confirmation", "post", False),
        ("/api/v1/uploads", "post", False),
        ("/api/v1/events", "get", False),
        ("/api/v1/sign-in", "post", False),
    ],
)
def test_what_stays_closed_from_outside(
    spec: dict[str, Any], address: str, used: str, outside: bool
) -> None:
    assert spec["paths"][address][used]["x-aquarium"]["outside"] is outside


def test_a_401_tells_a_client_with_a_token_where_to_get_one(spec: dict[str, Any]) -> None:
    answer = _operation(spec, STATUS, "GET")["responses"]["401"]
    assert "bearer token" in answer["description"]
    assert {"X-Aquarium-Signed-Out", "WWW-Authenticate"} <= set(answer["headers"])


# aquarium:end block external-access
