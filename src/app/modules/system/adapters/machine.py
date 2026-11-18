"""Adapters to the machine: volume facts and the core health probes."""

import http.client
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from http import HTTPStatus
from pathlib import Path

from app.kernel.files import FileArea
from app.modules.system.adapters.django_settings import peek_system_values
from app.modules.system.domain.status import ServerStatus
from app.platform import capacity, system
from app.platform.data_volume import is_in_place
from app.platform.database import reading
from app.platform.serve_state import BROKER, read_state


class LocalVolumes:
    """Volume facts from the local file system."""

    def free_bytes(self, folder: Path) -> int | None:
        """Returns the free space, or `None` if the folder is missing."""
        return system.free_bytes(folder)

    def is_writable(self, folder: Path) -> bool:
        """Tells whether the program can write in the folder."""
        return system.is_writable(folder)

    def same_device(self, first: Path, second: Path) -> bool:
        """Compares the devices of two folders."""
        return system.same_device(first, second)

    def part_sizes(self, folder: Path) -> dict[str, int]:
        """Measures the top-level entries of the folder."""
        return system.part_sizes(folder)


class ServeStateServer:
    """The web server's state from the state file of `serve`, else measured now (UI-02, CTR-16).

    Args:
        state_file: Where `serve` writes its state.
        cores: Measures the usable cores and the quota, for when `serve` does not run.
        memory: Reads the memory, for when `serve` does not run.
    """

    def __init__(
        self,
        state_file: Path,
        cores: Callable[[], tuple[int, str | None]] = capacity.measured_cores,
        memory: Callable[[], capacity.Memory | None] = capacity.read_memory,
    ) -> None:
        self._state_file = state_file
        self._cores = cores
        self._memory = memory

    def server(self) -> ServerStatus:
        """What `serve` wrote last; an unreadable file counts as `serve` not running."""
        try:
            state = read_state(self._state_file)
        except OSError, ValueError:
            state = None
        if state is not None:
            return ServerStatus(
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
            )
        cores, quota = self._cores()
        memory = self._memory()
        return ServerStatus(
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


class AreaProbe:
    """Healthy while an area of the file arm can be reached; reads only (DAT-01).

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
    with access from outside MCP over the network (MCP-05), and the broker.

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
        if set(state.pids) != set(state.children):
            return False
        return all(_alive(pid) for pid in state.pids.values())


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
        if not state.port or BROKER not in state.pids:  # the one listener on the port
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
