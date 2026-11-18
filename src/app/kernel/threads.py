"""Threads of the program, which may use the database (DAT-11).

Every thread of `src/` is a `ProgramThread`, or its line says `# no database` (a structural test
checks it). Django keeps one connection per thread and keeps it open (DAT-14), and a thread of
a web worker a second one for the requests that change data (platform/change_connections.py); a
thread that ends without closing them leaves them open for the rest of the process.
`ProgramThread` closes its connections when it ends, and a loop calls `unit()` before each round
of work, so that a connection to a file a restore replaced is opened anew. The threads of the
item pool (platform/parallel.py) run each item as such a unit and call `ending()` when they end.

The kernel imports nothing of the program, and Django even less: what `unit` and `ending` do,
the platform installs when it sets Django up (platform/django_setup.py); without Django they do
nothing. So the application layer, which never imports the platform (ARC-05), starts its threads
here too.
"""

import threading
from collections.abc import Callable


def _nothing() -> None:
    """Without Django a thread holds no connection."""


class _Hooks:
    """What the platform installs: before each unit of work, and when a thread ends."""

    def __init__(self) -> None:
        self.unit: Callable[[], None] = _nothing
        self.ending: Callable[[], None] = _nothing


HOOKS = _Hooks()
"""Set once by the platform when it sets Django up; tests put the defaults back."""


def unit() -> None:
    """Before each round of a loop: closes a connection that must not be used any more."""
    HOOKS.unit()


def ending() -> None:
    """When a thread ends: closes its connections; for a pool that starts its own threads."""
    HOOKS.ending()


def install(unit: Callable[[], None], ending: Callable[[], None]) -> None:
    """Sets what threads do before each unit of work and when they end (platform only)."""
    HOOKS.unit = unit
    HOOKS.ending = ending


class ProgramThread(threading.Thread):
    """A thread that closes its database connections when it ends, also after an error.

    A subclass puts its work into `work`, never into `run`, which would skip the closing.
    """

    def run(self) -> None:
        """Does the work, then closes this thread's connections."""
        try:
            self.work()
        finally:
            ending()

    def work(self) -> None:
        """The thread's work: the target it was given, or a subclass's own."""
        super().run()
