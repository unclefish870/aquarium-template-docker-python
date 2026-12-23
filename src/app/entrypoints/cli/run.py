"""Runs one command line: parse, confirm, call, write the result, map errors (CLI-03 to CLI-07).

The shell runs each of its lines through `execute` as well, so single calls and the shell behave the
same (CLI-09).
"""

import argparse
import json
import logging
import random
import signal
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from types import FrameType
from typing import IO, Protocol, runtime_checkable

from app.catalog.commands import APPROVE_JOB, COMMANDS, HEALTH, TYPE_JOB
from app.catalog.model import (
    ERROR_SCHEMA_VERSION,
    Command,
    ErrorOutput,
    ErrorReport,
    Kind,
    asks_first,
)
from app.catalog.schema import from_json, to_json
from app.entrypoints.application import (
    Application,
    StartOptions,
    Terminal,
    call_command,
    perform,
    shown_argument,
)
from app.entrypoints.cli.calls import CALL_SECONDS, LONG_SECONDS, Call
from app.entrypoints.cli.help import (
    HELP_SCHEMA_VERSION,
    catalog_json,
    command_help,
    command_json,
    program_help,
    start_lines,
    verb_help,
)
from app.entrypoints.cli.output import Output, fallback_error
from app.entrypoints.cli.parser import (
    GlobalOptions,
    UsageError,
    build_parser,
    command_words,
    global_options,
    program_words,
    scan_global_options,
    unknown_command,
    unknown_switch,
)
from app.entrypoints.cli.render import FOOTERS, RENDERERS, WARNINGS
from app.entrypoints.cli.render_jobs import question_text, render_approval
from app.entrypoints.jobs import JobQueue
from app.kernel.errors import AppError, InvocationError, UpdateFailedError, new_error_id
from app.kernel.events import Event, ItemCounts
from app.kernel.exit_codes import ExitCode, ExitStatus
from app.kernel.requester import TERMINAL
from app.modules.jobs import CONTINUING, JobDetails, JobState, JobSummary, QueuedJob
from app.modules.system import CheckResult, HealthReport, PreferencesExport
from app.modules.transfer import ExportReport
from app.platform import request_ids, restore_handover
from app.platform.audit import Way
from app.platform.database import is_busy
from app.platform.files import parse_json
from app.platform.i18n import Translator
from app.platform.log import MASK, as_fields, console_level
from app.platform.once_run import LostCommit, Shape, run_once
from app.platform.routers import CORE, PROGRAM

logger = logging.getLogger(__name__)
# How often the CLI looks at the job it waits for, and when it says that the job still waits.
_WAIT_SECONDS = 0.5
_WAITING_NOTE_SECONDS = 2.0
# How long a command's change is run again while its commit loses against other writers, as long
# as the web's steward sends a request again; and the random wait before the next try grows by up
# to this much with each try (DAT-11).
CONFLICT_SECONDS = 60.0
CONFLICT_STEP_SECONDS = 0.001
# Global options a session such as `serve` or `manage` cannot honor.
_NOT_FOR_SESSIONS = (("--dry-run", "dry_run"), ("--json", "json"), ("--yes", "yes"))
# `restore -` and `import preference -`: the file comes from the standard input.
STDIN = "-"
# Hands an exported file to stdout and removes it (`ExportList.hand_over`,
# `ExportPreferences.hand_over`).
type HandOver = Callable[[ExportReport | PreferencesExport, IO[bytes]], None]


class Starter(Protocol):
    """Wires the program for one call; implemented by bootstrap.py."""

    def start(self, options: StartOptions) -> Application:
        """Builds the program with the global options of the call.

        Raises:
            AppError: Configuration, settings or texts cannot be loaded.
        """
        ...

    def fallback_translator(self) -> Translator | None:
        """Returns English texts for a message after a failed start, if they can be loaded."""
        ...

    def serve_failed_update(self, error: UpdateFailedError) -> ExitCode:
        """Runs `serve` in its emergency mode after the update of its start failed (DAT-04)."""
        ...


def main(
    argv: Sequence[str],
    starter: Starter,
    terminal: Terminal | None = None,
    call: Call | None = None,
) -> int:
    """Runs the command line of the process and returns its exit code; never raises.

    Args:
        argv: The command line without the program name.
        starter: Wires the program.
        terminal: The streams to use.
        call: The call of a command line's child (entrypoints/cli/parent.py): its request ID and
            its try; `None` for a command line run at once, as in the tests.
    """
    terminal = terminal or Terminal()
    options = scan_global_options(program_words(argv, COMMANDS))
    peek = options.help or options.version
    verb, obj = command_words(argv, COMMANDS)
    command = next((c for c in COMMANDS if (c.verb, c.object) == (verb, obj)), None)
    service = command is not None and command.service
    start = StartOptions(
        options.language,
        _console_level(options) or (None if service else logging.WARNING),
        peek_settings=peek,
        prepare_data=not peek and (command is None or command.prepares_data),
        check_volume=not peek and (command is None or command.checks_volume),
        finish_update=not service,
        django=not peek and not service and command is not HEALTH,
    )
    if call is not None and call.ended is not None:  # it only reports, and changes nothing
        start = replace(
            start, peek_settings=True, prepare_data=False, check_volume=False, django=False
        )
    if service and not peek:
        # `serve` is PID 1, for which the kernel ignores SIGTERM without a handler; from here on
        # `docker stop` ends it at once, also during the migrations of the start (CTR-15).
        signal.signal(signal.SIGTERM, _stop_service)
    try:
        app = starter.start(start)
    except KeyboardInterrupt:  # SIGTERM or Ctrl+C during the start; a migration rolled back
        return ExitCode.ABORTED
    except UpdateFailedError as error:
        if service and not peek:  # keeps the port with the reason, instead of a restart loop
            return starter.serve_failed_update(error)
        return _start_failed(argv, options, starter, terminal, error)
    except Exception as error:  # an AppError, or anything unexpected: an ID and a message (ARC-10)
        return _start_failed(argv, options, starter, terminal, error)
    terminal = replace(terminal, no_color=options.no_color)
    if call is not None and call.ended is not None:
        return _call_ended(app, call, options, terminal)
    return execute(app, argv, terminal, call)


def _call_ended(
    app: Application, call: Call, options: GlobalOptions, terminal: Terminal
) -> ExitCode:
    """Reports why a command ended without its result (entrypoints/cli/parent.py).

    Its process ended twice, or it read the standard input, or its steward did not answer.
    """
    output = Output(
        terminal.stdout, terminal.stderr, app.translator, no_color=terminal.no_color,
        quiet=options.quiet,
    )  # fmt: skip
    request_id = request_ids.text(call.key)
    text = output.translator.text(f"error.call_{call.ended}", request_id=request_id)
    logger.error(
        Event.COMMAND_FAILED,
        extra={
            "error": f"call_{call.ended}",
            "request_id": request_id,
            "signal": call.signal or "",
        },
    )
    _report(output, text, ExitCode.UNEXPECTED, None, as_json=options.json)
    return ExitCode.UNEXPECTED


def execute(
    app: Application, argv: Sequence[str], terminal: Terminal, call: Call | None = None
) -> ExitCode:
    """Runs one command line against the wired program; never raises.

    Args:
        app: The wired program.
        argv: The command line without the program name.
        terminal: The streams to use.
        call: Its call at the command line's steward, `None` without one (entrypoints/cli/calls.py).

    Returns:
        The exit code of the command (ARC-11).
    """
    options = scan_global_options(program_words(argv, app.commands))
    no_color = options.no_color or terminal.no_color
    output = Output(
        terminal.stdout, terminal.stderr, app.translator, no_color=no_color, quiet=options.quiet
    )
    started = time.monotonic()
    code = ExitCode.UNEXPECTED
    counts = (0, 0, 0)
    try:
        if options.language:
            output = output.with_language(options.language)
        with console_level(_console_level(options)):
            code, outcome = _run(app, argv, options, output, terminal, call=call)
        if isinstance(outcome, ItemCounts):
            counts = outcome.item_counts()
    except AppError as error:
        code = _app_error(app, error, output, as_json=options.json)
    except KeyboardInterrupt:  # what already happened stays, for example a job's saved items
        output.message("cli.interrupted")
        code = ExitCode.ABORTED
    except Exception:
        code = _unexpected_error(app, output, as_json=options.json)
    logger.info(
        Event.RUN_FINISHED,
        extra={
            "exit_code": int(code),
            "ms": round((time.monotonic() - started) * 1000),
            **dict(zip(("done", "skipped", "failed"), counts, strict=True)),
        },
    )
    return code


def _run(  # noqa: PLR0913 - what the call needs
    app: Application,
    argv: Sequence[str],
    options: GlobalOptions,
    output: Output,
    terminal: Terminal,
    *,
    call: Call | None,
) -> tuple[ExitCode, object]:
    """Runs the command line; returns the exit code and the use case's result, if one ran."""
    if options.version:
        # The banner and the Aquarium tone only for a person at a terminal: never in a log, a pipe
        # or JSON (CLI-05, CLI-12).
        shown = terminal.stdout.isatty() and not options.json and not options.quiet
        if shown:
            output.banner(data=True)
        output.lines([app.program.version_line(toned=shown)])
        return ExitCode.SUCCESS, None
    if options.help:
        return _help(app, argv, options, output), None
    own = program_words(argv, app.commands)
    namespace = _parse(app, own, output)
    if namespace is None:
        return ExitCode.USAGE, None
    command = app.command(namespace.verb, getattr(namespace, "object", None))
    logger.info(Event.RUN_STARTED, extra=_run_fields(app, command, namespace))
    if command is None:
        _start_screen(app, output)
        return ExitCode.USAGE, None
    if command.session:
        words = tuple(argv[len(own) :])
        return _session(app, command, namespace, words, output=output, terminal=terminal), None
    return _call(app, command, namespace, output, terminal, call=call)


def _parse(app: Application, own: Sequence[str], output: Output) -> argparse.Namespace | None:
    """Parses the command line; reports what does not fit and returns `None` then."""
    if _rejected_words(app, own, output):
        return None
    try:
        return build_parser(app.program.name, app.commands).parse_args(list(own))
    except (UsageError, argparse.ArgumentError) as error:
        logger.info(Event.RUN_STARTED, extra=_run_fields(app, None))
        output.error(output.translator.text("error.usage", detail=str(error)))
        output.hint("cli.more_help", program=app.program.name)
        return None


def _start_screen(app: Application, output: Output) -> None:
    """What `myprog` without arguments shows: banner, name, usage and three signposts (CLI-12)."""
    program = app.program.name
    output.banner()
    output.notes([*start_lines(app.program, output.translator), ""])
    output.hint("cli.hint_help", program=program)
    output.hint("cli.hint_status", program=program)
    output.hint("cli.hint_shell", program=program)


def _rejected_words(app: Application, own: Sequence[str], output: Output) -> bool:
    """Reports a command or an option that does not exist, in the Aquarium tone (CLI-12).

    Returns:
        Whether the command line was rejected.
    """
    t = output.translator
    unknown = unknown_command(own, app.commands)
    switch = None
    if unknown is None:
        verb, obj = command_words(own, app.commands)
        command = app.command(verb, obj) if verb else None
        switch = unknown_switch(own, command) if command else None
    if unknown is None and switch is None:
        return False
    logger.info(Event.RUN_STARTED, extra=_run_fields(app, None))
    if unknown is not None:
        output.error(t.text("error.command_unknown", command=unknown.words))
        if unknown.suggestion:
            suggestion = f"{app.program.name} {unknown.suggestion}"
            output.hint("cli.hint_did_you_mean", command=suggestion)
        output.hint("cli.hint_help", program=app.program.name)
    else:
        output.error(t.text("error.invalid_switch", option=switch))
        output.hint("cli.more_help", program=app.program.name)
    return True


def _session(  # noqa: PLR0913 - what a session needs of the call
    app: Application,
    command: Command,
    namespace: argparse.Namespace,
    words: tuple[str, ...],
    *,
    output: Output,
    terminal: Terminal,
) -> ExitCode:
    """Starts a session such as `serve` or `manage` with the words after its command.

    A session with options of its own, such as `mcp --profile`, gets their values instead, in the
    order of the catalog.
    """
    given = [flag for flag, name in _NOT_FOR_SESSIONS if getattr(namespace, name, False)]
    if given:  # a session would ignore them, and `-n` must never change anything (CLI-05)
        text = output.translator.text("error.session_option", option=given[0], command=command.name)
        output.error(text)
        return ExitCode.USAGE
    own = [a for a in command.arguments if a.kind is not Kind.REST]
    if own:
        words = tuple(str(getattr(namespace, a.parameter)) for a in own)
    return app.sessions[command.key](app, terminal, words)


def _run_fields(
    app: Application, command: Command | None, namespace: argparse.Namespace | None = None
) -> dict[str, object]:
    """Returns the fields of `run_started` (LOG-06).

    Each argument is a field of its own, so that the secret filter masks it by name (LOG-11).
    """
    arguments = {}
    if command is not None and namespace is not None:
        arguments = {
            f"arg_{a.parameter}": MASK
            if a.masked and getattr(namespace, a.parameter) is not None
            else shown_argument(a.parameter, getattr(namespace, a.parameter))
            for a in command.arguments
            if a.kind not in {Kind.SECRET, Kind.REST}
        }
    return {
        "version": app.program.version,
        "architecture": app.program.architecture,
        "python": app.program.python,
        "command": command.name if command else None,
        "config_sources": ",".join(app.config_sources),
        **as_fields(arguments),
    }


def _call(  # noqa: PLR0913 - what the call needs
    app: Application,
    command: Command,
    namespace: argparse.Namespace,
    output: Output,
    terminal: Terminal,
    *,
    call: Call | None = None,
) -> tuple[ExitCode, object]:
    """Calls the command's use case, after a confirmation if it needs one, and writes the result.

    A command that changes data runs once (DAT-11): in one transaction with its exit code and
    result, stored under its request ID (`_once`). Started again after its process ended in the
    middle, it shows that stored result if its change was made already, and asks again otherwise.

    Returns:
        The exit code and the result, whose item counts go to `run_finished` (LOG-06).
    """
    options = global_options(namespace)
    action = app.actions[command.key]
    # `export <object>` and `export preference`
    hand_over: HandOver | None = getattr(action, "hand_over", None)
    given = {a.parameter: getattr(namespace, a.parameter, None) for a in command.arguments}
    once = app.changes_once and _runs_once(
        command, given, dry_run=command.dry_run and options.dry_run
    )
    level = _console_level(options) or logging.WARNING
    if call is not None and call.attempt > 1:
        restoring = _restore_job(app, command, call)
        if restoring is not None:  # its job waited for the switch of `serve`, which ended it
            output.message("cli.restarted", request_id=request_ids.text(call.key))
            return _queued(
                app,
                command,
                restoring,
                output,
                as_json=options.json,
                level=level,
                hand_over=hand_over,
            )
        replayed = _again(app, command, call, output, once=once, options=options, hand=hand_over)
        if replayed is not None:
            return replayed
    arguments = _arguments(command, namespace, action, output, terminal)
    if asks_first(command, arguments, app.commands) and not options.dry_run and not options.yes:
        refused, confirmed = _confirm(command, action, arguments, output, terminal)
        if refused is not None:
            return refused, None
        arguments |= confirmed
    queue = app.queue
    dry_run = command.dry_run and options.dry_run
    key = None if call is None else call.key
    if command.queued and not dry_run and queue is not None and queue.usable(command):
        _working(app, key, None)  # it waits for its job, which is announced itself
        job = _submitted(app, command, arguments, key if once else None, once=once)
        if command.replaces_data and key is not None:
            restore_handover.remember_call(app.paths.run, request_ids.text(key), job)
        return _queued(
            app, command, job, output, as_json=options.json, level=level, hand_over=hand_over
        )
    _working(app, key, LONG_SECONDS if command.long else CALL_SECONDS)

    def performed() -> object:
        return perform(
            app, command, lambda: action(**arguments), way=Way.CLI, actor=None, arguments=arguments
        )

    outcome = _once(app, command, key, performed) if once else performed()
    if dry_run:
        output.message("cli.dry_run")
    else:
        outcome = _approved(app, outcome, output, level, key) if command == APPROVE_JOB else outcome
    _written(command, outcome, output, as_json=options.json, hand_over=hand_over)
    return _code_of(outcome), outcome


def _written(
    command: Command, outcome: object, output: Output, *, as_json: bool, hand_over: HandOver | None
) -> None:
    """Writes a command's result: as JSON for `--json`, in words otherwise."""
    if as_json:
        output.json(to_json(outcome, command.schema_version))
        return
    _show(command, outcome, output, hand_over)
    following = getattr(outcome, "next", None) if command.paged else None
    if following:
        output.message("cli.next_page", after=following)


def _code_of(outcome: object) -> ExitCode:
    return outcome.exit_status() if isinstance(outcome, ExitStatus) else ExitCode.SUCCESS


def _runs_once(command: Command, given: Mapping[str, object], *, dry_run: bool) -> bool:
    """Whether a command runs once with its answer (DAT-11): it changes the program's data.

    Not a call that only reads (`set <key>`), nor a dry run, which changes nothing, nor a command
    that works on data of any version (`prepares_data` off: `backup`, `restore`), whose database
    may not have the table of the answers yet.
    """
    changes = command.changes_data or command.deletes_data
    if not changes or dry_run or command.only_reads(given):
        return False
    return command.prepares_data and not command.session


def _restore_job(app: Application, command: Command, call: Call) -> int | None:
    """The job a restore's command line queued before `serve` ended it for the switch (BAK-04)."""
    if not command.replaces_data:
        return None
    return restore_handover.job_of_call(app.paths.run, request_ids.text(call.key))


def _working(app: Application, key: int | None, limit: float | None) -> None:
    """Tells the steward that the command's work begins, after its questions (DAT-11)."""
    if app.calls is not None and key is not None:
        app.calls.working(key, limit)


@dataclass(frozen=True, slots=True)
class _Refused:
    """A command the program refused: its audit row commits, no answer is stored."""

    error: AppError


def _once(
    app: Application, command: Command, key: int | None, performed: Callable[[], object]
) -> object:
    """Runs a command that changes data once, its exit code and result stored with its change."""
    return _committed(
        app,
        command,
        key,
        performed,
        answer_of=lambda outcome: _answer_of(command, outcome),
        replayed=lambda answer: _outcome_of(command, answer),
    )


def _once_job(
    app: Application, command: Command, key: int | None, submitted: Callable[[], int]
) -> int:
    """Queues a command's job once: its number stored with the job (DAT-11)."""
    return _committed(
        app,
        command,
        key,
        submitted,
        answer_of=lambda job: request_ids.Answer(0, (), json.dumps({"job": job}).encode()),
        replayed=_job_of,
    )


def _committed[R](  # noqa: PLR0913 - the call and how its answer is kept
    app: Application,
    command: Command,
    key: int | None,
    run: Callable[[], R],
    *,
    answer_of: Callable[[R], request_ids.Answer],
    replayed: Callable[[request_ids.Answer], R],
) -> R:
    """Runs a call that may change data in one transaction with its answer (DAT-11).

    A refusal (`AppError`) commits as a web request's 4xx does, with its audit row (LOG-14), but
    stores no answer: it changed nothing, and a start again may run it again. A statement that
    lost against another writer inside the call is no refusal: what the call wrote before it
    rolls back and the call runs again, as a web request answers 503. Anything unexpected rolls
    everything back.

    Raises:
        AppError: The program refused the call.
    """

    def refusable() -> R | _Refused:
        try:
            return run()
        except AppError as error:
            if is_busy(error):  # never commit a half: `run_once` makes it a lost commit
                raise
            return _Refused(error)

    shape = Shape[R | _Refused](
        answer_of=lambda done: None if isinstance(done, _Refused) else answer_of(done),
        replayed=replayed,
        failed=lambda _done: False,
        goes_out=lambda _done: True,
        what=f"cli {command.name}",
    )
    done = _until_committed(lambda: run_once(key, refusable, shape, development=_dev(app)))
    if isinstance(done, _Refused):
        raise done.error
    return done


def _dev(app: Application) -> bool:
    return app.paths.development


def _until_committed[R](attempt: Callable[[], R]) -> R:
    """Runs a call again while its commit loses against another writer (DAT-11).

    As the web's steward sends a request again; after `CONFLICT_SECONDS` the last loss is the error.
    """
    began = time.monotonic()
    tries = 0
    while True:
        tries += 1
        try:
            return attempt()
        except LostCommit:
            if time.monotonic() - began >= CONFLICT_SECONDS:
                raise
            time.sleep(random.random() * min(tries, 8) * CONFLICT_STEP_SECONDS)  # noqa: S311 - a random wait, no secret


def _answer_of(command: Command, outcome: object) -> request_ids.Answer:
    """A command's answer as it is stored: its exit code, its result as JSON."""
    body = None if command.result is None else to_json(outcome, command.schema_version)
    return request_ids.Answer(int(_code_of(outcome)), (), json.dumps(body).encode())


def _outcome_of(command: Command, answer: request_ids.Answer) -> object:
    """The command's result as it was the first time."""
    body = parse_json(answer.body.decode())
    return None if body is None or command.result is None else from_json(command.result, body)


def _job_of(answer: request_ids.Answer) -> int:
    body = parse_json(answer.body.decode())
    if not isinstance(body, dict) or not isinstance(body.get("job"), int):
        raise TypeError(f"the stored answer of a queued command holds no job: {body!r}")
    return int(body["job"])


def _stored(key: int) -> request_ids.Answer | None:
    """The stored answer of a command's change, if it committed before its process ended."""
    return request_ids.answered(key, PROGRAM) or request_ids.answered(key, CORE)


def _again(  # noqa: PLR0913 - what showing the stored answer needs
    app: Application,
    command: Command,
    call: Call,
    output: Output,
    *,
    once: bool,
    options: GlobalOptions,
    hand: HandOver | None,
) -> tuple[ExitCode, object] | None:
    """A command started again: its stored answer if its change was made already, else `None`."""
    output.message("cli.restarted", request_id=request_ids.text(call.key))
    stored = _stored(call.key) if once else None
    if stored is None:
        return None  # it runs, and asks, again
    return _replayed(app, command, stored, output, options=options, hand_over=hand)


def _replayed(  # noqa: PLR0913 - what showing the stored answer needs
    app: Application,
    command: Command,
    stored: request_ids.Answer,
    output: Output,
    *,
    options: GlobalOptions,
    hand_over: HandOver | None,
) -> tuple[ExitCode, object]:
    """Shows the stored answer of a command whose change was made before its process ended."""
    if command.queued:  # its job was queued: wait for it, as the first start did
        level = _console_level(options) or logging.WARNING
        job = _job_of(stored)
        return _queued(
            app,
            command,
            job,
            output,
            as_json=options.json,
            level=level,
            hand_over=hand_over,
            restarted=True,
        )
    outcome = _outcome_of(command, stored)
    _written(command, outcome, output, as_json=options.json, hand_over=hand_over)
    return _exit_code(stored.status), outcome


def _arguments(
    command: Command,
    namespace: argparse.Namespace,
    action: object,
    output: Output,
    terminal: Terminal,
) -> dict[str, object]:
    """The use case's arguments: from the command line, the secrets asked, the standard input."""
    options = global_options(namespace)
    arguments = {
        arg.parameter: getattr(namespace, arg.parameter)
        for arg in command.arguments
        if arg.kind is not Kind.SECRET
    }
    arguments |= _secrets(command, output, terminal)
    if command.requester:
        arguments["requester"] = TERMINAL  # the terminal counts as an administrator
    if command.dry_run:
        arguments["dry_run"] = options.dry_run
    if arguments.get("name") == STDIN and hasattr(action, "receive"):
        arguments["name"] = _from_stdin(
            command, action, terminal, yes=options.yes or options.dry_run
        )
    return arguments


def _from_stdin(command: Command, action: object, terminal: Terminal, *, yes: bool) -> str:
    """`restore -`, `import preference -`: the file read from the standard input first.

    It is read before the command runs or its job is queued, since a job never sees the caller's
    standard input. The standard input then holds the file, so it cannot answer the question:
    `--yes` or `--dry-run` is needed.

    Raises:
        InvocationError: Neither `--yes` nor `--dry-run` was given.
    """
    if not yes:
        raise InvocationError("stdin_needs_yes", command=f"{command.verb} {command.object}")
    stream = getattr(terminal.stdin, "buffer", terminal.stdin)
    return str(action.receive(stream))  # type: ignore[attr-defined]  # the caller checked `receive` with `hasattr`


def _submitted(
    app: Application,
    command: Command,
    arguments: Mapping[str, object],
    key: int | None,
    *,
    once: bool,
) -> int:
    """Queues a long-running command and returns its job; once, when it changes data (DAT-11)."""
    queue = app.queue
    assert queue is not None  # noqa: S101 - checked by the caller

    def submitted() -> int:
        if command.key in CONTINUING:  # the job keeps its account; the audit names who continued
            return perform(
                app,
                command,
                lambda: queue.submit(command, arguments, requester=TERMINAL, way=Way.CLI),
                way=Way.CLI,
                actor=None,
                arguments=arguments,
            )
        return queue.submit(command, arguments, requester=TERMINAL, way=Way.CLI)

    return _once_job(app, command, key, submitted) if once else submitted()


def _queued(  # noqa: PLR0913 - what the wait needs of the call
    app: Application,
    command: Command,
    job: int,
    output: Output,
    *,
    as_json: bool,
    level: int,
    hand_over: HandOver | None = None,
    restarted: bool = False,
) -> tuple[ExitCode, object]:
    """Waits for the job of a long-running command and shows its result.

    The worker process of `serve` runs the job; without `serve` this process starts the job
    process itself. Ctrl+C stops the job, a second Ctrl+C stops waiting.

    Returns:
        The job's exit code and the command's result, `None` without one.
    """
    queue = app.queue
    assert queue is not None  # noqa: S101 - checked by the caller
    label = output.translator.text("cli.progress_label", job=job)
    with output.progress(label) as bar, queue.interruption.watch() as interrupted:
        watch = interrupted if bar is None else _watching(queue, job, bar, interrupted)
        ran = (
            None
            if queue.worker_runs()
            else queue.executor(level).run_one(job, watch, restarted=restarted)
        )
        if ran is not None:  # a restore's job may have a new number in the restored data
            job = ran
        ended = queue.store.get(job) if ran is not None else _wait(app, job, watch, output)
    if command.replaces_data and ended is not None and ended.command != command.key:
        ended = None  # the restored job table has another job of that number
    return _job_outcome(app, command, job, ended, output, as_json=as_json, hand_over=hand_over)


def _approved(app: Application, job: object, output: Output, level: int, key: int | None) -> object:
    """Runs a job approved in the terminal here when no worker process of `serve` would (DAT-10).

    Returns:
        The job as it is now: in the queue of the worker process, or as it ended here.
    """
    queue = app.queue
    if queue is None or queue.worker_runs() or not isinstance(job, JobSummary):
        return job
    _working(app, key, None)  # the job has its own time limit
    label = output.translator.text("cli.progress_label", job=job.id)
    with output.progress(label) as bar, queue.interruption.watch() as interrupted:
        watch = interrupted if bar is None else _watching(queue, job.id, bar, interrupted)
        queue.executor(level).run_one(job.id, watch)
    details = call_command(app, TYPE_JOB.key, (job.id,), {"requester": TERMINAL}, way=Way.CLI)
    return details.job if isinstance(details, JobDetails) else job


def _watching(
    queue: JobQueue, job: int, bar: Callable[[int, int], None], interrupted: Callable[[], bool]
) -> Callable[[], bool]:
    """Looks at the job's items each time the wait looks for Ctrl+C, and shows the bar (CLI-12)."""

    def watch() -> bool:
        counts = queue.progress(job)
        if counts is not None and counts.total:
            bar(counts.handled, counts.total)
        return interrupted()

    return watch


def _wait(
    app: Application, job: int, interrupted: Callable[[], bool], output: Output
) -> QueuedJob | None:
    """Waits until the worker process of `serve` has run the job.

    A restore's job hands its switch over to `serve`, which ends the job's process first: the job
    then looks interrupted until the switch enters it again. The command line waits on, and `serve`
    ends it too and starts it again before the switch (platform/restore_handover.py).
    """
    queue = app.queue
    assert queue is not None  # noqa: S101 - checked by the caller
    started = time.monotonic()
    asked = noted = False
    attempt = 1
    while True:
        found = queue.store.get(job)
        settled = found is None or found.settled(queue.store.running())
        if settled and not _switch_to_come(app, job):
            return found
        if found is None:
            time.sleep(_WAIT_SECONDS)
            continue
        if found.attempt > attempt:  # it failed and waits for its next attempt
            attempt = found.attempt
            output.message("cli.job_retry", job=job, attempt=attempt)
        if interrupted() and not asked:
            asked = True
            queue.request_stop(job)
            queue.store.cancel(job)  # a waiting job ends at once
        waiting = found.state is JobState.QUEUED
        if not noted and waiting and time.monotonic() - started >= _WAITING_NOTE_SECONDS:
            noted = True
            output.message("cli.job_waiting", job=job)
        time.sleep(_WAIT_SECONDS)


def _switch_to_come(app: Application, job: int) -> bool:
    """Whether `serve` is still to switch the restore the job handed over (BAK-04)."""
    handover = restore_handover.pending(app.paths.run, app.paths.instance_lock)
    return handover is not None and handover.job == job


def _job_outcome(  # noqa: PLR0913 - what showing the job needs
    app: Application,
    command: Command,
    job: int,
    ended: QueuedJob | None,
    output: Output,
    *,
    as_json: bool,
    hand_over: HandOver | None = None,
) -> tuple[ExitCode, object]:
    """Shows the result and the error of a job that ended, like a command run at once."""
    t = output.translator
    if ended is None:
        output.error(t.text("error.job_not_found", job=job))
        return ExitCode.UNEXPECTED, None
    if ended.approval is not None:  # a person has to approve it first (DAT-10)
        question = question_text(ended.approval, t)
        text = t.text("cli.job_asks", job=job, question=question)
        _report(output, text, ExitCode.BLOCKED, None, as_json=as_json)
        output.notes(render_approval(job, ended.approval, t))
        return ExitCode.BLOCKED, None
    outcome: object = None
    if ended.result is not None and command.result is not None:
        outcome = from_json(command.result, parse_json(ended.result))
        if as_json:
            output.json(to_json(outcome, command.schema_version))
        else:
            _show(command, outcome, output, hand_over)
    error = ended.error
    if error is not None:
        text = t.text(f"error.{error.key}", **error.params)
        if error.error_id is not None:
            text = f"{text} {_log_hint(app, t)}"
        code = _exit_code(error.exit_code)
        _report(output, text, code, error.error_id, as_json=as_json and outcome is None)
    elif outcome is None:
        key = f"cli.job_{ended.state.value}"
        output.mark(key, ok=ended.state is JobState.FINISHED, job=job)
    if ended.exit_code is not None:
        return _exit_code(ended.exit_code), outcome
    if error is not None:
        return _exit_code(error.exit_code), outcome
    return ExitCode.ABORTED if ended.state is JobState.STOPPED else ExitCode.UNEXPECTED, outcome


def _show(
    command: Command, outcome: object, output: Output, hand_over: HandOver | None = None
) -> None:
    """Writes a result in words; an export writes its file to stdout and removes it.

    The terminal is the CLI's way to download: `export job > jobs.csv`. The rows go to stderr
    then, so that stdout holds the file alone; with `--json` the file waits for a download through
    `transfer` instead.
    """
    lines = RENDERERS[command.key](outcome, output.translator)
    if (
        hand_over is not None
        and isinstance(outcome, ExportReport | PreferencesExport)
        and outcome.file is not None
    ):
        hand_over(outcome, output.data())
        output.notes(lines)
        return
    output.lines(lines)
    footer = FOOTERS.get(command.key)
    text = footer(outcome, output.translator) if footer else None
    if text:
        output.footer(text)


def _exit_code(code: int) -> ExitCode:
    try:
        return ExitCode(code)
    except ValueError:
        return ExitCode.UNEXPECTED


def _secrets(command: Command, output: Output, terminal: Terminal) -> dict[str, str]:
    """Asks for the command's secret arguments, which never stand on the command line (SEC-09).

    On a terminal each is asked twice without echo; otherwise one line of standard input is read,
    for example `docker exec -i <container> myprog <command> < file`.

    Raises:
        InvocationError: A value is empty, or the two entries differ.
    """
    values: dict[str, str] = {}
    for argument in command.arguments:
        if argument.kind is not Kind.SECRET:
            continue
        name = output.translator.text(f"secret.{argument.name}")
        try:
            value = _secret(name, output, terminal)
        except EOFError:
            value = ""
        if not value:
            raise InvocationError("secret_missing", name=name)
        values[argument.parameter] = value
    return values


def _secret(name: str, output: Output, terminal: Terminal) -> str:
    if not terminal.stdin.isatty():
        return terminal.stdin.readline().rstrip("\r\n")
    value = output.ask_secret(terminal.stdin, "cli.secret", name=name)
    if output.ask_secret(terminal.stdin, "cli.secret_again", name=name) != value:
        raise InvocationError("secret_mismatch", name=name)
    return value


def _help(
    app: Application, argv: Sequence[str], options: GlobalOptions, output: Output
) -> ExitCode:
    t = output.translator
    verb, obj = command_words(argv, app.commands)
    command = app.command(verb, obj) if verb else None
    verbs = {c.verb for c in app.commands}
    if verb and command is None and not (verb in verbs and obj is None):
        output.error(t.text("error.command_unknown", command=" ".join(filter(None, (verb, obj)))))
        return ExitCode.USAGE
    if options.json:
        if command is None:
            output.json(catalog_json(app.program, app.commands, t))
        else:
            output.json({"schema_version": HELP_SCHEMA_VERSION, **command_json(command, t)})
    elif command is not None:
        output.lines(command_help(app.program, command, t))
    elif verb:
        output.lines(verb_help(app.program, verb, app.commands, t))
    else:
        output.lines(program_help(app.program, app.commands, t))
    return ExitCode.SUCCESS


@runtime_checkable
class _Confirmable(Protocol):
    """A preview whose yes confirms more than the call itself, such as a fingerprint it showed."""

    def confirmed(self) -> Mapping[str, object]:
        """The arguments a yes adds to the call."""
        ...


def _confirm(
    command: Command,
    action: Callable[..., object],
    arguments: Mapping[str, object],
    output: Output,
    terminal: Terminal,
) -> tuple[ExitCode | None, Mapping[str, object]]:
    """Shows what would happen and asks (CLI-07).

    Without a terminal nobody can answer, so the preview, which may read every item, is skipped.

    Returns:
        The exit code if it must not run, and what the yes confirmed beyond the call, such as the
        fingerprint of the key that signed a backup (BAK-03); `--yes` never confirms that.
    """
    t = output.translator
    if not terminal.stdin.isatty():
        output.error(t.text("error.confirmation_needed"))
        return ExitCode.USAGE, {}
    preview = action(**{**arguments, "dry_run": True})
    output.notes(RENDERERS[command.key](preview, t))
    warn = WARNINGS.get(command.key)
    warning = warn(preview) if warn else None
    if warning and warning[1]:
        output.warning(warning[0], count=warning[1])
    answer = output.ask(terminal.stdin, "cli.confirm")
    if answer.casefold() in t.text("cli.confirm_yes").split(","):
        return None, preview.confirmed() if isinstance(preview, _Confirmable) else {}
    output.message("cli.aborted")
    return ExitCode.ABORTED, {}


def _app_error(app: Application, error: AppError, output: Output, *, as_json: bool) -> ExitCode:
    """Reports a known error (ARC-10).

    A rejected input is logged as such; anything else as an error with ID and cause (LOG-05).
    """
    fields = {"error": error.message_key, **as_fields(error.params)}
    text = output.translator.text(f"error.{error.message_key}", **error.params)
    if error.caused_by_input:
        logger.info(Event.COMMAND_REJECTED, extra=fields)
        _report(output, text, error.exit_code, None, as_json=as_json)
        return error.exit_code
    error_id = new_error_id()
    logger.error(Event.COMMAND_FAILED, exc_info=error, extra={**fields, "error_id": error_id})
    _report(
        output,
        f"{text} {_log_hint(app, output.translator)}",
        error.exit_code,
        error_id,
        as_json=as_json,
    )
    return error.exit_code


def report_failure(app: Application, error: Exception, output: Output) -> ExitCode:
    """Reports an error of work outside a command line as a command's error (ARC-10).

    Call it in the `except` block, so that an unexpected error keeps its traceback for the log.
    """
    if isinstance(error, AppError):
        return _app_error(app, error, output, as_json=False)
    return _unexpected_error(app, output, as_json=False)


def _stop_service(_number: int, _frame: FrameType | None) -> None:
    raise KeyboardInterrupt


def _unexpected_error(app: Application, output: Output, *, as_json: bool) -> ExitCode:
    error_id = new_error_id()
    logger.critical(Event.UNEXPECTED_ERROR, exc_info=True, extra={"error_id": error_id})
    text = output.translator.text("error.unexpected", log_hint=_log_hint(app, output.translator))
    _report(output, text, ExitCode.UNEXPECTED, error_id, as_json=as_json)
    return ExitCode.UNEXPECTED


def _start_failed(
    argv: Sequence[str],
    options: GlobalOptions,
    starter: Starter,
    terminal: Terminal,
    error: Exception,
) -> int:
    """Reports that the program could not be wired, like any other error.

    For `health` the answer is "unhealthy", because the container health check knows only 0 and 1
    (CTR-10).
    """
    translator = starter.fallback_translator()
    error_id: str | None = None
    if isinstance(error, AppError) and error.caused_by_input:
        logger.info(Event.COMMAND_REJECTED, extra={"error": error.message_key})
        code = error.exit_code
    elif isinstance(error, AppError):
        error_id = new_error_id()
        fields = {"error": error.message_key, "error_id": error_id}
        logger.error(Event.COMMAND_FAILED, exc_info=error, extra=fields)
        code = error.exit_code
    else:
        error_id = new_error_id()
        logger.critical(Event.UNEXPECTED_ERROR, exc_info=error, extra={"error_id": error_id})
        code = ExitCode.UNEXPECTED
    if translator is None:
        fallback_error(terminal.stderr, f"{error!r} ({error_id})")
        return code
    output = Output(
        terminal.stdout, terminal.stderr, translator, no_color=options.no_color, quiet=options.quiet
    )
    if isinstance(error, AppError):
        text = translator.text(f"error.{error.message_key}", **error.params)
    else:
        text = translator.text(
            "error.unexpected", log_hint=translator.text("error.log_hint_container")
        )
    if command_words(argv, (HEALTH,)) == (HEALTH.verb, None) and code != ExitCode.USAGE:
        return _start_unhealthy(output, text, as_json=options.json)
    _report(output, text, code, error_id, as_json=options.json)
    return code


def _start_unhealthy(output: Output, text: str, *, as_json: bool) -> ExitCode:
    report = HealthReport((CheckResult("start", healthy=False),))
    output.notes([text])
    if as_json:
        output.json(to_json(report, HEALTH.schema_version))
    else:
        output.lines(RENDERERS[HEALTH.key](report, output.translator))
    return report.exit_status()


def _log_hint(app: Application, t: Translator) -> str:
    """Where the details are: the container log, and the error log if log files are on (LOG-08)."""
    if app.settings.log.files:
        return t.text("error.log_hint_files", folder=app.paths.logs)
    return t.text("error.log_hint_container")


def _report(
    output: Output, text: str, code: ExitCode, error_id: str | None, *, as_json: bool
) -> None:
    """Writes the message, with the error ID if there is one (LOG-05), and as JSON for `--json`."""
    if error_id is None:
        output.error(text)
    else:
        output.error(f"{text} ({output.translator.text('error.id', error_id=error_id)})")
    if as_json:
        report = ErrorOutput(ErrorReport(text, int(code), error_id))
        output.json(to_json(report, ERROR_SCHEMA_VERSION))


def _console_level(options: GlobalOptions) -> int | None:
    """The stderr log level from `-q`, `-v` and `-vv` (LOG-04); `None` if none of them was given."""
    if options.quiet:
        return logging.ERROR
    if options.verbose:
        return logging.DEBUG if options.verbose > 1 else logging.INFO
    return None
