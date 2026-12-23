"""The MCP server through the wired program (MCP-01 to MCP-05, DAT-10, LOG-14).

A client of the official SDK talks to the server in this process, and once to `myprog mcp` as a
child over standard input and output, the way `docker exec -i` runs it.
"""

import asyncio
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime

# Any (QUA-02): the MCP server and JSON answers.
from typing import Any

import pytest
from mcp import Client, StdioServerParameters, types

from app.entrypoints.application import Application
from app.entrypoints.mcp.calls import Agent, Caller
from app.entrypoints.mcp.server import build
from app.entrypoints.mcp.tools import POLL_SECONDS, profile_requester
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import PATHS_VARIABLE, AppPaths, paths_variable
from app.platform.call_limit import CallLimit
from conftest import BACKUP_ENDINGS, Run
from web_client import program

type Cli = Callable[..., Run]
type Call = Callable[..., types.CallToolResult]


def _now() -> datetime:
    return datetime.now(UTC)


class Agents:
    """Servers of the wired program for an agent of one profile, in this process."""

    def __init__(self, app: Application) -> None:
        self.app = app
        self.now: Callable[[], datetime] = _now  # the clock the call limit counts minutes by
        self.schedule_changes = False
        self.jobs: list[int] = []

    def server(self, profile: str, app: Application | None = None) -> Any:
        app = app or self.app
        queue = app.queue
        assert queue is not None
        executor = queue.executor(None)

        def run_job(job: int) -> None:  # no `serve` here: the test's thread runs it, as the CLI
            self.jobs.append(job)
            executor.run_one(job, lambda: False, tick=0.02)

        caller = Caller(
            app,
            Agent(profile_requester(profile), profile),
            take=CallLimit(self.now).take,
            schedule_changes=lambda: self.schedule_changes,
            run_job=run_job,
        )
        return build(app, caller)

    def call(self, profile: str, app: Application | None = None) -> Call:
        server = self.server(profile, app)

        def call(tool: str, /, **arguments: object) -> types.CallToolResult:
            async def go() -> types.CallToolResult:
                async with Client(server) as client:
                    return await client.call_tool(tool, arguments)

            return asyncio.run(go())

        return call

    def listed(self, profile: str) -> tuple[set[str], str]:
        server = self.server(profile)

        async def go() -> tuple[set[str], str]:
            async with Client(server) as client:
                found = await client.list_tools()
                return {tool.name for tool in found.tools}, client.instructions or ""

        return asyncio.run(go())


@pytest.fixture
def agents(paths: AppPaths, cli: Cli) -> Iterator[Agents]:
    assert cli("status").code == ExitCode.SUCCESS  # the volumes are prepared
    yield Agents(program(paths, {}))


def _texts(result: types.CallToolResult) -> list[str]:
    return [block.text for block in result.content if isinstance(block, types.TextContent)]


def _resource(result: types.CallToolResult) -> types.TextResourceContents | None:
    found = [b.resource for b in result.content if isinstance(b, types.EmbeddedResource)]
    assert len(found) <= 1
    resource = found[0] if found else None
    assert resource is None or isinstance(resource, types.TextResourceContents)
    return resource


def test_each_profile_lists_its_tools_and_the_server_says_how_to_use_them(agents: Agents) -> None:
    read, instructions = agents.listed("read")
    operate, _ = agents.listed("operate")
    assert {"status", "dir_job", "type_job"} <= read
    assert not {"dir_event", "type_error", "backup", "edit_password", "new_access"} & read
    assert {"dir_event", "type_error"} <= operate
    assert "yes: true" in instructions
    assert f"every {POLL_SECONDS} seconds" in instructions


def test_a_tool_answers_its_json_result_as_structured_content(agents: Agents) -> None:
    result = agents.call("read")("status")
    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["schema_version"] == 1
    assert json.loads(_texts(result)[0]) == result.structured_content


def test_a_tool_above_the_profile_is_refused(agents: Agents) -> None:
    result = agents.call("read")("dir_event")
    assert result.is_error
    report = json.loads(_texts(result)[-1])["error"]
    assert report["exit_code"] == ExitCode.USAGE
    assert "dir event" in report["message"]


def test_a_wrong_argument_names_itself(agents: Agents) -> None:
    result = agents.call("read")("dir_job", limit="many")
    assert result.is_error
    assert json.loads(_texts(result)[-1])["error"]["argument"] == "limit"
    unknown = agents.call("read")("dir_job", confirm=True)
    assert json.loads(_texts(unknown)[-1])["error"]["argument"] == "confirm"


def test_a_change_is_audited_as_mcp_and_a_profile_below_admin_changes_no_setting(
    agents: Agents,
) -> None:
    operate = agents.call("operate")
    refused = operate("set", key="transfer.max_upload_gb", value="5")
    assert refused.is_error
    admin = agents.call("admin")
    changed = admin("set", key="transfer.max_upload_gb", value="5")
    assert not changed.is_error, _texts(changed)
    audit = admin("dir_audit", limit=5).structured_content
    assert audit is not None
    entries = [e for e in audit["entries"] if e["command"] == "set"]
    assert {(e["way"], e["actor"]) for e in entries} == {("mcp", None)}
    assert sorted(e["exit_code"] == ExitCode.SUCCESS for e in entries) == [False, True]


def test_an_agent_never_changes_a_setting_kept_for_people(agents: Agents, cli: Cli) -> None:
    """MCP-02, MCP-05, SEC-07: neither the schedules, which MCP clients may come nor which proxies
    may name a client."""
    admin = agents.call("admin")
    for key, value in (
        ("web.trusted_proxies", "192.168.1.0/24"),
        ("mcp.schedule_changes", "true"),
        ("mcp.open_registration", "true"),
        ("mcp.client_ids", "https://client.example/meta.json"),
    ):
        refused = admin("set", key=key, value=value)
        assert refused.is_error
        assert key in _texts(refused)[0]
    shown = admin("set", key="mcp.schedule_changes")
    assert not shown.is_error  # reading it is fine
    assert cli("set", "mcp.schedule_changes", "true").code == ExitCode.SUCCESS
    exported = admin("export_setting", name="with-agents.json")
    assert not exported.is_error
    document = _resource(exported)
    assert document is not None
    assert document.mime_type == "application/json"
    assert '"mcp.schedule_changes"' in document.text
    assert cli("set", "mcp.schedule_changes", "false").code == ExitCode.SUCCESS
    imported = admin("import_setting", name="with-agents.json", yes=True)
    assert imported.structured_content is not None
    skipped = imported.structured_content["skipped"]
    # the four settings kept for people, each with its stored value
    assert [s["reason"] for s in skipped] == ["setting_not_for_agents"] * 4
    assert "false" in cli("set", "mcp.schedule_changes").stdout


def test_a_command_that_asks_first_shows_its_preview_until_yes(agents: Agents, cli: Cli) -> None:
    admin = agents.call("admin")
    assert not admin("export_setting", name="settings.json").is_error
    assert cli("set", "transfer.max_upload_gb", "7").code == ExitCode.SUCCESS
    preview = admin("import_setting", name="settings.json")
    assert not preview.is_error
    assert preview.structured_content is not None
    assert preview.structured_content["changed"] is False
    assert "yes: true" in _texts(preview)[-1]
    assert "7" in cli("set", "transfer.max_upload_gb").stdout
    done = admin("import_setting", name="settings.json", yes=True)
    assert done.structured_content is not None
    assert done.structured_content["changed"] is True
    assert "10" in cli("set", "transfer.max_upload_gb").stdout


def test_schedules_change_only_with_the_setting(agents: Agents) -> None:
    admin = agents.call("admin")
    line = {"name": "night", "when": "@daily", "command": "backup"}
    refused = admin("new_schedule", **line)
    assert refused.is_error
    assert "mcp.schedule_changes" in _texts(refused)[0]
    agents.schedule_changes = True
    preview = admin("new_schedule", **line)  # its command deletes old backups: it asks first
    assert not preview.is_error, _texts(preview)
    assert "yes: true" in _texts(preview)[-1]
    made = admin("new_schedule", **line, yes=True)
    assert not made.is_error, _texts(made)
    listed = agents.call("read")("dir_schedule").structured_content
    assert listed is not None
    assert "night" in {s["name"] for s in listed["schedules"]}


def _ended(call: Call, job: int) -> dict[str, Any]:
    deadline = time.monotonic() + 30
    while True:
        details = call("type_job", job=job)
        assert details.structured_content is not None
        if details.structured_content["job"]["ended"] is not None:
            return {"details": details.structured_content, "answer": details}
        assert time.monotonic() < deadline
        time.sleep(0.05)


def test_a_long_command_answers_its_job_and_type_job_its_result(agents: Agents) -> None:
    admin = agents.call("admin")
    queued = admin("backup")
    assert not queued.is_error, _texts(queued)
    assert queued.structured_content is not None
    job = queued.structured_content["job"]
    assert queued.structured_content["poll_seconds"] == POLL_SECONDS
    assert f"type_job {job}" in _texts(queued)[-1]
    assert agents.jobs == [job]
    ended = _ended(admin, job)
    assert ended["details"]["job"]["state"] == "finished"
    result = ended["details"]["result"]
    assert result["schema_version"] == 1
    assert result["name"].endswith(BACKUP_ENDINGS)


# aquarium:begin block example
def test_an_agent_learns_that_a_person_has_to_approve_its_job(
    agents: Agents, paths: AppPaths
) -> None:
    """DAT-10: the agent starts the work and sees the question, but no tool answers it."""
    (paths.data / "files").mkdir(parents=True, exist_ok=True)
    file = paths.data / "files" / "report.pdf"
    file.write_bytes(b"report")
    operate = agents.call("operate")
    queued = operate("archive_file", path=str(file))
    assert not queued.is_error, _texts(queued)
    assert queued.structured_content is not None
    job = queued.structured_content["job"]
    deadline = time.monotonic() + 30
    while True:
        answer = operate("type_job", job=job)
        assert answer.structured_content is not None
        if (asked := answer.structured_content["job"]["approval"]) is not None:
            break
        assert time.monotonic() < deadline
        time.sleep(0.05)
    assert (asked["question"], asked["params"]) == ("archive_file", {"file": "report.pdf"})
    assert "you cannot give it" in _texts(answer)[-1]
    refused = agents.call("admin")("approve_job", job=job, request=asked["id"], input="report.pdf")
    assert refused.is_error
    assert file.exists()


# aquarium:end block example
def test_an_export_comes_with_its_ended_job_once(agents: Agents) -> None:
    read = agents.call("read")
    queued = read("export_job")
    assert queued.structured_content is not None
    job = queued.structured_content["job"]
    ended = _ended(read, job)
    csv = _resource(ended["answer"])
    assert csv is not None
    assert csv.mime_type == "text/csv"
    assert csv.text.splitlines()[0].startswith("id")
    again = read("type_job", job=job)
    assert _resource(again) is None
    assert "export again" in _texts(again)[-1]


def test_an_expensive_command_is_throttled_for_the_agent(agents: Agents) -> None:
    commands = tuple(
        replace(c, calls_per_minute=1) if c.key == "status" else c for c in agents.app.commands
    )
    moment = _now()
    agents.now = lambda: moment  # both calls in one minute, even when the clock turns one
    call = agents.call("read", replace(agents.app, commands=commands))
    assert not call("status").is_error
    throttled = call("status")
    assert throttled.is_error
    assert json.loads(_texts(throttled)[-1])["error"]["exit_code"] == ExitCode.BLOCKED


@pytest.mark.heavy
def test_myprog_mcp_serves_a_client_over_standard_input_and_output(paths: AppPaths) -> None:
    """`docker exec -i <container> myprog mcp --profile operate`, with this test's volumes.

    Both commands run in processes of their own, as in the container, and the client in a thread
    of its own: a heavy test shares its worker with the browser tests, whose Playwright keeps an
    event loop running in this thread, where neither Django nor `asyncio.run` would work.
    """
    start = (
        "import os, sys; from app.bootstrap import Bootstrap; "
        "from app.bootstrap import paths_from; from app.entrypoints.cli.run import main; "
        "sys.exit(main(sys.argv[1:], Bootstrap(paths_from(os.environ))))"
    )
    environ = {**os.environ, PATHS_VARIABLE: paths_variable(paths)}
    prepared = subprocess.run(  # noqa: S603 - the test's own interpreter and code
        [sys.executable, "-c", start, "status"], env=environ, capture_output=True, check=False
    )
    assert prepared.returncode == ExitCode.SUCCESS, prepared.stderr
    server = StdioServerParameters(
        command=sys.executable, args=["-c", start, "mcp", "--profile", "operate"], env=environ
    )

    async def go() -> tuple[set[str], types.CallToolResult]:
        async with Client(server) as client:
            listed = await client.list_tools()
            status = await client.call_tool("status", {})
            return {tool.name for tool in listed.tools}, status

    with ThreadPoolExecutor(1) as thread:
        names, status = thread.submit(asyncio.run, go()).result()
    assert {"status", "dir_event", "type_error"} <= names
    assert "backup" not in names
    assert not status.is_error
    assert status.structured_content is not None


def test_after_a_restore_the_same_server_reads_the_restored_data(agents: Agents, cli: Cli) -> None:
    """The server lives on across a restore (DAT-10): each call opens the replaced files anew."""
    admin = agents.call("admin")
    assert cli("set", "transfer.max_upload_gb", "3").code == ExitCode.SUCCESS
    backup = _ended(admin, admin("backup").structured_content["job"])
    name = backup["details"]["result"]["name"]
    assert cli("set", "transfer.max_upload_gb", "4").code == ExitCode.SUCCESS
    restore = admin("restore", name=name, yes=True)
    assert not restore.is_error, _texts(restore)
    restored = _ended(admin, restore.structured_content["job"])
    assert restored["details"]["job"]["state"] == "finished", restored["details"]
    shown = admin("set", key="transfer.max_upload_gb").structured_content
    assert shown is not None
    assert shown["entries"][0]["value"] == "3"
    assert not admin("dir_backup").is_error
