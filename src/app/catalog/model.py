"""The shape of a catalog entry (CLI-02): what parser, shell, MCP server and docs need."""

from dataclasses import dataclass
from enum import StrEnum

from app.kernel.exit_codes import ExitCode


class Level(StrEnum):
    """Permission level of a command; MCP profiles expose commands up to their level (MCP-02)."""

    READ = "read"
    OPERATE = "operate"
    ADMIN = "admin"


class Kind(StrEnum):
    """The value type of an argument."""

    TEXT = "text"
    INTEGER = "integer"  # zero or more
    PATH = "path"
    CHOICE = "choice"
    FLAG = "flag"  # an option without a value
    # Never on the command line, where shell history and process lists would keep it (SEC-09): the
    # CLI asks for it without echo, twice, or reads one line from standard input without a terminal.
    SECRET = "secret"  # noqa: S105 - the name of a kind, no secret
    # Every word after the command, handed on unchanged (`manage`); the program's own options stand
    # before the command. Only a session has one, as its last argument.
    REST = "rest"


@dataclass(frozen=True, slots=True)
class Argument:
    """A positional argument or an option of one command.

    Texts come from i18n: `command.<command key>.arguments.<name>`.

    Attributes:
        name: Lowercase, words joined by hyphens (CLI-03); an option is written `--<name>`.
        kind: The value type.
        positional: An identifier or path given without a name (CLI-10: at most two per command).
        required: The argument must be given.
        default: The value when it is not given; `None` means "not given".
        choices: The allowed values of a `CHOICE`.
    """

    name: str
    kind: Kind
    positional: bool = False
    required: bool = False
    default: str | int | bool | None = None
    choices: tuple[str, ...] = ()

    @property
    def parameter(self) -> str:
        """The name of the use case's parameter."""
        return self.name.replace("-", "_")


@dataclass(frozen=True, slots=True)
class Command:
    """One command of the catalog.

    Texts come from i18n: `command.<key>.summary` and `command.<key>.description`.

    Attributes:
        verb: The verb (CLI-04).
        object: The object type, singular; `None` for commands with exactly one target.
        arguments: Positional arguments first, then options.
        examples: Calls without the program name, at least one.
        result: The dataclass the use case returns; its fields are the `--json` output. `None` for
            sessions.
        schema_version: The version of the `--json` output; raised when the result changes
            incompatibly.
        exit_codes: The exit codes the command can end with.
        level: The permission level.
        changes_data: The command changes data; it then supports `--dry-run`.
        deletes_data: The command deletes or overwrites data.
        confirm: The command asks before it changes anything (CLI-07).
        open_world: The command reaches outside the program: external tools or the network (MCP-03).
        session: The command starts a server or a session (`shell`, `serve`, `mcp`); it has no use
            case to call and is no MCP tool (MCP-01).
        prepares_data: The program brings its data up to date before the command: settings
            file, database migrations (DAT-04). Off for commands that must work on data of any
            version, such as `health` and `restore`, which rolls back after a failed update.
        service: The command runs until it is stopped, such as `serve`; it logs to stderr at
            `log.level`, not only warnings like a single command (LOG-04).
        checks_volume: The program checks the data volume before the command (CTR-13). Off only
            for `health`, which Docker calls every half minute and which checks the folder itself.
    """

    verb: str
    object: str | None
    arguments: tuple[Argument, ...]
    examples: tuple[str, ...]
    result: type | None
    exit_codes: tuple[ExitCode, ...]
    level: Level
    schema_version: int = 1
    changes_data: bool = False
    deletes_data: bool = False
    confirm: bool = False
    open_world: bool = False
    session: bool = False
    prepares_data: bool = True
    service: bool = False
    checks_volume: bool = True

    @property
    def name(self) -> str:
        """The command as typed, for example `dir job`."""
        return f"{self.verb} {self.object}" if self.object else self.verb

    @property
    def key(self) -> str:
        """The identifier of texts, use case and MCP tool, for example `dir_job` (MCP-01)."""
        return f"{self.verb}_{self.object}" if self.object else self.verb

    @property
    def dry_run(self) -> bool:
        """Whether the command takes `--dry-run`: every command that changes data (CLI-07)."""
        return self.changes_data


@dataclass(frozen=True, slots=True)
class ErrorReport:
    """A failed command in `--json` output: `{"schema_version": 1, "error": {...}}` (CLI-06).

    Attributes:
        message: The translated message.
        exit_code: The exit code (ARC-11).
        error_id: The error ID (LOG-05); `None` for a rejected input.
    """

    message: str
    exit_code: int
    error_id: str | None


@dataclass(frozen=True, slots=True)
class ErrorOutput:
    """The `--json` output of every failed command; its schema is part of `--help --json`."""

    error: ErrorReport


ERROR_SCHEMA_VERSION = 1
