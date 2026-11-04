"""The OpenAPI document from the catalog (UI-18)."""

from pathlib import Path
from typing import Any

import pytest

from app.catalog.commands import COMMANDS, DEL_USER, EDIT_PASSWORD, RESTORE, SET, STATUS
from app.catalog.model import Command
from app.entrypoints.web.api_calls import api_commands, method, path
from app.entrypoints.web.openapi import EXTRA_PATHS, document
from app.kernel.program import ProgramInfo
from app.platform.i18n import Translator, load_texts

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = ProgramInfo("myprog", "1.2.3", "3.14", "aarch64")


@pytest.fixture(scope="module")
def spec() -> dict[str, Any]:
    texts = load_texts(ROOT / "config" / "frontend" / "i18n")
    return document(PROGRAM, COMMANDS, Translator(texts, "de"))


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
