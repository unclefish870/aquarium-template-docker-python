"""The state file of `serve`: what it supervises and measured, for the other processes (CTR-15).

`serve` writes it every half second into the temporary folder, one file per config volume, so that
two programs on different data never read each other's state. `health` reads which children run
and on which port the web answers; the stewards which web workers run and which are drained; the job
slots read the emergency stage and the cores the capacity regulator leaves them (CTR-16); `status`
and `/metrics` read the cores, the workers, the threads and the regulator (LOG-13). The file is
gone while `serve` does not run.
"""

import hashlib
import json
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.platform.files import parse_json

# The children's names: the web workers `web-1`, `web-2` …, the steward on each port, and the
# steward of the command line, the jobs and the schedules on its socket, which ends last.
WEB_PREFIX = "web-"
STEWARD = "steward"
CLI_STEWARD = "steward-cli"
# The watcher of every process with a database, the first child and among the last to end.
WATCHER = "watcher"
# aquarium:begin variant reef
# The one writer of the program's documents (platform/document_writer.py), among the last to end.
SCRIBE = "scribe"
# aquarium:end variant reef
# aquarium:begin block external-access
MCP_STEWARD = "steward-mcp"
# aquarium:end block external-access
STEWARDS = (
    STEWARD,
    MCP_STEWARD,  # aquarium:block external-access
)
# The steps of a restore's switch (`ServeState.restoring`): the processes with a database end,
# then the switch runs (platform/restore_handover.py).
RESTORE_STOPPING = "stopping"
RESTORE_SWITCHING = "switching"


def state_path(config: Path, folder: Path | None = None) -> Path:
    """The state file of the `serve` that works on `config`, in the temporary folder."""
    digest = hashlib.sha256(str(config).encode()).hexdigest()[:16]
    return (folder or Path(tempfile.gettempdir())) / f"aquarium-serve-{digest}.json"


@dataclass(frozen=True, slots=True)
class ServeState:
    """One round of `serve`.

    Attributes:
        children: The names of every child `serve` runs now (`web-1` …, `worker`, `mcp` and
            `steward-mcp` with access from outside, `steward`); `health` wants each of them running.
            A web worker being drained is not among them.
        pids: The process IDs of the running children, by name, those being drained too.
        draining: The web workers being drained: the steward sends them nothing new, and `serve`
            ends each once its requests are done.
        failed: A child crashed too often; `serve` is ending.
        stopping: `serve` ends its children; the watcher ends none of them meanwhile.
        generation: The watcher's generation: it counts up with every recovery after a freeze.
        recovering: The watcher ended every process with a database after a freeze, and the
            database has not answered again yet.
        update_failed: An update failed; `serve` answers every request with 503 (DAT-04).
        restoring: The step of a restore's switch: `stopping` (every process with a database
            ends, the stewards hold the requests), `switching` (the switch runs), empty otherwise
            (platform/restore_handover.py).
        port: The port the web's steward listens on.
        cores: The usable cores measured at the start.
        quota: The cgroup CPU quota read, `None` without one.
        workers: The web workers that take requests now.
        workers_by_cores: The most web workers: one per usable core, at least 2.
        threads_limit: The most threads per web worker.
        threads: The threads of all web workers now, `None` until measured.
        regulator: What the capacity regulator does now (platform/regulator.py), empty until it
            decided.
        regulator_change: Its last step (`up`, `down`, `renew`), empty before the first.
        regulator_why: Why it took that step (`queue`, `threads`, `cpu`, `low_load`, ...).
        stage: The stage of the memory emergency mode, 0 for normal.
        job_cores: The cores the jobs may use now, 0 until the regulator decided.
        web_first: The web wants more workers and the CPU is full: no job starts beside others.
        memory_used: Bytes in use, `None` when they cannot be read.
        memory_limit: The limit of the container or the machine.
        memory_pressure: PSI "some" of memory, percent over 60 seconds.
        memory_reclaimable: What the caches hold above their least: room they give back for a
            job (platform/memory_regulator.py).
        steward_requests: The most requests the web's steward holds at once, by the memory.
        mcp_steward_requests: The same for MCP's steward with access from outside, 0 without.
        steward_reserve: What the stewards' requests may take with a whole body each, kept free of
            the caches.
        caches_used: What the caches hold together, `None` before the memory regulator decided.
        caches_budget: What the memory regulator allows them together.
        # aquarium:begin part rack-cache
        rack_most: The most the rack cache may hold: half its tmpfs; from the start on.
        cache_tmpfs: The size of the rack cache's tmpfs, its ceiling; from the start on.
        # aquarium:end part rack-cache
    """

    children: list[str] = field(default_factory=list)
    pids: dict[str, int] = field(default_factory=dict)
    draining: list[str] = field(default_factory=list)
    failed: bool = False
    stopping: bool = False
    generation: int = 0
    recovering: bool = False
    update_failed: bool = False
    restoring: str = ""
    port: int = 0
    cores: int = 0
    quota: str | None = None
    workers: int = 0
    workers_by_cores: int = 0
    threads_limit: int = 0
    threads: int | None = None
    regulator: str = ""
    regulator_change: str = ""
    regulator_why: str = ""
    stage: int = 0
    job_cores: int = 0
    web_first: bool = False
    memory_used: int | None = None
    memory_limit: int | None = None
    memory_pressure: float | None = None
    memory_reclaimable: int = 0
    steward_requests: int = 0
    mcp_steward_requests: int = 0  # aquarium:block external-access
    steward_reserve: int = 0
    caches_used: int | None = None
    caches_budget: int | None = None
    # aquarium:begin part rack-cache
    rack_most: int | None = None
    cache_tmpfs: int | None = None
    # aquarium:end part rack-cache

    def write(self, path: Path) -> None:
        """Replaces the file atomically, so that a reader never sees half of it.

        Raises:
            OSError: The temporary folder cannot be written.
        """
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(asdict(self), sort_keys=True), encoding="utf-8")
        temporary.replace(path)


def read_state(path: Path) -> ServeState | None:
    """The state `serve` wrote last; `None` while `serve` does not run.

    Raises:
        ValueError: The file exists but is not a state of this program.
        OSError: The file exists but cannot be read.
    """
    try:
        raw = parse_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f"{path} holds no state")
    known = {name: value for name, value in raw.items() if name in ServeState.__dataclass_fields__}
    wrong = [name for name, value in known.items() if not _fits(name, value)]
    if wrong:
        raise ValueError(f"{path}: {wrong[0]} has the wrong type")
    return ServeState(**known)


# The types of the fields, as JSON brings them; `None` is allowed where the field allows it.
_INTEGERS = frozenset(
    {
        "port",
        "cores",
        "workers",
        "workers_by_cores",
        "threads_limit",
        "stage",
        "generation",
        "job_cores",
        "memory_reclaimable",
        "steward_requests",
        "mcp_steward_requests",  # aquarium:block external-access
        "steward_reserve",
    }
)
_OPTIONAL_INTEGERS = frozenset(
    {
        "threads",
        "memory_used",
        "memory_limit",
        "caches_used",
        "caches_budget",
        # aquarium:begin part rack-cache
        "rack_most",
        "cache_tmpfs",
        # aquarium:end part rack-cache
    }
)


def _fits(name: str, value: object) -> bool:
    if name in _INTEGERS or name in _OPTIONAL_INTEGERS:
        none_allowed = name in _OPTIONAL_INTEGERS and value is None
        return none_allowed or (isinstance(value, int) and not isinstance(value, bool))
    if name == "pids":
        return isinstance(value, dict) and all(
            isinstance(key, str) and isinstance(pid, int) for key, pid in value.items()
        )
    if name in {"children", "draining"}:
        return isinstance(value, list) and all(isinstance(child, str) for child in value)
    if name in {"failed", "stopping", "recovering", "update_failed", "web_first"}:
        return isinstance(value, bool)
    if name in {"quota", "regulator", "regulator_change", "regulator_why", "restoring"}:
        return isinstance(value, str) or (value is None and name == "quota")
    return value is None or isinstance(value, int | float)  # memory_pressure
