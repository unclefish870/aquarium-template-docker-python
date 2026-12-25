"""The MCP tools from the catalog (MCP-01, MCP-02, MCP-03): which, for whom, with what schema."""

from pathlib import Path
from typing import Any

import pytest

from app.catalog.commands import COMMANDS
from app.catalog.model import Command, Kind
from app.entrypoints.mcp.tools import (
    PROFILES,
    YES,
    input_schema,
    is_tool,
    profile_requester,
    shape,
    tools,
)
from app.entrypoints.web.api_calls import CONFIRM, accepted, method, path
from app.entrypoints.web.openapi import document
from app.kernel.program import ProgramInfo
from app.platform.i18n import Translator, load_texts

ROOT = Path(__file__).resolve().parents[4]
_LANGUAGE = "en"
_LANGUAGE = "de"  # aquarium:language de
TEXTS = Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), _LANGUAGE)
BY_KEY = {command.key: command for command in COMMANDS}


def _names(profile: str, *, schedule_changes: bool = False) -> set[str]:
    listed = tools(COMMANDS, profile_requester(profile), TEXTS, schedule_changes=schedule_changes)
    return {tool.name for tool in listed}


def test_every_command_is_a_tool_or_has_a_reason_not_to_be_one() -> None:
    """Parity (MCP-01): no list of exceptions by hand, only the catalog's marks."""
    for command in COMMANDS:
        reasons = (
            command.session
            or command.reauthenticate
            or command.inside_only
            or any(a.kind in {Kind.SECRET, Kind.REST} for a in command.arguments)
        )
        assert is_tool(command) != reasons, command.key


@pytest.mark.parametrize(
    "key",
    [
        *("serve", "shell", "manage", "mcp", "edit_password", "new_user", "new_access"),
        *("dir_access", "approve_job", "reject_job"),
        # aquarium:begin block user-secrets
        *("dir_user-secret", "export_user-secret", "edit_user-secret", "del_user-secret"),
        # aquarium:end block user-secrets
    ],
)
def test_sessions_passwords_and_accesses_are_never_tools(key: str) -> None:
    assert not is_tool(BY_KEY[key])
    assert all(key not in _names(profile, schedule_changes=True) for profile in PROFILES)


def test_each_profile_sees_its_levels_and_never_more() -> None:
    read, operate, admin = (_names(profile) for profile in PROFILES)
    assert {"status", "dir_job", "type_job", "dir_schedule"} <= read
    assert not {"dir_event", "type_error", "backup", "dir_audit"} & read
    assert {"dir_event", "type_error", "stop_job", "cont_job"} <= operate
    assert not {"backup", "restore", "dir_audit", "dir_user"} & operate
    assert {"backup", "restore", "dir_audit", "dir_user", "dir_role"} <= admin
    assert read < operate < admin


def test_schedules_change_through_mcp_only_with_the_setting() -> None:
    changes = {"new_schedule", "edit_schedule", "hold_schedule", "unhold_schedule", "del_schedule"}
    assert {command.key for command in COMMANDS if command.changes_schedules} == changes
    assert not changes & _names("admin")
    assert _names("admin", schedule_changes=True) >= changes
    assert {"dir_schedule", "run_schedule"} <= _names("operate")


def test_the_requester_of_a_profile_is_the_terminal_with_its_role() -> None:
    read = profile_requester("read")
    assert (read.account, read.role, read.agent, read.admin) == (None, "read", True, False)
    assert not read.may("backup")
    admin = profile_requester("admin")
    assert (admin.role, admin.commands, admin.agent) == ("admin", None, True)
    with pytest.raises(ValueError, match="root"):
        profile_requester("root")


def _parameters(operation: dict[str, Any]) -> dict[str, Any]:
    """The arguments of an API operation as one object schema's properties."""
    if "requestBody" in operation:
        found: dict[str, Any] = operation["requestBody"]["content"]["application/json"]["schema"]
        return dict(found["properties"])
    return {
        p["name"]: {**p["schema"], "description": p["description"]}
        for p in operation["parameters"]
        if p["in"] == "query"  # `If-Match`: a local agent changes as the terminal does
    }


@pytest.mark.parametrize("command", [c for c in COMMANDS if is_tool(c)], ids=lambda c: c.key)
def test_a_tools_input_is_its_api_call(command: Command) -> None:
    """The same generator as the HTTP API (MCP-01): arguments, `dry_run`, `yes` for `confirm`."""
    spec = document(ProgramInfo("myprog", "1.2.3", "3.14", "aarch64"), COMMANDS, TEXTS)
    used = method(command)
    operation = spec["paths"][path(command)][used.lower()]
    expected = _parameters(operation)
    if CONFIRM in expected:
        expected[YES] = expected.pop(CONFIRM)
    given = input_schema(command, TEXTS)
    properties = given["properties"]
    assert set(properties) == set(expected), command.key
    for argument in accepted(command, used):
        assert properties[argument.parameter] == expected[argument.parameter], argument.name
    assert given["additionalProperties"] is False
    assert given.get("required", []) == [a.parameter for a in command.arguments if a.required]


def test_annotations_follow_the_catalog() -> None:
    hints = {
        key: shape(BY_KEY[key], TEXTS).annotations for key in ("status", "del_schedule", "set")
    }
    assert (hints["status"].read_only, hints["status"].destructive) == (True, False)
    assert (hints["del_schedule"].read_only, hints["del_schedule"].destructive) == (False, True)
    assert hints["del_schedule"].idempotent
    assert (hints["set"].read_only, hints["set"].idempotent) == (False, True)
    cont = shape(BY_KEY["cont_job"], TEXTS).annotations
    assert cont.open_world


def test_only_commands_that_change_data_are_idempotent() -> None:
    for command in COMMANDS:
        if command.idempotent:
            assert command.changes_data, command.key


def test_descriptions_are_english_and_tell_how_a_job_is_followed() -> None:
    backup = shape(BY_KEY["backup"], TEXTS)
    assert backup.description.startswith("Create a backup") or "backup" in backup.description
    assert "type_job" in backup.description
    assert backup.output_schema is None  # the answer is the job, or a dry run's preview
    status = shape(BY_KEY["status"], TEXTS)
    assert status.output_schema is not None
    assert status.output_schema["properties"]["schema_version"] == {"type": "integer"}
    restore = shape(BY_KEY["restore"], TEXTS)
    assert f"`{YES}`" in restore.description
    assert YES in restore.input_schema["properties"]
