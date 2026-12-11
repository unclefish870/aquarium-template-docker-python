"""One command line from parse to exit code, against a fake program (CLI-01 to CLI-08, ARC-10)."""

import io
import json
import logging
import os
import re
import signal
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from app.catalog.commands import COMMANDS
from app.catalog.model import Argument, Command, Kind, Level
from app.entrypoints.application import Application, StartOptions, Terminal
from app.entrypoints.cli import render
from app.entrypoints.cli.help import argument_label, program_help, usage
from app.entrypoints.cli.output import Output
from app.entrypoints.cli.parser import program_words
from app.entrypoints.cli.render import FOOTERS, WARNINGS
from app.entrypoints.cli.run import execute, main
from app.kernel.errors import (
    AdapterError,
    ConfigError,
    DomainError,
    InvocationError,
    SettingsError,
    ToolExecutionError,
    UpdateFailedError,
)
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo, Standards
from app.kernel.requester import TERMINAL
from app.kernel.settings import LogSettings, Source
from app.modules.system import CheckResult, HealthReport, SettingEntry, SettingsView
from app.platform.i18n import Translator, load_texts
from app.platform.secrets import SecretRegistry, SecretsReader
from app.platform.system import read_banner
from conftest import Answer, settings_with, shipped_definition

ROOT = Path(__file__).resolve().parents[4]
# Test commands, so that the core's CLI tests need no building block.
NOTE_TEXTS = {
    "command.del_note.summary": "delete a note",
    "command.del_note.description": "Deletes a note.",
    "command.del_note.arguments.title": "the note",
    "command.dir_note.summary": "list notes",
    "command.dir_note.description": "Lists the notes in a folder.",
    "command.dir_note.arguments.path": "the folder",
    "command.dir_note.arguments.sort": "the order",
    "command.dir_note.arguments.reverse": "reverse the order",
    "command.dir_note.arguments.limit": "at most this many",
    "command.type_note.summary": "show a note",
    "command.type_note.description": "Shows a note.",
    "command.type_note.arguments.path": "the note",
}
TEXTS = {
    language: texts | NOTE_TEXTS
    for language, texts in load_texts(ROOT / "config" / "frontend" / "i18n").items()
}
CORE = tuple(
    command for command in COMMANDS if command.verb in {"set", "health", "status", "shell"}
)
VIEW = SettingsView(
    (SettingEntry("log.level", "debug", "info", Source.SYSTEM),), changed=False, version=0
)


@dataclass(frozen=True, slots=True)
class Note:
    title: str
    deleted: bool


DIR_NOTE = Command(
    verb="dir",
    object="note",
    arguments=(
        Argument("path", Kind.PATH, positional=True, required=True),
        Argument("sort", Kind.CHOICE, default="name", choices=("name", "date", "size")),
        Argument("reverse", Kind.FLAG),
        Argument("limit", Kind.INTEGER),
    ),
    examples=("dir note /data", "dir note /data --sort size --limit 10"),
    result=SettingsView,
    exit_codes=(ExitCode.SUCCESS, ExitCode.USAGE),
    level=Level.READ,
)
TYPE_NOTE = Command(
    verb="type",
    object="note",
    arguments=(Argument("path", Kind.PATH, positional=True, required=True),),
    examples=("type note /data/a",),
    result=SettingsView,
    exit_codes=(ExitCode.SUCCESS, ExitCode.USAGE),
    level=Level.READ,
)
DEL_NOTE = Command(
    verb="del",
    object="note",
    arguments=(Argument("title", Kind.TEXT, positional=True, required=True),),
    examples=("del note shopping",),
    result=Note,
    exit_codes=(ExitCode.SUCCESS, ExitCode.USAGE, ExitCode.ABORTED),
    level=Level.ADMIN,
    changes_data=True,
    deletes_data=True,
    confirm=True,
)


@dataclass
class Calls:
    """What the fake use cases received."""

    received: list[tuple[str, dict[str, object]]] = field(default_factory=list)

    def action(self, key: str, result: object) -> Callable[..., object]:
        def call(**arguments: object) -> object:
            self.received.append((key, arguments))
            if isinstance(result, BaseException):
                raise result
            if key == "del_note":
                return Note(str(arguments["title"]), deleted=not arguments["dry_run"])
            return result

        return call


@pytest.fixture
def calls() -> Calls:
    return Calls()


@pytest.fixture(autouse=True)
def note_renderer(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = {True: "deleted {}", False: "would delete {}"}
    monkeypatch.setitem(
        render.RENDERERS, "del_note", lambda note, _: [lines[note.deleted].format(note.title)]
    )
    monkeypatch.setitem(render.RENDERERS, "dir_note", render.render_settings)
    monkeypatch.setitem(render.RENDERERS, "type_note", render.render_settings)


def _app(
    calls: Calls, results: dict[str, object] | None = None, *, language: str = "en"
) -> Application:
    results = {
        "set": VIEW,
        "health": HealthReport((CheckResult("config_volume", healthy=True),)),
    } | (results or {})
    return Application(
        program=ProgramInfo("myprog", "1.2.3", "3.14.8", "x86_64"),
        paths=AppPaths.container(),
        settings=settings_with(LogSettings("info", False, 1, 1, 30, 365, 100_000, 1_000_000), "en"),
        translator=Translator(TEXTS, language),
        commands=(*CORE, DIR_NOTE, TYPE_NOTE, DEL_NOTE),
        actions={
            key: calls.action(key, result) for key, result in (results | {"del_note": None}).items()
        },
        sessions={"shell": lambda *_: ExitCode.SUCCESS},
        config_sources=("app_config.yaml",),
        definition=shipped_definition(),
        secrets=SecretsReader(Path("/run/secrets"), {}, SecretRegistry()),
    )


@dataclass
class Outcome:
    code: int
    out: str
    err: str


def _run(app: Application, *argv: str, stdin: io.StringIO | None = None) -> Outcome:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = execute(app, list(argv), Terminal(stdin or io.StringIO(), stdout, stderr))
    return Outcome(code, stdout.getvalue(), stderr.getvalue())


class Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_version_prints_name_and_version(calls: Calls) -> None:
    assert _run(_app(calls), "--version") == Outcome(0, "myprog 1.2.3 (Python 3.14.8)\n", "")


def test_version_shows_the_banner_only_to_a_person_at_a_terminal(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI-05, CLI-12: banner and Aquarium tone at a terminal; not with --json, -q or a pipe."""
    monkeypatch.setenv("NO_COLOR", "1")
    app = replace(_app(calls), program=replace(_app(calls).program, aquarium=Standards("1.0.0")))
    line = "myprog 1.2.3 (Aquarium 1.0.0, Python 3.14.8)"
    for argv in (["--version"], ["--version", "--json"], ["--version", "-q"]):
        stdout, stderr = Tty(), io.StringIO()
        assert execute(app, argv, Terminal(io.StringIO(), stdout, stderr)) == ExitCode.SUCCESS
        shown = stdout.getvalue()
        if argv == ["--version"]:
            toned = line.replace("myprog ", "myprog Version ")
            assert shown == f"{read_banner()}\n\n{toned}\n"
        else:
            assert shown == f"{line}\n"
    assert _run(app, "--version").out == f"{line}\n"  # a pipe


def test_the_banner_is_painted_in_the_accent_color(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI-12: a terminal with colors gets the accent color #6aa9e3; no color without one."""
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.setenv("TERM", "xterm-256color")
    stdout = Tty()
    execute(_app(calls), ["--version"], Terminal(io.StringIO(), stdout, io.StringIO()))
    assert stdout.getvalue().startswith("\x1b[38;2;106;169;227m")
    stdout = Tty()
    terminal = Terminal(io.StringIO(), stdout, io.StringIO())
    execute(_app(calls), ["--version", "--no-color"], terminal)
    assert "\x1b[" not in stdout.getvalue()


def test_program_help_lists_every_command(calls: Calls) -> None:
    outcome = _run(_app(calls), "--help")
    assert outcome.code == ExitCode.SUCCESS
    assert outcome.out.startswith("myprog 1.2.3 - ")
    assert "Commands:" in outcome.out
    # One line per verb (CLI-12): a command without an object shows its summary, a verb its objects.
    assert "\n  set  " in outcome.out
    assert re.search(r"\n  dir +note\n", outcome.out)
    assert "dir note" not in outcome.out


def test_command_help_works_with_missing_arguments(calls: Calls) -> None:
    outcome = _run(_app(calls), "dir", "note", "--help")
    assert outcome.code == ExitCode.SUCCESS
    assert outcome.out.startswith(
        "Usage: myprog dir note <path> [--sort name|date|size] [--reverse] [--limit <integer>]\n"
    )
    assert "  myprog dir note /data --sort size --limit 10\n" in outcome.out
    assert calls.received == []


def test_help_for_an_unknown_command_is_a_usage_error(calls: Calls) -> None:
    outcome = _run(_app(calls), "frobnicate", "--help")
    assert outcome.code == ExitCode.USAGE
    assert outcome.err.startswith("Error: Bad command or file name: 'frobnicate'\n")


def test_help_json_describes_the_whole_catalog(calls: Calls) -> None:
    catalog = json.loads(_run(_app(calls), "--help", "--json").out)
    assert catalog["schema_version"] == 1
    assert catalog["program"] == "myprog"
    assert catalog["languages"] == [
        # aquarium:begin language de
        "de",
        # aquarium:end language de
        "en",
    ]
    keys = [command["key"] for command in catalog["commands"]]
    assert keys == [command.key for command in (*CORE, DIR_NOTE, TYPE_NOTE, DEL_NOTE)][: len(keys)]
    set_command = catalog["commands"][0]
    assert set_command["summary"] == {
        # aquarium:begin language de
        "de": "Einstellungen anzeigen und ändern",
        # aquarium:end language de
        "en": "show and change settings",
    }
    assert set_command["level"] == "read"  # every account its own preferences
    assert set_command["dry_run"] is True
    assert set_command["output_schema"]["required"][0] == "schema_version"
    assert {option["flags"] for option in catalog["global_options"]} >= {"--json", "-y, --yes"}


def test_help_json_for_one_command(calls: Calls) -> None:
    command = json.loads(_run(_app(calls), "status", "--help", "--json").out)
    assert (command["schema_version"], command["name"], command["arguments"]) == (1, "status", [])


def test_without_a_command_the_help_goes_to_stderr(calls: Calls) -> None:
    outcome = _run(_app(calls))
    assert outcome.code == ExitCode.USAGE
    assert outcome.out == ""
    # The description is the program's own: the setup step writes it into the texts (SET-10).
    description = Translator(TEXTS, "en").text("program.description")
    assert outcome.err == (
        f"myprog 1.2.3 - {description}\n"
        "\n"
        "Usage: myprog [options] <command> [<arguments>]\n"
        "\n"
        "Hint: myprog --help lists every command\n"
        "Hint: myprog status shows the state of the program\n"
        "Hint: myprog shell starts the interactive shell\n"
    )


def test_without_a_command_a_terminal_gets_the_banner(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI-12: the banner above the same text; the text alone without a terminal."""
    monkeypatch.setenv("NO_COLOR", "1")
    stderr = Tty()
    code = execute(_app(calls), [], Terminal(io.StringIO(), io.StringIO(), stderr))
    assert code == ExitCode.USAGE
    assert stderr.getvalue().startswith(f"{read_banner()}\n\nmyprog 1.2.3 - ")
    assert "Commands:" not in stderr.getvalue()


@pytest.mark.parametrize(
    ("argv", "error", "hints"),
    [
        (["frobnicate"], "Bad command or file name: 'frobnicate'", ["Hint: myprog --help lists"]),
        (["Set"], "Bad command or file name: 'Set'", ["Hint: Did you mean 'myprog set'?"]),
        (
            ["dir", "nots"],
            "Bad command or file name: 'dir nots'",
            ["Did you mean 'myprog dir note'?"],
        ),
        (["dir", "note", "/data", "--force"], "Invalid switch: --force", ["Hint: Help for one"]),
        (["status", "--frob=1"], "Invalid switch: --frob", ["Hint: Help for one"]),
    ],
)
def test_a_wrong_command_or_switch_answers_in_the_aquarium_tone(
    calls: Calls, argv: list[str], error: str, hints: list[str]
) -> None:
    outcome = _run(_app(calls), *argv)
    assert outcome.code == ExitCode.USAGE
    first, *rest = outcome.err.splitlines()
    assert first == f"Error: {error}"
    assert all(any(hint in line for line in rest) for hint in hints)
    assert calls.received == []


def test_the_program_help_breaks_long_lists_and_cuts_nothing() -> None:
    """The real catalog has verbs with many objects: every object stays, no line is too long."""
    program = ProgramInfo("myprog", "1.2.3", "3.14.8", "x86_64")
    lines = program_help(program, COMMANDS, Translator(TEXTS, "en"))
    verbs = lines[lines.index("Commands:") + 1 :]
    assert all(len(line) <= 80 for line in verbs[: verbs.index("")])
    text = "\n".join(lines)
    assert "\N{HORIZONTAL ELLIPSIS}" not in text
    for command in COMMANDS:
        assert command.verb in text
        assert command.object is None or command.object in text
    assert len(lines) < len(COMMANDS)  # not one line per command


def test_the_help_roles_become_colors_only_at_a_terminal(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI-12: headings bold, commands in the accent color; the text itself never changes."""
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.setenv("TERM", "xterm-256color")
    shown = Tty()
    execute(_app(calls), ["--help"], Terminal(io.StringIO(), shown, io.StringIO()))
    plain = _run(_app(calls), "--help").out
    assert "\x1b[1mCommands:\x1b[0m" in shown.getvalue()
    assert "\x1b[38;2;106;169;227mset" in shown.getvalue()
    assert re.sub(r"\x1b\[[0-9;]*m", "", shown.getvalue()) == plain


@pytest.mark.parametrize(
    "argv",
    [
        ["dir", "note"],
        ["dir", "note", "/data", "--sort", "color"],
        ["dir", "note", "/data", "--limit", "-1"],
        ["dir", "note", "/data", "--limit", str(2**63)],  # too large for the database
        ["status", "--version"],
    ],
)
def test_wrong_invocations_exit_with_2(calls: Calls, argv: list[str]) -> None:
    outcome = _run(_app(calls), *argv)
    assert outcome.code == ExitCode.USAGE
    assert outcome.err.startswith("Error: Wrong invocation: ")
    assert calls.received == []


def test_arguments_and_global_options_reach_the_use_case(calls: Calls) -> None:
    for argv in (
        ["--json", "dir", "note", "/data", "--limit", "3"],
        ["dir", "note", "/data", "--limit=3", "--json"],
    ):
        calls.received.clear()
        _run(_app(calls, {"dir_note": VIEW}), *argv)
        assert calls.received == [
            ("dir_note", {"path": Path("/data"), "sort": "name", "reverse": False, "limit": 3})
        ]


def test_changing_commands_get_the_dry_run_flag(calls: Calls) -> None:
    outcome = _run(_app(calls), "set", "log.level", "debug", "--dry-run")
    assert calls.received == [
        (
            "set",
            {
                "key": "log.level",
                "value": "debug",
                "reset": False,
                "user": None,
                "role": None,
                "requester": TERMINAL,
                "dry_run": True,
            },
        )
    ]
    assert outcome.err == "Dry run: nothing was changed.\n"


def test_human_output_comes_from_the_renderer(calls: Calls) -> None:
    outcome = _run(_app(calls), "set")
    assert outcome == Outcome(0, "log.level  debug  (stored for the program; default: info)\n", "")


def test_json_output_has_the_schema_version(calls: Calls) -> None:
    output = json.loads(_run(_app(calls), "set", "--json").out)
    assert output == {
        "schema_version": 1,
        "entries": [{"key": "log.level", "value": "debug", "default": "info", "source": "system"}],
        "changed": False,
        "version": 0,
        "before": [],
    }


def test_a_result_can_decide_the_exit_code(calls: Calls) -> None:
    unhealthy = HealthReport((CheckResult("config_volume", healthy=False),))
    assert _run(_app(calls, {"health": unhealthy}), "health") == Outcome(
        1, "unhealthy: config_volume\n", ""
    )


def test_an_unreachable_external_path_is_named_but_the_program_stays_healthy(
    calls: Calls,
) -> None:
    report = HealthReport(
        (
            CheckResult("config_volume", healthy=True),
            CheckResult("external:photos", healthy=False, required=False),
        )
    )
    assert _run(_app(calls, {"health": report}), "health") == Outcome(
        0, "healthy\nnot reachable, the program goes on without: external:photos\n", ""
    )


def test_the_language_can_change_per_call(calls: Calls) -> None:
    # aquarium:begin language de
    assert (
        _run(_app(calls), "set", "--lang", "de").out
        == "log.level  debug  (für das Programm gespeichert; Standard: info)\n"
    )
    # aquarium:end language de
    outcome = _run(_app(calls), "set", "--lang", "fr")
    assert outcome.code == ExitCode.USAGE
    assert "There are no texts in the language fr" in outcome.err


def test_session_commands_start_their_session(calls: Calls) -> None:
    assert _run(_app(calls), "shell").code == ExitCode.SUCCESS
    assert calls.received == []


@pytest.mark.parametrize("option", ["--dry-run", "-n", "--json", "--yes"])
def test_a_session_refuses_options_it_cannot_honor(calls: Calls, option: str) -> None:
    outcome = _run(_app(calls), option, "shell")
    assert outcome.code == ExitCode.USAGE
    flag = {"-n": "--dry-run"}.get(option, option)
    assert outcome.err == f"Error: {flag} does not apply to shell, which runs on its own.\n"


def test_an_input_error_is_rejected_without_error_id(
    calls: Calls, events: pytest.LogCaptureFixture
) -> None:
    error = DomainError("path_not_allowed", path="/etc", name="reserved in LogRecord")
    outcome = _run(_app(calls, {"type_note": error}), "type", "note", "/etc")
    assert outcome.code == ExitCode.INPUT
    assert outcome.err.startswith("Error: /etc is not allowed.")
    assert "error ID" not in outcome.err
    record = next(r for r in events.records if r.msg is Event.COMMAND_REJECTED)
    assert record.levelno == logging.INFO
    assert (vars(record)["error"], vars(record)["path"], vars(record)["name_"]) == (
        "path_not_allowed",
        "/etc",
        "reserved in LogRecord",
    )


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (AdapterError("file_unreadable", path="/data/x"), ExitCode.TOOL),
        (ConfigError("config_missing", file="x"), ExitCode.CONFIGURATION),
    ],
)
def test_a_program_error_gets_an_error_id(
    calls: Calls, events: pytest.LogCaptureFixture, error: Exception, code: ExitCode
) -> None:
    outcome = _run(_app(calls, {"type_note": error}), "type", "note", "/data/x")
    assert outcome.code == code
    error_id = re.search(r"\(error ID (E-[0-9A-F]{4})\)$", outcome.err.strip())
    assert error_id is not None
    assert "docker logs" in outcome.err
    record = next(r for r in events.records if r.msg is Event.COMMAND_FAILED)
    assert (record.levelno, vars(record)["error_id"]) == (logging.ERROR, error_id.group(1))
    assert record.exc_info is not None
    assert record.exc_info[1] is error


def test_a_tool_error_leaves_its_stderr_to_the_tool_failed_event(
    calls: Calls, events: pytest.LogCaptureFixture
) -> None:
    error = ToolExecutionError("file_unreadable", returncode=2, stderr="x" * 900, path="/data/x")
    outcome = _run(_app(calls, {"type_note": error}), "type", "note", "/data/x")
    assert outcome.code == ExitCode.TOOL
    record = next(r for r in events.records if r.msg is Event.COMMAND_FAILED)
    assert "stderr" not in vars(record)


def test_an_unexpected_error_is_logged_with_traceback_and_error_id(
    calls: Calls, events: pytest.LogCaptureFixture
) -> None:
    outcome = _run(_app(calls, {"status": RuntimeError("secret detail")}), "status")
    assert outcome.code == ExitCode.UNEXPECTED
    assert "secret detail" not in outcome.err
    assert "docker logs" in outcome.err
    record = next(r for r in events.records if r.msg is Event.UNEXPECTED_ERROR)
    assert record.levelno == logging.CRITICAL
    assert record.exc_info is not None
    assert vars(record)["error_id"] in outcome.err


def test_errors_are_also_json_with_json(calls: Calls) -> None:
    outcome = _run(
        _app(calls, {"status": SettingsError("setting_unknown", key="x")}), "status", "--json"
    )
    assert json.loads(outcome.out) == {
        "schema_version": 1,
        "error": {
            "message": "There is no setting x.",
            "exit_code": 3,
            "error_id": None,
            "argument": None,
        },
    }


def test_ctrl_c_aborts_with_130(calls: Calls) -> None:
    outcome = _run(_app(calls, {"status": KeyboardInterrupt()}), "status")
    assert outcome == Outcome(130, "", "Interrupted.\n")


def test_run_started_and_finished_are_logged(
    calls: Calls, events: pytest.LogCaptureFixture
) -> None:
    _run(_app(calls), "set", "log.level")
    started = next(r for r in events.records if r.msg is Event.RUN_STARTED)
    finished = next(r for r in events.records if r.msg is Event.RUN_FINISHED)
    expected = {
        "version": "1.2.3",
        "command": "set",
        "arg_key": "log.level",
        "arg_value": None,
        "arg_reset": False,
        "config_sources": "app_config.yaml",
    }
    assert {key: vars(started)[key] for key in expected} == expected
    assert vars(finished)["exit_code"] == 0
    assert isinstance(vars(finished)["ms"], int)


def test_a_confirmation_without_terminal_and_without_yes_is_refused(calls: Calls) -> None:
    outcome = _run(_app(calls), "del", "note", "shopping")
    assert outcome.code == ExitCode.USAGE
    assert calls.received == []  # not even the preview, which nobody could answer
    assert outcome.err.startswith("Error: This command needs a confirmation.")


@pytest.mark.parametrize("answer", ["y\n", "YES\n"])
def test_a_confirmed_command_runs_after_the_preview(calls: Calls, answer: str) -> None:
    outcome = _run(_app(calls), "del", "note", "shopping", stdin=Tty(answer))
    assert outcome.code == ExitCode.SUCCESS
    assert [arguments["dry_run"] for _, arguments in calls.received] == [True, False]
    assert outcome.out == "deleted shopping\n"
    assert outcome.err == "would delete shopping\nAre you sure (Y/N)? "


@pytest.mark.parametrize("answer", ["\n", "n\n", ""])
def test_a_refused_confirmation_changes_nothing(calls: Calls, answer: str) -> None:
    outcome = _run(_app(calls), "del", "note", "shopping", stdin=Tty(answer))
    assert outcome.code == ExitCode.ABORTED
    assert [arguments["dry_run"] for _, arguments in calls.received] == [True]


@dataclass(frozen=True, slots=True)
class FingerprintNote(Note):
    """A preview that shows something the yes confirms, as a restore shows another key."""

    def confirmed(self) -> dict[str, object]:
        return {"signed_by": "3f2a 91bc"}


def test_a_yes_confirms_what_the_preview_showed_and_yes_does_not(calls: Calls) -> None:
    """BAK-03: the yes to a restore's preview confirms the key's fingerprint; --yes does not."""
    received: list[dict[str, object]] = []

    def delete(**arguments: object) -> FingerprintNote:
        received.append(arguments)
        return FingerprintNote(str(arguments["title"]), deleted=not arguments["dry_run"])

    app = _app(calls)
    app.actions["del_note"] = delete  # type: ignore[index]
    assert _run(app, "del", "note", "shopping", stdin=Tty("y\n")).code == ExitCode.SUCCESS
    assert [arguments.get("signed_by") for arguments in received] == [None, "3f2a 91bc"]
    received.clear()
    assert _run(app, "del", "note", "shopping", "--yes").code == ExitCode.SUCCESS
    assert [arguments.get("signed_by") for arguments in received] == [None]


# aquarium:begin language de
def test_german_confirmations_accept_ja(calls: Calls) -> None:
    outcome = _run(_app(calls, language="de"), "del", "note", "shopping", stdin=Tty("ja\n"))
    assert outcome.code == ExitCode.SUCCESS


# aquarium:end language de


def test_yes_skips_the_question_and_dry_run_skips_the_change(calls: Calls) -> None:
    assert _run(_app(calls), "del", "note", "shopping", "--yes").out == "deleted shopping\n"
    assert _run(_app(calls), "del", "note", "shopping", "-n").out == "would delete shopping\n"
    assert [arguments["dry_run"] for _, arguments in calls.received] == [False, True]


class Starter:
    def __init__(self, app: Application | None, error: Exception | None = None) -> None:
        self.app, self.error = app, error
        self.options: StartOptions | None = None
        self.emergency: UpdateFailedError | None = None

    def start(self, options: StartOptions) -> Application:
        self.options = options
        if self.error:
            raise self.error
        assert self.app is not None
        return self.app

    def fallback_translator(self) -> Translator | None:
        return Translator(TEXTS, "en") if self.app else None

    def serve_failed_update(self, error: UpdateFailedError) -> ExitCode:
        self.emergency = error
        return ExitCode.VERSION


@pytest.mark.parametrize(
    ("argv", "language", "level"),
    [
        (["status"], None, logging.WARNING),
        (["-v", "status", "--lang", "de"], "de", logging.INFO),
        (["-vv", "status"], None, logging.DEBUG),
        (["status", "-q"], None, logging.ERROR),
    ],
)
def test_main_starts_the_program_with_the_global_options(
    calls: Calls, argv: list[str], language: str | None, level: int
) -> None:
    starter = Starter(_app(calls))
    main(argv, starter, Terminal(io.StringIO(), io.StringIO(), io.StringIO()))
    assert starter.options == StartOptions(language, level, peek_settings=False)


class StoppedWhileStarting(Starter):
    """`docker stop` while the start migrates the database."""

    def start(self, options: StartOptions) -> Application:
        os.kill(os.getpid(), signal.SIGTERM)
        return super().start(options)


def test_sigterm_during_the_start_of_serve_ends_it_at_once(calls: Calls) -> None:
    """PID 1 needs its own handler, or the kernel ignores SIGTERM until the kill (CTR-15)."""
    previous = signal.getsignal(signal.SIGTERM)
    try:
        code = main(
            ["serve"],
            StoppedWhileStarting(_app(calls)),
            Terminal(io.StringIO(), io.StringIO(), io.StringIO()),
        )
    finally:
        signal.signal(signal.SIGTERM, previous)
    assert code == ExitCode.ABORTED


def test_a_failed_start_is_reported(calls: Calls) -> None:
    stderr = io.StringIO()
    starter = Starter(
        _app(calls), ConfigError("config_missing", file="/app/config/backend/app_config.yaml")
    )
    code = main(["status"], starter, Terminal(io.StringIO(), io.StringIO(), stderr))
    assert code == ExitCode.CONFIGURATION
    assert re.fullmatch(
        r"Error: The configuration file /app/config/backend/app_config.yaml is missing or cannot "
        r"be read. \(error ID E-[0-9A-F]{4}\)\n",
        stderr.getvalue(),
    )


@pytest.mark.parametrize(
    "error", [ConfigError("config_missing", file="x"), RuntimeError("boom"), PermissionError("p")]
)
def test_health_reports_a_failed_start_as_unhealthy(calls: Calls, error: Exception) -> None:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = main(
        ["health", "--json"], Starter(_app(calls), error), Terminal(io.StringIO(), stdout, stderr)
    )
    assert code == ExitCode.UNEXPECTED
    assert json.loads(stdout.getvalue()) == {
        "schema_version": 1,
        "checks": [{"name": "start", "healthy": False, "required": True}],
        "healthy": False,
    }


def test_an_unexpected_start_failure_gets_an_error_id(
    calls: Calls, events: pytest.LogCaptureFixture
) -> None:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = main(
        ["status", "--json"],
        Starter(_app(calls), KeyError(0)),
        Terminal(io.StringIO(), stdout, stderr),
    )
    assert code == ExitCode.UNEXPECTED
    report = json.loads(stdout.getvalue())["error"]
    assert report["error_id"] in stderr.getvalue()
    record = next(r for r in events.records if r.msg is Event.UNEXPECTED_ERROR)
    assert record.exc_info is not None


def test_an_unknown_language_at_start_is_a_wrong_invocation(calls: Calls) -> None:
    stderr = io.StringIO()
    error = InvocationError("language_unknown", language="fr", available="en, de")
    code = main(
        ["--lang", "fr", "health"],
        Starter(_app(calls), error),
        Terminal(io.StringIO(), io.StringIO(), stderr),
    )
    assert code == ExitCode.USAGE
    assert "error ID" not in stderr.getvalue()


def test_help_and_version_only_peek_at_the_settings(calls: Calls) -> None:
    peeks: dict[str, bool] = {}
    for argv in (["--version"], ["status", "--help"], ["status"]):
        starter = Starter(_app(calls))
        main(argv, starter, Terminal(io.StringIO(), io.StringIO(), io.StringIO()))
        assert starter.options is not None
        peeks[argv[-1]] = starter.options.peek_settings
    assert peeks == {"--version": True, "--help": True, "status": False}


def test_a_failed_update_keeps_serve_running_in_its_emergency_mode(calls: Calls) -> None:
    """DAT-04: `serve` holds the port with the reason; a command reports it and ends."""
    error = UpdateFailedError(
        "update_failed", version="2.0.0", previous="1.0.0", backup="b.tar.gz", detail="x"
    )
    starter = Starter(_app(calls), error)
    terminal = Terminal(io.StringIO(), io.StringIO(), io.StringIO())
    assert main(["serve"], starter, terminal) == ExitCode.VERSION
    assert starter.emergency is error
    assert starter.options is not None
    assert not starter.options.finish_update  # serve records the version after Django's migrations
    stderr = io.StringIO()
    starter = Starter(_app(calls), error)
    code = main(["status"], starter, Terminal(io.StringIO(), io.StringIO(), stderr))
    assert code == ExitCode.VERSION
    assert starter.emergency is None
    assert "version 1.0.0" in stderr.getvalue()


def test_a_failed_start_without_texts_shows_the_raw_error() -> None:
    stderr = io.StringIO()
    code = main(
        ["status"],
        Starter(None, ConfigError("config_missing", file="x")),
        Terminal(io.StringIO(), io.StringIO(), stderr),
    )
    assert code == ExitCode.CONFIGURATION
    assert "config_missing" in stderr.getvalue()


def test_help_for_a_verb_lists_its_commands(calls: Calls) -> None:
    outcome = _run(_app(calls), "dir", "--help")
    assert outcome.code == ExitCode.SUCCESS
    assert outcome.out.startswith("Usage: myprog dir <object> [<arguments>]\n")
    assert "  dir note  list notes\n" in outcome.out
    assert "type note" not in outcome.out


def test_help_json_names_the_error_schema(calls: Calls) -> None:
    catalog = json.loads(_run(_app(calls), "--help", "--json").out)
    error = catalog["error_output_schema"]["properties"]["error"]
    assert error["required"] == ["message", "exit_code", "error_id", "argument"]


# A command with a secret argument (Kind.SECRET): asked, never typed (SEC-09).
EDIT_NOTE = Command(
    verb="edit",
    object="note",
    arguments=(
        Argument("title", Kind.TEXT, positional=True, required=True),
        Argument("code", Kind.SECRET, required=True),
    ),
    examples=("edit note shopping",),
    result=SettingsView,
    exit_codes=(ExitCode.SUCCESS, ExitCode.USAGE),
    level=Level.ADMIN,
    changes_data=True,
)
SECRET_TEXTS = {
    "command.edit_note.summary": "lock a note",
    "command.edit_note.description": "Locks a note with a code.",
    "command.edit_note.arguments.title": "the note",
    "command.edit_note.arguments.code": "the code; asked",
    "secret.code": "Code",
}


def _secret_app(calls: Calls) -> Application:
    app = _app(calls, {"edit_note": VIEW})
    texts = {language: texts | SECRET_TEXTS for language, texts in TEXTS.items()}
    return replace(app, commands=(*CORE, EDIT_NOTE), translator=Translator(texts, "en"))


@pytest.fixture
def edit_renderer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(render.RENDERERS, "edit_note", render.render_settings)


@pytest.mark.usefixtures("edit_renderer")
def test_a_secret_is_asked_twice_on_a_terminal(calls: Calls) -> None:
    run = _run(_secret_app(calls), "edit", "note", "shopping", stdin=Tty("s3cret\ns3cret\n"))
    assert run.code == ExitCode.SUCCESS
    assert run.err.startswith("Code: Code (again): ")
    assert calls.received == [
        ("edit_note", {"title": "shopping", "code": "s3cret", "dry_run": False})
    ]


@pytest.mark.usefixtures("edit_renderer")
def test_without_a_terminal_a_secret_is_one_line_of_stdin(calls: Calls) -> None:
    run = _run(_secret_app(calls), "edit", "note", "shopping", stdin=io.StringIO("s3cret\r\n"))
    assert run.code == ExitCode.SUCCESS
    assert run.err == ""
    assert calls.received[0][1]["code"] == "s3cret"


@pytest.mark.parametrize(
    ("terminal", "typed", "message"),
    [
        (Tty, "one\ntwo\n", "Code: the two entries differ."),
        (Tty, "\n\n", "Code: nothing was entered."),
        (Tty, "", "Code: nothing was entered."),
        (io.StringIO, "", "Code: nothing was entered."),
    ],
)
def test_a_differing_or_missing_secret_is_a_wrong_invocation(
    calls: Calls, terminal: type[io.StringIO], typed: str, message: str
) -> None:
    run = _run(_secret_app(calls), "edit", "note", "shopping", stdin=terminal(typed))
    assert run.code == ExitCode.USAGE
    assert message in run.err
    assert calls.received == []


def test_a_secret_never_stands_on_the_command_line(calls: Calls) -> None:
    app = _secret_app(calls)
    for argv in (["shopping", "s3cret"], ["shopping", "--code", "s3cret"]):
        assert _run(app, "edit", "note", *argv, stdin=Tty("x\nx\n")).code == ExitCode.USAGE
    assert calls.received == []
    help_text = _run(app, "edit", "note", "--help").out
    assert "Usage: myprog edit note <title>\n" in help_text
    assert "  (code)   the code; asked" in help_text
    described = json.loads(_run(app, "edit", "note", "--help", "--json").out)
    assert described["arguments"][1]["kind"] == "secret"


def test_the_secret_is_not_logged_with_the_arguments(
    calls: Calls, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setitem(render.RENDERERS, "edit_note", render.render_settings)
    caplog.set_level(logging.INFO)
    _run(_secret_app(calls), "edit", "note", "shopping", stdin=io.StringIO("s3cret\n"))
    (started,) = [record for record in caplog.records if record.msg is Event.RUN_STARTED]
    assert started.__dict__["arg_title"] == "shopping"
    assert "arg_code" not in started.__dict__
    assert "s3cret" not in caplog.text


RELAY = Command(
    verb="relay",
    object=None,
    arguments=(Argument("words", Kind.REST),),
    examples=("relay check --help",),
    result=None,
    exit_codes=(ExitCode.SUCCESS, ExitCode.UNEXPECTED, ExitCode.USAGE),
    level=Level.ADMIN,
    session=True,
)


def _relay_app(calls: Calls, received: list[tuple[str, ...]]) -> Application:
    def relay(_app: Application, _terminal: Terminal, words: Sequence[str]) -> ExitCode:
        received.append(tuple(words))
        return ExitCode.SUCCESS

    app = _app(calls)
    texts = {
        language: texts
        | {
            "command.relay.summary": "hand words on",
            "command.relay.description": "Hands every word on.",
            "command.relay.arguments.words": "the words",
        }
        for language, texts in TEXTS.items()
    }
    return replace(
        app,
        commands=(*CORE, RELAY),
        sessions={**app.sessions, "relay": relay},
        translator=Translator(texts, "en"),
    )


def test_the_words_after_a_rest_command_go_on_unchanged(calls: Calls) -> None:
    """`manage` hands Django even `--help` and `-v`; options of the program come before it."""
    received: list[tuple[str, ...]] = []
    app = _relay_app(calls, received)
    run = _run(app, "-q", "relay", "check", "--help", "-v", "--json")
    assert (run.code, run.out) == (ExitCode.SUCCESS, "")
    assert received == [("check", "--help", "-v", "--json")]
    assert _run(app, "relay").code == ExitCode.SUCCESS
    assert received == [("check", "--help", "-v", "--json"), ()]
    assert _run(app, "--bogus", "relay", "check").code == ExitCode.USAGE
    assert "myprog relay [<words> ...]" in _run(app, "--help", "relay").out
    assert _run(app, "relay", "--help").out == ""
    assert received[-1] == ("--help",)


def test_the_program_reads_only_the_words_up_to_a_rest_command() -> None:
    commands = (*CORE, RELAY)
    assert program_words(["-v", "relay", "x", "-q"], commands) == ["-v", "relay"]
    assert program_words(["--lang", "de", "relay"], commands) == ["--lang", "de", "relay"]
    assert program_words(["status", "-q"], commands) == ["status", "-q"]
    assert program_words([], commands) == []


def test_the_help_names_the_rest_as_words() -> None:
    (argument,) = RELAY.arguments
    assert usage("myprog", RELAY) == "myprog relay [<words> ...]"
    assert argument_label(argument) == "<words> ..."


def test_control_characters_in_names_reach_the_terminal_escaped() -> None:
    """SEC-01: a file name cannot set the window title, clear the screen or reverse text."""
    stdout, stderr = io.StringIO(), io.StringIO()
    output = Output(stdout, stderr, Translator(TEXTS, "en"), no_color=True)
    output.lines(["a\x1b]0;title\x07b.txt\tok", "plain", "x\nError: forged"])
    output.notes(["x\ry"])
    output.error("/data/x\x1b[2J\u202ey")
    assert stdout.getvalue() == "a\\u001b]0;title\\u0007b.txt\tok\nplain\nx\\u000aError: forged\n"
    assert stderr.getvalue() == "x\\u000dy\nError: /data/x\\u001b[2J\\u202ey\n"


def test_json_output_escapes_what_json_dumps_leaves_raw() -> None:
    stdout = io.StringIO()
    Output(stdout, io.StringIO(), Translator(TEXTS, "en"), no_color=True).json(
        {"name": "a\x9b\u202e\U000e0001b\n"}
    )
    assert json.loads(stdout.getvalue()) == {"name": "a\x9b\u202e\U000e0001b\n"}
    assert "\\u009b\\u202e\\udb40\\udc01b\\n" in stdout.getvalue()


def test_the_error_prefix_keeps_its_color_on_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    stderr = Answer()
    Output(io.StringIO(), stderr, Translator(TEXTS, "en"), no_color=False).error("x\x1by")
    assert stderr.getvalue() == "\x1b[1;31mError:\x1b[0m x\\u001by\n"


def test_a_service_logs_at_the_level_of_the_settings(calls: Calls) -> None:
    """LOG-04: `serve` without -v or -q leaves the stderr level to `log.level`."""
    starter = Starter(_app(calls))
    terminal = Terminal(io.StringIO(), io.StringIO(), io.StringIO())
    main(["serve"], starter, terminal)
    assert starter.options == StartOptions(None, None, finish_update=False, django=False)
    main(["serve", "-v"], starter, terminal)
    assert starter.options == StartOptions(None, logging.INFO, finish_update=False, django=False)


@pytest.mark.parametrize(
    ("argv", "django"),
    [
        (["status"], True),
        (["shell"], True),
        (["restore", "x.tar.gz"], True),
        (["serve"], False),
        (["health"], False),
        (["--help"], False),
        (["--version"], False),
    ],
)
def test_django_is_set_up_for_every_command_but_serve_health_help_and_version(
    calls: Calls, argv: list[str], *, django: bool
) -> None:
    """DAT-03: `serve` (PID 1) and the quick answers load no Django."""
    starter = Starter(_app(calls))
    main(argv, starter, Terminal(io.StringIO(), io.StringIO(), io.StringIO()))
    assert starter.options is not None
    assert starter.options.django is django


def test_a_mark_is_flair_for_a_terminal_and_the_words_stay_the_same(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI-12: ✔ and ✖ lead a message at a terminal only; a pipe and -q get the words alone."""
    monkeypatch.setenv("NO_COLOR", "1")
    texts = Translator(TEXTS, "en")
    pipe, terminal, quiet = io.StringIO(), Answer(), Answer()
    Output(io.StringIO(), pipe, texts, no_color=False).mark("cli.job_finished", ok=True, job=7)
    Output(io.StringIO(), terminal, texts, no_color=False).mark("cli.job_finished", ok=True, job=7)
    Output(io.StringIO(), terminal, texts, no_color=False).mark("cli.job_failed", ok=False, job=8)
    Output(io.StringIO(), quiet, texts, no_color=False, quiet=True).mark(
        "cli.job_finished", ok=True, job=7
    )
    assert pipe.getvalue() == "Job 7 is finished.\n"
    assert terminal.getvalue() == (
        "\N{HEAVY CHECK MARK} Job 7 is finished.\n"
        "\N{HEAVY BALLOT X} Job 8 failed; type job 8 shows why.\n"
    )
    assert quiet.getvalue() == "Job 7 is finished.\n"


def test_a_hint_follows_the_error_and_a_file_name_cannot_forge_markup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`[bold]` is no markup and a control character is escaped, though rich draws the line."""
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.setenv("TERM", "xterm-256color")
    stderr = Answer()
    output = Output(io.StringIO(), stderr, Translator(TEXTS, "en"), no_color=False)
    output.error("[bold red]x[/] \x1b[2J")
    output.hint("cli.hint_help", program="myprog")
    shown = re.sub(r"\x1b\[[0-9;]*m", "", stderr.getvalue())
    assert shown == "Error: [bold red]x[/] \\u001b[2J\nHint: myprog --help lists every command\n"
    assert "\x1b[2J" not in stderr.getvalue()


def test_a_warning_with_a_number_comes_between_the_preview_and_the_question(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI-12: `17 values will be replaced!` above `Are you sure (Y/N)?`."""
    monkeypatch.setitem(WARNINGS, "del_note", lambda _preview: ("warning.import", 17))
    outcome = _run(_app(calls), "del", "note", "shopping", stdin=Tty("y\n"))
    assert outcome.err == (
        "would delete shopping\n17 values will be replaced!\nAre you sure (Y/N)? "
    )


def test_a_list_ends_with_its_footer_at_a_terminal_only(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setitem(FOOTERS, "dir_note", lambda _result, _t: "3 note(s)")
    app = _app(calls, {"dir_note": VIEW})
    stderr = Tty()
    execute(app, ["dir", "note", "/data"], Terminal(io.StringIO(), io.StringIO(), stderr))
    assert stderr.getvalue() == "3 note(s)\n"
    assert _run(app, "dir", "note", "/data").err == ""  # a pipe
