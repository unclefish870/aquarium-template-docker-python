"""The config volume must be local and writable (CTR-13, DAT-05).

SQLite with WAL needs working `fcntl` locks and shared memory (`mmap`); network file systems do not
provide them reliably. At every start of `serve` and of every command the program checks the file
system type of `/config` and runs a self-test there; if either fails, it refuses to start with the
reason and the solution. There is no setting to skip it.
"""

import errno
import fcntl
import mmap
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from app.kernel.errors import ConfigError
from app.platform import system
from app.platform.locks import _FLOCK, OFD_SETLK

MOUNTS = Path("/proc/mounts")
# File systems on which SQLite's locks or shared memory are not reliable.
NETWORK = frozenset({"nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "drvfs", "ceph", "glusterfs"})
# Each run uses a probe of its own: `serve`, a command and a backup may check at the same time.
PROBE_PREFIX = ".volume-check-"
# A second process reads what the first wrote through mmap.
_READER = (
    "import mmap, sys\n"
    "with open(sys.argv[1], 'r+b') as f, mmap.mmap(f.fileno(), 16) as m:\n"
    "    sys.stdout.write(m[:16].hex())\n"
)


def file_system(folder: Path, mounts: Path = MOUNTS) -> str | None:
    """The file system type of the mount that holds the folder, from /proc/mounts.

    Returns:
        The type, for example `ext4` or `nfs4`; `None` when /proc/mounts cannot be read.
    """
    try:
        lines = mounts.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    target = str(folder.resolve())
    best, kind = "", None
    for line in lines:
        fields = line.split()
        if len(fields) < 3:  # noqa: PLR2004 - device, mount point, type
            continue
        point = fields[1].replace("\\040", " ")
        inside = target == point or target.startswith(point.rstrip("/") + "/")
        if inside and len(point) >= len(best):
            best, kind = point, fields[2]
    return kind


def is_network(kind: str | None) -> bool:
    """Tells whether a file system type is a network or FUSE file system."""
    return kind is not None and (kind in NETWORK or is_fuse(kind))


def is_fuse(kind: str | None) -> bool:
    """Tells whether a file system type is FUSE, such as Unraid's /mnt/user (`fuse.shfs`)."""
    return kind is not None and (kind == "fuse" or kind.startswith("fuse."))


# FUSE file systems that pool the disks of this machine: local, not a share.
LOCAL_FUSE = frozenset({"fuse.shfs", "fuse.mergerfs"})


def is_share(kind: str | None) -> bool:
    """Tells whether a file system type is a mounted share.

    A share is a network or FUSE file system that does not pool the disks of this machine.
    """
    return is_network(kind) and kind not in LOCAL_FUSE


def check_config_volume(folder: Path, mounts: Path = MOUNTS) -> None:
    """Refuses a config volume that is not local, not writable, or fails the self-test.

    Raises:
        ConfigError: The folder is on a network or FUSE file system, cannot be written, or its
            locks or shared memory do not work.
    """
    kind = file_system(folder, mounts)
    if is_fuse(kind):
        raise ConfigError("config_volume_fuse", folder=str(folder), type=kind or "")
    if is_network(kind):
        raise ConfigError("config_volume_network", folder=str(folder), type=kind or "")
    if not system.is_writable(folder):
        try:
            stat = folder.stat()
            owner = f"{stat.st_uid}:{stat.st_gid}"
        except OSError:
            owner = "?"
        user = f"{os.getuid()}:{os.getgid()}"
        raise ConfigError("config_volume_not_writable", folder=str(folder), user=user, owner=owner)
    if not self_test(folder):
        raise ConfigError("config_volume_unsafe", folder=str(folder), type=kind or "")


def self_test(folder: Path) -> bool:
    """Checks that an `fcntl` lock excludes a second holder and that `mmap` is shared.

    Two open file descriptions stand for two processes for open file description locks; a second
    process reads what this one wrote through `mmap`.
    """
    data = os.urandom(16)
    try:
        handle, name = tempfile.mkstemp(prefix=PROBE_PREFIX, dir=folder)
    except OSError:
        return False
    os.close(handle)
    probe = Path(name)
    try:
        with probe.open("w+b") as first, probe.open("r+b") as second:
            first.write(bytes(16))
            first.flush()
            if not _locks_exclude(first.fileno(), second.fileno()):
                return False
            with mmap.mmap(first.fileno(), 16) as shared:
                shared[:16] = data
                shared.flush()
                seen = subprocess.run(  # noqa: S603 - this Python with a fixed script
                    [sys.executable, "-I", "-c", _READER, str(probe)],
                    capture_output=True,
                    text=True,
                    timeout=20,
                    check=False,
                )
        return seen.returncode == 0 and seen.stdout == data.hex()
    except OSError, ValueError, subprocess.TimeoutExpired:
        return False
    finally:
        probe.unlink(missing_ok=True)


def _locks_exclude(first: int, second: int) -> bool:
    lock = struct.pack(_FLOCK, fcntl.F_WRLCK, os.SEEK_SET, 0, 0, 0)
    fcntl.fcntl(first, OFD_SETLK, lock)
    try:
        fcntl.fcntl(second, OFD_SETLK, lock)
    except OSError as error:
        return error.errno in {errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES}
    return False
