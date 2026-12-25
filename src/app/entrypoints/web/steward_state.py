"""What the stewards leave for the other processes, without their HTTP client (CTR-15, DAT-11).

There is one steward per way in, each a Granian process of its own: `web` on the published port
sends to the web workers, `mcp` on the port of MCP over the network sends to MCP's Granian, both
with the same code (entrypoints/web/steward.py); `cli` on a Unix socket takes the calls of the
command line, the jobs and the schedules, which run in processes of their own
(entrypoints/cli/steward.py). Which request runs where, every process sees in the one folder of the
marks (`in_flight`). Each leaves its counts, its complaint and its events in files of its own:
`serve` reads the complaints and the spools of events, `/metrics` adds the counts up. This module
loads no `httpx2`, so that `serve` (PID 1) and the command line's parent stay light.
"""

from dataclasses import dataclass, field
from pathlib import Path

from app.kernel.paths import AppPaths
from app.platform.files import parse_json
from app.platform.serve_state import WEB_PREFIX, ServeState, state_path
from app.platform.watcher_state import state_file

# The ways in, each with a steward of its own.
WEB = "web"
# aquarium:begin block external-access
MCP = "mcp"
# aquarium:end block external-access
CLI = "cli"
ROLES = (
    WEB,
    MCP,  # aquarium:block external-access
    CLI,
)
# The socket of the command line's steward, beside those of the workers.
CLI_SOCKET = "steward-cli"
# Where the stewards and the watcher find their settings from `serve`: the threads of a worker and
# the log settings.
STEWARD_VARIABLE = "AQUARIUM_STEWARD"


@dataclass(frozen=True, slots=True)
class Places:
    """Where a steward finds its workers and leaves what `serve` reads.

    Attributes:
        role: The way in: `web`, `mcp` or `cli`.
        sockets: The Unix sockets of the workers, `<n>.sock` for `web-<n>`, `mcp.sock` for MCP,
            and the command line's steward's own, `steward-cli.sock`.
        in_flight: The marks of the requests the workers run (entrypoints/web/stewarded.py).
        state: The state file of `serve` (platform/serve_state.py).
        counts: The counts for `/metrics`.
        complaint: Written while a request waits too long.
        spool: The warnings and errors for the event table.
        watcher: The watcher's state file: why it ended a process (platform/watcher_state.py).
    """

    role: str
    sockets: Path
    in_flight: Path
    state: Path
    counts: Path
    complaint: Path
    spool: Path
    watcher: Path


@dataclass(slots=True)
class Counts:
    """What the steward counted since it started, for `/metrics`.

    The command line's steward counts its calls as requests, a call started again after its
    process ended as resent, and the calls that run now as its workers.

    Attributes:
        requests: The requests it took.
        resent: The requests it had to send more than once.
        lost: The tries that brought no answer, by why: `ended` (the worker ended), `recovered`
            (the watcher ended the worker after a freeze, because it answered no more, or after
            its longest life),
            `undelivered` (never begun), `refused` (no connection), `unmarked` (not the program's
            answer), `unavailable` (503 of a worker).
        held: The requests that waited for a worker.
        gave_up: The requests answered 503 after `DEADLINE_SECONDS`.
        poison: The requests answered 500 after ending a worker `WORKER_ENDS` times.
        too_large: The requests refused with 413.
        resumed: The answers it continued on another worker after theirs ended in the middle.
        wait_seconds: The time requests waited in the steward before the try that answered.
        waited: How many requests that time is about.
        answered: The answers that began, and `answer_seconds` the time until they began.
        workers: The workers it sends to now.
        open: The requests open at each worker now, by name, without the answers that flow.
        streams: The answers that flow from each worker now, by name; they continue elsewhere.
        outside: The threads of each worker that wait outside the program now, by name, for
            another service through a gateway (platform/waiting_board.py).
        answers: The answers each worker began since the steward has it, by name.
        delivered: The bytes of answers each worker delivered since the steward has it, by name.
        draining: The workers it sends nothing new to, as `serve` drains them.
        busy: The most requests open at once since the counts were written before.
        short_busy: Of those, the most short requests: their answers did not flow yet, and they
            did not wait outside the program.
        queue_seconds: How long requests have waited for a free worker without a pause; 0 while
            none waits.
    """

    requests: int = 0
    resent: int = 0
    lost: dict[str, int] = field(default_factory=dict)
    held: int = 0
    gave_up: int = 0
    poison: int = 0
    too_large: int = 0
    resumed: int = 0
    wait_seconds: float = 0.0
    waited: int = 0
    answered: int = 0
    answer_seconds: float = 0.0
    workers: int = 0
    open: dict[str, int] = field(default_factory=dict)
    streams: dict[str, int] = field(default_factory=dict)
    outside: dict[str, int] = field(default_factory=dict)
    answers: dict[str, int] = field(default_factory=dict)
    delivered: dict[str, int] = field(default_factory=dict)
    draining: list[str] = field(default_factory=list)
    busy: int = 0
    short_busy: int = 0
    queue_seconds: float = 0.0

    def lose(self, why: str) -> None:
        """Counts a try that brought no answer."""
        self.lost[why] = self.lost.get(why, 0) + 1


def read_counts(path: Path) -> Counts | None:
    """The counts the steward wrote last; `None` without the file or with a damaged one."""
    try:
        raw = parse_json(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(raw, dict):
        return None
    try:
        return Counts(**{k: v for k, v in raw.items() if k in Counts.__dataclass_fields__})
    except TypeError:
        return None


def places_of(paths: AppPaths, role: str = WEB) -> Places:
    """The places of one steward of a program."""
    return Places(
        role=role,
        sockets=paths.sockets,
        in_flight=paths.in_flight,
        state=state_path(paths.config),
        counts=paths.steward / f"{role}-counts.json",
        complaint=paths.steward / f"{role}-complaint.json",
        spool=paths.steward / f"{role}-events.jsonl",
        watcher=state_file(paths.watcher),
    )


def every_place(paths: AppPaths) -> tuple[Places, ...]:
    """The places of every steward of a program, the web's first."""
    return tuple(places_of(paths, role) for role in ROLES)


def socket_path(sockets: Path, name: str) -> Path:
    """The Unix socket of a child: `<n>.sock` for the web worker `web-<n>`, else `<name>.sock`."""
    return sockets / f"{name.removeprefix(WEB_PREFIX)}.sock"


def targets(role: str, state: ServeState) -> dict[str, int]:
    """The workers of a steward, by name, with their process IDs, as `serve` runs them now.

    The web's steward has every web worker that runs, those being drained too (`state.draining`),
    which get nothing new but finish what they have; MCP's has MCP's Granian; the command line's
    steward sends to nobody.
    """
    if role == CLI:
        return {}
    if role != WEB:
        return {role: state.pids[role]} if role in state.pids else {}
    return {
        name: pid
        for name, pid in state.pids.items()
        if name.startswith(WEB_PREFIX) and name.removeprefix(WEB_PREFIX).isdigit()
    }


def waiting_seconds(complaint: Path) -> float:
    """How long the longest waiting request waits, as the complaint says; 0 without one."""
    try:
        raw = parse_json(complaint.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return 0.0
    seconds = raw.get("seconds") if isinstance(raw, dict) else None
    return float(seconds) if isinstance(seconds, int | float) else 0.0


def cli_socket(paths: AppPaths) -> Path:
    """The Unix socket of the command line's steward."""
    return socket_path(paths.sockets, CLI_SOCKET)


def serve_spool(paths: AppPaths) -> Path:
    """The spool of the events of `serve` itself (PID 1), which opens no database once started."""
    return paths.steward / "serve-events.jsonl"


def watcher_spool(paths: AppPaths) -> Path:
    """The spool of the watcher's events (entrypoints/watcher.py)."""
    return paths.watcher / "events.jsonl"


# aquarium:begin variant reef
def scribe_socket(paths: AppPaths) -> Path:
    """The scribe's Unix socket (platform/document_writer.py)."""
    return paths.sockets / "scribe.sock"


def scribe_spool(paths: AppPaths) -> Path:
    """The spool of the scribe's warnings and errors (LOG-09)."""
    return paths.steward / "scribe-events.jsonl"


def scribe_counts(paths: AppPaths) -> Path:
    """The scribe's counts for `/metrics`."""
    return paths.steward / "scribe-counts.json"


# aquarium:end variant reef
def every_spool(paths: AppPaths) -> tuple[tuple[Path, bool], ...]:
    """Every spool of events of a program, each with whether storing it also notifies (UI-16).

    The stewards and the watcher have no notifications of their own; `serve` sends its own.
    """
    return (
        (serve_spool(paths), False),
        (watcher_spool(paths), True),
        (scribe_spool(paths), True),  # aquarium:variant reef
        *((place.spool, True) for place in every_place(paths)),
    )
