"""Django in every process with the program's database, and in no other (DAT-03, CTR-15)."""

import json
import os
import subprocess
import sys
from collections.abc import Callable

import pytest

from app import processes
from app.entrypoints.application import Application
from app.entrypoints.web.serve import PATHS_VARIABLE, paths_variable
from app.kernel.paths import AppPaths
from app.platform import django_setup
from conftest import ROOT

# Starts the program as `serve` (PID 1), `--help`, `--version` and `health` do, then tells which
# modules of Django were loaded; a process of its own, as the tests' process has Django already.
_LOADED = """
import json, sys
from pathlib import Path
from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions, Terminal
from app.entrypoints.cli.run import main
from app.kernel.paths import AppPaths
paths = AppPaths(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
argv = json.loads(sys.argv[5])
if argv == ["serve"]:  # the start of `serve`, without its children
    Bootstrap(paths, {}).start(StartOptions(None, None, finish_update=False, django=False))
else:
    import io
    main(argv, Bootstrap(paths, {}), Terminal(io.StringIO(), io.StringIO(), io.StringIO()))
print(json.dumps(sorted(name for name in sys.modules if name.split(".")[0] == "django")))
"""


def _loaded(paths: AppPaths, argv: list[str]) -> list[str]:
    folders = [str(p) for p in (paths.program, paths.data, paths.storage, paths.secrets)]
    done = subprocess.run(  # noqa: S603 - this interpreter with the test's own script
        [sys.executable, "-c", _LOADED, *folders, json.dumps(argv)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    assert done.returncode == 0, done.stderr
    loaded: list[str] = json.loads(done.stdout.splitlines()[-1])
    return loaded


@pytest.mark.parametrize("argv", [["serve"], ["--help"], ["--version"], ["health"]])
def test_serve_and_the_quick_answers_load_no_django(paths: AppPaths, argv: list[str]) -> None:
    assert _loaded(paths, argv) == []


def test_the_counter_check_finds_django_in_a_command(paths: AppPaths) -> None:
    assert "django.db" in _loaded(paths, ["status"])


@pytest.mark.parametrize(
    "start",
    [
        processes._program,  # the preparing child and the worker process
        lambda: processes._program(web=True),  # a web worker
        lambda: processes._program(None, 1),  # a job process
    ],
    ids=["prepare-and-worker", "web-worker", "job"],
)
def test_every_child_of_serve_sets_django_up_for_the_programs_database(
    paths: AppPaths, monkeypatch: pytest.MonkeyPatch, start: Callable[[], Application]
) -> None:
    monkeypatch.setenv(PATHS_VARIABLE, paths_variable(paths))
    monkeypatch.setattr(os, "umask", lambda _mask: 0)
    assert not django_setup.is_set_up(paths.program_db)
    app = start()
    assert django_setup.is_set_up(app.paths.program_db)
