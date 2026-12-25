"""A folder every user ID of the program's group writes, and no other (CTR-13).

`/config` lets every user ID of the program's group write its files; the folders the program
makes for its rack cache (platform/cache_store.py) and for the files the database engine maps
between its processes (platform/database_engine.py) follow the same rule. Each lies in a folder
every user may write, such as `/dev/shm`, with the sticky bit; there the kernel lets no process open
a file of another user with `O_CREAT` (`fs.protected_regular`), whatever its rights. In a folder of
their own, without that bit, each user ID of the group opens the files of the others.
"""

import os
import stat
from pathlib import Path

MODE = 0o770


def problem(folder: Path) -> tuple[str, dict[str, str]] | None:
    """Makes the folder when it is missing and tells what keeps this process from using it.

    Returns:
        `None` when the process may use it; otherwise `unusable` (it cannot be made), `unsafe`
        (no plain folder, or rights other than 0770 that this process may not set) or `foreign`
        (neither this user nor one of its groups owns it), with the details for the message.
    """
    try:
        folder.mkdir(mode=MODE)
    except FileExistsError:
        pass
    except OSError as error:
        return "unusable", {"detail": str(error)}
    else:
        folder.chmod(MODE)  # the umask took bits away
    info = folder.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        return "unsafe", {"mode": "not a folder"}
    mode = stat.S_IMODE(info.st_mode)
    mine = info.st_uid == os.geteuid()
    if mine and mode != MODE:
        folder.chmod(MODE)
        mode = MODE
    if not mine and info.st_gid not in {os.getegid(), *os.getgroups()}:
        return "foreign", {
            "user": f"{os.geteuid()}:{os.getegid()}",
            "owner": f"{info.st_uid}:{info.st_gid}",
        }
    if mode != MODE:
        return "unsafe", {"mode": f"{mode:04o}"}
    return None


def make(folder: Path) -> None:
    """Makes a folder below one of these, if it is missing, with the rights of the group."""
    try:
        folder.mkdir(mode=MODE)
    except FileExistsError:
        pass
    else:
        folder.chmod(MODE)  # the umask took bits away
