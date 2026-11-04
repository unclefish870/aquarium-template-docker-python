"""The storage the user provides, with its folders and marker files (CTR-13, DAT-01).

`/storage` holds every backup in the fixed folder `backups/` and the folders of `storage.folders`.
Each folder has a marker file `.aquarium`, the storage itself one with its identity, which `/data`
records. At the start the program refuses a storage that is not mounted, not writable, has a folder
without its marker, or is another one than the data belongs to: a NAS share that failed to mount
must not quietly become an empty local folder that receives the backups.
"""

import logging
import os
import uuid
from collections.abc import Mapping
from pathlib import Path

from app.kernel.errors import ConfigError
from app.kernel.events import Event
from app.platform import system
from app.platform.files import write_atomic
from app.platform.volumes import MOUNTS

logger = logging.getLogger(__name__)

MARKER = ".aquarium"
BACKUPS = "backups"
# Created by some file systems in every new volume; an empty storage may hold it.
_IGNORED = frozenset({"lost+found"})
ACCEPT_NEW_VARIABLE = "ACCEPT_NEW_STORAGE"


def check_storage_mounted(storage: Path, mounts: Path | None = None) -> None:
    """Refuses a storage that is no mount of its own, so that it never ends up in the container.

    Args:
        storage: The storage, `/storage`.
        mounts: The mount table; /proc/mounts unless a test gives its own.

    Raises:
        ConfigError: /proc/mounts names no mount at the folder.
    """
    try:
        lines = (mounts or MOUNTS).read_text(encoding="utf-8").splitlines()
    except OSError:
        return  # without /proc/mounts the check is left out, as for the data volume
    target = str(storage.resolve())
    points = {line.split()[1].replace("\\040", " ") for line in lines if len(line.split()) > 1}
    if target not in points:
        raise ConfigError("storage_not_mounted", folder=str(storage))


def prepare_storage(
    storage: Path,
    folders: Mapping[str, str],
    record: Path,
    *,
    accept_new: bool = False,
) -> None:
    """Checks the storage and creates what is missing: the folders and their markers.

    A storage without marker is set up only while it is empty. A folder added to `storage.folders`
    by a newer program version is created; an existing folder without its marker is refused,
    because it is usually the empty mount point of a share that is not there.

    Args:
        storage: The storage, `/storage`.
        folders: The folders besides `backups/`, by name with their purpose.
        record: The file in `/data` that names the storage the data belongs to.
        accept_new: Take this storage although the data belonged to another one; set by the user
            with the environment variable `ACCEPT_NEW_STORAGE` after a deliberate change.

    Raises:
        ConfigError: The storage cannot be written, is not empty without a marker, is another one
            than the data belongs to, or a folder lacks its marker.
    """
    if not system.is_writable(storage):
        raise ConfigError("storage_not_writable", folder=str(storage), user=_user())
    identity = _identity(storage / MARKER)
    if identity is None:
        identity = _set_up(storage, record, accept_new=accept_new)
    known = _identity(record)
    if known != identity:
        if known is not None and not accept_new:
            raise ConfigError("storage_changed", folder=str(storage), variable=ACCEPT_NEW_VARIABLE)
        if known is not None:
            logger.warning(Event.STORAGE_ACCEPTED, extra={"folder": str(storage)})
        _write(record, identity)
    for name, purpose in {BACKUPS: "backups of the program", **folders}.items():
        folder = storage / name
        if not folder.exists():
            _write(folder / MARKER, purpose)
            logger.info(Event.STORAGE_FOLDER_CREATED, extra={"folder": str(folder)})
        elif not (folder / MARKER).is_file():
            raise ConfigError("storage_marker_missing", folder=str(folder), marker=MARKER)


def is_in_place(storage: Path, record: Path) -> bool:
    """Tells, by reading only, whether the storage the data belongs to is still there.

    For the health check, which runs every half minute and must not write to a NAS: the root
    marker names the identity in `record`, and `backups/` has its marker. Without a record the
    data has no storage yet; the next start sets it up.

    Args:
        storage: The storage, `/storage`.
        record: The file in `/data` that names the storage the data belongs to.
    """
    known = _identity(record)
    if known is None:
        return True
    return _identity(storage / MARKER) == known and (storage / BACKUPS / MARKER).is_file()


def _set_up(storage: Path, record: Path, *, accept_new: bool) -> str:
    """Marks an empty storage as this program's; refuses one with foreign content."""
    if any(entry.name not in _IGNORED for entry in storage.iterdir()):
        raise ConfigError("storage_marker_missing", folder=str(storage), marker=MARKER)
    if record.exists() and not accept_new:
        raise ConfigError("storage_changed", folder=str(storage), variable=ACCEPT_NEW_VARIABLE)
    identity = uuid.uuid4().hex
    _write(storage / MARKER, identity)
    logger.info(Event.STORAGE_SET_UP, extra={"folder": str(storage)})
    return identity


def _identity(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _write(path: Path, text: str) -> None:
    try:
        write_atomic(path, f"{text}\n".encode())
    except OSError as error:
        raise ConfigError("storage_not_writable", folder=str(path.parent), user=_user()) from error


def _user() -> str:
    return f"{os.getuid()}:{os.getgid()}"
