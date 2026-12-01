"""The next version of the program, as far as its database is concerned (DAT-04, BAK-04).

A Django app with one more migration (tests/fakes/later) is installed in the test's process and
in the job processes it starts; `remove` takes it back: the older program on the newer data.
"""

import sys
from pathlib import Path

import pytest

from app import bootstrap

# The migration of the next version (tests/fakes/later); tests/fakes/broken fails halfway.
TAG = ("later", "0001_tag")
_STARTER = Path(__file__).parents[1] / "fakes" / "later_job.py"


class NextVersion:
    """Installs the next version's app, here and in every job process started from here."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._monkeypatch = monkeypatch
        self._installed = 0

    def install(self, app: str = "fakes.later") -> None:
        """Adds the app; Django must be set up (a command ran)."""
        from django.apps import apps  # noqa: PLC0415 - the program set Django up
        from django.conf import settings  # noqa: PLC0415

        apps.set_installed_apps([*settings.INSTALLED_APPS, app])
        self._installed += 1

        def command(job: int, console_level: int | None = None) -> list[str]:
            level = [] if console_level is None else ["--console-level", str(console_level)]
            return [sys.executable, str(_STARTER), app, str(job), *level]

        self._monkeypatch.setattr(bootstrap, "job_command", command)

    def remove(self) -> None:
        """Back to this version's apps."""
        from django.apps import apps  # noqa: PLC0415 - the program set Django up

        while self._installed:
            apps.unset_installed_apps()
            self._installed -= 1
        self._monkeypatch.undo()
