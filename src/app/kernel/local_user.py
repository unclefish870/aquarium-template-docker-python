"""A name for the local user when the system knows none, set once when the program starts."""

import getpass
import os

# The name the program gives a user without one; it never leaves the container.
NAME = "aquarium"


def name_the_local_user() -> None:
    """Sets `LOGNAME` when neither the environment nor `/etc/passwd` names the user.

    asyncssh asks for the local user's name on every SFTP connection, though it reads no SSH
    configuration here. A container may run under any user ID (SEC-10), such as the image's
    10001, with no entry in `/etc/passwd` and no `USER`: `getpass.getuser()` then raises
    `OSError`, which asyncssh does not catch; an empty `LOGNAME` counts as none. The name is never
    sent to a server. Called once at the start of `python -m app`, before any thread runs, so
    that no thread changes the environment beside others that read it; every process the
    program starts inherits it.
    """
    try:
        getpass.getuser()
    except OSError:
        os.environ["LOGNAME"] = NAME
