"""The overview of the program's state, as `status` and the status page show it (CLI-04, UI-13)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.kernel.databases import DatabaseCapabilities
from app.kernel.files import StorageCapabilities
from app.modules.system.domain.activity import LastDay
from app.modules.system.domain.tool_directory import SystemProfile, ToolEntry


@dataclass(frozen=True, slots=True)
class VolumeStatus:
    """One volume of the container, or one of the external paths (DAT-01).

    Attributes:
        name: `config`, `data` or the name of an external path.
        path: Where it is mounted.
        free_bytes: Free space, `None` if the folder is missing.
        writable: Whether the program can write there; never for an external path set
            `read_only`.
        files: What the file gateway's area there can do; `None` for `/config`, which is no
            area (DAT-01).
    """

    name: str
    path: Path
    free_bytes: int | None
    writable: bool
    files: StorageCapabilities | None = None


@dataclass(frozen=True, slots=True)
class DataPart:
    """One top-level entry of `/config` and the bytes it takes (DAT-17).

    Attributes:
        name: For example `core.sqlite` (with the files next to it) or `logs`.
        size: Bytes, everything below a folder included.
    """

    name: str
    size: int


@dataclass(frozen=True, slots=True)
class ConnectionStatus:
    """A connection of the program to a service outside it, such as its external database.

    Attributes:
        name: What it connects to; its label is the text `status.connection_name.<name>`, or
            `status.connection_name.<need>` with `<name>` for a named instance of a `multiple`
            need.
        target: Where, for example `aquarium on db:5432`; never a user or a password, and only
            for an administrator.
        configured: The program has this connection; without it the rest is `None`.
        reachable: The service answered now.
        seconds: How long connecting and the answer took; `None` when it failed.
        migrations: For a database the program migrates: whether its tables are `current`, lack
            migrations of this version (`outdated`) or come from a newer one (`too_new`); `None`
            for other connections and while it cannot be read.
        capabilities: For a database: what it can do, known without connecting; `None` for
            other connections and without one set up.
        need: The need this connection belongs to when it comes from `connections.needs`; `None`
            for fixed connections such as the external database.
        restore_interrupted: A restore of this database ended halfway, so that its tables are
            incomplete until a backup is restored; `migrations` is `None` then.
    """

    name: str
    target: str | None
    configured: bool
    reachable: bool | None
    seconds: float | None
    migrations: Literal["current", "outdated", "too_new"] | None = None
    capabilities: DatabaseCapabilities | None = None
    need: str | None = None
    restore_interrupted: bool = False


@dataclass(frozen=True, slots=True)
class CleanupDue:
    """A deleted account whose module cleanups have not all run yet (DAT-03).

    Attributes:
        user: The retired user name; `None` for who is no administrator.
        cleanups: The cleanups still to run, for example `example`.
    """

    user: str | None
    cleanups: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ServerStatus:
    """What the web server and the container have, as `serve` measured it (UI-02, CTR-16).

    Attributes:
        running: `serve` runs; without it the cores and the memory are measured now and the
            workers, threads and the stage are unknown.
        cores: The usable cores (affinity and cgroup quota).
        quota: The cgroup CPU quota as `cpu.max` writes it, `None` without one.
        workers: The web workers that take requests now, `None` without `serve`.
        workers_min: The fewest web workers.
        workers_by_cores: The most web workers: one per usable core, at least `workers_min`.
        threads_limit: The most threads per web worker.
        threads: The threads of all web workers now, `None` until measured.
        stage: The stage of the memory emergency mode, 0 for normal, `None` without `serve`.
        memory_used: Bytes in use, `None` when they cannot be read.
        memory_limit: The container's limit, or the machine's memory.
        memory_pressure: Percentage of the last minute in which tasks waited for memory.
        regulator: What the capacity regulator does now (`steady`, `starting`, `draining`,
            `pausing`, `most`, `cpu_full`, `memory_short`), `None` without `serve` or before it
            decided.
        regulator_change: Its last step (`up`, `down`, `renew`), `None` before the first.
        regulator_why: Why it took that step (`queue`, `threads`, `cpu`, `low_load`, `lifetime`,
            `memory`, `emergency`), `None` before the first.
        caches_used: What the caches hold together, `None` before the memory regulator decided.
        caches_budget: What the memory regulator allows them together.
        # aquarium:begin part rack-cache
        rack_most: The most the rack cache may hold: half its tmpfs.
        cache_tmpfs: The size of the rack cache's tmpfs, its ceiling.
        # aquarium:end part rack-cache
        workers_most: The most web workers the regulator starts now: `workers_by_cores`, or
            fewer with a cap.
        # aquarium:begin part worker-limit
        workers_ceiling: The cap of `WEB_MAX_WORKERS`, `None` without one.
        # aquarium:end part worker-limit
        draining: The web workers being drained now.
        jobs_most: The most jobs at a time: 8, or fewer with `JOBS_MAX_PARALLEL`.
        jobs_ceiling: The cap of `JOBS_MAX_PARALLEL`, `None` without one.
        steward_requests: The most requests the web's steward holds at once, by the memory.
        mcp_steward_requests: The same for MCP's steward, `None` without it.
        shm_size: The size of `/dev/shm`, where the database engine maps its shared files.
        shm_used: What those files take of it now.
        # aquarium:begin part rack-cache
        cache_rack: What the rack cache holds now, `None` before the watcher measured it.
        cache_entries: Its entries, `None` when they cannot be counted.
        # aquarium:end part rack-cache
        scribe_queue: The writes waiting for the scribe, `None` without it.  # aquarium:variant reef
        scribe_failed: Its writes that failed since it started.  # aquarium:variant reef
        watched: The processes the watcher watches now, `None` without its state.
        crashes: Processes that ended without a clean exit since the watcher started.
        freezes: Times the database froze since the watcher started.
    """

    running: bool
    cores: int
    quota: str | None
    workers: int | None
    workers_min: int
    workers_by_cores: int
    threads_limit: int
    threads: int | None
    stage: int | None
    memory_used: int | None
    memory_limit: int | None
    memory_pressure: float | None
    regulator: str | None = None
    regulator_change: str | None = None
    regulator_why: str | None = None
    caches_used: int | None = None
    caches_budget: int | None = None
    # aquarium:begin part rack-cache
    rack_most: int | None = None
    cache_tmpfs: int | None = None
    # aquarium:end part rack-cache
    workers_most: int | None = None
    workers_ceiling: int | None = None  # aquarium:part worker-limit
    draining: int = 0
    jobs_most: int | None = None
    jobs_ceiling: int | None = None
    steward_requests: int | None = None
    mcp_steward_requests: int | None = None
    shm_size: int | None = None
    shm_used: int | None = None
    # aquarium:begin part rack-cache
    cache_rack: int | None = None
    cache_entries: int | None = None
    # aquarium:end part rack-cache
    scribe_queue: int | None = None  # aquarium:variant reef
    scribe_failed: int | None = None  # aquarium:variant reef
    watched: int | None = None
    crashes: int | None = None
    freezes: int | None = None


@dataclass(frozen=True, slots=True)
class StatusReport:
    """The program's state.

    Attributes:
        same_device: `/data`, which holds the backups, is on the same disk as `/config`, so a
            failing disk takes the backups with it (BAK-05).
        server: Cores, workers, threads and the memory emergency mode.
        data: What `/config` holds, largest first, so that growth shows (DAT-17).
        last_day: The last 24 hours: memory, emergency mode, requests and the jobs that ended
            per hour (UI-13).
        backup_key: The fingerprint of the key that signs the backups, to note down: after the
            loss of `/config` a restore asks for it (BAK-03); `None` when the key cannot be read.
        waiting_backups: Backups made on `/config` that wait for `/data` to be reached (the
            outbox); the worker delivers them, but until then they are not on the NAS.
        cleanups_due: Deleted accounts whose module cleanups have not all run yet, oldest first;
            each stays until its cleanups ran (DAT-03).
        connections: The connections to services outside the program, each probed now.
        system: The system profile the last start recorded (DAT-07); `None` without a record.
        tools: The external programs as the last start found them, by name.
    """

    program: str
    version: str
    python: str
    architecture: str
    language: str
    log_files: bool
    volumes: tuple[VolumeStatus, ...]
    same_device: bool
    server: ServerStatus
    data: tuple[DataPart, ...]
    last_day: LastDay
    backup_key: str | None
    waiting_backups: int = 0
    cleanups_due: tuple[CleanupDue, ...] = ()
    connections: tuple[ConnectionStatus, ...] = ()
    system: SystemProfile | None = None
    tools: tuple[ToolEntry, ...] = ()
