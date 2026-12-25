"""The shape of a catalog entry (CLI-02): what parser, shell, MCP server and docs need."""

import builtins
import keyword
import shlex
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.kernel.exit_codes import ExitCode


class Level(StrEnum):
    """Permission level of a command; MCP profiles expose commands up to their level (MCP-02)."""

    READ = "read"
    OPERATE = "operate"
    ADMIN = "admin"


class Grant(StrEnum):
    """Who may run a command: the account's role decides, every account may, or `admin` alone."""

    # The account's role grants it: a fixed role by its level, a custom role by its rights.
    ROLE = "role"
    # Every account, for itself; the use case lets only administrators reach other accounts.
    OWN = "own"
    # The management of accounts and roles: the fixed role `admin` only, never a custom role.
    MANAGE = "manage"


# The largest whole number an argument takes: SQLite stores 64 bits; a larger one is a wrong call.
MAX_INTEGER = 2**63 - 1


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
        masked: The audit log never shows the value (LOG-14), as that of a `SECRET`; for a value
            that may stand on the command line but serves only once, such as a confirmation code.
    """

    name: str
    kind: Kind
    positional: bool = False
    required: bool = False
    default: str | int | bool | None = None
    choices: tuple[str, ...] = ()
    masked: bool = False

    @property
    def parameter(self) -> str:
        """The name of the use case's parameter; `from` becomes `from_`, as Python wants it."""
        name = self.name.replace("-", "_")
        return f"{name}_" if keyword.iskeyword(name) else name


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
        grant: Who may run it beyond the level: through the role, every account for itself, or
            the fixed role `admin` alone (UI-04).
        changes_data: The command changes data; it then supports `--dry-run`.
        deletes_data: The command deletes or overwrites data.
        confirm: The command asks before it changes anything (CLI-07).
        open_world: The command reaches outside the program: external tools or the network (MCP-03).
        idempotent: Calling the command again with the same arguments changes nothing more, as
            setting a value or deleting a record does (MCP-03); only for commands that change data.
        session: The command starts a server or a session (`shell`, `serve`, `mcp`); it has no use
            case to call and is no MCP tool (MCP-01).
        prepares_data: The program brings its data up to date before the command: settings
            file, database migrations (DAT-04). Off for commands that must work on data of any
            version, such as `health` and `restore`, which rolls back after a failed update.
        service: The command runs until it is stopped, such as `serve`; it logs to stderr at
            `log.level`, not only warnings like a single command (LOG-04).
        checks_volume: The program checks that the data volume is mounted before the command
            (CTR-13). Off only for `health`, which Docker calls every half minute. The config
            volume and the rack cache are checked before every command.
        requester: The use case gets who asks as `requester` (a `Requester`): the signed-in
            account, or the terminal, which counts as an administrator.
        approval: The use case gets a person's approval as `approval` (an `Approval`), `None`
            until there is one; it asks with `ApprovalNeededError`, and its job waits (DAT-10).
            Only for a queued command that is no task with items.
        reauthenticate: In the web interface and the API the account confirms its own password
            first, valid for a few minutes (SEC-09); never an MCP tool (MCP-02).
        versioned: The command changes a record that carries a version: the use case gets
            the version the caller read as `version` and refuses a change if the record moved on
            (`ChangedMeanwhileError`); the API needs it as `If-Match` and answers 412.
        reads_without: Without these arguments the command only reads, as `set` and `set <key>`
            do; the API offers that form as `GET` as well.
        calls_per_minute: How often one account may call the command per minute through the API
            (UI-18); `None` for no limit. Only for commands that are expensive to answer.
        long: The command is no job, but may work longer than the ten seconds of a request:
            the request watch gives it `LONG_SECONDS` of entrypoints/cli/calls.py (DAT-11).
        queued: The command can run longer than a request may take: it is a job in the queue,
            run by a job process (DAT-10). The CLI waits for it, the API answers
            `202` with the job; a dry run still runs at once.
        time_limit: Minutes a queued job may run before it is stopped like `stop job` (DAT-10);
            `None` for no limit.
        repeatable: Running the command again after an interruption does no harm, so that an
            interrupted job is queued again at the next start (DAT-10).
        replaces_data: The command replaces the program's data, the queue included (`restore`);
            its job is entered again afterward.
        retries: Attempts after the first when a queued job fails with exit code 4, an outside
            tool or target that failed, usually for a while; 0 for none.
        exclusive: A queued job of the command runs alone: it starts when nothing else runs, and
            nothing starts while it runs.
        schedulable: A schedule may run the command (DAT-16); never `serve`, `shell`, `manage`,
            commands with secret arguments or commands that act for the one who asks.
        confirm_target: The argument that holds a command line, as `new schedule` has: the
            command asks first, with a dry run, when the command of that line deletes data.
        exports: The key of the list whose rows the command writes as CSV, `dir_job` for
            `export job` (DAT-06); its arguments and their texts are the list's filters.
        function: The ID of the function in `docs/functional-spec.md` the command offers, for
            example `F-IMPORT-01` (DOC-05); the commands of Aquarium Core have none.
    """

    verb: str
    object: str | None
    arguments: tuple[Argument, ...]
    examples: tuple[str, ...]
    result: type | None
    exit_codes: tuple[ExitCode, ...]
    level: Level
    grant: Grant = Grant.ROLE
    schema_version: int = 1
    changes_data: bool = False
    deletes_data: bool = False
    confirm: bool = False
    open_world: bool = False
    idempotent: bool = False
    session: bool = False
    prepares_data: bool = True
    service: bool = False
    checks_volume: bool = True
    requester: bool = False
    approval: bool = False
    reauthenticate: bool = False
    versioned: bool = False
    reads_without: tuple[str, ...] = ()
    calls_per_minute: int | None = None
    long: bool = False
    queued: bool = False
    time_limit: int | None = None
    repeatable: bool = False
    replaces_data: bool = False
    retries: int = 0
    exclusive: bool = False
    schedulable: bool = False
    confirm_target: str | None = None
    exports: str | None = None
    function: str | None = None
    # aquarium:begin block external-access
    # Never through an access from outside or MCP, whatever its role: the management of the
    # accesses themselves (UI-18, MCP-02).
    inside_only: bool = False
    # It changes the schedules: an MCP tool only with `mcp.schedule_changes` (MCP-02, DAT-16).
    changes_schedules: bool = False
    # aquarium:end block external-access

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

    @property
    def paged(self) -> bool:
        """Whether the command lists in pages, with `--after` and `--limit`: every `dir`."""
        return self.verb == "dir"

    def argument_text(self, argument: Argument) -> str:
        """The text key of an argument; an export uses those of its list."""
        return f"command.{self.exports or self.key}.arguments.{argument.name}"

    def only_reads(self, arguments: Mapping[str, builtins.object]) -> bool:  # `object` is a field
        """Whether this call only reads: none of the arguments of `reads_without` is given.

        Such a call, `set <key>` for example, changes nothing and is not audited (LOG-14).
        """
        given = [arguments.get(a.parameter) for a in self.arguments if a.name in self.reads_without]
        return bool(given) and all(value is None or value is False for value in given)


def named(line: str, commands: Sequence[Command]) -> Command | None:
    """The command a command line names, by its words alone; `None` if it names none."""
    try:
        words = [word for word in shlex.split(line) if not word.startswith("-")]
    except ValueError:
        return None
    if not words:
        return None
    with_object = [c for c in commands if c.verb == words[0] and c.object is not None]
    if with_object:
        return next((c for c in with_object if len(words) > 1 and c.object == words[1]), None)
    return next((c for c in commands if c.verb == words[0] and c.object is None), None)


def asks_first(
    command: Command, arguments: Mapping[str, object], commands: Sequence[Command]
) -> bool:
    """Whether the command needs a confirmation for these arguments (CLI-07)."""
    if command.confirm:
        return True
    if command.confirm_target is None:
        return False
    line = arguments.get(command.confirm_target)
    target = named(line, commands) if isinstance(line, str) else None
    return target is not None and target.deletes_data


@dataclass(frozen=True, slots=True)
class ErrorReport:
    """A failed command in `--json` output: `{"schema_version": 1, "error": {...}}` (CLI-06).

    Attributes:
        message: The translated message.
        exit_code: The exit code (ARC-11).
        error_id: The error ID (LOG-05); `None` for a rejected input.
        argument: The argument the error is about, so that a form marks its field (UI-08);
            `None` when it concerns the call as a whole.
    """

    message: str
    exit_code: int
    error_id: str | None
    argument: str | None = None


@dataclass(frozen=True, slots=True)
class ErrorOutput:
    """The `--json` output of every failed command; its schema is part of `--help --json`."""

    error: ErrorReport


ERROR_SCHEMA_VERSION = 1
