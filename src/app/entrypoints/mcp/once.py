"""A tool call of MCP over the network that may change data runs once (DAT-11, MCP-05).

The steward sends a request to `/mcp` again, with the same request ID, when it brought no answer
(entrypoints/web/steward.py). A tool whose command changes or deletes data, or queues a job, runs
in one transaction with its answer (platform/once_run.py): a call that comes again gets the answer
it had, the attached export included, and runs no more. A call whose commit lost against another
writer leaves nothing and answers 503 (`stewarded.send_again`): the steward sends it again. A tool
that only reads runs as it comes.

The SDK builds the HTTP answer from the tool's answer and the JSON-RPC request alone, so the same
tool answer gives the same HTTP answer.
"""

import json
from collections.abc import Callable

from app.entrypoints.application import Application
from app.entrypoints.mcp.calls import Answer, Attachment
from app.entrypoints.web import stewarded
from app.kernel.exit_codes import ExitCode
from app.kernel.json_value import JsonValue
from app.platform import request_ids
from app.platform.files import parse_json
from app.platform.once_run import LostCommit, Shape, run_once

type Guard = Callable[[str, Callable[[], Answer]], Answer]
"""Runs one tool call, by the tool's name, the way it must run."""


def once_guard(app: Application) -> Guard:
    """The guard of the tool calls of MCP over the network.

    Args:
        app: The wired program: its catalog tells which tools change data.
    """
    changing = frozenset(
        command.key
        for command in app.commands
        if command.changes_data or command.deletes_data or command.queued
    )
    development = app.paths.development

    def guarded(tool: str, work: Callable[[], Answer]) -> Answer:
        if tool not in changing:
            return work()
        shape = Shape[Answer](
            answer_of=_stored,
            replayed=_answer_of,
            failed=lambda answer: answer.failed or answer.again,
            goes_out=lambda answer: not answer.again,
            what=f"mcp {tool}",
        )
        try:
            answer = run_once(stewarded.request_key(), work, shape, development=development)
        except LostCommit:
            stewarded.send_again()
            return Answer(None, (), error=True, exit_code=ExitCode.BLOCKED, again=True)
        if answer.again:
            stewarded.send_again()
        return answer

    return guarded


def _stored(answer: Answer) -> request_ids.Answer:
    """The tool's answer as it is kept: its fields as JSON, the exit code as the status."""
    attachment = answer.attachment
    body: dict[str, JsonValue] = {
        "structured": answer.structured,
        "texts": list(answer.texts),
        "error": answer.error,
        "exit_code": int(answer.exit_code),
        "attachment": None
        if attachment is None
        else {
            "name": attachment.name,
            "media_type": attachment.media_type,
            "text": attachment.text,
        },
    }
    content = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
    return request_ids.Answer(int(answer.exit_code), (), content)


def _answer_of(stored: request_ids.Answer) -> Answer:
    """The tool's answer as it was the first time."""
    body = parse_json(stored.body.decode())
    if not isinstance(body, dict):
        raise TypeError(f"exit code {stored.status}: the stored answer of a tool call is no object")
    structured = body.get("structured")
    texts = body.get("texts")
    attached = body.get("attachment")
    attachment = (
        Attachment(str(attached["name"]), str(attached["media_type"]), str(attached["text"]))
        if isinstance(attached, dict)
        else None
    )
    return Answer(
        structured if isinstance(structured, dict) else None,
        tuple(str(text) for text in texts) if isinstance(texts, list) else (),
        error=body.get("error") is True,
        exit_code=ExitCode(stored.status),
        attachment=attachment,
    )
