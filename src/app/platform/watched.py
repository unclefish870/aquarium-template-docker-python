"""The processes that use a database register themselves for the watcher (DAT-11, CTR-15).

Every process that `serve` or the command line's deputy starts gets `AQUARIUM_WATCHED` in its
environment. Before it opens a database, it registers itself: a file `<pid>.json` in the folder of
the registered processes, with its start time, so that a process ID used again is never taken for
it, and its command line for the log. A clean end removes the file (`atexit`). A process that a
signal ended, or that crashed, leaves it behind, and the watcher takes that for a hard end and
checks the database (entrypoints/watcher.py).

A web worker of Granian also names its parent, Granian's own process (`follow_parent`): when that
one is killed, its worker lives on without it, with the database open and on a socket nobody
reaches; the watcher ends such an orphan.

It also has `faulthandler` write the stacks of all its threads into `<pid>.stacks`: by itself when
it crashes, and on `STACKS_SIGNAL`, which the watcher sends to a process whose request hangs, just
before it ends that process. Beside it, the process reports what its caches hold in `<pid>.memory`
(platform/memory_share.py). Without the variable, as in the tests and in `serve` itself (PID 1,
which opens no database once it started), nothing is registered.
"""

import atexit
import contextlib
import faulthandler
import json
import os
import signal
import sys
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from app.platform.files import parse_json

# Set in the environment of every process the watcher watches.
WATCHED_VARIABLE = "AQUARIUM_WATCHED"
# The signal that has a registered process write the stacks of its threads.
STACKS_SIGNAL = signal.SIGUSR1
# The folder belongs to the program alone, as the other folders of the run folder (DAT-18).
FOLDER_MODE = 0o770
PROC = Path("/proc")
# The field of /proc/<pid>/stat with the start time, counted after the command's closing bracket.
_START_FIELD = 19

_lock = threading.Lock()
# The registration of this process, `None` before it registered; `False` once it left for good.
_mine: Path | bool | None = None
_stacks: IO[str] | None = None


@dataclass(frozen=True, slots=True)
class Registration:
    """A registered process.

    Attributes:
        pid: Its process ID.
        started: Its start time in clock ticks since the boot (`/proc/<pid>/stat`).
        command: Its command line, shortened, for the log.
        parent: The process ID and start time of the parent it lives no longer than; `None` for
            one that may outlive its parent.
    """

    pid: int
    started: int
    command: str
    parent: tuple[int, int] | None = None


def start_time(pid: int, proc: Path = PROC) -> int | None:
    """The start time of a process in clock ticks since the boot; `None` when it does not run."""
    try:
        stat = (proc / str(pid) / "stat").read_text(encoding="ascii", errors="replace")
    except OSError:
        return None
    fields = stat.rsplit(")", 1)[-1].split()
    try:
        return int(fields[_START_FIELD])
    except IndexError, ValueError:
        return None


def registration_path(folder: Path, pid: int) -> Path:
    """The file of a registered process."""
    return folder / f"{pid}.json"


def stacks_path(folder: Path, pid: int) -> Path:
    """Where a registered process writes the stacks of its threads."""
    return folder / f"{pid}.stacks"


def memory_path(folder: Path, pid: int) -> Path:
    """Where a registered process reports what its caches hold (platform/memory_share.py)."""
    return folder / f"{pid}.memory"


def register(folder: Path, environ: Mapping[str, str] = os.environ) -> Path | None:
    """Registers this process before it opens a database, once; only with `WATCHED_VARIABLE`.

    Returns:
        Its registration, `None` when it is not watched. A failure to write is logged by nobody:
        the process runs, unwatched, as before the watcher.
    """
    global _mine, _stacks  # noqa: PLW0603 - one registration per process
    if WATCHED_VARIABLE not in environ:
        return None
    with _lock:
        if isinstance(_mine, Path):
            return _mine
        if _mine is False:
            return None
        pid = os.getpid()
        started = start_time(pid)
        if started is None:
            return None
        command = " ".join(sys.orig_argv)[:200]
        path = registration_path(folder, pid)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with contextlib.suppress(PermissionError):  # made by another user of the group
                folder.chmod(FOLDER_MODE)
            stacks = stacks_path(folder, pid).open("w", encoding="utf-8")
            temporary = path.with_name(path.name + ".tmp")
            content = {"pid": pid, "started": started, "command": command}
            temporary.write_text(json.dumps(content), encoding="utf-8")
            temporary.replace(path)
        except OSError:
            return None
        _stacks = stacks
        faulthandler.enable(stacks, all_threads=True)
        if threading.current_thread() is threading.main_thread():
            faulthandler.register(STACKS_SIGNAL, stacks, all_threads=True)
        _mine = path
        atexit.register(unregister)
        return path


def follow_parent() -> None:
    """Names this process's parent in its registration: it is not to outlive it.

    Granian's web workers say so: Granian's process restarts its worker, but when that process is
    killed itself, the worker would live on as an orphan.
    """
    with _lock:
        mine = _mine
        if not isinstance(mine, Path):
            return
        parent = os.getppid()
        started = start_time(parent)
        registration = read_registration(mine)
        if started is None or registration is None:
            return
        content = {
            "pid": registration.pid,
            "started": registration.started,
            "command": registration.command,
            "parent": [parent, started],
        }
        with contextlib.suppress(OSError):
            temporary = mine.with_name(mine.name + ".tmp")
            temporary.write_text(json.dumps(content), encoding="utf-8")
            temporary.replace(mine)


def unregister() -> None:
    """Removes the registration at a clean end; later calls of `register` register nothing."""
    global _mine, _stacks
    with _lock:
        mine, _mine = _mine, False
        if not isinstance(mine, Path):
            return
        stacks, _stacks = _stacks, None
        if stacks is not None:
            with contextlib.suppress(Exception):
                faulthandler.disable()
                faulthandler.unregister(STACKS_SIGNAL)
            stacks.close()
            stacks_path(mine.parent, int(mine.stem)).unlink(missing_ok=True)
        memory_path(mine.parent, int(mine.stem)).unlink(missing_ok=True)
        mine.unlink(missing_ok=True)


def read_registration(path: Path) -> Registration | None:
    """A registration as its process wrote it; `None` for a damaged or half-written one."""
    try:
        raw = parse_json(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(raw, dict):
        return None
    pid, started, command = raw.get("pid"), raw.get("started"), raw.get("command")
    if not isinstance(pid, int) or not isinstance(started, int) or not isinstance(command, str):
        return None
    parent = raw.get("parent")
    if isinstance(parent, list) and len(parent) == 2 and all(isinstance(n, int) for n in parent):  # noqa: PLR2004 - pid, start
        return Registration(pid, started, command, (parent[0], parent[1]))
    return Registration(pid, started, command)


def registrations(folder: Path) -> dict[int, Registration]:
    """Every registration in the folder, by process ID; none without the folder."""
    try:
        paths = [p for p in folder.iterdir() if p.suffix == ".json"]
    except OSError:
        return {}
    found = {}
    for path in paths:
        registration = read_registration(path)
        if registration is not None and path.stem == str(registration.pid):
            found[registration.pid] = registration
    return found


def running(folder: Path, proc: Path = PROC) -> list[int]:
    """The registered processes that still run: those whose start time matches their own."""
    return [
        pid
        for pid, registration in registrations(folder).items()
        if start_time(pid, proc) == registration.started
    ]
