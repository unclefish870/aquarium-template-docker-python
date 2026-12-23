"""How an MCP tool call runs (MCP-01): checked like an API call, run like a CLI call.

The arguments pass the same checks as an API request (api_calls.py); the use case runs through
`perform`, so a changing call is in the audit log with the way `mcp` (LOG-14). A command that asks
first runs as a dry run until the agent repeats it with `yes` (CLI-07). A queued command becomes a
job, and the answer is its number at once; `type_job` tells its state and, once it ended, its
result (DAT-10). An exported file comes back in the result, as long as it is small enough.

This module knows neither the MCP SDK nor Django; server.py runs it in a thread of its own.
"""

import io
import json
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import BinaryIO

from app.catalog.model import Command, ErrorOutput, ErrorReport
from app.catalog.schema import from_json, to_json
from app.entrypoints.application import Application, call_command, perform
from app.entrypoints.mcp.tools import (
    EXPORT_MAX_BYTES,
    POLL_SECONDS,
    SCHEDULE_CHANGES,
    YES,
    is_tool,
)
from app.entrypoints.web.api_calls import (
    CONFIRM,
    DRY_RUN,
    RequestError,
    exit_code_of,
    parse_call,
    status_of,
)
from app.kernel.errors import AppError, NotFoundError, new_error_id
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode, ExitStatus
from app.kernel.json_value import JsonValue
from app.kernel.requester import Requester
from app.modules.jobs import CONTINUING, JobDetails
from app.modules.system import PreferencesExport, SettingsExport
from app.modules.transfer import ExportReport
from app.platform.audit import Way
from app.platform.database import DatabaseBusyError
from app.platform.i18n import Translator
from app.platform.log import MASK, as_fields
from app.platform.secrets import secrets_of_call

logger = logging.getLogger(__name__)

# The version of the answer of a queued command, the job, as the API's `202` gives it.
QUEUED_SCHEMA_VERSION = 1
# Copies an exported file to the target: `hand_over` removes it after, `copy` keeps it.
type Deliver = Callable[[object, BinaryIO], None]
_MEDIA_TYPES = {".csv": "text/csv", ".json": "application/json"}


@dataclass(frozen=True, slots=True)
class Attachment:
    """An exported file the answer carries (MCP: an embedded resource).

    Attributes:
        name: Its file name.
        media_type: `text/csv` or `application/json`.
        text: Its content.
    """

    name: str
    media_type: str
    text: str


@dataclass(frozen=True, slots=True)
class Answer:
    """What a tool call answers.

    Attributes:
        structured: The `--json` result, or the job of a queued command; `None` for an error.
        texts: The text blocks: the result as JSON text first, then notes for the agent.
        error: The call failed; the texts hold the message (`is_error` in MCP).
        exit_code: The exit code, for the log (MCP-04).
        attachment: An exported file.
        failed: The call failed on the program's side, as an API call answers 500 or more: over
            the network nothing of it stays and the answer is not kept for a call sent again
            (entrypoints/mcp/once.py).
        again: The call lost against other writers: over the network the steward sends it again.
    """

    structured: dict[str, JsonValue] | None
    texts: tuple[str, ...]
    error: bool = False
    exit_code: ExitCode = ExitCode.SUCCESS
    attachment: Attachment | None = None
    failed: bool = False
    again: bool = False


@dataclass(frozen=True, slots=True)
class Agent:
    """Who a server's calls run for, and how they are counted.

    Attributes:
        requester: The terminal with the profile's role locally (MCP-02).
        profile: The profile, for the log; `None` over the network.
        counters: The names the calls of an expensive command count under (`calls_per_minute`):
            `mcp` locally; the account and the access over the network.
    """

    requester: Requester
    profile: str | None
    counters: tuple[str, ...] = ("mcp",)


@dataclass(frozen=True, slots=True)
class Caller:
    """Runs the tool calls of one server.

    Attributes:
        app: The wired program.
        agent: Who the calls run for.
        take: Counts one call of an expensive command and tells the seconds to wait, if too many:
            `CallLimit.take`.
        schedule_changes: `mcp.schedule_changes` now, read at each call.
        run_job: Starts a queued job when no `serve` runs to take it.
    """

    app: Application
    agent: Agent
    take: Callable[[str, str, int], int] = field(hash=False)
    schedule_changes: Callable[[], bool] = field(hash=False)
    run_job: Callable[[int], None] = field(hash=False)

    def __call__(self, name: str, values: Mapping[str, object]) -> Answer:
        """Runs one tool call; never raises.

        Args:
            name: The tool, a command key.
            values: Its arguments as the agent sent them.
        """
        with secrets_of_call():
            return self._answered(name, values)

    def _answered(self, name: str, values: Mapping[str, object]) -> Answer:
        started = time.monotonic()
        try:
            command = self._tool(name)
            answer = self._answer(command, dict(values))
        except RequestError as refused:
            answer = self._refused(refused)
        except AppError as error:
            answer = self._failed(error)
        except Exception:  # every error becomes an answer, as in the CLI (ARC-10)
            answer = self._unexpected()
        masked = {
            a.parameter for c in self.app.commands if c.key == name for a in c.arguments if a.masked
        }  # also of a command that is no tool: the agent sent it all the same
        arguments = {
            f"arg_{key}": MASK if key in masked else value for key, value in values.items()
        }
        logger.info(
            Event.MCP_CALL,
            extra={
                "tool": name,
                "profile": self.agent.profile or "",
                "user": self.agent.requester.account or "",
                "access": self.agent.requester.access or "",
                "exit_code": int(answer.exit_code),
                "ms": round((time.monotonic() - started) * 1000),
                **as_fields(arguments),
            },
        )
        return answer

    @property
    def translator(self) -> Translator:
        """Texts in the program's language, as the terminal shows them."""
        return self.app.translator

    def _tool(self, name: str) -> Command:
        """The command of a tool the agent may call now.

        Raises:
            RequestError: There is no such tool, its command is not granted, or it changes
                schedules while `mcp.schedule_changes` is off.
        """
        command = next((c for c in self.app.commands if c.key == name and is_tool(c)), None)
        if command is None:
            raise RequestError(HTTPStatus.NOT_FOUND, "mcp_tool_unknown", tool=name)
        if not self.agent.requester.may(command.key):
            raise RequestError(HTTPStatus.FORBIDDEN, "command_not_granted", command=command.name)
        if command.key in SCHEDULE_CHANGES and not self.schedule_changes():
            raise RequestError(HTTPStatus.FORBIDDEN, "schedule_changes_off")
        return command

    def _answer(self, command: Command, values: dict[str, object]) -> Answer:
        if CONFIRM in values:  # the API's name; an agent says `yes`
            raise RequestError(
                HTTPStatus.BAD_REQUEST, "api_argument_unknown", CONFIRM, name=CONFIRM
            )
        if YES in values:
            values[CONFIRM] = values.pop(YES)
        preview = False
        try:
            call = parse_call(command, "POST", values)
        except RequestError as refused:
            if refused.message_key != "api_confirmation_needed":
                raise _as_yes(refused) from None
            call = parse_call(command, "POST", {**values, DRY_RUN: True})
            preview = True
        self._throttle(command)
        arguments = dict(call.arguments)
        if command.requester:
            arguments["requester"] = self.agent.requester
        queue = self.app.queue
        if command.queued and not call.dry_run and queue is not None and queue.usable(command):
            return self._submit(command, arguments)
        requester = self.agent.requester
        outcome = call_command(
            self.app,
            command.key,
            kwargs=arguments,
            way=Way.MCP,
            actor=requester.account,
            access=requester.access,
        )
        return self._result(command, outcome, preview=preview)

    def _throttle(self, command: Command) -> None:
        """Counts a call of an expensive command; refuses it when there were too many (UI-18)."""
        if command.calls_per_minute is None:
            return
        wait = max(
            self.take(counter, command.key, command.calls_per_minute)
            for counter in self.agent.counters
        )
        if wait:
            raise RequestError(HTTPStatus.TOO_MANY_REQUESTS, "api_throttled", seconds=wait)

    def _submit(self, command: Command, arguments: Mapping[str, object]) -> Answer:
        """Queues the command and answers its job at once (DAT-10)."""
        queue = self.app.queue
        assert queue is not None  # noqa: S101 - checked by the caller
        requester = self.agent.requester

        def submit() -> int:
            return queue.submit(command, arguments, requester=requester, way=Way.MCP)

        if command.key in CONTINUING:  # the job keeps its account; the audit names who continued
            job = perform(
                self.app,
                command,
                submit,
                way=Way.MCP,
                actor=requester.account,
                arguments=arguments,
                access=requester.access,
            )
        else:
            job = submit()
        if not queue.worker_runs():
            self.run_job(job)
        structured: dict[str, JsonValue] = {
            "schema_version": QUEUED_SCHEMA_VERSION,
            "job": job,
            "poll_seconds": POLL_SECONDS,
        }
        note = self.translator.text("mcp.queued", job=job, seconds=POLL_SECONDS)
        return Answer(structured, (_json_text(structured), note))

    def _result(self, command: Command, outcome: object, *, preview: bool) -> Answer:
        structured = to_json(outcome, command.schema_version)
        code = outcome.exit_status() if isinstance(outcome, ExitStatus) else ExitCode.SUCCESS
        notes: list[str] = []
        if preview:
            notes.append(self.translator.text("mcp.preview"))
        attachment, note = self._attachment(command, outcome)
        if note:
            notes.append(note)
        if isinstance(outcome, JobDetails) and outcome.job.approval is not None:
            notes.append(self.translator.text("mcp.job_waiting"))
        elif isinstance(outcome, JobDetails) and outcome.job.ended is None:
            notes.append(
                self.translator.text("mcp.job_running", job=outcome.job.id, seconds=POLL_SECONDS)
            )
        return Answer(
            structured, (_json_text(structured), *notes), exit_code=code, attachment=attachment
        )

    def _attachment(self, command: Command, outcome: object) -> tuple[Attachment | None, str]:
        """The exported file a result names, handed over: of an export, or of its ended job.

        Returns:
            The file, if there is one to hand over, and a note for the agent when it is too large.
        """
        if isinstance(outcome, JobDetails):
            exported = self._exported_by(outcome)
            if exported is None:
                return None, ""
            command, outcome = exported
        name, size = _file_of(outcome)
        deliver = self._deliverer(command)
        if name is None or deliver is None:
            return None, ""
        if size > EXPORT_MAX_BYTES:
            text = self.translator.text(
                "mcp.export_too_large", size=size, maximum=EXPORT_MAX_BYTES, file=name
            )
            return None, text
        buffer = io.BytesIO()
        try:
            deliver(outcome, buffer)
        except NotFoundError:  # handed over before, or removed after `KEEP_MINUTES`
            return None, self.translator.text("mcp.export_gone", file=name)
        content = buffer.getvalue()
        if not content:
            return None, ""
        media = _MEDIA_TYPES.get(name[name.rfind(".") :], "text/plain")
        return Attachment(name, media, content.decode("utf-8-sig")), ""

    def _deliverer(self, command: Command) -> Deliver | None:
        """How an export hands its file over: `hand_over` removes it after, `copy` keeps it.

        `hand_over` takes the file of the agent's account: the terminal's locally, the access's
        user's over the network.
        """
        action = self.app.actions[command.key]
        hand_over: Callable[..., None] | None = getattr(action, "hand_over", None)
        if hand_over is not None:
            owner = self.agent.requester.account
            return lambda report, target: hand_over(report, target, owner=owner)
        deliver: Deliver | None = getattr(action, "copy", None)
        return deliver

    def _exported_by(self, details: JobDetails) -> tuple[Command, object] | None:
        """The export command and its report, of a job of this agent that ended with one."""
        found = next((c for c in self.app.commands if c.key == details.job.command), None)
        if found is None or found.exports is None or found.result is None:
            return None
        if details.result is None or details.job.actor != self.agent.requester.account:
            return None
        return found, from_json(found.result, details.result)

    def _refused(self, refused: RequestError) -> Answer:
        """A call refused before its use case ran; logged as a rejected input (LOG-04)."""
        argument = refused.argument
        logger.info(
            Event.COMMAND_REJECTED, extra={"error": refused.message_key, "argument": argument or ""}
        )
        text = self.translator.text(f"error.{refused.message_key}", **refused.params)
        return self._error(text, exit_code_of(refused.status), None, argument)

    def _failed(self, error: AppError) -> Answer:
        """A known error of the use case (ARC-10): a rejected input, or one with an error ID."""
        t = self.translator
        fields = {"error": error.message_key, **as_fields(error.params)}
        text = t.text(f"error.{error.message_key}", **error.params)
        failed = status_of(error) >= HTTPStatus.INTERNAL_SERVER_ERROR
        again = isinstance(error, DatabaseBusyError)
        if error.caused_by_input:
            logger.info(Event.COMMAND_REJECTED, extra=fields)
            return self._error(text, error.exit_code, None, None, failed=failed, again=again)
        error_id = new_error_id()
        logger.error(Event.COMMAND_FAILED, exc_info=error, extra={**fields, "error_id": error_id})
        return self._error(text, error.exit_code, error_id, None, failed=failed, again=again)

    def _unexpected(self) -> Answer:
        error_id = new_error_id()
        logger.critical(Event.UNEXPECTED_ERROR, exc_info=True, extra={"error_id": error_id})
        text = self.translator.text("error.unexpected", log_hint="").strip()
        return self._error(text, ExitCode.UNEXPECTED, error_id, None, failed=True)

    def _error(  # noqa: PLR0913 - the report's fields and how the call failed
        self,
        text: str,
        code: ExitCode,
        error_id: str | None,
        argument: str | None,
        *,
        failed: bool = False,
        again: bool = False,
    ) -> Answer:
        """The answer of an error: the message, and the report as `--json` gives it (CLI-06)."""
        report = to_json(ErrorOutput(ErrorReport(text, int(code), error_id, argument)), 1)
        texts = [text]
        if error_id is not None:
            texts.append(self.translator.text("mcp.error_details", error_id=error_id))
        texts.append(_json_text(report))
        return Answer(None, tuple(texts), error=True, exit_code=code, failed=failed, again=again)


def _as_yes(refused: RequestError) -> RequestError:
    """A refusal of the API's `confirm` as one of `yes`, the name the agent used."""
    if refused.argument != CONFIRM:
        return refused
    params = {name: YES if value == CONFIRM else value for name, value in refused.params.items()}
    return RequestError(refused.status, refused.message_key, YES, **params)


def _file_of(report: object) -> tuple[str | None, int]:
    """The file an export wrote, and its size if known (0 otherwise); `None` without one."""
    if isinstance(report, ExportReport):
        return report.file, report.size
    if isinstance(report, PreferencesExport):
        return report.file, 0
    if isinstance(report, SettingsExport) and report.written:
        return report.name, 0
    return None, 0


def _json_text(value: dict[str, JsonValue]) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
