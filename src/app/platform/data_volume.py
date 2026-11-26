"""The data volume the user provides, with its folders and marker files (CTR-13, DAT-01).

`/data` holds every backup in the fixed folder `backups/` and the folders of `data.folders`.
Each folder has a marker file `.aquarium`, the data volume itself one with its identity, which
`/config` records. At the start the program refuses a data volume that is not mounted, not
writable, has a folder without its marker, or is another one than the config volume belongs to: a
NAS share that failed to mount must not quietly become an empty local folder that receives the
backups. The markers are written and read through the file gateway, the record through the writer of
`/config` (DAT-01, DAT-05).
"""

import logging
import os
import uuid
from collections.abc import Mapping
from pathlib import Path

from app.kernel.errors import AdapterError, ConfigError
from app.kernel.events import Event
from app.kernel.files import FileMissingError
from app.platform import locks, system
from app.platform.config_files import ConfigFiles
from app.platform.gateways.file_gateway.area import LocalArea
from app.platform.volumes import MOUNTS

logger = logging.getLogger(__name__)

MARKER = ".aquarium"
BACKUPS = "backups"
# Created by some file systems in every new volume; an empty data volume may hold it.
_IGNORED = frozenset({"lost+found"})
ACCEPT_NEW_VARIABLE = "ACCEPT_NEW_DATA_VOLUME"


def check_data_volume_mounted(data: Path, mounts: Path | None = None) -> None:
    """Refuses a data volume that is no mount of its own, so it never ends up in the container.

    Args:
        data: The data volume, `/data`.
        mounts: The mount table; /proc/mounts unless a test gives its own.

    Raises:
        ConfigError: /proc/mounts names no mount at the folder.
    """
    try:
        lines = (mounts or MOUNTS).read_text(encoding="utf-8").splitlines()
    except OSError:
        return  # without /proc/mounts the check is left out, as for the config volume
    target = str(data.resolve())
    points = {line.split()[1].replace("\\040", " ") for line in lines if len(line.split()) > 1}
    if target not in points:
        raise ConfigError("data_volume_not_mounted", folder=str(data))


def prepare_data_volume(
    data: Path,
    folders: Mapping[str, str],
    record: Path,
    *,
    lock: Path,
    accept_new: bool = False,
) -> None:
    """Checks the data volume and creates what is missing: the folders and their markers.

    A data volume without marker is set up only while it is empty. A folder added to `data.folders`
    by a newer program version is created; an existing folder without its marker is refused,
    because it is usually the empty mount point of a share that is not there.

    Args:
        data: The data volume, `/data`.
        folders: The folders besides `backups/`, by name with their purpose.
        record: The file in `/config` that names the data volume the config volume belongs to.
        lock: A lock file on the config volume: processes that start at once, such as `serve`
            and a command run right after it, set up an empty data volume one after the other,
            so that none sees a folder another one is still creating without its marker.
        accept_new: Take this data volume although the config volume belonged to another one; set
            by the user with the environment variable `ACCEPT_NEW_DATA_VOLUME` after a deliberate
            change.

    Raises:
        ConfigError: The data volume cannot be written, is not empty without a marker, is another
            one than the config volume belongs to, or a folder lacks its marker.
    """
    with locks.held(lock):
        _prepare(data, folders, record, accept_new=accept_new)


def _prepare(data: Path, folders: Mapping[str, str], record: Path, *, accept_new: bool) -> None:
    """`prepare_data_volume` while its lock is held."""
    if not system.is_writable(data):
        raise ConfigError("data_volume_not_writable", folder=str(data), user=_user())
    area = _area(data)
    identity = _marker(area, MARKER)
    if identity is None:
        identity = _set_up(area, data, record, accept_new=accept_new)
    known = _identity(record)
    if known != identity:
        if known is not None and not accept_new:
            raise ConfigError("data_volume_changed", folder=str(data), variable=ACCEPT_NEW_VARIABLE)
        if known is not None:
            logger.warning(Event.DATA_VOLUME_ACCEPTED, extra={"folder": str(data)})
        _record(record, identity)
    for name, purpose in {BACKUPS: "backups of the program", **folders}.items():
        folder = data / name
        if not _exists(area, name):
            _write(area, f"{name}/{MARKER}", purpose, data)
            logger.info(Event.DATA_VOLUME_FOLDER_CREATED, extra={"folder": str(folder)})
        elif _marker(area, f"{name}/{MARKER}") is None:
            raise ConfigError("data_volume_marker_missing", folder=str(folder), marker=MARKER)


def is_in_place(data: Path, record: Path) -> bool:
    """Tells, by reading only, whether the data volume of the config volume is still there.

    For the health check, which runs every half minute and must not write to a NAS: the root
    marker names the identity in `record`, and `backups/` has its marker. Without a record the
    config volume has no data volume yet; the next start sets it up.

    Args:
        data: The data volume, `/data`.
        record: The file in `/config` that names the data volume the config volume belongs to.
    """
    known = _identity(record)
    if known is None:
        return True
    area = _area(data)
    return _marker(area, MARKER) == known and _marker(area, f"{BACKUPS}/{MARKER}") is not None


def _set_up(area: LocalArea, data: Path, record: Path, *, accept_new: bool) -> str:
    """Marks an empty data volume as this program's; refuses one with foreign content."""
    try:
        names = {entry.path.name for entry in area.children()}
    except AdapterError, FileMissingError:
        names = set()
    if names - _IGNORED:
        raise ConfigError("data_volume_marker_missing", folder=str(data), marker=MARKER)
    if record.exists() and not accept_new:
        raise ConfigError("data_volume_changed", folder=str(data), variable=ACCEPT_NEW_VARIABLE)
    identity = uuid.uuid4().hex
    _write(area, MARKER, identity, data)
    logger.info(Event.DATA_VOLUME_SET_UP, extra={"folder": str(data)})
    return identity


def _area(data: Path) -> LocalArea:
    return LocalArea("data", data, own=True, writable=True)


def _marker(area: LocalArea, path: str) -> str | None:
    """The text of a marker, `None` if it is missing, a link or cannot be read."""
    try:
        with area.read(path) as file:
            return file.read().decode("utf-8", errors="replace").strip() or None
    except AdapterError, FileMissingError:
        return None


def _exists(area: LocalArea, path: str) -> bool:
    try:
        area.info(path)
    except AdapterError, FileMissingError:
        return False
    return True


def _identity(record: Path) -> str | None:
    """The identity `/config` records, `None` without one."""
    try:
        return record.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _record(record: Path, identity: str) -> None:
    try:
        ConfigFiles(record.parent).write(record.name, f"{identity}\n".encode())
    except OSError as error:
        raise ConfigError(
            "data_volume_not_writable", folder=str(record.parent), user=_user()
        ) from error


def _write(area: LocalArea, path: str, text: str, data: Path) -> None:
    try:
        area.write(path, f"{text}\n".encode())
    except (AdapterError, OSError) as error:
        folder = data.joinpath(path).parent
        raise ConfigError("data_volume_not_writable", folder=str(folder), user=_user()) from error


def _user() -> str:
    return f"{os.getuid()}:{os.getgid()}"
