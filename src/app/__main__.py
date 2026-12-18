"""`python -m app`: the program's command line, as the image's entry point runs it.

The first process is the command line's parent, without Django: it announces the command to the
command line's steward and runs it as its child (entrypoints/cli/parent.py). The child, the same
module with its call in the environment, runs the command (entrypoints/cli/run.py).
"""

import os
import sys
from collections.abc import Sequence

from app.entrypoints.cli.calls import CALL_VARIABLE, call_of
from app.kernel.local_user import name_the_local_user


def _here(words: Sequence[str]) -> int:
    """Runs a command line in this process, without announcement (entrypoints/cli/parent.py)."""
    from app.bootstrap import Bootstrap  # noqa: PLC0415 - the whole program only here
    from app.entrypoints.cli.run import main  # noqa: PLC0415 - the whole program only here

    return main(list(words), Bootstrap())


def _main() -> int:
    call = call_of(os.environ)
    if call is None:
        from app.entrypoints.cli.parent import Parent  # noqa: PLC0415 - without Django
        from app.kernel.paths import AppPaths  # noqa: PLC0415 - without Django

        child = [sys.executable, "-m", "app"]
        return Parent(AppPaths.container(), os.environ, child, _here).run(sys.argv[1:])
    # The child's own children, such as a job process, are no command line's child.
    os.environ.pop(CALL_VARIABLE, None)
    from app.bootstrap import Bootstrap  # noqa: PLC0415 - the whole program only in the child
    from app.entrypoints.cli.run import main  # noqa: PLC0415 - the whole program only in the child

    return main(sys.argv[1:], Bootstrap(), call=call)


# What the program creates on the volumes belongs to group 0 as well, so that any user ID in that
# group can work with it (CTR-13, SEC-10): folders 0770, files 0660.
os.umask(0o007)
name_the_local_user()
sys.exit(_main())
