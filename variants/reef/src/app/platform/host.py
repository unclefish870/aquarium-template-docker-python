"""What the program needs of the host before it opens a database (CTR-10, CTR-15, DAT-11).

- **A kernel of at least 5.3** (`KERNEL`): the watcher learns of every ended process through a
  `pidfd` (`os.pidfd_open`), which older kernels lack.
- **Room in `/dev/shm`** (`SHM_NEEDED`): multiwriter maps its shared files there, sparse files of a
  fixed size (platform/database_engine.py). They take memory only as they fill, but a first touch of
  a page that finds the file system full is a SIGBUS that ends the process, not an error. So every
  process checks at its start that `/dev/shm` holds the files of three databases whole: the core's,
  the program's and one a restore checks. Docker gives a container 64 MiB unless told otherwise;
  `compose.yaml` gives it 1 GiB (`shm_size`), a ceiling that reserves nothing.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import ConfigError
from app.platform.database_engine import SIDECARS

KERNEL = (5, 3)
SHM = Path("/dev/shm")  # noqa: S108 - the shared memory of the container
# multiwriter 0.7.0 makes one index per database (`-mwidx`) of this size, for databases up to
# 32 GiB (2^24 pages and 4 Mi versions), and a header with its locks (`-mwlock`).
INDEX_BYTES = 218_656_768
LOCK_BYTES = 303_104
DATABASES = 3
SHM_NEEDED = DATABASES * (INDEX_BYTES + LOCK_BYTES)


@dataclass(frozen=True, slots=True)
class SharedMemory:
    """`/dev/shm` now.

    Attributes:
        size: The size of the file system.
        free: What is free in it.
        ours: What multiwriter's files of this container take of it.
    """

    size: int
    free: int
    ours: int


def kernel(release: str | None = None) -> tuple[int, int]:
    """The kernel's version, major and minor, from its release such as `6.8.0-45-generic`."""
    text = os.uname().release if release is None else release
    parts = text.split("-", 1)[0].split(".")
    try:
        return int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        return 0, 0


def check_kernel(release: str | None = None) -> None:
    """Refuses a kernel older than `KERNEL`.

    Raises:
        ConfigError: `kernel_too_old`.
    """
    found = kernel(release)
    if found < KERNEL:
        text = os.uname().release if release is None else release
        raise ConfigError("kernel_too_old", found=text, needed=".".join(map(str, KERNEL)))


def shared_memory(mount: Path = SHM, folder: Path = SIDECARS) -> SharedMemory:
    """Measures `/dev/shm` and what multiwriter's files take of it.

    Raises:
        OSError: The file system cannot be measured.
    """
    stats = os.statvfs(mount)
    ours = 0
    try:
        entries = list(os.scandir(folder))
    except FileNotFoundError:
        entries = []
    for entry in entries:
        try:
            ours += entry.stat(follow_symlinks=False).st_blocks * 512
        except FileNotFoundError:
            continue  # the last process removed it meanwhile
    return SharedMemory(stats.f_blocks * stats.f_frsize, stats.f_bavail * stats.f_frsize, ours)


def check_shared_memory(mount: Path = SHM, folder: Path = SIDECARS) -> None:
    """Refuses a `/dev/shm` that cannot hold the files of `DATABASES` databases whole.

    What this container's files take already counts as room: they are part of what they need.

    Raises:
        ConfigError: `shm_too_small`, or `shm_unusable` when it cannot be measured.
    """
    try:
        found = shared_memory(mount, folder)
    except OSError as error:
        raise ConfigError("shm_unusable", folder=str(mount), detail=error.strerror) from error
    if found.free + found.ours < SHM_NEEDED:
        raise ConfigError(
            "shm_too_small",
            folder=str(mount),
            size=_mib(found.size),
            free=_mib(found.free + found.ours),
            needed=_mib(SHM_NEEDED),
        )


def _mib(value: int) -> str:
    return f"{value / 1024 / 1024:.0f} MiB"
