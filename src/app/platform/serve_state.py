"""The state file of `serve`: what it supervises and measured, for the other processes (CTR-15).

`serve` writes it every half second into the temporary folder, one file per config volume, so that
two programs on different data never read each other's state. `health` reads which children run
and on which port the web answers; the job slots read the emergency stage (CTR-16); `status` and
`/metrics` read the cores, the workers and the threads (LOG-13). The file is gone while `serve`
does not run.
"""

import hashlib
import json
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.platform.files import parse_json


def state_path(config: Path, folder: Path | None = None) -> Path:
    """The state file of the `serve` that works on `config`, in the temporary folder."""
    digest = hashlib.sha256(str(config).encode()).hexdigest()[:16]
    return (folder or Path(tempfile.gettempdir())) / f"aquarium-serve-{digest}.json"


@dataclass(frozen=True, slots=True)
class ServeState:
    """One round of `serve`.

    Attributes:
        children: The names of every child `serve` supervises (`web`, `worker`, and `mcp` with
            access from outside); `health` wants each of them running.
        pids: The process IDs of the running children, by name.
        failed: A child crashed too often; `serve` is ending.
        update_failed: An update failed; `serve` answers every request with 503 (DAT-04).
        port: The port Granian listens on.
        cores: The usable cores measured at the start.
        quota: The cgroup CPU quota read, `None` without one.
        workers: The web workers now.
        workers_by_cores: The web workers the cores allow, without the emergency mode.
        threads_limit: The most threads per web worker.
        threads: The threads of all web workers now, `None` until measured.
        stage: The stage of the memory emergency mode, 0 for normal.
        memory_used: Bytes in use, `None` when they cannot be read.
        memory_limit: The limit of the container or the machine.
        memory_pressure: PSI "some" of memory, percent over 60 seconds.
    """

    children: list[str] = field(default_factory=list)
    pids: dict[str, int] = field(default_factory=dict)
    failed: bool = False
    update_failed: bool = False
    port: int = 0
    cores: int = 0
    quota: str | None = None
    workers: int = 0
    workers_by_cores: int = 0
    threads_limit: int = 0
    threads: int | None = None
    stage: int = 0
    memory_used: int | None = None
    memory_limit: int | None = None
    memory_pressure: float | None = None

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
_INTEGERS = frozenset({"port", "cores", "workers", "workers_by_cores", "threads_limit", "stage"})
_OPTIONAL_INTEGERS = frozenset({"threads", "memory_used", "memory_limit"})


def _fits(name: str, value: object) -> bool:
    if name in _INTEGERS or name in _OPTIONAL_INTEGERS:
        none_allowed = name in _OPTIONAL_INTEGERS and value is None
        return none_allowed or (isinstance(value, int) and not isinstance(value, bool))
    if name == "pids":
        return isinstance(value, dict) and all(
            isinstance(key, str) and isinstance(pid, int) for key, pid in value.items()
        )
    if name == "children":
        return isinstance(value, list) and all(isinstance(child, str) for child in value)
    if name == "failed":
        return isinstance(value, bool)
    if name == "quota":
        return value is None or isinstance(value, str)
    return value is None or isinstance(value, int | float)  # memory_pressure
