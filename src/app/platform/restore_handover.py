"""The handover of a prepared restore to whoever switches the databases (BAK-04, DAT-11).

multiwriter names the files its processes share after the database's path (platform/
multiwriter.py): a switch of the files while any process has a database open would leave that
process on the old file and spoil the new one. So a restore runs in two halves. The job of the
restore extracts and checks the backup and makes the safety backup while everything runs; then it
writes this handover and leaves the switch to one that can make sure no process has the databases
open:

- `serve`, when it runs: it holds the stewards' requests, ends every process with a database,
  runs the switch in a child of its own and starts the processes again
  (entrypoints/web/supervisor.py);
- without `serve`, the process that started the job and waits for it, the command line's
  (modules/jobs/application/executor.py).

A pending handover is part of the maintenance mode: no job starts, the web shows the maintenance
page, the event table waits. It lives in the run folder in memory, so that a restart of the
container forgets it; the staging folders it names on /config are then removed as left over.
"""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from app.platform import locks
from app.platform.files import parse_json

# Who switches: `serve`, or the process that started the job.
SERVE = "serve"
CALLER = "caller"
_FILE = "restore.json"
# The jobs command lines queued for a restore, by request ID (`remember_call`).
_CALLS = "restore-calls"


@dataclass(frozen=True, slots=True)
class Handover:
    """A restore whose archive is extracted, checked and backed up, waiting for its switch.

    Attributes:
        by: Who switches: `serve` or `caller`.
        pid: The process that switches, for `caller`; `serve` is found by its instance lock.
        job: The job that prepared it.
        name: The archive's name.
        folder: The staging folder on /config with the backup's files.
        loaded: The staging folder with the external database's part, `None` without one.
        part: That part as the manifest describes it, `None` without one.
        files: How many files the backup restores, for the log.
        safety: The name of the safety backup.
        exit_code: The job's exit code once switched.
        result: The job's result as JSON text, as `--json` writes it.
    """

    by: str
    pid: int
    job: int
    name: str
    folder: str
    loaded: str | None
    part: dict[str, object] | None
    files: int
    safety: str
    exit_code: int
    result: str


def path_of(run: Path) -> Path:
    """The handover's file in the run folder."""
    return run / _FILE


def write(run: Path, handover: Handover) -> None:
    """Writes the handover atomically, so that a reader never sees half of it."""
    path = path_of(run)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(asdict(handover), sort_keys=True), encoding="utf-8")
    temporary.replace(path)


def read(run: Path) -> Handover | None:
    """The pending handover, `None` without one or when it cannot be read."""
    try:
        raw = parse_json(path_of(run).read_text(encoding="utf-8"))
        known = {name: raw[name] for name in Handover.__dataclass_fields__ if name in raw}
        return Handover(**known)
    except FileNotFoundError:
        return None
    except OSError, ValueError, TypeError, KeyError:
        return None


def remove(run: Path) -> None:
    """Forgets the handover once its switch is done or given up."""
    path_of(run).unlink(missing_ok=True)


def alive(handover: Handover, instance_lock: Path) -> bool:
    """Whether the one that is to switch still runs; otherwise the handover is left over."""
    if handover.by == SERVE:
        return locks.is_held(instance_lock)
    try:
        os.kill(handover.pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def pending(run: Path, instance_lock: Path) -> Handover | None:
    """The handover whose switch is still to come; one left by a process that ended is not."""
    handover = read(run)
    if handover is None or not alive(handover, instance_lock):
        return None
    return handover


def remember_call(run: Path, call: str, job: int) -> None:
    """Notes the job a command line queued for a restore, by the call's request ID.

    `serve` ends the command line that waits for it before the switch; its parent starts it again
    with the same request ID, and then it waits for this job instead of queuing a new one.
    """
    folder = run / _CALLS
    folder.mkdir(parents=True, exist_ok=True)
    (folder / call).write_text(str(job), encoding="utf-8")


def job_of_call(run: Path, call: str) -> int | None:
    """The job a command line queued for a restore before it was started again; `None` if none."""
    try:
        return int((run / _CALLS / call).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
