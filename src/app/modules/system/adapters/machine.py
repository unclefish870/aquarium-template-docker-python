"""Adapters to the machine: volume facts and the core health probes."""

import http.client
import os
import sqlite3
from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import dataclass, replace
from http import HTTPStatus
from pathlib import Path

from app.kernel.errors import AppError
from app.kernel.files import FileArea, Reach, StorageCapabilities
from app.modules.system.adapters.django_settings import peek_system_values
from app.modules.system.domain.status import ServerStatus
from app.platform import (
    cache_store,  # aquarium:part rack-cache
    capacity,
    host,
    system,
)
from app.platform.data_volume import is_in_place
from app.platform.database import reading
from app.platform.document_writer import read_scribe_counts  # aquarium:variant reef
from app.platform.memory_regulator import RACK  # aquarium:part rack-cache
from app.platform.serve_state import STEWARD, read_state
from app.platform.watcher_state import read_watcher_state

# aquarium:begin part rack-cache
# How long the process keeps the count of the rack cache's entries: counting opens every shard,
# and `status` is asked often (DAT-18).
ENTRIES_SECONDS = 2.0


def kept_entries(folder: Path) -> int | None:
    """`cache_store.entries`, kept in the process's own cache for `ENTRIES_SECONDS` (DAT-18).

    Every count opens each shard of the rack cache; a busy status page would count it many
    times a second, each time in every web worker.
    """
    from app.platform.versions import blade  # noqa: PLC0415 - Django is set up by then

    found: int | None = blade().get_or_compute(
        f"cache_entries:{folder}", lambda: cache_store.entries(folder), ENTRIES_SECONDS
    )
    return found


# aquarium:end part rack-cache
class LocalVolumes:
    """Volume facts from the local file system, and what the file gateway's areas can do.

    Args:
        areas: The areas of the file gateway by their folders (DAT-01).
    """

    def __init__(self, areas: Mapping[Path, FileArea]) -> None:
        self._areas = areas

    def free_bytes(self, folder: Path) -> int | None:
        """Returns the free space, or `None` if the folder is missing.

        A remote area answers itself: `None` while its server cannot be reached, 0 where it does
        not tell its free space (its capabilities say so).
        """
        area = self._remote(folder)
        if area is None:
            return system.free_bytes(folder)
        if not area.healthy():
            return None
        try:
            return area.free_bytes()
        except AppError:
            return None

    def is_writable(self, folder: Path) -> bool:
        """Tells whether the program can write in the folder; a remote area while it answers."""
        area = self._remote(folder)
        if area is None:
            return system.is_writable(folder)
        return area.writable and area.healthy()

    def _remote(self, folder: Path) -> FileArea | None:
        """The remote area in the folder; nothing of it lies in the container."""
        area = self._areas.get(folder)
        if area is None or area.capabilities.reach is not Reach.REMOTE:
            return None
        return area

    def same_device(self, first: Path, second: Path) -> bool:
        """Compares the devices of two folders."""
        return system.same_device(first, second)

    def part_sizes(self, folder: Path) -> dict[str, int]:
        """Measures the top-level entries of the folder."""
        return system.part_sizes(folder)

    def capabilities(self, folder: Path) -> StorageCapabilities | None:
        """What the area in the folder can do; `None` where there is no area."""
        area = self._areas.get(folder)
        return None if area is None else area.capabilities


@dataclass(frozen=True, slots=True)
class ServerFiles:
    """Where the status finds what the processes beside `serve` counted (CTR-15, CTR-16, DAT-07).

    Attributes:
        watcher_state: The watcher's state file.
        scribe_counts: The scribe's counts.  # aquarium:variant reef
        rack_cache: The folder of the rack cache on its tmpfs.  # aquarium:part rack-cache
    """

    watcher_state: Path | None = None
    scribe_counts: Path | None = None  # aquarium:variant reef
    rack_cache: Path | None = None  # aquarium:part rack-cache


@dataclass(frozen=True, slots=True)
class Ceilings:
    """The optional caps of the environment, as this process read them (`capacity.ceiling`).

    Attributes:
        workers: `WEB_MAX_WORKERS`, `None` without one.  # aquarium:part worker-limit
        jobs: The most jobs at a time, with `JOBS_MAX_PARALLEL` or without.
        jobs_capped: Whether `JOBS_MAX_PARALLEL` set `jobs`.
    """

    workers: int | None = None  # aquarium:part worker-limit
    jobs: int | None = None
    jobs_capped: bool = False


class ServeStateServer:
    """The web server's state from the state file of `serve`, else measured now (UI-02, CTR-16).

    Args:
        state_file: Where `serve` writes its state.
        cores: Measures the usable cores and the quota, for when `serve` does not run.
        memory: Reads the memory, for when `serve` does not run.
        files: Where the watcher and the others leave what they counted.
        ceilings: The caps of the environment.
        shared_memory: Measures `/dev/shm`.
        entries: Counts the entries of the rack cache.  # aquarium:part rack-cache
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace
        self,
        state_file: Path,
        cores: Callable[[], tuple[int, str | None]] = capacity.measured_cores,
        memory: Callable[[], capacity.Memory | None] = capacity.read_memory,
        *,
        files: ServerFiles | None = None,
        ceilings: Ceilings | None = None,
        shared_memory: Callable[[], host.SharedMemory] = host.shared_memory,
        entries: Callable[[Path], int | None] = cache_store.entries,  # aquarium:part rack-cache
    ) -> None:
        self._entries = entries  # aquarium:part rack-cache
        self._state_file = state_file
        self._cores = cores
        self._memory = memory
        self._files = files or ServerFiles()
        self._ceilings = ceilings or Ceilings()
        self._shared_memory = shared_memory

    def server(self) -> ServerStatus:
        """What `serve` wrote last; an unreadable file counts as `serve` not running."""
        try:
            state = read_state(self._state_file)
        except OSError, ValueError:
            state = None
        if state is not None:
            found = ServerStatus(
                running=True,
                cores=state.cores,
                quota=state.quota,
                workers=state.workers,
                workers_min=capacity.MIN_WORKERS,
                workers_by_cores=state.workers_by_cores,
                threads_limit=state.threads_limit,
                threads=state.threads,
                stage=state.stage,
                memory_used=state.memory_used,
                memory_limit=state.memory_limit,
                memory_pressure=state.memory_pressure,
                regulator=state.regulator or None,
                regulator_change=state.regulator_change or None,
                regulator_why=state.regulator_why or None,
                caches_used=state.caches_used,
                caches_budget=state.caches_budget,
                # aquarium:begin part rack-cache
                rack_most=state.rack_most,
                cache_tmpfs=state.cache_tmpfs,
                # aquarium:end part rack-cache
                draining=len(state.draining),
                steward_requests=state.steward_requests or None,
                # aquarium:begin block external-access
                mcp_steward_requests=state.mcp_steward_requests or None,
                # aquarium:end block external-access
            )
        else:
            cores, quota = self._cores()
            memory = self._memory()
            found = ServerStatus(
                running=False,
                cores=cores,
                quota=quota,
                workers=None,
                workers_min=capacity.MIN_WORKERS,
                workers_by_cores=capacity.most_workers(cores),
                threads_limit=capacity.THREADS,
                threads=None,
                stage=None,
                memory_used=None if memory is None else memory.used,
                memory_limit=None if memory is None else memory.limit,
                memory_pressure=None if memory is None else memory.pressure,
            )
        return self._operation(found)

    def _operation(self, found: ServerStatus) -> ServerStatus:
        """Adds the caps, `/dev/shm`, the caches, the watcher and the others."""
        ceilings = self._ceilings
        most = found.workers_by_cores
        # aquarium:begin part worker-limit
        if ceilings.workers is not None:
            most = min(most, ceilings.workers)
        # aquarium:end part worker-limit
        try:
            shm: host.SharedMemory | None = self._shared_memory()
        except OSError:
            shm = None
        files = self._files
        watcher = None if files.watcher_state is None else read_watcher_state(files.watcher_state)
        # aquarium:begin variant reef
        scribe = None if files.scribe_counts is None else read_scribe_counts(files.scribe_counts)
        # aquarium:end variant reef
        # aquarium:begin part rack-cache
        shared = None if watcher is None else watcher.memory.caches.get(RACK, {}).get("used")
        entries = None if files.rack_cache is None else self._entries(files.rack_cache)
        # aquarium:end part rack-cache
        return replace(
            found,
            workers_most=most,
            workers_ceiling=ceilings.workers,  # aquarium:part worker-limit
            jobs_most=ceilings.jobs,
            jobs_ceiling=ceilings.jobs if ceilings.jobs_capped else None,
            shm_size=None if shm is None else shm.size,
            shm_used=None if shm is None else shm.ours,
            # aquarium:begin part rack-cache
            cache_rack=shared,
            cache_entries=entries,
            # aquarium:end part rack-cache
            scribe_queue=None if scribe is None else scribe.queue,  # aquarium:variant reef
            scribe_failed=None if scribe is None else scribe.failed,  # aquarium:variant reef
            watched=None if watcher is None else watcher.watched,
            crashes=None if watcher is None else watcher.counts.hard_ends,
            freezes=None if watcher is None else watcher.counts.freezes,
        )


class AreaProbe:
    """Healthy while an area of the file gateway can be reached; reads only (DAT-01).

    For the external paths: shown by `health` and `/health`, but optional, so that a share that is
    away does not make the program sick (CheckHealth's `optional`).

    Args:
        area: The area, such as `external:photos`.
    """

    def __init__(self, area: FileArea) -> None:
        self.name = area.name
        self._area = area

    def healthy(self) -> bool:
        """Opens the area's folder."""
        return self._area.healthy()


class WritableFolderProbe:
    """Healthy while the program can write in a folder, for example the config volume.

    Args:
        name: The name of the check.
        folder: The folder.
    """

    def __init__(self, name: str, folder: Path) -> None:
        self.name = name
        self._folder = folder

    def healthy(self) -> bool:
        """Tries to create and remove a file."""
        return system.is_writable(self._folder)


class DataVolumeProbe:
    """Healthy while the data volume of the config volume is mounted; reads only (CTR-13).

    A NAS share that drops while the program runs leaves an empty folder: its markers are gone,
    and the next backup would fail. The probe reads the markers instead of writing a file, so that
    the health check does not write to the NAS every half minute.

    Args:
        data: The data volume, `/data`.
        record: The file in `/config` that names the data volume the config volume belongs to.
    """

    name = "data_volume"

    def __init__(self, data: Path, record: Path) -> None:
        self._data = data
        self._record = record

    def healthy(self) -> bool:
        """Reads the markers of the data volume and of `backups/`."""
        return is_in_place(self._data, self._record)


class SettingsProbe:
    """Healthy while the stored settings can be read; reads only, never creates anything.

    Args:
        database: The core database, which holds them (FMT-07).
    """

    name = "settings"

    def __init__(self, database: Path) -> None:
        self._database = database

    def healthy(self) -> bool:
        """Reads their version; without a database yet it is healthy, the next start makes it."""
        return not self._database.exists() or peek_system_values(self._database)[0] >= 0


class DatabaseProbe:
    """Healthy while a database can be read; reads only, never creates anything.

    Args:
        name: The name of the check.
        database: The database file, such as the program database (DAT-03).
    """

    def __init__(self, name: str, database: Path) -> None:
        self.name = name
        self._database = database

    def healthy(self) -> bool:
        """Reads its schema; without a database yet it is healthy, the next start makes it."""
        if not self._database.exists():
            return True
        try:
            with closing(reading(self._database)) as connection:
                connection.execute("SELECT count(*) FROM sqlite_schema").fetchone()
        except sqlite3.Error:
            return False
        return True


class ServeProbe:
    """Healthy while `serve` runs every child, or when `serve` does not run (CTR-10, CTR-15).

    The state file names the children `serve` supervises: the web workers, the worker process,
    with access from outside MCP over the network (MCP-05), and the steward. A web worker that is
    drained, as the regulator renews one after its lifetime, is no longer a wanted child; it runs
    until its last answer is sent and may end any moment, so it counts neither way.

    Args:
        state_file: Where `serve` writes the process IDs of its children.
    """

    name = "processes"

    def __init__(self, state_file: Path) -> None:
        self._state_file = state_file

    def healthy(self) -> bool:
        """Reads the state file: every child alive, and `serve` has not failed."""
        try:
            state = read_state(self._state_file)
        except OSError, ValueError:
            return False
        if state is None:
            return True
        if state.failed or state.update_failed or not state.children:
            return False
        running = {name: pid for name, pid in state.pids.items() if name not in state.draining}
        if set(running) != set(state.children):
            return False
        return all(_alive(pid) for pid in running.values())


class WebProbe:
    """Healthy while the web answers `/health` with 200, or when `serve` does not run (CTR-10).

    `health` in the container's health check asks the web over HTTP, so that a Granian that runs
    but no longer answers counts as unhealthy. The web's own `/health` leaves this probe out: it
    would ask itself.

    Args:
        state_file: Where `serve` writes the port of the web.
        timeout: Seconds for the answer; the health check gives the whole command 5.
    """

    name = "web"

    def __init__(self, state_file: Path, timeout: float = 2.0) -> None:
        self._state_file = state_file
        self._timeout = timeout

    def healthy(self) -> bool:
        """Sends `GET /health` to the port in the state file."""
        try:
            state = read_state(self._state_file)
        except OSError, ValueError:
            return False
        if state is None:
            return True
        if not state.port or STEWARD not in state.pids:  # the one listener on the port
            return False
        connection = http.client.HTTPConnection("127.0.0.1", state.port, timeout=self._timeout)
        try:
            connection.request("GET", "/health", headers={"Host": "localhost"})
            return connection.getresponse().status == HTTPStatus.OK
        except OSError, http.client.HTTPException:
            return False
        finally:
            connection.close()


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
